"""Versionado inmutable del perfil, ACK y rollback multinivel (ADR-059 §8)."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
from typing import Any

import pytest

from bolsa_analytics.analysis.experiment_v1 import (
    experiment_artifact_hash,
)
from bolsa_analytics.analysis.experimental_v1 import (
    BASELINE_CONFIG,
    experiment_config_hash,
)
from bolsa_analytics.indicators.compute import OhlcvBar
from bolsa_application import technical_analysis_service as service_module
from bolsa_application.technical_analysis_service import TechnicalAnalysisService
from bolsa_infrastructure.database.repositories.technical_analysis_repository import (
    profile_parameter_hash,
)


def _valid_experiment(*thresholds: float) -> dict[str, Any]:
    bull = thresholds[0] if thresholds else 55.0
    bear = thresholds[1] if len(thresholds) > 1 else 45.0
    candidate_config = {**BASELINE_CONFIG, "thresholds": [bull, bear]}
    payload: dict[str, Any] = {
        "experimentVersion": "adr059_2_experiment_v1",
        "corpusKind": "replay",
        "corpusId": "replay:fixture",
        "hypothesisId": "hyp-0123456789abcdef",
        "preregistrationHash": "a" * 64,
        "protocolHash": "b" * 64,
        "baselineConfig": dict(BASELINE_CONFIG),
        "candidateConfig": candidate_config,
        "baselineConfigHash": experiment_config_hash(BASELINE_CONFIG),
        "candidateConfigHash": experiment_config_hash(candidate_config),
        "development": {"status": "ready_for_holdout"},
        "holdoutEvaluation": {
            "status": "validated_awaiting_ack",
            "gates": {"sample": True},
            "reasons": [],
            "holdout": {
                "sealHash": "c" * 64,
                "startDate": "2024-10-01",
                "endDate": "2024-12-31",
                "evaluatedOnce": True,
            },
            "baseline": {"hitRate": 0.5, "referenceExpectancyR": 0.1},
            "candidate": {"hitRate": 0.6, "referenceExpectancyR": 0.2},
            "multipleComparisons": {"method": "bonferroni", "significant": True},
        },
        "status": "validated_awaiting_ack",
        "decision": "CONFIRMADA",
        "ackEligible": True,
        "holdoutAccessed": True,
        "holdoutAccessedOnce": True,
        "integratesAutomatically": False,
        "activationAllowed": False,
        "gates": {"sample": True, "holdout": True},
        "reasons": [],
    }
    payload["artifactHash"] = experiment_artifact_hash(payload)
    payload["experimentId"] = f"exp-{payload['artifactHash'][:16]}"
    return payload


class _FakeResearch:
    def __init__(self, experiments: dict[str, dict[str, Any]] | None = None) -> None:
        self.experiments = dict(experiments or {})
        self.acknowledged: list[tuple[str, str]] = []

    async def get_experiment(self, experiment_id: str) -> dict[str, Any] | None:
        return self.experiments.get(experiment_id)

    async def mark_experiment_acknowledged(
        self,
        experiment_id: str,
        *,
        profile_version_id: str,
    ) -> None:
        self.acknowledged.append((experiment_id, profile_version_id))


class _FakeProfileVersionRepository:
    def __init__(self) -> None:
        self.versions: list[SimpleNamespace] = []
        self.active_version_id: str | None = None
        self.proposals: dict[str, SimpleNamespace] = {}
        self.rollbacks: list[SimpleNamespace] = []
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
        experiment_id: str | None = None,
    ) -> SimpleNamespace:
        payload: dict[str, Any] = {
            "status": status,
            "candidateThresholds": {
                "bullishMinPct": bull,
                "bearishMaxPct": bear,
            },
            "promotableToGlobal": promotable,
            "integratesAutomatically": False,
        }
        if experiment_id is not None:
            payload["experimentId"] = experiment_id
        row = SimpleNamespace(
            id=proposal_id,
            status=status,
            payload=payload,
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
        source_hypothesis_id: str | None = None,
        source_experiment_id: str | None = None,
        source_corpus_id: str | None = None,
        evaluation_snapshot: dict[str, Any] | None = None,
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
            source_hypothesis_id=source_hypothesis_id,
            source_experiment_id=source_experiment_id,
            source_corpus_id=source_corpus_id,
            evaluation_snapshot=evaluation_snapshot,
            activation_reason=activation_reason,
            created_at=datetime.now(UTC),
        )
        self.versions.append(row)
        self.active_version_id = row.id
        return row, SimpleNamespace(active_version_id=row.id)

    async def rollback_profile_version(
        self,
        *,
        from_version_id: str,
        target_version_id: str,
        actor: str,
        reason: str,
    ) -> tuple[SimpleNamespace, SimpleNamespace]:
        actor_text = str(actor or "").strip()
        reason_text = str(reason or "").strip()
        if not actor_text:
            raise ValueError("El rollback requiere un actor identificado.")
        if not reason_text:
            raise ValueError("El rollback requiere un motivo explícito.")
        current = await self.active_profile()
        if current is None:
            raise ValueError("No hay una versión activa que revertir.")
        if str(from_version_id) != current.id:
            raise ValueError("La versión de origen no coincide con la versión activa.")
        target = next((row for row in self.versions if row.id == target_version_id), None)
        if target is None:
            raise KeyError(target_version_id)
        if target.id == current.id:
            raise ValueError("La versión indicada ya es la versión activa.")
        if target.version >= current.version:
            raise ValueError("Solo se puede volver a una versión anterior.")
        cursor: SimpleNamespace | None = current
        seen: set[str] = set()
        is_ancestor = False
        while cursor is not None and cursor.id not in seen:
            seen.add(cursor.id)
            parent_id = cursor.parent_version_id
            if parent_id == target.id:
                is_ancestor = True
                break
            cursor = next((row for row in self.versions if row.id == parent_id), None)
        if not is_ancestor:
            raise ValueError(
                "La versión destino no fue promovida anteriormente en el linaje activo."
            )
        expected_hash = profile_parameter_hash(
            engine_version=target.engine_version,
            indicator_pack=target.indicator_pack,
            bullish_min_pct=target.bullish_min_pct,
            bearish_max_pct=target.bearish_max_pct,
            parameters=target.parameters,
        )
        if target.parameter_hash != expected_hash:
            raise ValueError(
                "La versión destino no conserva su integridad (parameter_hash)."
            )
        event = SimpleNamespace(
            id=f"rb-{len(self.rollbacks) + 1}",
            from_version_id=current.id,
            to_version_id=target.id,
            from_version_number=current.version,
            to_version_number=target.version,
            relation="ancestor_restore",
            target_parameter_hash=target.parameter_hash,
            actor=actor_text,
            reason=reason_text,
            created_at=datetime.now(UTC),
        )
        self.rollbacks.append(event)
        self.active_version_id = target.id
        return target, event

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


def _service(
    repo: _FakeProfileVersionRepository,
    research: _FakeResearch | None = None,
) -> TechnicalAnalysisService:
    return TechnicalAnalysisService(repo, None, None, research=research)  # type: ignore[arg-type]


@pytest.mark.asyncio
async def test_ack_creates_immutable_version_with_hash_and_parent() -> None:
    repo = _FakeProfileVersionRepository()
    experiment = _valid_experiment(55.0, 45.0)
    research = _FakeResearch({experiment["experimentId"]: experiment})
    proposal = repo._add_proposal(
        "p1",
        status="awaiting_ack",
        bull=55.0,
        bear=45.0,
        experiment_id=experiment["experimentId"],
    )
    before = [dict(vars(row)) for row in repo.versions]

    result = await _service(repo, research).acknowledge("p1")

    assert proposal.status == "acknowledged"
    assert len(repo.versions) == 2
    assert [vars(row) for row in repo.versions[:1]] == before
    created = repo.versions[1]
    assert created.version == 2
    assert created.parent_version_id == "pv-1"
    assert created.source_proposal_id == "p1"
    assert created.source_experiment_id == experiment["experimentId"]
    assert created.source_hypothesis_id == experiment["hypothesisId"]
    assert created.source_corpus_id == experiment["corpusId"]
    assert created.activation_reason == "human_ack"
    assert created.bullish_min_pct == 55.0
    assert created.bearish_max_pct == 45.0
    assert created.parameters["experimentConfig"] == experiment["candidateConfig"]
    assert created.parameters["experimentId"] == experiment["experimentId"]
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
    assert result["experimentId"] == experiment["experimentId"]
    assert result["activationAllowed"] is False
    assert research.acknowledged == [(experiment["experimentId"], created.id)]


@pytest.mark.asyncio
async def test_rollback_to_grandparent_keeps_history_intact() -> None:
    repo = _FakeProfileVersionRepository()
    exp1 = _valid_experiment(55.0, 45.0)
    exp2 = _valid_experiment(65.0, 35.0)
    research = _FakeResearch(
        {exp1["experimentId"]: exp1, exp2["experimentId"]: exp2}
    )
    repo._add_proposal(
        "p1", status="awaiting_ack", experiment_id=exp1["experimentId"]
    )
    repo._add_proposal(
        "p2", status="awaiting_ack", experiment_id=exp2["experimentId"]
    )
    service = _service(repo, research)
    await service.acknowledge("p1")
    await service.acknowledge("p2")
    snapshot = [dict(vars(row)) for row in repo.versions]
    assert repo.active_version_id == "pv-3"

    rolled = await service.rollback_profile(
        "pv-3",
        "pv-1",
        actor="auditor",
        reason="prueba_abuelo",
    )

    assert rolled["versionId"] == "pv-1"
    assert rolled["rollbackReason"] == "prueba_abuelo"
    assert rolled["rollbackEvent"]["fromVersionId"] == "pv-3"
    assert rolled["rollbackEvent"]["toVersionId"] == "pv-1"
    assert rolled["rollbackEvent"]["fromVersionNumber"] == 3
    assert rolled["rollbackEvent"]["toVersionNumber"] == 1
    assert rolled["rollbackEvent"]["relation"] == "ancestor_restore"
    assert rolled["rollbackEvent"]["actor"] == "auditor"
    assert rolled["rollbackEvent"]["reason"] == "prueba_abuelo"
    assert len(repo.rollbacks) == 1
    assert repo.active_version_id == "pv-1"
    assert [vars(row) for row in repo.versions] == snapshot
    listing = await service.list_profile_versions()
    assert listing["activeVersionId"] == "pv-1"
    assert [item["version"] for item in listing["versions"]] == [3, 2, 1]
    assert listing["n"] == 3


@pytest.mark.asyncio
async def test_rollback_rejects_invalid_origin_target_integrity_and_metadata() -> None:
    repo = _FakeProfileVersionRepository()
    exp1 = _valid_experiment(55.0, 45.0)
    exp2 = _valid_experiment(65.0, 35.0)
    research = _FakeResearch({exp1["experimentId"]: exp1, exp2["experimentId"]: exp2})
    repo._add_proposal("p1", status="awaiting_ack", experiment_id=exp1["experimentId"])
    repo._add_proposal("p2", status="awaiting_ack", experiment_id=exp2["experimentId"])
    service = _service(repo, research)
    await service.acknowledge("p1")
    await service.acknowledge("p2")
    versions_before = [vars(row) for row in repo.versions]
    active_before = repo.active_version_id

    with pytest.raises(ValueError, match="origen"):
        await service.rollback_profile("pv-2", "pv-1", actor="auditor", reason="r")
    with pytest.raises(ValueError, match="ya es la versión activa"):
        await service.rollback_profile("pv-3", "pv-3", actor="auditor", reason="r")
    with pytest.raises(ValueError, match="versión anterior"):
        higher = SimpleNamespace(
            id="pv-4",
            version=4,
            parent_version_id="pv-3",
            engine_version="analysis_engine_v2",
            indicator_pack="analysis_pack_v2",
            bullish_min_pct=50.0,
            bearish_max_pct=50.0,
            parameters={},
            parameter_hash="x",
            source_proposal_id=None,
            activation_reason="human_ack",
            created_at=datetime.now(UTC),
        )
        repo.versions.append(higher)
        try:
            await service.rollback_profile(
                "pv-3", "pv-4", actor="auditor", reason="r"
            )
        finally:
            repo.versions.remove(higher)
    non_ancestor = SimpleNamespace(
        id="pv-alt",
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
        created_at=datetime.now(UTC),
    )
    repo.versions.append(non_ancestor)
    try:
        with pytest.raises(ValueError, match="promovida anteriormente"):
            await service.rollback_profile(
                "pv-3", "pv-alt", actor="auditor", reason="r"
            )
    finally:
        repo.versions.remove(non_ancestor)
    with pytest.raises(ValueError, match="actor"):
        await service.rollback_profile("pv-3", "pv-1", actor="", reason="r")
    with pytest.raises(ValueError, match="motivo"):
        await service.rollback_profile("pv-3", "pv-1", actor="auditor", reason="  ")
    target = next(row for row in repo.versions if row.id == "pv-1")
    original_hash = target.parameter_hash
    target.parameter_hash = "0" * 64
    try:
        with pytest.raises(ValueError, match="integridad"):
            await service.rollback_profile(
                "pv-3", "pv-1", actor="auditor", reason="r"
            )
    finally:
        target.parameter_hash = original_hash
    with pytest.raises(KeyError):
        await service.rollback_profile(
            "pv-3", "pv-missing", actor="auditor", reason="r"
        )

    assert [vars(row) for row in repo.versions] == versions_before
    assert repo.active_version_id == active_before
    assert repo.rollbacks == []
    assert research.acknowledged == [
        (exp1["experimentId"], "pv-2"),
        (exp2["experimentId"], "pv-3"),
    ]
    assert exp1["ackEligible"] is True and exp2["ackEligible"] is True


@pytest.mark.asyncio
async def test_veto_after_ack_restores_parent_without_deleting_version() -> None:
    repo = _FakeProfileVersionRepository()
    experiment = _valid_experiment(55.0, 45.0)
    research = _FakeResearch({experiment["experimentId"]: experiment})
    proposal = repo._add_proposal(
        "p1",
        status="awaiting_ack",
        experiment_id=experiment["experimentId"],
    )
    service = _service(repo, research)
    await service.acknowledge("p1")
    ack_version = repo.versions[-1]

    result = await service.veto("p1", actor="qa", reason="veto_prueba")

    assert proposal.status == "vetoed"
    assert repo.active_version_id == "pv-1"
    assert repo.versions[-1] == ack_version
    assert result["profileVersion"]["versionId"] == "pv-1"
    assert result["rollbackEvent"]["actor"] == "qa"
    assert result["rollbackEvent"]["reason"] == "veto_prueba"
    assert len(repo.rollbacks) == 1

    # También por ID de experimento, sin propuesta intermedia.
    direct = _FakeProfileVersionRepository()
    exp2 = _valid_experiment(55.0, 45.0)
    research2 = _FakeResearch({exp2["experimentId"]: exp2})
    service2 = _service(direct, research2)
    result2 = await service2.acknowledge(exp2["experimentId"])
    assert result2["experimentId"] == exp2["experimentId"]
    assert direct.active_version_id == "pv-2"
    vetoed = await service2.veto(
        exp2["experimentId"], actor="qa", reason="veto_experimento"
    )
    assert vetoed["status"] == "vetoed"
    assert direct.active_version_id == "pv-1"
    assert vetoed["rollbackEvent"]["fromVersionId"] == "pv-2"
    assert vetoed["rollbackEvent"]["toVersionId"] == "pv-1"


@pytest.mark.asyncio
async def test_veto_without_active_profile_fails_closed() -> None:
    repo = _FakeProfileVersionRepository()
    experiment = _valid_experiment(55.0, 45.0)
    research = _FakeResearch({experiment["experimentId"]: experiment})
    repo._add_proposal(
        "p1",
        status="awaiting_ack",
        experiment_id=experiment["experimentId"],
    )
    service = _service(repo, research)
    await service.acknowledge("p1")
    repo.active_version_id = None

    with pytest.raises(ValueError, match="No hay versión activa que restaurar"):
        await service.veto("p1", actor="qa", reason="veto_sin_perfil")

    with pytest.raises(ValueError, match="No hay una versión activa promovida"):
        await service.veto(
            experiment["experimentId"], actor="qa", reason="veto_sin_perfil"
        )

    assert repo.proposals["p1"].status == "acknowledged"


@pytest.mark.asyncio
async def test_ack_rejects_proposal_without_validated_experiment_and_tampered() -> None:
    repo = _FakeProfileVersionRepository()
    repo._add_proposal("p1", status="awaiting_ack", bull=55.0, bear=45.0)
    with pytest.raises(ValueError, match="experimento validado"):
        await _service(repo).acknowledge("p1")
    assert len(repo.versions) == 1

    bad = _valid_experiment(55.0, 45.0)
    bad["gates"] = {"sample": True, "multipleComparisons": False}
    research = _FakeResearch({bad["experimentId"]: bad})
    with pytest.raises(ValueError, match="Experimento no válido"):
        await _service(repo, research).acknowledge(bad["experimentId"])
    assert len(repo.versions) == 1
    assert repo.active_version_id == "pv-1"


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
    await service.veto("rejected", actor="qa", reason="veto_prueba")

    assert proposal.status == "vetoed"
    assert repo.active_version_id == "pv-1"
    assert len(repo.versions) == 1
    assert repo.versions[0].id == "pv-1"
