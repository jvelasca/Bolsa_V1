"""Versionado inmutable del perfil, ACK y rollback multinivel (ADR-059 §8)."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
from typing import Any

import pytest

from bolsa_analytics.indicators.compute import OhlcvBar
from bolsa_application import technical_analysis_service as service_module
from bolsa_application.technical_analysis_service import TechnicalAnalysisService
from bolsa_infrastructure.database.repositories.technical_analysis_repository import (
    profile_parameter_hash,
)


class _FakeProfileVersionRepository:
    def __init__(self) -> None:
        self.versions: list[SimpleNamespace] = []
        self.active_version_id: str | None = None
        self.proposals: dict[str, SimpleNamespace] = {}
        self._seed_base()

    def _seed_base(self) -> None:
        now = datetime.now(UTC)
        base = SimpleNamespace(
            id="pv-1",
            version=1,
            parent_version_id=None,
            engine_version="analysis_engine_v2",
            indicator_pack="analysis_pack_v2",
            bullish_min_pct=60.0,
            bearish_max_pct=40.0,
            parameters={},
            parameter_hash=profile_parameter_hash(
                engine_version="analysis_engine_v2",
                indicator_pack="analysis_pack_v2",
                bullish_min_pct=60.0,
                bearish_max_pct=40.0,
                parameters={},
            ),
            source_proposal_id=None,
            activation_reason="base_seed",
            created_at=now,
        )
        self.versions.append(base)
        self.active_version_id = base.id

    def _add_proposal(
        self,
        proposal_id: str,
        *,
        status: str,
        bull: float = 55.0,
        bear: float = 45.0,
        promotable: bool = True,
    ) -> SimpleNamespace:
        row = SimpleNamespace(
            id=proposal_id,
            status=status,
            payload={
                "status": status,
                "candidateThresholds": {
                    "bullishMinPct": bull,
                    "bearishMaxPct": bear,
                },
                "promotableToGlobal": promotable,
                "integratesAutomatically": False,
            },
            decided_at=None,
        )
        self.proposals[proposal_id] = row
        return row

    async def active_profile(self) -> SimpleNamespace | None:
        for row in self.versions:
            if row.id == self.active_version_id:
                return row
        return None

    async def list_profile_versions(self) -> list[SimpleNamespace]:
        return sorted(self.versions, key=lambda item: item.version, reverse=True)

    async def create_profile_version(
        self,
        *,
        engine_version: str,
        indicator_pack: str,
        bullish_min_pct: float,
        bearish_max_pct: float,
        parameters: dict[str, Any] | None = None,
        source_proposal_id: str | None = None,
        activation_reason: str,
        parent_version_id: str | None = None,
    ) -> tuple[SimpleNamespace, Any]:
        current = await self.active_profile()
        parent_id = parent_version_id or (None if current is None else current.id)
        next_version = max(item.version for item in self.versions) + 1
        params = dict(parameters or {})
        row = SimpleNamespace(
            id=f"pv-{next_version}",
            version=next_version,
            parent_version_id=parent_id,
            engine_version=engine_version,
            indicator_pack=indicator_pack,
            bullish_min_pct=float(bullish_min_pct),
            bearish_max_pct=float(bearish_max_pct),
            parameters=params,
            parameter_hash=profile_parameter_hash(
                engine_version=engine_version,
                indicator_pack=indicator_pack,
                bullish_min_pct=bullish_min_pct,
                bearish_max_pct=bearish_max_pct,
                parameters=params,
            ),
            source_proposal_id=source_proposal_id,
            activation_reason=activation_reason,
            created_at=datetime.now(UTC),
        )
        self.versions.append(row)
        self.active_version_id = row.id
        return row, SimpleNamespace(active_version_id=row.id)

    async def activate_profile_version(
        self,
        version_id: str,
        *,
        activation_reason: str | None = None,
    ) -> SimpleNamespace:
        target = next((row for row in self.versions if row.id == version_id), None)
        if target is None:
            raise KeyError(version_id)
        current = await self.active_profile()
        if current is not None and current.id == target.id:
            raise ValueError("La versión indicada ya es la versión activa.")
        if current is not None and target.version >= current.version:
            raise ValueError("Solo se puede volver a una versión anterior.")
        self.active_version_id = target.id
        return target

    async def get_proposal(self, proposal_id: str) -> SimpleNamespace | None:
        return self.proposals.get(proposal_id)

    async def decide_proposal(
        self,
        row: SimpleNamespace,
        status: str,
    ) -> SimpleNamespace:
        row.status = status
        row.decided_at = datetime.now(UTC)
        return row


def _service(repo: _FakeProfileVersionRepository) -> TechnicalAnalysisService:
    return TechnicalAnalysisService(repo, None, None)  # type: ignore[arg-type]


@pytest.mark.asyncio
async def test_ack_creates_immutable_version_with_hash_and_parent() -> None:
    repo = _FakeProfileVersionRepository()
    proposal = repo._add_proposal("p1", status="awaiting_ack", bull=55.0, bear=45.0)
    before = [dict(vars(row)) for row in repo.versions]

    result = await _service(repo).acknowledge("p1")

    assert proposal.status == "acknowledged"
    assert len(repo.versions) == 2
    assert [vars(row) for row in repo.versions[:1]] == before
    created = repo.versions[1]
    assert created.version == 2
    assert created.parent_version_id == "pv-1"
    assert created.source_proposal_id == "p1"
    assert created.activation_reason == "human_ack"
    assert created.bullish_min_pct == 55.0
    assert created.bearish_max_pct == 45.0
    assert len(created.parameter_hash) == 64
    assert created.parameter_hash == profile_parameter_hash(
        engine_version=created.engine_version,
        indicator_pack=created.indicator_pack,
        bullish_min_pct=created.bullish_min_pct,
        bearish_max_pct=created.bearish_max_pct,
        parameters=created.parameters,
    )
    assert repo.active_version_id == created.id
    assert result["profileVersion"]["versionId"] == created.id
    assert result["profileVersion"]["version"] == 2


@pytest.mark.asyncio
async def test_rollback_to_grandparent_keeps_history_intact() -> None:
    repo = _FakeProfileVersionRepository()
    repo._add_proposal("p1", status="awaiting_ack", bull=55.0, bear=45.0)
    repo._add_proposal("p2", status="awaiting_ack", bull=50.0, bear=50.0)
    service = _service(repo)
    await service.acknowledge("p1")
    await service.acknowledge("p2")
    snapshot = [dict(vars(row)) for row in repo.versions]
    assert repo.active_version_id == "pv-3"

    rolled = await service.rollback_profile("pv-1", reason="prueba_abuelo")

    assert rolled["versionId"] == "pv-1"
    assert rolled["rollbackReason"] == "prueba_abuelo"
    assert repo.active_version_id == "pv-1"
    assert [vars(row) for row in repo.versions] == snapshot
    listing = await service.list_profile_versions()
    assert listing["activeVersionId"] == "pv-1"
    assert [item["version"] for item in listing["versions"]] == [3, 2, 1]
    assert listing["n"] == 3


@pytest.mark.asyncio
async def test_veto_after_ack_restores_parent_without_deleting_version() -> None:
    repo = _FakeProfileVersionRepository()
    proposal = repo._add_proposal("p1", status="awaiting_ack", bull=55.0, bear=45.0)
    service = _service(repo)
    await service.acknowledge("p1")
    ack_version = repo.versions[-1]

    result = await service.veto("p1")

    assert proposal.status == "vetoed"
    assert repo.active_version_id == "pv-1"
    assert repo.versions[-1] == ack_version
    assert result["profileVersion"]["versionId"] == "pv-1"


class _PublicationAnalyses(_FakeProfileVersionRepository):
    def __init__(self) -> None:
        super().__init__()
        self.inserted: list[dict[str, Any]] = []
        self.row: SimpleNamespace | None = None

    async def list_open(self, instrument_id: str, timeframe: str) -> list[Any]:
        return []

    async def latest(self, instrument_id: str, timeframe: str) -> Any:
        return None

    async def insert_publication(self, **kwargs: Any) -> SimpleNamespace:
        self.inserted.append(kwargs)
        self.row = SimpleNamespace(
            id="ta-new",
            instrument_id=kwargs["instrument_id"],
            timeframe=kwargs["timeframe"],
            as_of_bar_date=kwargs["as_of_bar_date"],
            engine_version=kwargs["engine_version"],
            publication=kwargs["publication"],
            status=kwargs["status"],
            outcome=None,
            news=kwargs["news"],
            created_at=datetime.now(UTC),
        )
        return self.row

    async def update_follow_up(
        self,
        row: SimpleNamespace,
        *,
        status: str,
        outcome: dict[str, Any] | None,
        news: dict[str, Any] | None,
    ) -> SimpleNamespace:
        row.status = status
        row.outcome = outcome
        row.news = news
        return row

    async def list_for(self, instrument_id: str, timeframe: str) -> list[Any]:
        return []

    async def latest_open_proposal(self, instrument_id: str) -> None:
        return None


class _Ohlcv:
    def __init__(self, bars: list[OhlcvBar]) -> None:
        self.bars = bars

    async def get_bars(self, instrument_id: str, timeframe: Any, limit: int = 400):
        return self.bars[-limit:]


class _Instruments:
    async def get_by_id(self, instrument_id: str) -> SimpleNamespace:
        return SimpleNamespace(
            id=instrument_id,
            symbol="BBVA",
            yahoo_symbol="BBVA.MC",
            exchange="BME",
            country="ES",
        )


@pytest.mark.asyncio
async def test_new_publication_stamps_profile_id_and_version(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def _no_news(*args: Any, **kwargs: Any) -> dict[str, Any]:
        return {"gap": "Sin noticias en prueba.", "items": []}

    monkeypatch.setattr(service_module, "build_news_block", _no_news)
    start = date(2024, 1, 2)
    bars = [
        OhlcvBar(
            f"{(start + timedelta(days=index)).isoformat()}T00:00:00Z",
            10.0,
            10.2,
            9.8,
            10.0,
            1000,
        )
        for index in range(70)
    ]
    repo = _PublicationAnalyses()
    service = TechnicalAnalysisService(
        repo,  # type: ignore[arg-type]
        _Ohlcv(bars),  # type: ignore[arg-type]
        _Instruments(),  # type: ignore[arg-type]
    )

    payload = await service.get_or_publish("bbva", timeframe="1d")

    assert len(repo.inserted) == 1
    publication = repo.inserted[0]["publication"]
    assert publication["profileId"] == "pv-1"
    assert publication["profileVersion"] == 1
    assert payload["activeProfile"]["versionId"] == "pv-1"


@pytest.mark.asyncio
async def test_rejected_proposal_does_not_change_profile() -> None:
    repo = _FakeProfileVersionRepository()
    proposal = repo._add_proposal(
        "rejected",
        status="rejected_by_gate",
        promotable=False,
    )
    service = _service(repo)

    with pytest.raises(ValueError):
        await service.acknowledge("rejected")
    await service.veto("rejected")

    assert proposal.status == "vetoed"
    assert repo.active_version_id == "pv-1"
    assert len(repo.versions) == 1
    assert repo.versions[0].id == "pv-1"
