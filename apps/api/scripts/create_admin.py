"""Safe CLI bootstrap script to create or promote a TravelWise ADMIN account.

Usage:
    # Interactive password prompt:
    uv run python scripts/create_admin.py --email admin@travelwise.vn --full-name "TravelWise Admin"

    # Non-interactive via environment variable:
    $env:ADMIN_PASSWORD="..." ; uv run python scripts/create_admin.py --email admin@travelwise.vn

    # Promote an existing USER account to ADMIN:
    uv run python scripts/create_admin.py --email existing@travelwise.vn --promote
"""

import argparse
import getpass
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from sqlmodel import Session, select

from app.api.deps import UserRole
from app.core.security import hash_password
from app.db.session import engine
from app.models.user import User

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MIN_PASSWORD_LEN = 8


def _resolve_password(password_env: str = "ADMIN_PASSWORD") -> str:
    env_val = os.getenv(password_env, "").strip()
    if env_val:
        if len(env_val) < MIN_PASSWORD_LEN:
            raise ValueError(f"{password_env} must be at least {MIN_PASSWORD_LEN} characters long.")
        return env_val

    pw1 = getpass.getpass("Admin password (min 8 chars): ")
    pw2 = getpass.getpass("Confirm admin password: ")
    if pw1 != pw2:
        raise ValueError("Passwords do not match.")
    if len(pw1) < MIN_PASSWORD_LEN:
        raise ValueError(f"Password must be at least {MIN_PASSWORD_LEN} characters long.")
    return pw1


def create_or_promote_admin(
    session: Session,
    email: str,
    full_name: str | None = None,
    password: str | None = None,
    promote: bool = False,
) -> User:
    clean_email = email.strip().lower()
    if not EMAIL_RE.match(clean_email):
        raise ValueError(f"Invalid email address: {email}")

    existing = session.exec(select(User).where(User.email == clean_email)).first()
    if existing:
        if not promote:
            raise ValueError(
                f"User '{clean_email}' already exists (role={existing.role}). "
                "Re-run with --promote to elevate this account to ADMIN."
            )
        existing.role = UserRole.ADMIN.value
        existing.is_active = True
        if full_name:
            existing.full_name = full_name.strip()
        if password:
            existing.password = hash_password(password)
        session.add(existing)
        session.commit()
        session.refresh(existing)
        return existing

    if not password:
        raise ValueError("Password is required when creating a new ADMIN user.")

    admin = User(
        email=clean_email,
        password=hash_password(password),
        full_name=full_name.strip() if full_name else "TravelWise Admin",
        role=UserRole.ADMIN.value,
        is_active=True,
    )
    session.add(admin)
    session.commit()
    session.refresh(admin)
    return admin


def main() -> int:
    parser = argparse.ArgumentParser(description="Create or promote a TravelWise ADMIN account.")
    parser.add_argument("--email", required=True, help="Admin email address")
    parser.add_argument("--full-name", default=None, help="Optional display name")
    parser.add_argument(
        "--promote",
        action="store_true",
        help="Promote an existing user with the same email to ADMIN",
    )
    args = parser.parse_args()

    try:
        with Session(engine) as session:
            existing = session.exec(
                select(User).where(User.email == args.email.strip().lower())
            ).first()
            password: str | None = None
            if not existing or os.getenv("ADMIN_PASSWORD", "").strip():
                password = _resolve_password()
            admin = create_or_promote_admin(
                session=session,
                email=args.email,
                full_name=args.full_name,
                password=password,
                promote=args.promote,
            )
            print(f"OK: user id={admin.id} email={admin.email} role={admin.role} is_active={admin.is_active}")
            return 0
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
