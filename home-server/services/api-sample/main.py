import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

root_path = os.getenv("ROOT_PATH", "")

app = FastAPI(
    title="Home Server Sample API",
    description="Microservice FastAPI mẫu chạy trên Windows 11 Home Server",
    version="1.0.0",
    root_path=root_path,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/health")
def health():
    return {"status": "ok", "service": "api-service", "runtime": "FastAPI on Docker"}

@app.get("/")
def read_root():
    return {
        "message": "Xin chào từ FastAPI Microservice trên Windows 11 Home Server!",
        "architecture": "Cloudflare Tunnel -> Caddy Reverse Proxy -> FastAPI",
    }

@app.get("/system-info")
def system_info():
    return {
        "service": "api-service",
        "environment": os.getenv("ENVIRONMENT", "production"),
        "features": ["Docker Network", "Zero Public IP", "Cloudflare Tunnel SSL"],
    }
