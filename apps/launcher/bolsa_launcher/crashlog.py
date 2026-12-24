"""Registro de fallos del lanzador sin secretos."""

from __future__ import annotations

import re
from datetime import datetime, timezone

_CRASH_HANDLE = None

_SECRET_PATTERNS = (
    re.compile(r"(?i)(password|passwd|pwd|secret|token|api[_-]?key)\s*[=:]\s*\S+"),
    re.compile(r"(?i)(postgres(?:ql)?|mysql|mongodb)://\S+"),
    re.compile(r"(?i)(DATABASE_URL|REDIS_URL|BOLSA_.*(?:SECRET|TOKEN|PASSWORD))\s*=\s*\S+"),
)


def set_crash_handle(handle) -> None:
    global _CRASH_HANDLE
    _CRASH_HANDLE = handle


def sanitize_crash_text(text: str) -> str:
    cleaned = text
    for pattern in _SECRET_PATTERNS:
        cleaned = pattern.sub("[redacted]", cleaned)
    return cleaned


def write_crash(text: str) -> None:
    if _CRASH_HANDLE is None:
        return
    stamp = datetime.now(timezone.utc).isoformat()
    payload = sanitize_crash_text(text)
    _CRASH_HANDLE.write(f"{stamp} {payload}")
    if not payload.endswith("\n"):
        _CRASH_HANDLE.write("\n")
    _CRASH_HANDLE.flush()
