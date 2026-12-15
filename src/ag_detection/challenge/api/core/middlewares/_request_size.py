# -*- coding: utf-8 -*-

import json

from starlette.types import ASGIApp, Message, Receive, Scope, Send

MAX_REQUEST_BYTES = 4 * 1024 * 1024  # covers 13 detector files at MAX_FILE_BYTES plus JSON overhead


class _TooLarge(Exception):
    pass


class RequestSizeLimitMiddleware:
    """Reject request bodies larger than max_bytes with 413.

    Checks Content-Length first, then counts streamed bytes (covers chunked bodies).
    Pure ASGI so the body is not buffered by Starlette's BaseHTTPMiddleware.
    """

    def __init__(self, app: ASGIApp, max_bytes: int = MAX_REQUEST_BYTES) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        _length = dict(scope.get("headers", [])).get(b"content-length")
        if _length is not None and _length.isdigit() and int(_length) > self.max_bytes:
            await self._reject(send)
            return

        _seen = 0

        async def _limited_receive() -> Message:
            nonlocal _seen
            message = await receive()
            if message["type"] == "http.request":
                _seen += len(message.get("body", b""))
                if _seen > self.max_bytes:
                    raise _TooLarge()
            return message

        try:
            await self.app(scope, _limited_receive, send)
        except _TooLarge:
            await self._reject(send)

    async def _reject(self, send: Send) -> None:
        _body = json.dumps({"detail": "Request body too large."}).encode("utf-8")
        await send(
            {
                "type": "http.response.start",
                "status": 413,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(_body)).encode("ascii")),
                ],
            }
        )
        await send({"type": "http.response.body", "body": _body})


__all__ = ["RequestSizeLimitMiddleware", "MAX_REQUEST_BYTES"]
