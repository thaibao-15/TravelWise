from datetime import datetime, timezone
from typing import Optional

from fastapi import HTTPException, status
import jwt
from sqlalchemy import inspect
from sqlmodel import Session, SQLModel, select

from app.core.config import settings
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)
from app.models.revoked_token import RevokedToken
from app.models.user import User
from app.schemas.auth import (
    LoginRequest,
    RegisterRequest,
    TokenResponse,
)

_ENSURED_REVOKED_BINDS: set[int] = set()


def _ensure_revoked_tokens_table(session: Session) -> None:
    """Create the revoked_tokens table non-destructively once per engine if not yet present."""
    bind = session.get_bind()
    bind_key = id(bind)
    if bind_key in _ENSURED_REVOKED_BINDS:
        return
    if not inspect(bind).has_table("revoked_tokens"):
        revoked_table = SQLModel.metadata.tables.get("revoked_tokens")
        if revoked_table is not None:
            SQLModel.metadata.create_all(bind=bind, tables=[revoked_table], checkfirst=True)
    _ENSURED_REVOKED_BINDS.add(bind_key)


class AuthService:
    @staticmethod
    def register_user(session: Session, register_data: RegisterRequest) -> User:
        statement = select(User).where(User.email == register_data.email)
        existing_user = session.exec(statement).first()
        if existing_user:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Email already registered",
            )

        hashed_password = hash_password(register_data.password)

        user = User(
            email=register_data.email,
            password=hashed_password,
            full_name=register_data.full_name,
            role="USER",
            is_active=True,
        )

        session.add(user)
        session.commit()
        session.refresh(user)
        return user

    @staticmethod
    def authenticate_user(session: Session, login_data: LoginRequest) -> User:
        statement = select(User).where(User.email == login_data.email)
        user = session.exec(statement).first()
        if not user or not user.password:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Incorrect email or password",
                headers={"WWW-Authenticate": "Bearer"},
            )

        if not verify_password(login_data.password, user.password):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Incorrect email or password",
                headers={"WWW-Authenticate": "Bearer"},
            )

        if not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="User account is disabled",
            )

        return user

    @staticmethod
    def create_user_token(user: User) -> TokenResponse:
        if user.id is None:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="User ID is missing",
            )
        access_token = create_access_token(
            subject=user.id,
            email=user.email,
            role=user.role,
        )
        refresh_token = create_refresh_token(
            subject=user.id,
            email=user.email,
            role=user.role,
        )
        return TokenResponse(
            access_token=access_token,
            token_type="bearer",
            refresh_token=refresh_token,
            expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        )

    @staticmethod
    def is_token_revoked(session: Session, jti: str) -> bool:
        _ensure_revoked_tokens_table(session)
        existing = session.exec(
            select(RevokedToken.id).where(RevokedToken.jti == jti)
        ).first()
        return existing is not None

    @staticmethod
    def revoke_token_payload(
        session: Session,
        payload: dict,
        fallback_user_id: Optional[int] = None,
    ) -> None:
        jti = payload.get("jti")
        if not isinstance(jti, str) or not jti:
            return
        _ensure_revoked_tokens_table(session)
        already = session.exec(
            select(RevokedToken.id).where(RevokedToken.jti == jti)
        ).first()
        if already is not None:
            return

        exp_raw = payload.get("exp")
        expires_at: Optional[datetime] = None
        if isinstance(exp_raw, (int, float)):
            expires_at = datetime.fromtimestamp(exp_raw, tz=timezone.utc)

        sub_raw = payload.get("sub")
        user_id = fallback_user_id
        if sub_raw is not None:
            try:
                user_id = int(sub_raw)
            except (TypeError, ValueError):
                pass

        token_type = str(payload.get("type") or "access")[:20]
        record = RevokedToken(
            jti=jti,
            user_id=user_id,
            token_type=token_type,
            expires_at=expires_at,
        )
        session.add(record)
        session.commit()

    @staticmethod
    def refresh_user_tokens(session: Session, refresh_token: str) -> TokenResponse:
        credentials_exception = HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token",
            headers={"WWW-Authenticate": "Bearer"},
        )
        try:
            payload = decode_token(refresh_token)
        except jwt.PyJWTError:
            raise credentials_exception

        if payload.get("type") != "refresh":
            raise credentials_exception

        jti = payload.get("jti")
        if isinstance(jti, str) and AuthService.is_token_revoked(session, jti):
            raise credentials_exception

        sub = payload.get("sub")
        try:
            user_id = int(sub) if sub is not None else None
        except (TypeError, ValueError):
            user_id = None
        if user_id is None:
            raise credentials_exception

        user = session.get(User, user_id)
        if not user:
            raise credentials_exception
        if not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="User account is disabled",
            )

        # Rotate refresh token by revoking the consumed jti before issuing new tokens
        AuthService.revoke_token_payload(session, payload, fallback_user_id=user.id)
        return AuthService.create_user_token(user)

    @staticmethod
    def logout_user(
        session: Session,
        access_token: str,
        current_user: User,
        refresh_token: Optional[str] = None,
    ) -> None:
        try:
            access_payload = decode_token(access_token)
            AuthService.revoke_token_payload(
                session, access_payload, fallback_user_id=current_user.id
            )
        except jwt.PyJWTError:
            pass

        if refresh_token:
            try:
                refresh_payload = decode_token(refresh_token)
                if (
                    refresh_payload.get("type") == "refresh"
                    and str(refresh_payload.get("sub")) == str(current_user.id)
                ):
                    AuthService.revoke_token_payload(
                        session, refresh_payload, fallback_user_id=current_user.id
                    )
            except jwt.PyJWTError:
                pass
