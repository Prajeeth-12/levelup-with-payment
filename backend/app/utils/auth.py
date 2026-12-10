import os
from firebase_admin import auth
from fastapi import Header, HTTPException
from app.config import ENV
from app.utils.firebase import init_firebase_app

# TEMPORARY DEV AUTH BYPASS: remove or set BYPASS_AUTH=false to restore strict auth
DEV_BYPASS_UID = "dev-bypass-user"


def _is_auth_bypassed() -> bool:
    return ENV == "development" and os.getenv("BYPASS_AUTH", "").lower() == "true"


def verify_firebase_token(authorization: str | None = Header(default=None)):
    if _is_auth_bypassed():
        if not authorization or authorization == "Bearer dev-bypass-token":
            return DEV_BYPASS_UID

    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Invalid auth header")

    token = authorization.split(" ", 1)[1].strip()

    try:
        init_firebase_app()  # ensure Firebase is initialized before verifying
        decoded_token = auth.verify_id_token(token)
        return decoded_token["uid"]
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid or expired token")


def get_optional_firebase_token(authorization: str | None = Header(default=None)):
    """Return the Firebase uid when a valid token is present, otherwise None.

    This is useful for endpoints where authentication enables persistence,
    but the core operation should still work without a valid token.
    """
    if _is_auth_bypassed() and (not authorization or authorization == "Bearer dev-bypass-token"):
        return DEV_BYPASS_UID

    if not authorization:
        return None

    if not authorization.startswith("Bearer "):
        return None

    token = authorization.split(" ", 1)[1].strip()
    if not token:
        return None

    try:
        init_firebase_app()
        decoded_token = auth.verify_id_token(token)
        return decoded_token.get("uid")
    except Exception:
        return None
