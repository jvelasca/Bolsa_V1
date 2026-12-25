"""Lectura de logs de desarrollo."""

from __future__ import annotations

from pathlib import Path

from bolsa_launcher.paths import AGENT_LOGS_DIR, DEV_LOGS_DIR, STARTUP_LOG


def newest_dev_log() -> Path | None:
    if not DEV_LOGS_DIR.exists():
        return None
    files = sorted(DEV_LOGS_DIR.glob("dev-*.log"), key=lambda p: p.stat().st_mtime, reverse=True)
    return files[0] if files else None


def tail_file(path: Path, max_chars: int = 80_000) -> str:
    if not path.exists():
        return f"(no existe {path})"
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError as error:
        return f"(no se pudo leer {path}: {error})"
    if len(text) > max_chars:
        return text[-max_chars:]
    return text


def read_registers() -> str:
    chunks: list[str] = []
    newest = newest_dev_log()
    if newest:
        chunks.append(f"===== {newest.name} =====\n{tail_file(newest)}")
    else:
        chunks.append("(aún no hay logs/dev/dev-*.log)")
    events = AGENT_LOGS_DIR / "events.log"
    if events.exists():
        chunks.append(f"\n===== events.log =====\n{tail_file(events, 20_000)}")
    if STARTUP_LOG.exists():
        chunks.append(f"\n===== startup/latest.json =====\n{tail_file(STARTUP_LOG, 8_000)}")
    return "\n".join(chunks)
