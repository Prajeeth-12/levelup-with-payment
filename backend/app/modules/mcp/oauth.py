import base64
import hashlib
import html
import secrets
from datetime import datetime, timedelta, timezone
from typing import List, Optional
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Form, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from pydantic import BaseModel, Field

from app.core.config import settings
from app.core.database import UnitOfWork, get_uow
from app.core.security import get_current_user
from app.domain.models import McpApiKey, McpOAuthClient, McpOAuthCode
from app.modules.mcp.router import hash_mcp_token

router = APIRouter(tags=["Custom MCP OAuth"])


def resolve_public_origin(request: Request) -> str:
    """Resolve external https:// origin cleanly behind AWS CloudFront / App Runner / tunnels."""
    proto = (
        request.headers.get("x-forwarded-proto")
        or request.headers.get("cloudfront-forwarded-proto")
        or request.url.scheme
        or "http"
    ).split(",")[0].strip()
    host = (request.headers.get("x-forwarded-host") or request.headers.get("host") or request.url.netloc).split(",")[0].strip()
    return f"{proto}://{host}".rstrip("/")


def _verify_pkce_s256(verifier: str, expected_challenge: str) -> bool:
    if not verifier or not expected_challenge:
        return False
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    encoded = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return secrets.compare_digest(encoded, expected_challenge)


def _protected_resource_payload(origin: str) -> dict:
    return {
        "resource": f"{origin}/mcp",
        "authorization_servers": [origin],
        "bearer_methods_supported": ["header"],
        "scopes_supported": ["mcp:tools"],
    }


@router.get("/.well-known/oauth-protected-resource")
@router.get("/.well-known/oauth-protected-resource/mcp")
async def oauth_protected_resource(request: Request):
    return _protected_resource_payload(resolve_public_origin(request))


@router.get("/.well-known/oauth-authorization-server")
async def oauth_authorization_server(request: Request):
    origin = resolve_public_origin(request)
    return {
        "issuer": origin,
        "authorization_endpoint": f"{origin}/mcp/oauth/authorize",
        "token_endpoint": f"{origin}/mcp/oauth/token",
        "registration_endpoint": f"{origin}/mcp/oauth/register",
        "response_types_supported": ["code"],
        "grant_types_supported": ["authorization_code"],
        "code_challenge_methods_supported": ["S256"],
        "token_endpoint_auth_methods_supported": ["none", "client_secret_post"],
        "scopes_supported": ["mcp:tools"],
    }


class DcrRegisterIn(BaseModel):
    client_name: str = Field(default="Google Gemini MCP", max_length=120)
    redirect_uris: List[str] = Field(..., min_length=1)


@router.post("/mcp/oauth/register", status_code=201)
async def register_oauth_client(body: DcrRegisterIn, uow: UnitOfWork = Depends(get_uow)):
    clean_uris = [u.strip() for u in body.redirect_uris if u.strip().startswith(("https://", "http://localhost", "http://127.0.0.1"))]
    if not clean_uris:
        raise HTTPException(status_code=400, detail="At least one valid redirect_uri is required")
    client_id = f"lup_cli_{secrets.token_hex(12)}"
    row = McpOAuthClient(
        client_id=client_id,
        client_name=body.client_name.strip()[:120] or "Google Gemini MCP",
        redirect_uris=clean_uris,
    )
    uow.session.add(row)
    await uow.commit()
    return {
        "client_id": row.client_id,
        "client_name": row.client_name,
        "redirect_uris": row.redirect_uris,
        "token_endpoint_auth_method": "none",
        "grant_types": ["authorization_code"],
        "response_types": ["code"],
    }


@router.get("/mcp/oauth/authorize", response_class=HTMLResponse)
async def authorize_page(
    client_id: str = Query(...),
    redirect_uri: str = Query(...),
    response_type: str = Query(default="code"),
    code_challenge: str = Query(...),
    code_challenge_method: str = Query(default="S256"),
    state: str = Query(default=""),
    scope: str = Query(default="mcp:tools"),
    uow: UnitOfWork = Depends(get_uow),
):
    if response_type != "code" or code_challenge_method.upper() != "S256":
        raise HTTPException(status_code=400, detail="Only response_type=code with PKCE S256 is supported")

    client = uow.session.get(McpOAuthClient, client_id)
    if client and redirect_uri not in (client.redirect_uris or []):
        raise HTTPException(status_code=400, detail="redirect_uri does not match registered client")
    if not redirect_uri.startswith(("https://", "http://localhost", "http://127.0.0.1")):
        raise HTTPException(status_code=400, detail="Invalid redirect_uri scheme")

    client_label = html.escape(client.client_name if client else client_id)
    is_dev = settings.is_auth_bypassed
    token_field = "" if is_dev else (
        '<label style="display:block;font-size:12px;font-weight:600;margin-bottom:6px">Firebase ID Token (from your signed-in LevelUP account)</label>'
        '<input name="id_token" type="password" required placeholder="Paste Firebase Bearer token" '
        'style="width:100%;padding:10px;border:1px solid #d4d4d8;border-radius:10px;margin-bottom:14px;box-sizing:border-box" />'
    )
    account_note = (
        "<p style='font-size:13px;color:#52525b'>Dev account: <strong>dev@levelup.local</strong></p>"
        if is_dev
        else "<p style='font-size:13px;color:#52525b'>Verify your LevelUP account to connect.</p>"
    )

    page = f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Authorize {client_label} — LevelUP MCP</title></head>
