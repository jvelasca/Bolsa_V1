"""Auto-adopción / rotación de mandatos para cartera AUTO (sello B).

Actor ``system_auto``: cuando la política de cuenta está ``enabled`` y el TOP
cumple rango + evidencia LAB, abre o rota el tenure sin Confirm humano.

Fail-closed: sin política enabled, sin TOP, evidencia insuficiente, kill-switch
o rank fuera de ``autoAdoptTopRank`` ⇒ no muta.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Protocol
from uuid import uuid4

from bolsa_application.portfolio_auto_policy import (
    PortfolioAutoPolicy,
    default_portfolio_auto_policy,
)
from bolsa_application.risk_runtime import effective_kill_switch

ACTOR_SYSTEM_AUTO = "system_auto"
REASON_AUTO_ADOPT = "auto_adopt"
REASON_AUTO_ROTATE = "auto_rotate"
REASON_OBSOLETE = "obsolete"

EVIDENCE_LAB = "lab_validated"


@dataclass(frozen=True, slots=True)
class TopSlotCandidate:
    instrument_id: str
    strategy_definition_id: str
    strategy_label: str | None
    rank: int
    evidence_level: str | None
    source_top_id: str | None = None
    source_top_version: str | None = None
    timeframe: str | None = None


@dataclass(frozen=True, slots=True)
class AutoAdoptResult:
    applied: bool
    reason: str
    tenure_id: str | None = None
    previous_tenure_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "applied": self.applied,
            "reason": self.reason,
            "tenureId": self.tenure_id,
            "previousTenureId": self.previous_tenure_id,
        }


class MandateMutator(Protocol):
    async def get_open_tenure(
        self, account_id: str, instrument_id: str
    ) -> dict[str, Any] | None: ...

    async def close_tenure(self, tenure_id: str, *, reason: str, actor: str) -> None: ...

    async def open_tenure(self, payload: dict[str, Any]) -> str: ...


class InMemoryMandateMutator:
    """Mutador in-memory para tests (tenures por account+instrument)."""

    def __init__(self) -> None:
        self.tenures: dict[str, dict[str, Any]] = {}

    def _key(self, account_id: str, instrument_id: str) -> str:
        return f"{account_id}:{instrument_id}"

    async def get_open_tenure(
        self, account_id: str, instrument_id: str
    ) -> dict[str, Any] | None:
        row = self.tenures.get(self._key(account_id, instrument_id))
        if row is None or row.get("effective_to"):
            return None
        return dict(row)

    async def close_tenure(self, tenure_id: str, *, reason: str, actor: str) -> None:
        for row in self.tenures.values():
            if row.get("id") == tenure_id and not row.get("effective_to"):
                row["effective_to"] = datetime.now(UTC).isoformat()
                row["reason"] = reason
                row["actor"] = actor
                return

    async def open_tenure(self, payload: dict[str, Any]) -> str:
        tid = str(payload.get("id") or f"mt_{uuid4().hex}")
        account_id = str(payload["account_id"])
        instrument_id = str(payload["instrument_id"])
        row = {**payload, "id": tid, "effective_to": None}
        self.tenures[self._key(account_id, instrument_id)] = row
        return tid


def _evidence_ok(slot: TopSlotCandidate, policy: PortfolioAutoPolicy) -> bool:
    if not policy.require_lab_validated:
        return True
    level = (slot.evidence_level or "").strip().lower()
    return level == EVIDENCE_LAB or level == "lab"


async def auto_adopt_top_mandate(
    *,
    account_id: str,
    slot: TopSlotCandidate,
    policy: PortfolioAutoPolicy | None,
    mutator: MandateMutator,
    kill_switch: bool | None = None,
    rotate: bool = False,
) -> AutoAdoptResult:
    """Adopta o rota el mandato del instrumento según la política AUTO."""
    pol = policy or default_portfolio_auto_policy(account_id)
    if not pol.enabled:
        return AutoAdoptResult(False, "policy_disabled")
    ks = kill_switch if kill_switch is not None else await effective_kill_switch()
    if ks:
        return AutoAdoptResult(False, "kill_switch")
    if slot.rank < 1 or slot.rank > int(pol.auto_adopt_top_rank):
        return AutoAdoptResult(False, f"rank_out_of_range:{slot.rank}>{pol.auto_adopt_top_rank}")
    if not slot.strategy_definition_id:
        return AutoAdoptResult(False, "missing_strategy")
    if not _evidence_ok(slot, pol):
        return AutoAdoptResult(False, "evidence_not_lab_validated")

    open_row = await mutator.get_open_tenure(account_id, slot.instrument_id)
    if open_row is not None:
        current_sid = str(open_row.get("strategy_definition_id") or "")
        if current_sid == slot.strategy_definition_id:
            return AutoAdoptResult(
                False, "already_adopted", tenure_id=str(open_row.get("id"))
            )
        if not rotate and not pol.auto_rotate_on_degrade:
            return AutoAdoptResult(
                False, "rotation_disabled", tenure_id=str(open_row.get("id"))
            )
        prev_id = str(open_row.get("id"))
        await mutator.close_tenure(
            prev_id, reason=REASON_OBSOLETE, actor=ACTOR_SYSTEM_AUTO
        )
        new_id = await mutator.open_tenure(
            {
                "account_id": account_id,
                "instrument_id": slot.instrument_id,
                "timeframe": slot.timeframe,
                "strategy_definition_id": slot.strategy_definition_id,
                "strategy_label_snapshot": slot.strategy_label,
                "effective_from": datetime.now(UTC).isoformat(),
                "actor": ACTOR_SYSTEM_AUTO,
                "reason": REASON_AUTO_ROTATE if rotate else REASON_AUTO_ADOPT,
                "source_top_id": slot.source_top_id,
                "source_top_version": slot.source_top_version,
                "evidence_level": slot.evidence_level or EVIDENCE_LAB,
            }
        )
        return AutoAdoptResult(
            True, REASON_AUTO_ROTATE if rotate else REASON_AUTO_ADOPT,
            tenure_id=new_id,
            previous_tenure_id=prev_id,
        )

    new_id = await mutator.open_tenure(
        {
            "account_id": account_id,
            "instrument_id": slot.instrument_id,
            "timeframe": slot.timeframe,
            "strategy_definition_id": slot.strategy_definition_id,
            "strategy_label_snapshot": slot.strategy_label,
            "effective_from": datetime.now(UTC).isoformat(),
            "actor": ACTOR_SYSTEM_AUTO,
            "reason": REASON_AUTO_ADOPT,
            "source_top_id": slot.source_top_id,
            "source_top_version": slot.source_top_version,
            "evidence_level": slot.evidence_level or EVIDENCE_LAB,
        }
    )
    return AutoAdoptResult(True, REASON_AUTO_ADOPT, tenure_id=new_id)


async def auto_adopt_slots(
    *,
    account_id: str,
    slots: list[TopSlotCandidate],
    policy: PortfolioAutoPolicy,
    mutator: MandateMutator,
    kill_switch: bool | None = None,
) -> list[AutoAdoptResult]:
    """Adopta en lote los slots elegibles (rank ≤ autoAdoptTopRank)."""
    out: list[AutoAdoptResult] = []
    for slot in sorted(slots, key=lambda s: s.rank):
        out.append(
            await auto_adopt_top_mandate(
                account_id=account_id,
                slot=slot,
                policy=policy,
                mutator=mutator,
                kill_switch=kill_switch,
            )
        )
    return out
