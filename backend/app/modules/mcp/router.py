import hashlib
import secrets
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.core.database import UnitOfWork, get_uow
from app.core.security import AuthUser, get_current_user
from app.domain.models import McpApiKey

router = APIRouter(prefix="/api/v1/mcp", tags=["Custom MCP"])


class McpKeyCreateIn(BaseModel):
    name: str = Field(default="Google / Gemini MCP", min_length=1, max_length=120)


def hash_mcp_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


@router.get("/keys")
async def list_mcp_keys(
    request: Request,
    user: AuthUser = Depends(get_current_user),
    uow: UnitOfWork = Depends(get_uow),
):
    stmt = (
        select(McpApiKey)
        .where(McpApiKey.user_id == user.uid)
        .order_by(McpApiKey.created_at.desc())
    )
    rows = list(uow.session.execute(stmt).scalars().all())
    base_url = str(request.base_url).rstrip("/")
    return {
        "mcp_url": f"{base_url}/mcp",
        "keys": [
            {
                "id": k.id,
                "name": k.name,
                "key_prefix": k.key_prefix,
                "created_at": k.created_at.isoformat() if k.created_at else None,
                "last_used_at": k.last_used_at.isoformat() if k.last_used_at else None,
            }
            for k in rows
        ],
    }


@router.post("/keys", status_code=201)
async def create_mcp_key(
    body: McpKeyCreateIn,
    request: Request,
    user: AuthUser = Depends(get_current_user),
    uow: UnitOfWork = Depends(get_uow),
):
    uow.users.ensure_user(user.uid, email=user.email)
    raw_token = f"lup_mcp_{secrets.token_hex(24)}"
    key_row = McpApiKey(
        user_id=user.uid,
        name=body.name.strip(),
        key_prefix=raw_token[:16],
        key_hash=hash_mcp_token(raw_token),
    )
    uow.session.add(key_row)
    await uow.commit()
    base_url = str(request.base_url).rstrip("/")
    return {
        "id": key_row.id,
        "name": key_row.name,
        "key_prefix": key_row.key_prefix,
        "token": raw_token,
        "mcp_url": f"{base_url}/mcp",
        "created_at": key_row.created_at.isoformat() if key_row.created_at else None,
    }


@router.delete("/keys/{key_id}")
async def revoke_mcp_key(
    key_id: str,
    user: AuthUser = Depends(get_current_user),
    uow: UnitOfWork = Depends(get_uow),
):
    key_row = uow.session.get(McpApiKey, key_id)
    if not key_row or key_row.user_id != user.uid:
        raise HTTPException(status_code=404, detail="MCP key not found")
    uow.session.delete(key_row)
    await uow.commit()
    return {"revoked": True}
