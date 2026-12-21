"""Revoked JWT token persistence model for server-side logout and refresh rotation."""

from datetime import datetime
from typing import Optional

from sqlmodel import Field, SQLModel

from app.db.base import _utcnow


class RevokedToken(SQLModel, table=True):
    __tablename__ = "revoked_tokens"

    id: Optional[int] = Field(default=None, primary_key=True)
    jti: str = Field(max_length=64, unique=True, index=True, nullable=False)
    user_id: Optional[int] = Field(default=None, index=True, nullable=True)
    token_type: str = Field(default="access", max_length=20, nullable=False)
    expires_at: Optional[datetime] = Field(default=None, nullable=True)
    revoked_at: datetime = Field(default_factory=_utcnow, nullable=False)
