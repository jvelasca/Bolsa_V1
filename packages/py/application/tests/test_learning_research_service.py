"""Servicio de investigación ADR-059.2: hold-out de acceso único y dictamen."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest

from bolsa_analytics.analysis.experiment_v1 import (
    build_replay_corpus,
    experiment_artifact_hash,
    seal_holdout,
    validate_experiment_for_ack,
)
from bolsa_analytics.analysis.experimental_v1 import (
    BASELINE_CONFIG,
    experiment_config_hash,
)
from bolsa_analytics.indicators.compute import OhlcvBar
from bolsa_application import learning_research_service as service_module
from bolsa_application.learning_research_service import LearningResearchService


def _bars(count: int = 180, *, step: float = 0.3) -> list[OhlcvBar]:
    bars: list[OhlcvBar] = []
    day = date(2023, 1, 2)
    price = 100.0
    for index in range(count):
        while day.weekday() >= 5:
            day += timedelta(days=1)
        close = price + step * (1.0 + 0.02 * ((index % 5) - 2))
        bars.append(
            OhlcvBar(
                timestamp=f"{day.isoformat()}T00:00:00Z",
                open=price,
                high=close + 0.3,
                low=price - 0.2,
                close=close,
                volume=1000 + index,
            )
        )
        price = close
        day += timedelta(days=1)
    return bars


class _FakeResearchRepository:
    def __init__(self) -> None:
        self.corpora: dict[str, dict[str, Any]] = {}
        self.hypotheses: dict[str, dict[str, Any]] = {}
        self.hypothesis_status: dict[str, str] = {}
        self.experiments: dict[str, dict[str, Any]] = {}
        self.segments: list[dict[str, Any]] = []
        self.accesses: list[dict[str, Any]] = []
        self.allowed_families: set[tuple[str, str]] = set()
        self.acknowledged: list[tuple[str, str]] = []

    async def save_corpus(self, corpus: dict[str, Any]) -> None:
        self.corpora[str(corpus["corpusId"])] = dict(corpus)

    async def get_corpus(self, corpus_id: str) -> dict[str, Any] | None:
        return self.corpora.get(corpus_id)

    async def list_corpora(self) -> list[dict[str, Any]]:
        return [dict(item) for item in self.corpora.values()]

    async def save_hypothesis(
        self,
        corpus_id: str,
        hypothesis: dict[str, Any],
        *,
        status: str = "preregistered",
    ) -> None:
        self.hypotheses[str(hypothesis["hypothesisId"])] = dict(hypothesis)
        self.hypothesis_status[str(hypothesis["hypothesisId"])] = status

    async def get_hypothesis(self, hypothesis_id: str) -> dict[str, Any] | None:
        return self.hypotheses.get(hypothesis_id)

    async def update_hypothesis_status(self, hypothesis_id: str, status: str) -> None:
        self.hypothesis_status[hypothesis_id] = status

    async def list_hypotheses(
        self,
        *,
        corpus_id: str | None = None,
    ) -> list[dict[str, Any]]:
        items = []
        for hid, hypothesis in self.hypotheses.items():
            if corpus_id and (hypothesis.get("protocol") or {}).get("corpusId") != corpus_id:
                continue
            items.append(
                {**hypothesis, "status": self.hypothesis_status.get(hid, "preregistered")}
            )
        return items

    async def save_experiment(
        self,
        experiment: dict[str, Any],
        *,
        hypothesis_id: str,
        corpus_id: str,
    ) -> None:
        self.experiments[str(experiment["experimentId"])] = dict(experiment)

    async def get_experiment(self, experiment_id: str) -> dict[str, Any] | None:
        return self.experiments.get(experiment_id)

    async def list_experiments(
        self,
        *,
        hypothesis_id: str | None = None,
        corpus_id: str | None = None,
    ) -> list[dict[str, Any]]:
        return [
            dict(item)
            for item in self.experiments.values()
            if (hypothesis_id is None or item.get("hypothesisId") == hypothesis_id)
            and (corpus_id is None or item.get("corpusId") == corpus_id)
        ]

    async def list_segment_results(self, experiment_id: str) -> list[dict[str, Any]]:
        return [item for item in self.segments if item.get("experimentId") == experiment_id]

    async def request_holdout_access(
        self,
        *,
        corpus_id: str,
        holdout_seal_hash: str,
        hypothesis_id: str,
        hypothesis_family: str,
        experiment_id: str | None = None,
        explicit_authorization: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        key = (corpus_id, hypothesis_family)
        explicit = (explicit_authorization or "").strip()
        access_id = f"access-{len(self.accesses) + 1}"
        if key in self.allowed_families and not explicit:
            record = {
                "accessId": access_id,
                "corpusId": corpus_id,
                "holdoutSealHash": holdout_seal_hash,
                "hypothesisId": hypothesis_id,
                "hypothesisFamily": hypothesis_family,
                "allowed": False,
                "reason": "holdout_already_accessed_for_family",
                "explicitAuthorization": None,
                "requestedAt": datetime.now(UTC).isoformat(),
            }
            self.accesses.append(record)
            return {"allowed": False, **record}
        self.allowed_families.add(key)
        record = {
            "accessId": access_id,
            "corpusId": corpus_id,
            "holdoutSealHash": holdout_seal_hash,
            "hypothesisId": hypothesis_id,
            "hypothesisFamily": hypothesis_family,
            "allowed": True,
            "reason": "holdout_access_override" if explicit else "holdout_single_access_granted",
            "explicitAuthorization": explicit or None,
            "requestedAt": datetime.now(UTC).isoformat(),
        }
        self.accesses.append(record)
        return {**record, "heldOutPreviously": bool(explicit), "previousAccesses": 1 if explicit else 0}

    async def list_holdout_accesses(
        self,
        *,
        corpus_id: str | None = None,
    ) -> list[dict[str, Any]]:
        return [
            item
            for item in self.accesses
            if corpus_id is None or item.get("corpusId") == corpus_id
        ]

    async def mark_experiment_acknowledged(
        self,
        experiment_id: str,
        *,
        profile_version_id: str,
    ) -> None:
        self.acknowledged.append((experiment_id, profile_version_id))


@pytest.fixture()
def corpus() -> dict[str, Any]:
    return build_replay_corpus(
        {
            "AAA": _bars(180, step=0.28),
            "BBB": _bars(180, step=0.36),
        },
        corpus_version="replay_corpus_v1",
        code_commit="deadbeef",
        calendar_hash="cal-fixture",
        baseline_profile=BASELINE_CONFIG,
        holdout_fraction=0.2,
        embargo_bars=20,
        walk_forward_folds=3,
    )


def _fake_development(corpus: dict[str, Any], hypothesis: dict[str, Any]) -> dict[str, Any]:
    config = hypothesis["proposedChange"]
    return {
        "experimentVersion": "adr059_2_experiment_v1",
        "stage": "development",
        "status": "ready_for_holdout",
        "corpusKind": "replay",
        "corpusId": corpus["corpusId"],
        "corpusArtifactHash": corpus["artifactHash"],
        "hypothesisId": hypothesis["hypothesisId"],
        "hypothesisFamily": hypothesis["family"],
        "preregistrationHash": hypothesis["preregistrationHash"],
        "protocolHash": "fake-protocol-hash",
        "baselineConfig": BASELINE_CONFIG,
        "candidateConfig": config,
        "baselineConfigHash": experiment_config_hash(BASELINE_CONFIG),
        "candidateConfigHash": experiment_config_hash(config),
        "baseline": {"closedOperable": 30, "hitRate": 0.5, "referenceExpectancyR": 0.1},
        "candidate": {"closedOperable": 30, "hitRate": 0.62, "referenceExpectancyR": 0.22},
        "commonCards": {"n": 30},
        "byAsset": {
            "baseline": {"AAA": {"closedOperable": 15}, "BBB": {"closedOperable": 15}},
            "candidate": {"AAA": {"closedOperable": 15}, "BBB": {"closedOperable": 15}},
        },
        "byRegime": {"baseline": {}, "candidate": {}},
        "byDirection": {"baseline": {}, "candidate": {}},
        "walkForward": {
            "folds": [{"fold": 1}, {"fold": 2}],
            "measuredFolds": 2,
            "strictImprovedFolds": 2,
            "requiredMeasuredFolds": 2,
            "purgeAndEmbargoApplied": True,
        },
        "multipleComparisons": {
            "method": "bonferroni",
            "alpha": 0.05,
            "declaredCandidates": 1,
            "adjustedAlpha": 0.05,
            "pValueHitRate": 0.01,
            "pValueExpectancy": 0.01,
            "significant": True,
        },
        "assetGate": {
            "evaluatedAssets": ["AAA", "BBB"],
            "improvedAssets": ["AAA", "BBB"],
            "requiredAssets": 2,
        },
        "gates": {"sample": True, "multipleComparisons": True},
        "reasons": [],
        "sampleInsufficient": False,
        "usedHoldout": False,
        "holdoutAccessed": False,
        "waitingForAck": False,
        "integratesAutomatically": False,
        "activationAllowed": False,
    }


def _fake_holdout(
    corpus: dict[str, Any],
    hypothesis: dict[str, Any],
    *,
    access_token: str,
    **_: Any,
) -> dict[str, Any]:
    seal = seal_holdout(corpus)
    assert access_token == seal["sealHash"]
    config = hypothesis["proposedChange"]
    return {
        "experimentVersion": "adr059_2_experiment_v1",
        "stage": "holdout",
        "status": "validated_awaiting_ack",
        "corpusKind": "replay",
        "corpusId": corpus["corpusId"],
        "corpusArtifactHash": corpus["artifactHash"],
        "hypothesisId": hypothesis["hypothesisId"],
        "preregistrationHash": hypothesis["preregistrationHash"],
        "baselineConfig": BASELINE_CONFIG,
        "candidateConfig": config,
        "holdout": {
            "startDate": seal["startDate"],
            "endDate": seal["endDate"],
            "sealHash": seal["sealHash"],
            "protocol": seal["protocol"],
            "singleAccess": True,
            "embargoBars": 20,
            "evaluatedOnce": True,
        },
        "baseline": {"closedOperable": 25, "hitRate": 0.5, "referenceExpectancyR": 0.1},
        "candidate": {"closedOperable": 25, "hitRate": 0.62, "referenceExpectancyR": 0.22},
        "commonCards": {"n": 25},
        "byAsset": {
            "baseline": {"AAA": {"closedOperable": 12}, "BBB": {"closedOperable": 13}},
            "candidate": {"AAA": {"closedOperable": 12}, "BBB": {"closedOperable": 13}},
        },
        "byRegime": {"baseline": {}, "candidate": {}},
        "byDirection": {"baseline": {}, "candidate": {}},
        "multipleComparisons": {
            "method": "bonferroni",
            "alpha": 0.05,
            "declaredCandidates": 1,
            "adjustedAlpha": 0.05,
            "pValueHitRate": 0.01,
            "pValueExpectancy": 0.01,
            "significant": True,
        },
        "assetGate": {
            "evaluatedAssets": ["AAA", "BBB"],
            "improvedAssets": ["AAA", "BBB"],
            "requiredAssets": 2,
        },
        "gates": {"multipleComparisons": True},
        "reasons": [],
        "sampleInsufficient": False,
        "usedHoldout": True,
        "holdoutAccessed": True,
        "integratesAutomatically": False,
        "activationAllowed": False,
    }


@pytest.mark.asyncio
async def test_single_access_holdout_and_validated_experiment(
    monkeypatch: pytest.MonkeyPatch,
    corpus: dict[str, Any],
) -> None:
    repo = _FakeResearchRepository()
    await repo.save_corpus(corpus)
    monkeypatch.setattr(
        service_module,
        "evaluate_development",
        lambda c, h, **kwargs: _fake_development(c, h),
    )
    monkeypatch.setattr(
        service_module,
        "evaluate_holdout",
        lambda c, h, **kwargs: _fake_holdout(c, h, **kwargs),
    )
    service = LearningResearchService(repo)
    diagnosis = {
        "n": 60,
        "technical": {"closedOperable": 35, "hitRate": 0.42},
        "overlap": {"nonOverlappingEpisodes": 9},
        "byFamily": {},
        "byRegime": {},
        "byDirection": {},
    }
    generated = await service.propose_hypotheses(
        corpus["corpusId"],
        diagnosis=diagnosis,
        max_candidates_per_family=1,
    )
    assert generated["status"] == "hypotheses_generated"
    first = generated["hypotheses"][0]
    same_family = [item for item in generated["hypotheses"] if item["family"] == first["family"]]
    assert len(same_family) == 1

    experiment = await service.run_experiment(first["hypothesisId"])
    assert experiment["status"] == "validated_awaiting_ack"
    assert experiment["decision"] == "CONFIRMADA"
    assert experiment["ackEligible"] is True
    assert experiment["holdoutAccessedOnce"] is True
    assert experiment["integratesAutomatically"] is False
    assert experiment["activationAllowed"] is False
    assert experiment["artifactHash"] == experiment_artifact_hash(experiment)
    check = validate_experiment_for_ack(
        experiment,
        expected_experiment_id=experiment["experimentId"],
    )
    assert check["valid"] is True, check["reasons"]
    assert repo.hypothesis_status[first["hypothesisId"]] == "validated_awaiting_ack"

    # Segunda apertura de la misma familia/corpus: bloqueada sin autorización expresa.
    second = await service.run_experiment(first["hypothesisId"])
    assert second["status"] == "rejected_by_holdout_gate"
    assert second["decision"] == "INCONCLUSA"
    assert any("Hold-out bloqueado" in reason for reason in second["reasons"])
    assert second["holdoutEvaluation"]["access"]["allowed"] is False
    assert second["ackEligible"] is False

    # Nueva autorización expresa permite una apertura adicional auditada.
    overridden = await service.run_experiment(
        first["hypothesisId"],
        explicit_holdout_authorization="aprobacion-expresa-2026-12",
    )
    assert overridden["status"] == "validated_awaiting_ack"
    assert overridden["holdoutEvaluation"]["holdout"]["override"] is True

    accesses = await service.list_holdout_accesses(corpus_id=corpus["corpusId"])
    assert [item["allowed"] for item in accesses["accesses"]] == [True, False, True]
    overview = await service.overview(corpus_id=corpus["corpusId"])
    assert overview["activationAllowed"] is False
    assert overview["liveSeparate"] is True
    assert overview["recentExperiments"]
    assert overview["recentExperiments"][0]["requiresHumanAck"] is True


@pytest.mark.asyncio
async def test_development_only_stage_does_not_open_holdout(
    monkeypatch: pytest.MonkeyPatch,
    corpus: dict[str, Any],
) -> None:
    repo = _FakeResearchRepository()
    await repo.save_corpus(corpus)
    monkeypatch.setattr(
        service_module,
        "evaluate_development",
        lambda c, h, **kwargs: _fake_development(c, h),
    )
    holdout_calls: list[Any] = []
    monkeypatch.setattr(
        service_module,
        "evaluate_holdout",
        lambda *args, **kwargs: holdout_calls.append((args, kwargs)),
    )
    service = LearningResearchService(repo)
    generated = await service.propose_hypotheses(
        corpus["corpusId"],
        diagnosis={
            "n": 60,
            "technical": {"closedOperable": 35, "hitRate": 0.42},
            "overlap": {"nonOverlappingEpisodes": 9},
            "byFamily": {},
            "byRegime": {},
            "byDirection": {},
        },
        max_candidates_per_family=1,
    )
    hypothesis = generated["hypotheses"][0]
    stage = await service.run_experiment(
        hypothesis["hypothesisId"],
        evaluate_holdout_after_development=False,
    )
    assert stage["status"] == "ready_for_holdout"
    assert stage["holdoutSkipped"] is True
    assert stage["experimentId"] is None
    assert holdout_calls == []
    assert repo.accesses == []
    assert repo.experiments == {}
