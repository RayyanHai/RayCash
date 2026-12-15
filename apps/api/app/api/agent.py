"""Agent chat endpoint."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_session
from app.services.agent import run_agent_stream

router = APIRouter(prefix="/agent", tags=["agent"])


class HistoryMessage(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    user_id: uuid.UUID
    message: str
    history: list[HistoryMessage] = []


@router.post("/chat")
async def chat(
    payload: ChatRequest,
    db: AsyncSession = Depends(get_session),
) -> StreamingResponse:
    """Stream an agent response as Server-Sent Events.

    Each event is a JSON-encoded dict on a `data:` line. Event types:
      tool_call  — agent called a tool ({"name": "..."})
      text       — streamed text token ({"delta": "..."})
      done       — stream complete
      error      — fatal error ({"message": "..."})
    """
    history = [{"role": m.role, "content": m.content} for m in payload.history]

    async def generate():
        async for chunk in run_agent_stream(
            db, payload.user_id, payload.message, history
        ):
            yield chunk

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )
