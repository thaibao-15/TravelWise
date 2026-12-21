from typing import Optional

from fastapi import APIRouter, Depends, Security, status
from fastapi.security import HTTPAuthorizationCredentials
from sqlmodel import Session

from app.api.deps import get_current_user, get_session, http_bearer
from app.models.user import User
from app.schemas.auth import (
    AuthMessageResponse,
    LoginRequest,
    LogoutRequest,
    RefreshTokenRequest,
    RegisterRequest,
    TokenResponse,
)
from app.schemas.user import UserResponse
from app.services.auth_service import AuthService

router = APIRouter(
    prefix="/api/v1/auth",
    tags=["Auth"],
)


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
)
def register(
    register_data: RegisterRequest,
    session: Session = Depends(get_session),
) -> User:
    user = AuthService.register_user(session, register_data)
    return user


@router.post(
    "/login",
    response_model=TokenResponse,
    status_code=status.HTTP_200_OK,
)
def login(
    login_data: LoginRequest,
    session: Session = Depends(get_session),
) -> TokenResponse:
    user = AuthService.authenticate_user(session, login_data)
    return AuthService.create_user_token(user)


@router.post(
    "/refresh",
    response_model=TokenResponse,
    status_code=status.HTTP_200_OK,
)
def refresh_token(
    request: RefreshTokenRequest,
    session: Session = Depends(get_session),
) -> TokenResponse:
    return AuthService.refresh_user_tokens(session, request.refresh_token)


@router.post(
    "/logout",
    response_model=AuthMessageResponse,
    status_code=status.HTTP_200_OK,
)
def logout(
    request: Optional[LogoutRequest] = None,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
    credentials: HTTPAuthorizationCredentials = Security(http_bearer),
) -> AuthMessageResponse:
    AuthService.logout_user(
        session=session,
        access_token=credentials.credentials,
        current_user=current_user,
        refresh_token=request.refresh_token if request else None,
    )
    return AuthMessageResponse(detail="Successfully logged out")


@router.get(
    "/me",
    response_model=UserResponse,
    status_code=status.HTTP_200_OK,
)
def get_me(
    current_user: User = Depends(get_current_user),
) -> User:
    return current_user
