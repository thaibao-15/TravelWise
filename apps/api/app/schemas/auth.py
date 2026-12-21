import re
from typing import Annotated, Optional

from email_validator import EmailNotValidError, validate_email
from pydantic import AfterValidator, BaseModel

_LOCAL_DOMAIN_RE = re.compile(r"^([^@\s]+)@([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*)\.local$", re.IGNORECASE)


def validate_app_email(value: str) -> str:
    """Validate email syntax while allowing internal `.local` development domains."""
    clean = value.strip()
    try:
        return validate_email(clean, check_deliverability=False).normalized
    except EmailNotValidError as exc:
        match = _LOCAL_DOMAIN_RE.match(clean)
        if match:
            local_part, domain_prefix = match.groups()
            try:
                normalized_probe = validate_email(
                    f"{local_part}@{domain_prefix}.com",
                    check_deliverability=False,
                ).normalized
                probe_local, probe_domain = normalized_probe.rsplit("@", 1)
                return f"{probe_local}@{probe_domain[:-4]}.local"
            except EmailNotValidError:
                pass
        raise ValueError(str(exc)) from exc


AppEmail = Annotated[str, AfterValidator(validate_app_email)]


class RegisterRequest(BaseModel):
    email: AppEmail
    password: str
    full_name: Optional[str] = None


class LoginRequest(BaseModel):
    email: AppEmail
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    refresh_token: Optional[str] = None
    expires_in: Optional[int] = None


class RefreshTokenRequest(BaseModel):
    refresh_token: str


class LogoutRequest(BaseModel):
    refresh_token: Optional[str] = None


class AuthMessageResponse(BaseModel):
    detail: str
