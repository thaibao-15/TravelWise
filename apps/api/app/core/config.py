"""
Application settings — loaded from environment variables / .env file.

Database strategy:
- Set DATABASE_URL directly to use any SQLAlchemy-compatible database
  (e.g. PostgreSQL, SQLite for tests).
- If DATABASE_URL is not set, falls back to building the mssql+pyodbc URL
  from individual SQLSERVER_* variables (current SQL Server setup).

To migrate to PostgreSQL later:
  1. Set DATABASE_URL=postgresql+psycopg2://user:pass@host/dbname
  2. Remove or ignore SQLSERVER_* variables.
  3. No code changes required outside of this file.
"""

from typing import Optional
from urllib.parse import quote_plus

from pydantic import computed_field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    PROJECT_NAME: str = "TravelWise API"
    API_V1_STR: str = "/api/v1"

    # -------------------------------------------------------------------------
    # Primary database URL (database-agnostic).
    # Set this to override all SQLSERVER_* variables below.
    # Examples:
    #   SQL Server : mssql+pyodbc:///?odbc_connect=...
    #   PostgreSQL : postgresql+psycopg2://user:pass@localhost:5432/dbname
    #   SQLite     : sqlite:///./test.db   (for local testing only)
    # -------------------------------------------------------------------------
    DATABASE_URL: Optional[str] = None

    # -------------------------------------------------------------------------
    # SQL Server connection params (used only when DATABASE_URL is not set).
    # These are SQL Server-specific and will NOT be needed after PostgreSQL migration.
    # -------------------------------------------------------------------------
    SQLSERVER_SERVER: str = "localhost"
    SQLSERVER_PORT: int = 1433
    SQLSERVER_USER: str = "sa"
    SQLSERVER_PASSWORD: str = "12345"
    SQLSERVER_DB: str = "TravelWiseDB"
    SQLSERVER_DRIVER: str = "ODBC Driver 17 for SQL Server"
    SQLSERVER_TRUST_CERT: str = "yes"

    # -------------------------------------------------------------------------
    # JWT Configuration
    # -------------------------------------------------------------------------
    ENVIRONMENT: str = "development"
    JWT_SECRET: str = "your-secret-key"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    REFRESH_TOKEN_EXPIRE_MINUTES: int = 60 * 24 * 7  # 7 days

    # -------------------------------------------------------------------------
    # LLM Configuration (supports "gemini" and "openai")
    # -------------------------------------------------------------------------
    LLM_PROVIDER: str = "gemini"  # "gemini" or "openai"

    # Google Gemini Configuration
    GEMINI_API_KEY: Optional[str] = None
    GEMINI_MODEL: str = "gemini-3.1-flash-lite"
    GEMINI_VOICE_MODEL: str = "gemini-3.1-flash-lite"

    # OpenAI Configuration
    OPENAI_API_KEY: Optional[str] = None
    OPENAI_MODEL: str = "gpt-4o-mini"
    OPENAI_BASE_URL: Optional[str] = None

    # -------------------------------------------------------------------------
    # Blaze AI - Speech to Text Realtime Configuration
    # -------------------------------------------------------------------------
    BLAZE_API_KEY: Optional[str] = None
    BLAZE_STT_WS_URL: str = "wss://api.blaze.vn/v1/stt/realtime"
    BLAZE_STT_API_URL: str = "https://api.blaze.vn/v1/audio/transcriptions"
    BLAZE_STT_MODEL: str = "stt-stream-1.5"
    BLAZE_STT_SAMPLE_RATE: int = 16000
    BLAZE_STT_LANGUAGE: str = "vi"

    # -------------------------------------------------------------------------
    # Blaze AI - Text to Speech Configuration (Realtime WebSocket & Stream)
    # -------------------------------------------------------------------------
    BLAZE_TTS_WS_URL: str = "wss://api.blaze.vn/v1/tts/realtime"
    BLAZE_TTS_API_URL: str = "https://api.blaze.vn/v1/tts"
    BLAZE_TTS_VOICES_URL: str = "https://api.blaze.vn/v1/audio/voices"
    BLAZE_TTS_SPEAKER_ID: str = "HCM-Nar-Nu-SaleThuyVy"
    BLAZE_TTS_MODEL: str = "2.0-realtime"
    BLAZE_TTS_SPEED: str = "1.5"
    BLAZE_TTS_AUDIO_QUALITY: int = 64
    BLAZE_TTS_AUDIO_FORMAT: str = "mp3"
    BLAZE_TTS_NORMALIZATION: str = "basic"

    # -------------------------------------------------------------------------
    # LiveKit Realtime Voice Configuration
    # -------------------------------------------------------------------------
    LIVEKIT_URL: Optional[str] = None
    LIVEKIT_API_KEY: Optional[str] = None
    LIVEKIT_API_SECRET: Optional[str] = None
    LIVEKIT_AGENT_NAME: str = "travelwise-voice-assistant"
    LIVEKIT_TOKEN_TTL_MINUTES: int = 60

    # -------------------------------------------------------------------------
    # Weather Configuration
    # -------------------------------------------------------------------------
    OPEN_METEO_FORECAST_URL: str = "https://api.open-meteo.com/v1/forecast"
    WEATHER_TIMEZONE: str = "Asia/Ho_Chi_Minh"
    WEATHER_HTTP_TIMEOUT_SECONDS: float = 10.0
    WEATHER_CACHE_TTL_SECONDS: int = 2700

    # -------------------------------------------------------------------------
    # RAG & Chroma Vector Store Configuration
    # -------------------------------------------------------------------------
    CHROMA_PERSIST_DIRECTORY: str = "data/chroma"
    CHROMA_COLLECTION_NAME: str = "travelwise_knowledge"
    EMBEDDING_PROVIDER: str = "gemini"  # "gemini", "openai", "local", "auto"
    EMBEDDING_MODEL: str = "models/gemini-embedding-2"
    RAG_CHUNK_SIZE: int = 1200
    RAG_CHUNK_OVERLAP: int = 250
    RAG_TOP_K: int = 6

    # -------------------------------------------------------------------------
    # OpenStreetMap / Overpass Configuration
    # -------------------------------------------------------------------------
    OVERPASS_API_URL: str = "https://overpass-api.de/api/interpreter"
    OVERPASS_TIMEOUT_SECONDS: float = 30.0
    OVERPASS_MAX_RETRIES: int = 3
    OVERPASS_RETRY_BACKOFF_SECONDS: float = 2.0
    DANANG_BBOX_SOUTH: float = 15.90
    DANANG_BBOX_WEST: float = 107.90
    DANANG_BBOX_NORTH: float = 16.25
    DANANG_BBOX_EAST: float = 108.35

    # -------------------------------------------------------------------------
    # CORS & Media Proxy Security Configuration
    # -------------------------------------------------------------------------
    CORS_ORIGINS: list[str] = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ]
    IMAGE_PROXY_ALLOWED_HOSTS: list[str] = [
        "upload.wikimedia.org",
        "commons.wikimedia.org",
        "images.unsplash.com",
        "images.pexels.com",
        "img.youtube.com",
        "i.ytimg.com",
        "lh3.googleusercontent.com",
        "lh5.googleusercontent.com",
        "tile.openstreetmap.org",
        "vi.wikipedia.org",
        "en.wikipedia.org",
    ]

    @computed_field
    @property
    def SQLALCHEMY_DATABASE_URI(self) -> str:
        """Build the SQLAlchemy connection URL.

        Priority:
        1. DATABASE_URL env var (database-agnostic — use this for PostgreSQL).
        2. Constructed mssql+pyodbc URL from SQLSERVER_* vars (SQL Server fallback).
        """
        if self.DATABASE_URL:
            return self.DATABASE_URL

        # SQL Server-specific URL construction.
        # TODO (PostgreSQL migration): Remove this block and only use DATABASE_URL.
        odbc_params = (
            f"DRIVER={{{self.SQLSERVER_DRIVER}}};"
            f"SERVER={self.SQLSERVER_SERVER},{self.SQLSERVER_PORT};"
            f"DATABASE={self.SQLSERVER_DB};"
            f"UID={self.SQLSERVER_USER};"
            f"PWD={self.SQLSERVER_PASSWORD};"
            f"TrustServerCertificate={self.SQLSERVER_TRUST_CERT};"
        )
        return f"mssql+pyodbc:///?odbc_connect={quote_plus(odbc_params)}"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=True,
    )


settings = Settings()
