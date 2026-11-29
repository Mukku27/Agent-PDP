"""Optional bearer token for the control plane.

An empty token leaves local development open. Set API_TOKEN before any
port is reachable from another machine.
"""

from __future__ import annotations

import hmac

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.config import settings

_PUBLIC_PATHS = {"/", "/api/health"}


def bearer_token(header: str | None) -> str:
    if not header:
        return ""
    scheme, _, value = header.partition(" ")
    if scheme.lower() != "bearer" or not value.strip():
        return ""
    return value.strip()


def token_matches(provided: str, expected: str) -> bool:
    if not expected:
        return True
    if not provided:
        return False
    return hmac.compare_digest(provided.encode(), expected.encode())


def install_auth(app: FastAPI) -> None:
    @app.middleware("http")
    async def authenticate(request: Request, call_next):
        if request.method == "OPTIONS" or not settings.api_token:
            return await call_next(request)
        path = request.url.path.rstrip("/") or "/"
        if path in _PUBLIC_PATHS or not path.startswith("/api"):
            return await call_next(request)
        provided = bearer_token(request.headers.get("authorization"))
        if not token_matches(provided, settings.api_token):
            return JSONResponse({"detail": "Unauthorized"}, status_code=401)
        return await call_next(request)
