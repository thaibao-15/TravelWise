import ipaddress
import socket
from typing import List, Optional
from urllib.parse import urljoin, urlparse
import httpx
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import Response
from sqlmodel import Session

from app.api.deps import get_current_user, get_session
from app.core.config import settings
from app.models.user import User
from app.schemas.media import ChatMediaResponse
from app.services.media_service import MediaService

router = APIRouter(
    prefix="/api/v1/media",
    tags=["Media"],
)

_MAX_PROXY_IMAGE_BYTES = 10 * 1024 * 1024  # 10 MB
_MAX_PROXY_REDIRECTS = 3


def _is_forbidden_ip(ip_str: str) -> bool:
    try:
        addr = ipaddress.ip_address(ip_str)
    except ValueError:
        return True
    return (
        addr.is_private
        or addr.is_loopback
        or addr.is_link_local
        or addr.is_multicast
        or addr.is_reserved
        or addr.is_unspecified
    )


def _is_allowed_proxy_host(hostname: str) -> bool:
    host = hostname.rstrip(".").lower()
    for allowed in settings.IMAGE_PROXY_ALLOWED_HOSTS:
        allowed_norm = allowed.strip().lower()
        if host == allowed_norm or host.endswith(f".{allowed_norm}"):
            return True
    return False


def _validate_proxy_url(raw_url: str) -> str:
    parsed = urlparse(raw_url.strip())
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid image URL protocol or hostname",
        )
    if parsed.username or parsed.password:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="URL credentials are not permitted",
        )
    try:
        port = parsed.port
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid port in URL",
        ) from exc
    if port not in (None, 80, 443):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="URL port is not permitted",
        )

    hostname = parsed.hostname.rstrip(".").lower()
    if not _is_allowed_proxy_host(hostname):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Image host is not in the allowed whitelist",
        )

    try:
        addr_infos = socket.getaddrinfo(hostname, None, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Could not resolve remote image hostname",
        ) from exc

    if not addr_infos:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="No addresses resolved for remote image hostname",
        )

    for info in addr_infos:
        resolved_ip = str(info[4][0])
        if _is_forbidden_ip(resolved_ip):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access to private or internal network addresses is forbidden",
            )

    return raw_url.strip()


@router.post(
    "/upload",
    response_model=ChatMediaResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload image or video for chat attachments",
    description="Tải lên tệp hình ảnh hoặc video từ thiết bị của người dùng để gửi trong tin nhắn trò chuyện.",
)
async def upload_chat_media(
    file: UploadFile = File(..., description="Tệp hình ảnh hoặc video đính kèm"),
    media_type: Optional[str] = Form(default=None, description="Tùy chọn: 'image' hoặc 'video'"),
    current_user: User = Depends(get_current_user),
) -> ChatMediaResponse:
    """Securely uploads an image or video file and returns its public URL and metadata."""
    return await MediaService.save_upload(file=file, media_type=media_type)


@router.get(
    "/suggest",
    response_model=List[ChatMediaResponse],
    status_code=status.HTTP_200_OK,
    summary="Suggest destination media for a query",
    description="Gợi ý hình ảnh hoặc video địa điểm du lịch dựa trên từ khóa tìm kiếm hoặc câu hỏi của người dùng.",
)
def suggest_destination_media(
    q: str = Query(..., min_length=2, description="Từ khóa hoặc câu hỏi của người dùng"),
    session: Session = Depends(get_session),
) -> List[ChatMediaResponse]:
    """Retrieve verified destination media for user questions."""
    return MediaService.suggest_media_for_query(session=session, query=q)


@router.get(
    "/image-proxy",
    status_code=status.HTTP_200_OK,
    summary="Proxy destination images (Wikimedia, OSM)",
    description="Chuyển tiếp và cache ảnh từ Wikimedia/OSM để vượt qua rào cản CORS và User-Agent trên client.",
)
async def proxy_image(url: str = Query(..., description="Target image URL")):
    """Proxies images with strict SSRF host/IP allowlisting, redirect re-validation, and size limits."""
    current_url = _validate_proxy_url(url)

    headers = {
        "User-Agent": "TravelWise/1.0 (Travel Planner App; contact@travelwise.vn)",
        "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
    }

    try:
        async with httpx.AsyncClient(follow_redirects=False, timeout=12.0) as client:
            resp = await client.get(current_url, headers=headers)
            redirects = 0
            while resp.is_redirect and redirects < _MAX_PROXY_REDIRECTS:
                location = resp.headers.get("location")
                if not location:
                    break
                next_url = _validate_proxy_url(urljoin(current_url, location))
                current_url = next_url
                redirects += 1
                resp = await client.get(current_url, headers=headers)

            if resp.is_redirect:
                raise HTTPException(
                    status_code=status.HTTP_502_BAD_GATEWAY,
                    detail="Too many redirects from remote image server",
                )

            if resp.status_code != 200:
                raise HTTPException(
                    status_code=resp.status_code,
                    detail=f"Remote image returned status {resp.status_code}",
                )

            content_type = resp.headers.get("content-type", "").split(";")[0].strip().lower()
            if not content_type.startswith("image/"):
                raise HTTPException(
                    status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                    detail="Remote resource is not an image",
                )

            if len(resp.content) > _MAX_PROXY_IMAGE_BYTES:
                raise HTTPException(
                    status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                    detail="Remote image exceeds maximum allowed size",
                )

            return Response(
                content=resp.content,
                media_type=content_type,
                headers={
                    "Cache-Control": "public, max-age=604800, immutable",
                },
            )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Failed to fetch remote image: {type(exc).__name__}",
        ) from exc

