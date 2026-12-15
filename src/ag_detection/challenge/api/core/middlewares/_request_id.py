# -*- coding: utf-8 -*-

from uuid import uuid4
from typing import Callable

from starlette.middleware.base import BaseHTTPMiddleware
from fastapi import Request, Response


class RequestIdMiddleware(BaseHTTPMiddleware):
    """Assign a server-generated request id to each request.

    Client-supplied X-Request-ID / X-Correlation-ID headers are ignored: they are
    attacker-controlled and must not reach the logs or response headers.

    Inherits:
        BaseHTTPMiddleware: Base HTTP middleware from Starlette.
    """

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        _request_id: str = uuid4().hex
        request.state.request_id = _request_id
        response: Response = await call_next(request)
        response.headers["X-Request-ID"] = _request_id

        return response


__all__ = ["RequestIdMiddleware"]
