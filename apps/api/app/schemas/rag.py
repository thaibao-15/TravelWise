"""
Pydantic schemas for RAG retrieval and semantic search.
"""

from typing import Any, List, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.media import ChatMediaResponse
from app.schemas.trip_planning import CurrentLocation, TripPlanningContext


class RAGSearchRequest(BaseModel):
    """Request payload for semantic knowledge search."""

    query: str = Field(
        ...,
        min_length=1,
        description="Nội dung câu hỏi hoặc từ khóa tìm kiếm",
        examples=["Chùa Linh Ứng có gì đặc biệt?"],
    )
    top_k: int = Field(
        default=3,
        gt=0,
        le=50,
        description="Số lượng chunks liên quan nhất cần trả về",
        examples=[3],
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "query": "Chùa Linh Ứng có gì đặc biệt?",
                "top_k": 3,
            }
        }
    )


class RAGSearchMetadata(BaseModel):
    """Metadata associated with a retrieved knowledge chunk."""

    knowledge_id: Optional[int] = None
    place_id: Optional[int] = None
    place_name: Optional[str] = None
    place_address: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    title: Optional[str] = None
    source: Optional[str] = None
    chunk_index: Optional[int] = None

    model_config = ConfigDict(from_attributes=True)


class RAGSearchResultItem(BaseModel):
    """A single retrieved chunk with its relevance score and metadata."""

    content: str
    score: float
    metadata: RAGSearchMetadata

    model_config = ConfigDict(from_attributes=True)


class RAGSearchResponse(BaseModel):
    """Response payload containing query and matching knowledge chunks."""

    query: str
    results: List[RAGSearchResultItem]

    model_config = ConfigDict(from_attributes=True)


class LLMTestRequest(BaseModel):
    """Minimal request schema for testing LLM connection."""

    prompt: str = Field(
        default="Xin chào, bạn có thể giúp tôi lên kế hoạch du lịch không?",
        description="Prompt test gửi tới OpenAI LLM",
        examples=["Xin chào, bạn là ai?"],
    )


class LLMTestResponse(BaseModel):
    """Response schema from minimal LLM test endpoint."""

    status: str
    provider: str
    model: str
    response: str


from datetime import datetime
from typing import Any


class MessageResponse(BaseModel):
    """Payload representing a single saved chat message."""

    id: int
    sender: str
    content: str
    created_at: datetime
    audio_url: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class RAGAskRequest(BaseModel):
    """Request payload for RAG question-answering with optional conversation memory."""

    query: Optional[str] = Field(
        default=None,
        description="Nội dung câu hỏi du lịch của người dùng (tương thích ngược)",
        examples=["Chùa Linh Ứng có gì đặc biệt?"],
    )
    message: Optional[str] = Field(
        default=None,
        description="Nội dung câu hỏi hoặc tin nhắn",
        examples=["Nó có gì đặc biệt?"],
    )
    conversation_id: Optional[int] = Field(
        default=None,
        description="ID cuộc trò chuyện (nếu tiếp tục hội thoại)",
        examples=[15],
    )
    mode: Optional[str] = Field(
        default="chat",
        description="Chế độ hội thoại: 'chat' (chi tiết đầy đủ) hoặc 'voice' (ngắn gọn trực tiếp, tối ưu cho đàm thoại giọng nói)",
        examples=["chat", "voice"],
    )
    current_location: Optional[CurrentLocation] = Field(
        default=None,
        description="Vị trí GPS hiện tại của người dùng nếu đã cấp quyền.",
    )
    image_urls: Optional[List[str]] = Field(
        default=None,
        description="Danh sách đường dẫn (URL hoặc đường dẫn tương đối) của các hình ảnh đính kèm để AI quan sát và nhận diện địa điểm.",
    )

    @field_validator("query", "message")
    @classmethod
    def clean_text(cls, v: Optional[str]) -> Optional[str]:
        if v is not None:
            stripped = v.strip()
            return stripped if stripped else None
        return None

    @model_validator(mode="after")
    def validate_content(self) -> "RAGAskRequest":
        q = (self.message or self.query or "").strip()
        if not q:
            if self.image_urls and len(self.image_urls) > 0:
                self.message = "Cho tôi biết đây là địa điểm nào và thông tin chi tiết về nơi này."
                return self
            raise ValueError("Cần cung cấp nội dung câu hỏi ('message' hoặc 'query').")
        return self

    def get_question(self) -> str:
        q = (self.message or self.query or "").strip()
        if not q:
            if self.image_urls and len(self.image_urls) > 0:
                return "Cho tôi biết đây là địa điểm nào và thông tin chi tiết về nơi này."
            raise ValueError("Cần cung cấp nội dung câu hỏi ('message' hoặc 'query').")
        return q

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "conversation_id": 15,
                "message": "Nó có gì đặc biệt?",
            }
        }
    )


class RAGAskResponse(BaseModel):
    """Response payload for RAG question-answering with conversational message and optional planning context."""

    conversation_id: int
    message: MessageResponse
    planning_context: Optional[TripPlanningContext] = None
    planning_status: Optional[str] = None
    is_ready_to_generate: Optional[bool] = None
    planning_action: Optional[str] = None
    media: Optional[List[ChatMediaResponse]] = None
    dialogue_state: Optional[dict[str, Any]] = None
    emotion: Optional[str] = None
    speaking_style: Optional[str] = None
    conversation_action: Optional[str] = None
    next_question: Optional[str] = None

    model_config = ConfigDict(
        from_attributes=True,
        json_schema_extra={
            "example": {
                "conversation_id": 15,
                "message": {
                    "id": 42,
                    "sender": "AI",
                    "content": "Chùa Linh Ứng - Bãi Bụt nổi bật với tượng Phật Quan Thế Âm cao 67m...",
                    "created_at": "2026-10-05T08:00:00Z",
                    "audio_url": None,
                },
                "planning_context": None,
            }
        },
    )


class QuizEvaluateRequest(BaseModel):
    """Request payload for semantic Vietnamese quiz answer evaluation."""

    question: str = Field(..., min_length=1, description="Nội dung câu hỏi đố vui")
    correct_answer: str = Field(..., description="Đáp án đúng chuẩn (chỉ dùng nội bộ để chấm)")
    explanation: str = Field(default="", description="Giải thích ngắn về đáp án")
    user_answer: str = Field(..., min_length=1, description="Câu trả lời người dùng qua giọng nói hoặc văn bản")
    options: List[str] = Field(default_factory=list, description="Danh sách lựa chọn nếu có")
    accepted_aliases: List[str] = Field(default_factory=list, description="Các cách diễn đạt đúng được chấp nhận")
    stt_confidence: Optional[float] = Field(default=None, ge=0.0, le=1.0, description="Độ tin cậy STT nếu có")


class QuizEvaluateResponse(BaseModel):
    """Structured semantic evaluation verdict from Gemini/LLM."""

    verdict: Literal["correct", "incorrect", "incomplete", "clarify"]
    is_correct: bool
    feedback: str = ""
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)


