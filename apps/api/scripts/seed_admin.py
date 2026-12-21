"""Idempotent development Admin seeder for TravelWise.

Usage (Windows PowerShell):
    Set-Location "d:\\TravelWise 1\\TravelWise\\apps\\api"
    $env:ADMIN_PASSWORD = "YourStrongAdminPassword!"
    .\\.venv\\Scripts\\python.exe scripts\\seed_admin.py
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from sqlmodel import Session, select

from app.api.deps import UserRole
from app.core.config import settings
from app.core.security import hash_password
from app.db.session import engine
from app.models.user import User

DEFAULT_ADMIN_EMAIL = "admin@travelwise.local"
DEFAULT_ADMIN_FULL_NAME = "TravelWise Administrator"
MIN_PASSWORD_LEN = 8


def seed_admin_user(
    session: Session,
    email: str = DEFAULT_ADMIN_EMAIL,
    full_name: str = DEFAULT_ADMIN_FULL_NAME,
    password: str | None = None,
) -> tuple[User, bool]:
    """Idempotently create the default development ADMIN account.

    Returns (user, created). If the account already exists, it is left untouched
    (existing password and data are never overwritten).
    """
    env_name = (os.getenv("APP_ENV") or settings.ENVIRONMENT or "development").strip().lower()
    if env_name in ("production", "prod"):
        raise RuntimeError(
            "Refusing to run development admin seeder in production environment."
        )

    clean_email = email.strip().lower()
    existing = session.exec(select(User).where(User.email == clean_email)).first()
    if existing:
        return existing, False

    raw_password = password if password is not None else os.getenv("ADMIN_PASSWORD", "")
    raw_password = raw_password.strip()
    if not raw_password:
        raise ValueError(
            "ADMIN_PASSWORD environment variable is required to seed the Admin account."
        )
    if len(raw_password) < MIN_PASSWORD_LEN:
        raise ValueError(
            f"ADMIN_PASSWORD must be at least {MIN_PASSWORD_LEN} characters long."
        )

    admin_user = User(
        email=clean_email,
        password=hash_password(raw_password),
        full_name=full_name.strip() or DEFAULT_ADMIN_FULL_NAME,
        role=UserRole.ADMIN.value,
        is_active=True,
    )
    session.add(admin_user)
    session.commit()
    session.refresh(admin_user)
    return admin_user, True


def main() -> int:
    try:
        with Session(engine) as session:
            user, created = seed_admin_user(session)
            action = "CREATED" if created else "EXISTS (skipped)"
            print(
                f"{action}: id={user.id} email={user.email} "
                f"full_name={user.full_name!r} role={user.role} is_active={user.is_active}"
            )
            return 0
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
