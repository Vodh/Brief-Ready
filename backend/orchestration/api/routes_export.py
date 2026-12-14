"""GET /api/sessions/{id}/brief: rendered brief (Markdown + JSON)."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException

from backend.orchestration.api.routes_analyze import get_store
from backend.orchestration.e10_brief_generator import render_brief
from backend.shared.store.session_store import SessionStore

router = APIRouter(prefix="/api")


@router.get("/sessions/{session_id}/brief")
def get_brief(
    session_id: str, sessions: Annotated[SessionStore, Depends(get_store)]
) -> dict[str, Any]:
    session = sessions.get(session_id)
    if session is None:
        raise HTTPException(404, "Session not found (it may have expired).")
    brief = render_brief(session)
    return {"markdown": brief.markdown, "data": brief.data}
