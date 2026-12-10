from typing import Optional
from fastapi import Header
from app.core.security import get_current_user, get_optional_user


async def verify_firebase_token(authorization: Optional[str] = Header(default=None)) -> str:
    """Backward-compatible wrapper returning authenticated uid."""
    user = await get_current_user(authorization=authorization)
    return user.uid


async def get_optional_firebase_token(authorization: Optional[str] = Header(default=None)) -> Optional[str]:
    """Backward-compatible wrapper returning optional authenticated uid."""
    user = await get_optional_user(authorization=authorization)
    return user.uid if user else None
