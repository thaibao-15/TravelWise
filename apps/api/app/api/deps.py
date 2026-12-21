from enum import Enum
from typing import Callable, Optional
from fastapi import Depends, HTTPException, Query, Security, WebSocket, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt
from sqlmodel import Session

from app.core.security import decode_token
from app.db.session import get_session
from app.models.user import User
from app.services.auth_service import AuthService

# HTTPBearer reads "Authorization: Bearer <token>" header.
http_bearer = HTTPBearer(auto_error=True)
http_bearer_optional = HTTPBearer(auto_error=False)


class UserRole(str, Enum):
    USER = "USER"
    ADMIN = "ADMIN"
    MANAGER = "MANAGER"


def _credentials_exception() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )


def _authenticate_token(session: Session, token: str) -> User:
    """Decode JWT, reject refresh/revoked tokens, load user from DB, and enforce active status."""
    credentials_exception = _credentials_exception()
    try:
        payload = decode_token(token)
        if payload.get("type") == "refresh":
            raise credentials_exception
        user_id_str: str | None = payload.get("sub")
        if user_id_str is None:
            raise credentials_exception
        user_id = int(user_id_str)
    except (jwt.PyJWTError, ValueError):
        raise credentials_exception

    jti = payload.get("jti")
    if isinstance(jti, str) and AuthService.is_token_revoked(session, jti):
        raise credentials_exception

    user = session.get(User, user_id)
    if not user:
        raise credentials_exception

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is disabled",
        )

    return user


def get_current_user(
    session: Session = Depends(get_session),
    credentials: HTTPAuthorizationCredentials = Security(http_bearer),
) -> User:
    return _authenticate_token(session, credentials.credentials)


def get_current_user_optional(
    session: Session = Depends(get_session),
    credentials: Optional[HTTPAuthorizationCredentials] = Security(http_bearer_optional),
) -> Optional[User]:
    """Extract user if Authorization header is present and valid; returns None otherwise."""
    if not credentials:
        return None
    return _authenticate_token(session, credentials.credentials)


def get_current_user_from_header_or_query(
    session: Session = Depends(get_session),
    credentials: Optional[HTTPAuthorizationCredentials] = Security(http_bearer_optional),
    token: Optional[str] = Query(default=None),
) -> User:
    """Authenticate via Bearer header or `?token=` query param (for audio stream elements)."""
    raw_token = credentials.credentials if credentials else (token.strip() if token else None)
    if not raw_token:
        raise _credentials_exception()
    return _authenticate_token(session, raw_token)


def authenticate_websocket(websocket: WebSocket, session: Session) -> User:
    """Authenticate a WebSocket connection from Authorization Bearer header or `?token=` query param."""
    auth_header = websocket.headers.get("authorization", "")
    raw_token: Optional[str] = None
    if auth_header.lower().startswith("bearer "):
        raw_token = auth_header[7:].strip()
    if not raw_token:
        query_token = websocket.query_params.get("token")
        if query_token:
            raw_token = query_token.strip()
    if not raw_token:
        raise _credentials_exception()
    return _authenticate_token(session, raw_token)


def require_roles(*roles: UserRole | str) -> Callable[[User], User]:
    """Dependency factory enforcing that the authenticated user has one of `roles`."""
    allowed = {r.value if isinstance(r, UserRole) else str(r) for r in roles}

    def _role_checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions",
            )
        return current_user

    return _role_checker


def require_user_id(user: User) -> int:
    """Ensure the authenticated User has a persisted database ID."""
    if user.id is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="User ID is missing",
        )
    return user.id


require_admin = require_roles(UserRole.ADMIN)


__all__ = [
    "UserRole",
    "get_session",
    "get_current_user",
    "get_current_user_optional",
    "get_current_user_from_header_or_query",
    "authenticate_websocket",
    "require_roles",
    "require_admin",
    "require_user_id",
    "http_bearer",
    "http_bearer_optional",
]
