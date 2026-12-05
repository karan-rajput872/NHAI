"""Structured logging and request correlation-ID middleware (Phase K)."""

from __future__ import annotations

from contextvars import ContextVar
from datetime import datetime, timezone
import json
import logging
import re
import time
import uuid

from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware

_CORRELATION_ID_CTX: ContextVar[str] = ContextVar("correlation_id", default="-")
_SAFE_CORRELATION_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")

request_logger = logging.getLogger("dpr_intelligence.access")


def get_correlation_id() -> str:
    return _CORRELATION_ID_CTX.get()


def sanitize_correlation_id(raw_value: str | None) -> str:
    """Validate incoming correlation ID or generate a safe UUID4."""
    if raw_value:
        candidate = raw_value.strip()
        if _SAFE_CORRELATION_RE.fullmatch(candidate):
            return candidate
    return str(uuid.uuid4())


class RequestCorrelationMiddleware(BaseHTTPMiddleware):
    """Attach validated X-Request-ID and emit structured, secret-free access logs."""

    def __init__(self, app) -> None:
        super().__init__(app)
        request_logger.disabled = False

    async def dispatch(self, request: Request, call_next):
        incoming = request.headers.get("x-request-id") or request.headers.get("x-correlation-id")
        corr_id = sanitize_correlation_id(incoming)
        token = _CORRELATION_ID_CTX.set(corr_id)
        start = time.perf_counter()
        status_code = 500
        outcome = "error"
        try:
            response = await call_next(request)
            status_code = response.status_code
            outcome = "success" if status_code < 400 else "client_error" if status_code < 500 else "server_error"
            response.headers["X-Request-ID"] = corr_id
            return response
        finally:
            duration_ms = round((time.perf_counter() - start) * 1000.0, 2)
            log_record = {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "level": "INFO" if status_code < 500 else "ERROR",
                "request_id": corr_id,
                "method": request.method,
                "path": request.url.path,
                "status_code": status_code,
                "duration_ms": duration_ms,
                "outcome": outcome,
            }
            request_logger.info(json.dumps(log_record))
            _CORRELATION_ID_CTX.reset(token)
