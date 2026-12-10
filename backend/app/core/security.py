from dataclasses import dataclass
from typing import Optional

from fastapi import Depends, Header, HTTPException
from firebase_admin import auth as firebase_auth

from app.core.config import settings
from app.domain.enums import AccountRole
from app.utils.firebase import init_firebase_app


@dataclass(frozen=True)
class AuthUser:
    uid: str
    email: Optional[str] = None
    role: AccountRole = AccountRole.USER


def _verify_token(token: str) -> AuthUser:
    init_firebase_app()
    decoded = firebase_auth.verify_id_token(token)
    role_raw = str(decoded.get("role", AccountRole.USER.value)).upper()
    role = AccountRole.ADMIN if role_raw == AccountRole.ADMIN.value else AccountRole.USER
    return AuthUser(uid=decoded["uid"], email=decoded.get("email"), role=role)


async def get_current_user(authorization: Optional[str] = Header(default=None)) -> AuthUser:
    """Authenticate the caller via Firebase Bearer token or dev-only bypass."""
    if settings.is_auth_bypassed and (not authorization or authorization == "Bearer dev-bypass-token"):
        return AuthUser(uid=settings.DEV_BYPASS_UID, email="dev@levelup.local", role=AccountRole.USER)

    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Invalid auth header")

    token = authorization.split(" ", 1)[1].strip()
    if not token:
        raise HTTPException(status_code=401, detail="Empty auth token")

    try:
        return _verify_token(token)
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid or expired token")


async def get_optional_user(authorization: Optional[str] = Header(default=None)) -> Optional[AuthUser]:
    """Return AuthUser when valid credentials or dev bypass are active, else None."""
    if settings.is_auth_bypassed and (not authorization or authorization == "Bearer dev-bypass-token"):
        return AuthUser(uid=settings.DEV_BYPASS_UID, email="dev@levelup.local", role=AccountRole.USER)

    if not authorization or not authorization.startswith("Bearer "):
        return None

    token = authorization.split(" ", 1)[1].strip()
    if not token:
        return None
    try:
        return _verify_token(token)
    except Exception:
        return None


def require_admin(user: AuthUser = Depends(get_current_user)) -> AuthUser:
    if user.role != AccountRole.ADMIN:
        raise HTTPException(status_code=403, detail="Admin access required")
    return user
