"""Limits that keep the public API usable while someone abuses it."""

from __future__ import annotations

import json
import os
import threading
import time
from collections import deque
from typing import Any, Deque

from fastapi import HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

MAX_BODY_BYTES = 512 * 1024  # the longest conversation the chat accepts stays below this
TOO_LARGE = "Nội dung gửi lên quá lớn."

_HEADERS = [
    (b"x-frame-options", b"DENY"),  # no other site may show the app inside its own page
    (b"content-security-policy", b"frame-ancestors 'none'; object-src 'none'; base-uri 'none'"),
    (b"x-content-type-options", b"nosniff"),
    (b"referrer-policy", b"strict-origin-when-cross-origin"),  # map tiles need the origin
]


class Protection:
    """ASGI middleware: refuses huge bodies before they are read into memory and adds security headers."""

    def __init__(self, app: Any):
        self.app = app

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        async def send_with_headers(message: Any) -> None:
            if message["type"] == "http.response.start":
                message = {**message, "headers": [*message.get("headers", []), *_HEADERS]}
            await send(message)

        length = dict(scope["headers"]).get(b"content-length", b"")
        if length.isdigit() and int(length) > MAX_BODY_BYTES:
            body = json.dumps({"detail": TOO_LARGE}, ensure_ascii=False).encode()
            headers = [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]
            # The server then skips the rest of the upload; closing the connection would lose this answer
            await send_with_headers({"type": "http.response.start", "status": 413, "headers": headers})
            return await send({"type": "http.response.body", "body": body})

        received = 0

        async def receive_limited() -> Any:  # a chunked request does not announce its length
            nonlocal received
            message = await receive()
            received += len(message.get("body", b""))
            if received > MAX_BODY_BYTES:
                raise HTTPException(status_code=413, detail=TOO_LARGE)
            return message

        await self.app(scope, receive_limited, send_with_headers)


async def invalid_request(_request: Request, exc: RequestValidationError) -> JSONResponse:
    """What is wrong, without repeating the input: it may be huge, or impossible to write as JSON (NaN)."""
    detail = [{key: error[key] for key in ("type", "loc", "msg")} for error in exc.errors()]
    return JSONResponse(status_code=422, content={"detail": detail})


def visitor_of(request: Request) -> str:
    """Address of the visitor, only kept in memory. Headers can be forged, so they count only on Render,
    where Cloudflare sets CF-Connecting-IP itself."""
    if os.getenv("RENDER"):
        forwarded = request.headers.get("cf-connecting-ip") or request.headers.get("x-forwarded-for", "").split(",")[0]
        if forwarded.strip():
            return forwarded.strip()
    return request.client.host if request.client else ""


class RateLimit:
    """At most `per_visitor` events per visitor and `total` altogether within `seconds`."""

    def __init__(self, per_visitor: int, total: int, seconds: float):
        self.per_visitor, self.total, self.seconds = per_visitor, total, seconds
        self._events: Deque[tuple] = deque()
        self._lock = threading.Lock()

    def _reached(self, visitor: str) -> bool:
        while self._events and time.monotonic() - self._events[0][0] > self.seconds:
            self._events.popleft()
        return len(self._events) >= self.total or sum(v == visitor for _, v in self._events) >= self.per_visitor

    def reached(self, visitor: str) -> bool:
        with self._lock:
            return self._reached(visitor)

    def allow(self, visitor: str) -> bool:
        """Count one more event, unless the limit is reached."""
        with self._lock:
            if self._reached(visitor):
                return False
            self._events.append((time.monotonic(), visitor))
            return True

    def reset(self) -> None:
        with self._lock:
            self._events.clear()
