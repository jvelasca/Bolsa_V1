"""Entidad de dominio — run async del Sim Walk (ADR-056 S3).

Cola propia ``dia_d_sim_runs``. Dinero VIRTUAL; no escribe política activa ni
libro durable. ``progress``/``result`` vacíos ≠ ceros inventados.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

SIM_RUN_STATUS_QUEUED = "queued"
SIM_RUN_STATUS_RUNNING = "running"
SIM_RUN_STATUS_COMPLETED = "completed"
SIM_RUN_STATUS_FAILED = "failed"
SIM_RUN_STATUS_CANCELLED = "cancelled"

SIM_RUN_ACTIVE_STATUSES: tuple[str, ...] = (
    SIM_RUN_STATUS_QUEUED,
    SIM_RUN_STATUS_RUNNING,
)

SIM_RUN_STATUSES: tuple[str, ...] = (
    SIM_RUN_STATUS_QUEUED,
    SIM_RUN_STATUS_RUNNING,
    SIM_RUN_STATUS_COMPLETED,
    SIM_RUN_STATUS_FAILED,
    SIM_RUN_STATUS_CANCELLED,
)


@dataclass(frozen=True, slots=True)
class DiaDSimRun:
    """Foto inmutable de un run Sim Walk."""

    id: str
    account_id: str
    status: str
    payload: dict[str, Any] = field(default_factory=dict)
    progress: dict[str, Any] = field(default_factory=dict)
    result: dict[str, Any] = field(default_factory=dict)
    error: str | None = None
    input_hash: str | None = None
    attempt: int = 0
    created_at: str | None = None
    started_at: str | None = None
    finished_at: str | None = None
    heartbeat_at: str | None = None

    @property
    def is_active(self) -> bool:
        return self.status in SIM_RUN_ACTIVE_STATUSES

    @property
    def cancel_requested(self) -> bool:
        progress = self.progress or {}
        return bool(progress.get("cancelRequested") or progress.get("cancel_requested"))