<body style="font-family:system-ui,-apple-system,sans-serif;background:#faf7f2;color:#18181b;display:flex;align-items:center;justify-content:center;min-height:100vh;margin:0;padding:16px">
  <form method="post" action="/mcp/oauth/authorize/approve" style="background:#fff;border:1px solid #e4e4e7;border-radius:20px;padding:28px;max-width:420px;width:100%;box-shadow:0 12px 30px rgba(0,0,0,.06)">
    <div style="font-size:11px;font-weight:700;letter-spacing:.16em;color:#ea580c;text-transform:uppercase">LevelUP Cloud Vault</div>
    <h1 style="font-size:20px;margin:8px 0 6px">Connect {client_label}</h1>
    <p style="font-size:13px;color:#52525b;line-height:1.5">This grants read &amp; write access to your Knowledge Vault notes, Study Folders, Kanban Tasks, and Knowledge Graph ({html.escape(scope)}).</p>
    {account_note}
    <input type="hidden" name="client_id" value="{html.escape(client_id)}" />
    <input type="hidden" name="redirect_uri" value="{html.escape(redirect_uri)}" />
    <input type="hidden" name="code_challenge" value="{html.escape(code_challenge)}" />
    <input type="hidden" name="state" value="{html.escape(state)}" />
    <input type="hidden" name="scope" value="{html.escape(scope)}" />
    {token_field}
    <button type="submit" style="width:100%;padding:12px;border:0;border-radius:12px;background:#ea580c;color:#fff;font-weight:700;font-size:14px;cursor:pointer">Approve &amp; Connect</button>
  </form>
</body></html>"""
    return HTMLResponse(content=page)


@router.post("/mcp/oauth/authorize/approve")
async def approve_authorize(
    client_id: str = Form(...),
    redirect_uri: str = Form(...),
    code_challenge: str = Form(...),
    state: str = Form(default=""),
    scope: str = Form(default="mcp:tools"),
    id_token: Optional[str] = Form(default=None),
    uow: UnitOfWork = Depends(get_uow),
):
    auth_header = f"Bearer {id_token.strip()}" if id_token else None
    user = await get_current_user(authorization=auth_header)
    uow.users.ensure_user(user.uid, email=user.email)

    client = uow.session.get(McpOAuthClient, client_id)
    if client and redirect_uri not in (client.redirect_uris or []):
        raise HTTPException(status_code=400, detail="Invalid redirect_uri")

    code = secrets.token_urlsafe(32)
    row = McpOAuthCode(
        code=code,
        client_id=client_id,
        user_id=user.uid,
        redirect_uri=redirect_uri,
        code_challenge=code_challenge,
        scope=scope[:120],
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=5),
        used=False,
    )
    uow.session.add(row)
    await uow.commit()

    params = {"code": code}
    if state:
        params["state"] = state
    sep = "&" if "?" in redirect_uri else "?"
    return RedirectResponse(url=f"{redirect_uri}{sep}{urlencode(params)}", status_code=302)


@router.post("/mcp/oauth/token")
async def exchange_oauth_token(request: Request, uow: UnitOfWork = Depends(get_uow)):
    content_type = (request.headers.get("content-type") or "").lower()
    if "application/json" in content_type:
        data = await request.json()
    else:
        form = await request.form()
        data = dict(form)

    grant_type = str(data.get("grant_type") or "")
    if grant_type != "authorization_code":
        return JSONResponse({"error": "unsupported_grant_type"}, status_code=400)

    code_str = str(data.get("code") or "").strip()
    client_id = str(data.get("client_id") or "").strip()
    redirect_uri = str(data.get("redirect_uri") or "").strip()
    code_verifier = str(data.get("code_verifier") or "").strip()

    code_row = uow.session.get(McpOAuthCode, code_str)
    if not code_row or code_row.used:
        return JSONResponse({"error": "invalid_grant", "error_description": "Invalid or used code"}, status_code=400)

    exp = code_row.expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if exp < datetime.now(timezone.utc):
        return JSONResponse({"error": "invalid_grant", "error_description": "Authorization code expired"}, status_code=400)

    if code_row.client_id != client_id or code_row.redirect_uri != redirect_uri:
        return JSONResponse({"error": "invalid_grant", "error_description": "Client or redirect mismatch"}, status_code=400)

    if not _verify_pkce_s256(code_verifier, code_row.code_challenge):
        return JSONResponse({"error": "invalid_grant", "error_description": "PKCE verification failed"}, status_code=400)

    code_row.used = True
    raw_token = f"lup_mcp_{secrets.token_hex(24)}"
    uow.session.add(
        McpApiKey(
            user_id=code_row.user_id,
            name=f"OAuth: {client_id[:24]}",
            key_prefix=raw_token[:16],
            key_hash=hash_mcp_token(raw_token),
        )
    )
    await uow.commit()

    return JSONResponse(
        {
            "access_token": raw_token,
            "token_type": "Bearer",
            "expires_in": 2592000,
            "scope": code_row.scope or "mcp:tools",
        },
        headers={"Cache-Control": "no-store", "Pragma": "no-cache"},
    )
