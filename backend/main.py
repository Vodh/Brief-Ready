"""FastAPI entry point: API routes, CORS, request limits and security headers.

In production (one container) it also serves the built frontend from FRONTEND_DIST, so the browser
talks to the same origin and no CORS is needed. In development Vite serves the frontend instead.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import Depends, FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from backend.orchestration.api import (
    routes_analyze,
    routes_export,
    routes_improvements,
    routes_questions,
    routes_review,
)
from backend.shared.config import settings
from backend.shared.llm.base import LLMChain, default_chain

app = FastAPI(title="BriefReady API", version="0.0.1")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)

# Largest legitimate body: an analysis request (5,000 chars, up to 4 bytes each) plus JSON.
MAX_BODY_BYTES = 64 * 1024

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    # Scripts and data only from this origin; no other site may show the app in a frame.
    "Content-Security-Policy": (
        # Fonts of the approved design come from Google Fonts (docs/decisions.md, 2026-12-12).
        "default-src 'self'; script-src 'self'; "
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
        "font-src 'self' https://fonts.gstatic.com; "
        "img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'none'; "
        "frame-ancestors 'self'"
    ),
}


@app.middleware("http")
async def limits_and_headers(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    length = request.headers.get("content-length")
    if length is not None and (not length.isdigit() or int(length) > MAX_BODY_BYTES):
        return JSONResponse({"detail": "Request body too large."}, status_code=413)
    response = await call_next(request)
    for name, value in SECURITY_HEADERS.items():
        response.headers.setdefault(name, value)
    return response


app.include_router(routes_analyze.router)
app.include_router(routes_review.router)
app.include_router(routes_questions.router)
app.include_router(routes_export.router)
app.include_router(routes_improvements.router)


@app.get("/api/health")
def health(chain: Annotated[LLMChain, Depends(default_chain)]) -> dict[str, object]:
    active = chain.active_provider()
    return {
        "status": "ok",
        "llm_provider_order": settings.llm_provider_order,
        "configured_providers": [p.name for p in chain.configured()],
        # "Active" means first configured provider in order; it may still fall back at call time.
        "active_provider": active,
        "fixture_mode": active == "fixture",
        # Where the landing page's "Give feedback" link goes (a Google Form), or None.
        "feedback_url": settings.feedback_form_url,
    }


# Production: serve the built frontend (after every /api route, so the API always wins).
if settings.frontend_dist is not None and (settings.frontend_dist / "index.html").is_file():
    app.mount("/", StaticFiles(directory=settings.frontend_dist, html=True), name="frontend")
