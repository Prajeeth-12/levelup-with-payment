import json
from typing import Any, Dict, List

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.adapters.llm.provider import LLMProvider, get_llm_provider
from app.adapters.storage.blob_store import BlobStore, get_blob_store
from app.core.database import UnitOfWork, get_uow
from app.core.quotas import QuotaGuard
from app.core.security import AuthUser, get_current_user

router = APIRouter(prefix="/api/v1/ai-coach", tags=["AI Coach (Pro)"])
chat_history_router = APIRouter(prefix="/api/v1/chat", tags=["AI Chat History"])


class DiagnosticQuizIn(BaseModel):
    topic: str


@router.post("/diagnostic-quiz")
async def generate_diagnostic_quiz(
    body: DiagnosticQuizIn,
    user: AuthUser = Depends(QuotaGuard.require_pro),
    llm: LLMProvider = Depends(get_llm_provider),
):
    fallback = {
        "topic": body.topic,
        "questions": [
            {
                "q": f"What is the primary goal when structuring {body.topic} cleanly?",
                "options": ["Separation of concerns", "Global mutable state", "Hardcoded SQL"],
                "answer_index": 0,
            }
        ],
    }
    return await llm.generate_json(
        "Generate 3 concise multiple-choice diagnostic questions as JSON.",
        {"topic": body.topic},
        fallback=fallback,
    )


class VaultQuizIn(BaseModel):
    note_id: str


class VaultAskIn(BaseModel):
    question: str = Field(..., min_length=1)


@router.post("/vault-quiz")
async def generate_vault_quiz(
    body: VaultQuizIn,
    user: AuthUser = Depends(QuotaGuard.require_pro),
    uow: UnitOfWork = Depends(get_uow),
    store: BlobStore = Depends(get_blob_store),
    llm: LLMProvider = Depends(get_llm_provider),
):
    note = await uow.vault.get(body.note_id)
    if not note or note.user_id != user.uid:
        raise HTTPException(status_code=404, detail="Vault note not found")

    raw = store.get_object(note.s3_key)
    note_text = raw.decode("utf-8") if raw is not None else note.content_excerpt
    fallback = {
        "topic": note.title,
        "questions": [
            {
                "q": f"What key concept is captured in '{note.title}'?",
                "options": [note.content_excerpt[:80] or note.title, "Unrelated topic"],
                "answer_index": 0,
            }
        ],
    }
    system_prompt = (
        'Generate 3 concise diagnostic multiple-choice questions strictly grounded in the note content. '
        'Return JSON {"topic": "...", "questions": [{"q": "...", "options": ["...", "..."], "answer_index": 0}]}. '
        'Do not invent external facts.'
    )
    quiz = await llm.generate_json(
        system_prompt,
        {"title": note.title, "note_content": note_text[:4000]},
        fallback=fallback,
    )
    return {**quiz, "source_note": {"id": note.id, "title": note.title, "file_path": note.file_path}}


@router.post("/vault-ask")
async def ask_vault_agent(
    body: VaultAskIn,
    user: AuthUser = Depends(QuotaGuard.require_pro),
    uow: UnitOfWork = Depends(get_uow),
    store: BlobStore = Depends(get_blob_store),
    llm: LLMProvider = Depends(get_llm_provider),
):
    matches = uow.vault.search(user.uid, body.question, limit=5)
    if not matches:
        matches = uow.vault.list_by_user(user.uid)[:3]

    citations = []
    snippets = []
    for note in matches:
        raw = store.get_object(note.s3_key)
        text = raw.decode("utf-8") if raw is not None else note.content_excerpt
        citations.append({"id": note.id, "title": note.title, "file_path": note.file_path})
        snippets.append({"file_path": note.file_path, "title": note.title, "content": text[:1500]})

    fallback = {
        "answer": (
            f"Found {len(citations)} relevant note(s) in your vault: "
            + ", ".join(c["title"] for c in citations)
            if citations
            else "No matching notes found in your vault yet."
        )
    }
    res = await llm.generate_json(
        'Answer strictly using the learner vault notes below. Format `answer` in clean concise markdown '
        '(<= 120 words, bulleted, cite note titles) and return JSON {"answer": "..."}.',
        {"question": body.question, "notes": snippets},
        fallback=fallback,
    )
    return {"answer": res.get("answer", fallback["answer"]), "citations": citations}


@router.post("/gap-quota-check")
async def consume_gap_quota(
    user: AuthUser = Depends(get_current_user),
    uow: UnitOfWork = Depends(get_uow),
):
    used = await QuotaGuard.consume_monthly_quota(uow, user.uid, "gap_analysis")
    await uow.commit()
    return {"allowed": True, "used_count": used}


class ChatHistoryPayload(BaseModel):
    messages: List[Dict[str, Any]] = Field(default_factory=list)


def _chat_history_key(user_id: str) -> str:
    return f"chat/{user_id}/history.json"


@chat_history_router.get("/history")
async def get_chat_history(
    user: AuthUser = Depends(get_current_user),
    store: BlobStore = Depends(get_blob_store),
):
    raw = store.get_object(_chat_history_key(user.uid))
    if not raw:
        return {"messages": []}
    try:
        parsed = json.loads(raw.decode("utf-8"))
        return {"messages": parsed if isinstance(parsed, list) else []}
    except Exception:
        return {"messages": []}


@chat_history_router.put("/history")
async def put_chat_history(
    body: ChatHistoryPayload,
    user: AuthUser = Depends(get_current_user),
    store: BlobStore = Depends(get_blob_store),
):
    trimmed = [
        {
            "id": m.get("id"),
            "role": m.get("role", "user"),
            "content": m.get("content", ""),
            "suggestedFollowUps": m.get("suggestedFollowUps") or [],
            "pendingActions": m.get("pendingActions") or [],
            "actionsExecuted": m.get("actionsExecuted") or [],
        }
        for m in (body.messages or [])[-40:]
        if isinstance(m, dict)
    ]
    store.put_object(_chat_history_key(user.uid), json.dumps(trimmed).encode("utf-8"))
    return {"saved": len(trimmed)}
