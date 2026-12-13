"""Políticas AUTO guardadas (Fase 3 esqueleto · ADR-054 · sello ``2.11.213``).

Biblioteca por cuenta distinta de la política **activa**
(``portfolio_auto_policy``). Promote escribe la activa; simulate usa
``InMemoryPortfolioAutoPolicyStore`` + ``plan_v2_tick`` y **no** muta la activa.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from typing import Any, Protocol

from bolsa_application.dia_d_sim_walk import PROMOTE_DISARM_MESSAGE
from bolsa_application.portfolio_auto_policy import (
    InMemoryPortfolioAutoPolicyStore,
    PortfolioAutoPolicy,
    PortfolioAutoPolicyStore,
    policy_from_dict,
    validate_portfolio_auto_policy,
)

__all__ = [
    "SavedPortfolioAutoPolicy",
    "SavedPortfolioAutoPolicyStore",
    "InMemorySavedPortfolioAutoPolicyStore",
    "PostgresSavedPortfolioAutoPolicyStore",
    "promote_saved_policy",
    "simulate_saved_policy",
    "SimulateSummary",
    "PromoteResult",
    "PROMOTE_DISARM_MESSAGE",
]


@dataclass(frozen=True, slots=True)
class SavedPortfolioAutoPolicy:
    id: str
    account_id: str
    name: str
    payload: dict[str, Any]
    created_at: str
    updated_at: str | None = None
    actor: str | None = None
    notes: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "accountId": self.account_id,
            "name": self.name,
            "payload": dict(self.payload),
            "createdAt": self.created_at,
            "updatedAt": self.updated_at,
            "actor": self.actor,
            "notes": self.notes,
        }


@dataclass(frozen=True, slots=True)
class SimulateSummary:
    approved_buys: int
    veto_reason_codes: list[str]
    policy_enabled: bool
    policy_version: int
    decisions: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "approvedBuys": self.approved_buys,
            "vetoReasonCodes": list(self.veto_reason_codes),
            "policyEnabled": self.policy_enabled,
            "policyVersion": self.policy_version,
            "decisions": self.decisions,
        }


@dataclass(frozen=True, slots=True)
class PromoteResult:
    """Resultado de promote: política activa + aviso de desarme (fail-closed)."""

    policy: PortfolioAutoPolicy
    armed: bool = False
    message: str = PROMOTE_DISARM_MESSAGE

    def to_dict(self) -> dict[str, Any]:
        payload = self.policy.to_dict()
        payload["armed"] = bool(self.armed)
        payload["message"] = self.message
        return payload


class SavedPortfolioAutoPolicyStore(Protocol):
    async def list(self, account_id: str) -> list[SavedPortfolioAutoPolicy]: ...

    async def get(
        self, account_id: str, saved_id: str
    ) -> SavedPortfolioAutoPolicy | None: ...

    async def create(
        self,
        *,
        account_id: str,
        name: str,
        payload: dict[str, Any],
        actor: str | None = None,
        notes: str | None = None,
    ) -> SavedPortfolioAutoPolicy: ...

    async def update(
        self,
        *,
        account_id: str,
        saved_id: str,
        name: str | None = None,
        payload: dict[str, Any] | None = None,
        actor: str | None = None,
        notes: str | None = None,
    ) -> SavedPortfolioAutoPolicy | None: ...

    async def delete(self, account_id: str, saved_id: str) -> bool: ...


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


def _payload_as_policy(account_id: str, payload: dict[str, Any]) -> PortfolioAutoPolicy:
    policy = policy_from_dict(account_id, payload)
    problems = validate_portfolio_auto_policy(policy)
    if problems:
        raise ValueError("invalid portfolio auto policy: " + ", ".join(problems))
    return policy


class InMemorySavedPortfolioAutoPolicyStore:
    def __init__(self) -> None:
        self._rows: dict[str, SavedPortfolioAutoPolicy] = {}

    async def list(self, account_id: str) -> list[SavedPortfolioAutoPolicy]:
        return sorted(
            (r for r in self._rows.values() if r.account_id == account_id),
            key=lambda r: r.created_at,
        )

    async def get(
        self, account_id: str, saved_id: str
    ) -> SavedPortfolioAutoPolicy | None:
        row = self._rows.get(saved_id)
        if row is None or row.account_id != account_id:
            return None
        return row

    async def create(
        self,
        *,
        account_id: str,
        name: str,
        payload: dict[str, Any],
        actor: str | None = None,
        notes: str | None = None,
    ) -> SavedPortfolioAutoPolicy:
        _payload_as_policy(account_id, payload)
        now = _now_iso()
        row = SavedPortfolioAutoPolicy(
            id=str(uuid.uuid4()),
            account_id=account_id,
            name=str(name).strip() or "unnamed",
            payload=dict(payload),
            created_at=now,
            updated_at=now,
            actor=actor,
            notes=notes,
        )
        self._rows[row.id] = row
        return row

    async def update(
        self,
        *,
        account_id: str,
        saved_id: str,
        name: str | None = None,
        payload: dict[str, Any] | None = None,
        actor: str | None = None,
        notes: str | None = None,
    ) -> SavedPortfolioAutoPolicy | None:
        current = await self.get(account_id, saved_id)
        if current is None:
            return None
        next_payload = dict(payload) if payload is not None else dict(current.payload)
        _payload_as_policy(account_id, next_payload)
        row = SavedPortfolioAutoPolicy(
            id=current.id,
            account_id=account_id,
            name=(str(name).strip() if name is not None else current.name) or current.name,
            payload=next_payload,
            created_at=current.created_at,
            updated_at=_now_iso(),
            actor=actor if actor is not None else current.actor,
            notes=notes if notes is not None else current.notes,
        )
        self._rows[row.id] = row
        return row

    async def delete(self, account_id: str, saved_id: str) -> bool:
        current = await self.get(account_id, saved_id)
        if current is None:
            return False
        del self._rows[saved_id]
        return True


class PostgresSavedPortfolioAutoPolicyStore:
    def __init__(self, session: Any, *, autocommit: bool = True) -> None:
        self._session = session
        self._autocommit = autocommit

    def _row_to_saved(self, row: Any) -> SavedPortfolioAutoPolicy:
        return SavedPortfolioAutoPolicy(
            id=str(row.id),
            account_id=str(row.account_id),
            name=str(row.name),
            payload=dict(row.payload or {}),
            created_at=row.created_at.isoformat() if row.created_at else _now_iso(),
            updated_at=row.updated_at.isoformat() if row.updated_at else None,
            actor=row.actor,
            notes=row.notes,
        )

    async def list(self, account_id: str) -> list[SavedPortfolioAutoPolicy]:
        import sqlalchemy as sa

        from bolsa_infrastructure.database.models.tables import (
            PortfolioAutoPolicySavedRow,
        )

        rows = (
            await self._session.execute(
                sa.select(PortfolioAutoPolicySavedRow)
                .where(PortfolioAutoPolicySavedRow.account_id == account_id)
                .order_by(PortfolioAutoPolicySavedRow.created_at.asc())
            )
        ).scalars().all()
        return [self._row_to_saved(r) for r in rows]

    async def get(
        self, account_id: str, saved_id: str
    ) -> SavedPortfolioAutoPolicy | None:
        import sqlalchemy as sa

        from bolsa_infrastructure.database.models.tables import (
            PortfolioAutoPolicySavedRow,
        )

        row = (
            await self._session.execute(
                sa.select(PortfolioAutoPolicySavedRow).where(
                    PortfolioAutoPolicySavedRow.id == saved_id,
                    PortfolioAutoPolicySavedRow.account_id == account_id,
                )
            )
        ).scalar_one_or_none()
        return None if row is None else self._row_to_saved(row)

    async def create(
        self,
        *,
        account_id: str,
        name: str,
        payload: dict[str, Any],
        actor: str | None = None,
        notes: str | None = None,
    ) -> SavedPortfolioAutoPolicy:
        from bolsa_infrastructure.database.models.tables import (
            PortfolioAutoPolicySavedRow,
        )

        _payload_as_policy(account_id, payload)
        now = datetime.now(UTC)
        row = PortfolioAutoPolicySavedRow(
            id=str(uuid.uuid4()),
            account_id=account_id,
            name=str(name).strip() or "unnamed",
            payload=dict(payload),
            created_at=now,
            updated_at=now,
            actor=actor,
            notes=notes,
        )
        self._session.add(row)
        if self._autocommit:
            await self._session.commit()
        else:
            await self._session.flush()
        return self._row_to_saved(row)

    async def update(
        self,
        *,
        account_id: str,
        saved_id: str,
        name: str | None = None,
        payload: dict[str, Any] | None = None,
        actor: str | None = None,
        notes: str | None = None,
    ) -> SavedPortfolioAutoPolicy | None:
        import sqlalchemy as sa

        from bolsa_infrastructure.database.models.tables import (
            PortfolioAutoPolicySavedRow,
        )

        row = (
            await self._session.execute(
                sa.select(PortfolioAutoPolicySavedRow).where(
                    PortfolioAutoPolicySavedRow.id == saved_id,
                    PortfolioAutoPolicySavedRow.account_id == account_id,
                )
            )
        ).scalar_one_or_none()
        if row is None:
            return None
        next_payload = dict(payload) if payload is not None else dict(row.payload or {})
        _payload_as_policy(account_id, next_payload)
        values: dict[str, Any] = {
            "payload": next_payload,
            "updated_at": datetime.now(UTC),
        }
        if name is not None:
            values["name"] = str(name).strip() or row.name
        if actor is not None:
            values["actor"] = actor
        if notes is not None:
            values["notes"] = notes
        await self._session.execute(
            sa.update(PortfolioAutoPolicySavedRow)
            .where(PortfolioAutoPolicySavedRow.id == saved_id)
            .values(**values)
        )
        if self._autocommit:
            await self._session.commit()
        return await self.get(account_id, saved_id)

    async def delete(self, account_id: str, saved_id: str) -> bool:
        import sqlalchemy as sa

        from bolsa_infrastructure.database.models.tables import (
            PortfolioAutoPolicySavedRow,
        )

        result = await self._session.execute(
            sa.delete(PortfolioAutoPolicySavedRow).where(
                PortfolioAutoPolicySavedRow.id == saved_id,
                PortfolioAutoPolicySavedRow.account_id == account_id,
            )
        )
        if self._autocommit:
            await self._session.commit()
        return bool(result.rowcount)


async def promote_saved_policy(
    *,
    saved: SavedPortfolioAutoPolicy,
    active_store: PortfolioAutoPolicyStore,
    actor: str | None = None,
) -> PromoteResult:
    """Copia el payload guardado sobre la política activa (bump version).

    Fail-closed: siempre escribe ``enabled=False``. Armar AUTO es un PUT
    explícito sobre la política activa; promote nunca enciende el motor.
    La respuesta declara ``armed=False`` y un mensaje para reactivar.
    """
    policy = _payload_as_policy(saved.account_id, saved.payload)
    await active_store.save(
        replace(
            policy,
            enabled=False,
            actor=actor or saved.actor,
            updated_at=_now_iso(),
            is_default=False,
        )
    )
    loaded = await active_store.load(saved.account_id)
    return PromoteResult(
        policy=loaded,
        armed=False,
        message=PROMOTE_DISARM_MESSAGE,
    )


async def simulate_saved_policy(
    *,
    account_id: str,
    payload: dict[str, Any],
) -> SimulateSummary:
    """Sim delgada: un ``plan_v2_tick`` hermético; no escribe política activa."""
    from bolsa_application.auto_v2_entry import (  # noqa: PLC0415
        V2Signal,
        V2Tunables,
        build_worker_snapshot,
        plan_v2_tick,
    )

    policy = _payload_as_policy(account_id, payload)
    mem = InMemoryPortfolioAutoPolicyStore()
    await mem.save(replace(policy, is_default=False))
    loaded = await mem.load(account_id)

    now = datetime(2026, 6, 1, 12, 0, tzinfo=UTC)
    bar = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    signal = V2Signal(
        "SIM",
        "BUY",
        price=100.0,
        atr=2.0,
        edge=0.9,
        sector="tech",
        liquidity_notional=1_000_000.0,
        strategy_version="st-sim",
        strategy_definition_id="st-sim",
        signal_id="sig-sim",
        bar_timestamp=bar,
        valid_until="2099-01-01T00:00:00Z",
    )
    # Sin régimen inventado: None ⇒ UNKNOWN (fail-closed). Smoke 1-tick, no evaluación.
    snapshot = build_worker_snapshot(
        account_id=account_id,
        equity=100_000.0,
        cash=80_000.0,
        open_positions={},
        entry_prices={},
        marks={},
        regime=None,
        risk_budget_pct=float(loaded.risk_budget_pct),
    )
    plan = plan_v2_tick(
        snapshot=snapshot,
        signals=[signal],
        regime=None,
        portfolio_policy=loaded,
        portfolio_feedback=None,
        tunables=V2Tunables(top_n=5, min_edge=0.1),
    )
    approved = [d for d in plan.decisions if d.approved]
    reasons: list[str] = []
    for entry in plan.journal_entries:
        for code in (entry.payload or {}).get("reasonCodes", []) or []:
            reasons.append(str(code))
    return SimulateSummary(
        approved_buys=len(approved),
        veto_reason_codes=sorted(set(reasons)),
        policy_enabled=bool(loaded.enabled),
        policy_version=int(loaded.version),
        decisions=len(plan.decisions),
    )
