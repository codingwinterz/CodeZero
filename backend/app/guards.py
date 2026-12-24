"""Request guards for state-changing calls: allowed origins and a simple rate limit."""

from __future__ import annotations

import time
from collections import defaultdict, deque
from typing import Mapping, Optional

from fastapi import Request
from fastapi.responses import JSONResponse

from app import config

_WINDOW_S = 60.0
_recent: dict[str, deque[float]] = defaultdict(deque)


def reset_rate_limits() -> None:
    _recent.clear()


def origin_allowed(headers: Mapping[str, str]) -> bool:
    """Allow listed origins, same-origin pages (a phone using the LAN address), and non-browser clients."""
    origin = headers.get("origin")
    if origin is None:
        return True
    return origin in config.allowed_origins() or origin.split("://", 1)[-1] == headers.get("host")


def _over_limit(client: str) -> bool:
    now = time.monotonic()
    hits = _recent[client]
    while hits and now - hits[0] > _WINDOW_S:
        hits.popleft()
    if len(hits) >= config.rate_limit_per_minute():
        return True
    hits.append(now)
    return False


def _changes_state(request: Request) -> bool:
    if request.method in ("GET", "HEAD"):
        return request.url.path.startswith("/api/incidents/") and "activate" in request.query_params
    return request.method != "OPTIONS"


def refuse(request: Request) -> Optional[JSONResponse]:
    """Return an error response if this request must not go through, else None."""
    changes_state = _changes_state(request)
    if changes_state and not origin_allowed(request.headers):
        return JSONResponse({"detail": "This page is not allowed to change CodeZero state."}, status_code=403)
    # Location search is read-only but calls a public map service, so it shares the limit.
    if changes_state or request.url.path == "/api/geo/search":
        client = request.client.host if request.client else "unknown"
        if _over_limit(client):
            return JSONResponse(
                {"detail": "Too many requests. Wait a minute and try again."},
                status_code=429,
                headers={"Retry-After": "60"},
            )
    return None
