"""Ciclo experimental ADR-059.2: corpus replay, hipótesis, walk-forward y hold-out."""

from __future__ import annotations

from copy import deepcopy
from datetime import date, timedelta
from typing import Any

import pytest

from bolsa_analytics.analysis.experiment_v1 import (
    EXPERIMENT_VERSION,
    MIN_CLOSED_OPERABLE,
    _core_reasons,
    _multiple_testing_block,
    adjusted_alpha,
    build_replay_corpus,
    build_replay_diagnosis,
    evaluate_development,
    evaluate_holdout,
    experiment_artifact_hash,
    generate_hypotheses,
    hypothesis_preregistration_hash,
    materialize_replay_feed,
    seal_holdout,
    two_proportion_p_value,
    validate_experiment_for_ack,
    welch_p_value,
)
from bolsa_analytics.analysis.experimental_v1 import (
    BASELINE_CONFIG,
    PARAMETER_REGISTRY,
    experiment_config_hash,
)
from bolsa_analytics.analysis.learning_feed_v1 import FEED_STATUSES
from bolsa_analytics.indicators.compute import OhlcvBar


def _bars(
    count: int = 280,
    *,
    start_price: float = 100.0,
    step: float = 0.3,
) -> list[OhlcvBar]:
    bars: list[OhlcvBar] = []
    day = date(2024, 1, 2)
    price = start_price
    for index in range(count):
        while day.weekday() >= 5:
            day += timedelta(days=1)
        drift = step * (1.0 + 0.05 * ((index % 7) - 3) / 3.0)
        close = price + drift
        bars.append(
            OhlcvBar(
                timestamp=f"{day.isoformat()}T00:00:00Z",
                open=price,
                high=close + 0.35,
                low=price - 0.25,
                close=close,
                volume=1000 + index,
            )
        )
        price = close
        day += timedelta(days=1)
    return bars


@pytest.fixture(scope="module")
def corpus() -> dict[str, Any]:
    return build_replay_corpus(
        {
            "AAA": _bars(280, step=0.28),
            "BBB": _bars(280, step=0.36, start_price=80.0),
        },
        corpus_version="replay_corpus_v1",
        code_commit="deadbeef",
        calendar_hash="calendar-fixture-2024",
        baseline_profile=BASELINE_CONFIG,
        holdout_fraction=0.2,
        embargo_bars=20,
        walk_forward_folds=3,
    )


@pytest.fixture(scope="module")
def diagnosis(corpus: dict[str, Any]) -> dict[str, Any]:
    return build_replay_diagnosis(corpus)


@pytest.fixture(scope="module")
def generated(corpus: dict[str, Any], diagnosis: dict[str, Any]) -> dict[str, Any]:
    return generate_hypotheses(diagnosis, corpus, max_candidates_per_family=2)


@pytest.fixture(scope="module")
def hypothesis(generated: dict[str, Any]) -> dict[str, Any]:
    assert generated["hypotheses"], generated
    return generated["hypotheses"][0]


@pytest.fixture(scope="module")
def development(corpus: dict[str, Any], hypothesis: dict[str, Any]) -> dict[str, Any]:
    return evaluate_development(corpus, hypothesis)


@pytest.fixture(scope="module")
def holdout(corpus: dict[str, Any], hypothesis: dict[str, Any]) -> dict[str, Any]:
    seal = seal_holdout(corpus)
    return evaluate_holdout(corpus, hypothesis, access_token=seal["sealHash"])


def test_corpus_is_versioned_reproducible_and_isolated(corpus: dict[str, Any]) -> None:
    assert corpus["corpusKind"] == "replay"
    assert corpus["corpusId"].startswith("replay:")
    assert corpus["artifactHash"]
    assert corpus["barsHash"]
    assert corpus["calendarHash"] == "calendar-fixture-2024"
    assert corpus["construction"]["ledgerIsolation"] == {
        "writesLiveLedger": False,
        "foreignKeysToLiveTables": False,
        "corpusKind": "replay",
    }
    slices = corpus["slices"]
    assert slices["holdout"]["sealed"] is True
    assert slices["holdout"]["singleAccess"] is True
    assert slices["holdout"]["embargoBars"] == 20
    assert slices["development"]["endDate"] < slices["holdout"]["startDate"]
    assert len(slices["walkForward"]) == 3
    assert all(fold["purgedBeforeStart"] for fold in slices["walkForward"])

    rebuilt = build_replay_corpus(
        {
            "BBB": _bars(280, step=0.36, start_price=80.0),
            "AAA": _bars(280, step=0.28),
        },
        corpus_version="replay_corpus_v1",
        code_commit="deadbeef",
        calendar_hash="calendar-fixture-2024",
        baseline_profile=BASELINE_CONFIG,
        holdout_fraction=0.2,
        embargo_bars=20,
        walk_forward_folds=3,
    )
    assert rebuilt["artifactHash"] == corpus["artifactHash"]
    assert rebuilt["corpusId"] == corpus["corpusId"]


def test_corpus_rejects_duplicate_bars_and_short_samples() -> None:
    bars = _bars(200)
    with pytest.raises(ValueError, match="duplicadas"):
        build_replay_corpus(
            {"AAA": [*bars, bars[-1]]},
            corpus_version="replay_corpus_v1",
            code_commit="x",
            calendar_hash="y",
        )
    with pytest.raises(ValueError, match="insuficiente"):
        build_replay_corpus(
            {"AAA": bars[:50]},
            corpus_version="replay_corpus_v1",
            code_commit="x",
            calendar_hash="y",
        )


def test_seal_holdout_requires_sealed_slice(corpus: dict[str, Any]) -> None:
    seal = seal_holdout(corpus)
    assert seal["sealed"] is True
    assert len(seal["sealHash"]) == 64
    tampered = deepcopy(corpus)
    tampered["slices"]["holdout"]["sealed"] = False
    with pytest.raises(ValueError, match="sellado"):
        seal_holdout(tampered)


def test_replay_feed_and_diagnosis_are_reproducible_and_separate(
    corpus: dict[str, Any], diagnosis: dict[str, Any]
) -> None:
    rows = materialize_replay_feed(corpus)
    assert rows
    assert all(row["corpusKind"] == "replay" for row in rows)
    assert all(row["status"] in FEED_STATUSES for row in rows)
    assert diagnosis["corpusKind"] == "replay"
    assert diagnosis["corpusId"] == corpus["corpusId"]
    assert diagnosis["feedCoverage"]["isolatedFromLiveLedger"] is True
    assert diagnosis["feedCoverage"]["feedRows"] == len(rows)
    assert diagnosis["n"] == len(rows)
    again = build_replay_diagnosis(corpus)
    assert again["artifactHash"] == diagnosis["artifactHash"]
    assert again == diagnosis


def test_hypothesis_engine_is_deterministic_and_preregisters_before_eval(
    corpus: dict[str, Any], diagnosis: dict[str, Any], generated: dict[str, Any]
) -> None:
    assert generated["status"] == "hypotheses_generated"
    assert generated["declaredCandidates"] == len(generated["hypotheses"])
    assert generated["declaredByFamily"]
    assert all(
        count <= 2 for count in generated["declaredByFamily"].values()
    )
    allowed_keys = set(BASELINE_CONFIG)
    for candidate in generated["hypotheses"]:
        assert candidate["hypothesisId"].startswith("hyp-")
        assert candidate["preregistrationHash"] == hypothesis_preregistration_hash(candidate)
        assert set(candidate["proposedChange"]) <= allowed_keys
        protocol = candidate["protocol"]
        assert protocol["corpusKind"] == "replay"
        assert protocol["corpusArtifactHash"] == corpus["artifactHash"]
        assert protocol["preregisteredBeforeEvaluation"] is True
        assert protocol["usedHoldoutForDesign"] is False
        assert protocol["holdoutSealed"] is True
        assert protocol["horizonBars"] == 20
        assert protocol["embargoBars"] == 20
        assert protocol["multipleComparisons"]["method"] == "bonferroni"
        assert (
            protocol["multipleComparisons"]["declaredCandidates"]
            == generated["declaredByFamily"][candidate["family"]]
        )
        assert candidate["falsificationCriterion"]

    repeated = generate_hypotheses(diagnosis, corpus, max_candidates_per_family=2)
    assert repeated == generated


def test_hypothesis_engine_reports_sin_hipotesis_on_insufficient_sample() -> None:
    result = generate_hypotheses(
        {
            "n": 3,
            "technical": {"closedOperable": 0},
            "overlap": {"nonOverlappingEpisodes": 0},
        },
        {"corpusKind": "replay"},
    )
    assert result["status"] == "sin_hipotesis"
    assert result["hypotheses"] == []
    assert any("Muestra insuficiente" in reason for reason in result["reasons"])


def test_registry_never_includes_frozen_contract_parameters() -> None:
    parameters = PARAMETER_REGISTRY["parameters"]
    assert set(parameters) == {
        "thresholds",
        "familyWeights",
        "indicatorPeriods",
        "packVersion",
    }
    assert "windowBars" not in parameters
    assert "targets" not in parameters


def test_tampered_hypothesis_is_rejected_before_evaluation(
    corpus: dict[str, Any], hypothesis: dict[str, Any]
) -> None:
    tampered = deepcopy(hypothesis)
    tampered["proposedChange"] = {**BASELINE_CONFIG, "thresholds": [70.0, 30.0]}
    with pytest.raises(ValueError, match="pre-registro"):
        evaluate_development(corpus, tampered)

    tampered_hash = deepcopy(hypothesis)
    tampered_hash["preregistrationHash"] = "0" * 64
    with pytest.raises(ValueError, match="pre-registro"):
        evaluate_holdout(corpus, tampered_hash, access_token="x")

    wrong_corpus = deepcopy(corpus)
    wrong_corpus["artifactHash"] = "1" * 64
    with pytest.raises(ValueError, match="no corresponde al corpus"):
        evaluate_development(wrong_corpus, hypothesis)


def test_development_never_touches_holdout_and_is_reproducible(
    corpus: dict[str, Any],
    hypothesis: dict[str, Any],
    development: dict[str, Any],
) -> None:
    assert development["usedHoldout"] is False
    assert development["holdoutAccessed"] is False
    assert development["integratesAutomatically"] is False
    assert development["activationAllowed"] is False
    assert development["waitingForAck"] is False
    assert development["corpusKind"] == "replay"
    assert development["candidateConfigHash"] == hypothesis["proposedChangeHash"]
    assert development["preregistrationHash"] == hypothesis["preregistrationHash"]
    assert development["artifactHash"] == experiment_artifact_hash(development)
    assert set(development["gates"]) >= {
        "sample",
        "technicalHitRate",
        "referenceExpectancy",
        "coverageNotWorse",
        "nonConclusiveNotWorse",
        "commonCards",
        "noExtremeEpisode",
        "assetsRobust",
        "foldRobust",
        "multipleComparisons",
    }
    assert development["walkForward"]["purgeAndEmbargoApplied"] is True
    assert len(development["walkForward"]["folds"]) == 3
    assert all(
        fold["purgedBeforeStart"] is True
        for fold in corpus["slices"]["walkForward"]
    )
    assert development["multipleComparisons"]["method"] == "bonferroni"
    assert development["status"] in {
        "ready_for_holdout",
        "rejected_by_development_gate",
    }
    if development["status"] != "ready_for_holdout":
        assert development["reasons"]

    again = evaluate_development(corpus, hypothesis)
    assert again["artifactHash"] == development["artifactHash"]
    assert again == development


def test_holdout_requires_valid_token_and_is_evaluated_once(
    corpus: dict[str, Any],
    hypothesis: dict[str, Any],
    holdout: dict[str, Any],
) -> None:
    seal = seal_holdout(corpus)
    with pytest.raises(ValueError, match="token de sello inválido"):
        evaluate_holdout(corpus, hypothesis, access_token="token-falso")
    with pytest.raises(ValueError, match="token de sello inválido"):
        evaluate_holdout(corpus, hypothesis, access_token="")

    assert holdout["stage"] == "holdout"
    assert holdout["usedHoldout"] is True
    assert holdout["holdoutAccessed"] is True
    assert holdout["holdout"]["evaluatedOnce"] is True
    assert holdout["holdout"]["sealHash"] == seal["sealHash"]
    assert holdout["holdout"]["singleAccess"] is True
    assert holdout["integratesAutomatically"] is False
    assert holdout["activationAllowed"] is False
    assert holdout["corpusKind"] == "replay"
    assert holdout["artifactHash"] == experiment_artifact_hash(holdout)
    assert holdout["status"] in {"validated_awaiting_ack", "rejected_by_holdout_gate"}


def test_multiple_testing_adjusts_alpha_and_reports_non_significance() -> None:
    assert adjusted_alpha(1) == pytest.approx(0.05)
    assert adjusted_alpha(4) == pytest.approx(0.0125)
    assert adjusted_alpha(1, alpha=0.1) == pytest.approx(0.1)
    assert two_proportion_p_value(10, 40, 10, 40) == pytest.approx(0.5)
    assert two_proportion_p_value(35, 40, 10, 40) < 0.05
    assert welch_p_value([1.0, 1.0, 1.0], [1.0, 1.0, 1.0]) == pytest.approx(0.5)
    assert welch_p_value([5.0, 5.1, 4.9], [1.0, 1.1, 0.9]) < 0.05

    base = [
        {"closedOperable": True, "targetHit": True, "referenceExpectancyR": 0.5, "cardId": f"c{i}", "publishIndex": i * 20}
        for i in range(20)
    ]
    cand = deepcopy(base)
    block = _multiple_testing_block(base, cand, declared_candidates=5)
    assert block["method"] == "bonferroni"
    assert block["declaredCandidates"] == 5
    assert block["adjustedAlpha"] == pytest.approx(0.01)
    assert block["significant"] is False


def test_anti_abstention_extreme_episode_and_no_improvement_are_rejected() -> None:
    base = {
        "closedOperable": 40,
        "hitRate": 0.5,
        "referenceExpectancyR": 0.2,
        "referenceExpectancyWithoutBestTradeR": 0.1,
        "coverage": {"operableRate": 0.8, "nonConclusiveRate": 0.2},
    }
    candidate = {
        "closedOperable": 40,
        "hitRate": 0.6,
        "referenceExpectancyR": 0.3,
        "referenceExpectancyWithoutBestTradeR": 0.05,
        "coverage": {"operableRate": 0.5, "nonConclusiveRate": 0.5},
    }
    reasons = _core_reasons(base, candidate)
    joined = " ".join(reasons)
    assert "abstención artificial" in joined
    assert "no concluyentes" in joined
    assert "episodio extremo" in joined

    equal = _core_reasons(base, deepcopy(base))
    assert any("no mejora" in reason for reason in equal)


def test_validate_experiment_for_ack_requires_validated_experiment() -> None:
    valid = _craft_valid_experiment()
    check = validate_experiment_for_ack(valid, expected_experiment_id=valid["experimentId"])
    assert check["valid"] is True, check["reasons"]
    assert check["experimentArtifactHash"] == valid["artifactHash"]

    assert validate_experiment_for_ack(None)["valid"] is False
    for mutate, needle in (
        (lambda item: item.update(status="rejected_by_holdout_gate"), "validated_awaiting_ack"),
        (lambda item: item.update(decision="REFUTADA"), "CONFIRMADA"),
        (lambda item: item.update(activationAllowed=True), "activar"),
        (lambda item: item.update(gates={"sample": True, "multipleComparisons": False}), "Puertas"),
        (lambda item: item.update(reasons=["rechazo"]), "motivos"),
        (lambda item: item.update(corpusKind="live"), "replay"),
        (lambda item: item["candidateConfig"].update({"thresholds": [55.0, 45.0]}), "hash"),
    ):
        broken = deepcopy(valid)
        mutate(broken)
        result = validate_experiment_for_ack(broken)
        assert result["valid"] is False
        assert any(needle.lower() in reason.lower() for reason in result["reasons"]), result

    tampered_hash = deepcopy(valid)
    tampered_hash["artifactHash"] = "0" * 64
    assert validate_experiment_for_ack(tampered_hash)["valid"] is False


def _craft_valid_experiment() -> dict[str, Any]:
    candidate_config = {**BASELINE_CONFIG, "thresholds": [65.0, 35.0]}
    payload: dict[str, Any] = {
        "experimentVersion": EXPERIMENT_VERSION,
        "corpusKind": "replay",
        "hypothesisId": "hyp-0123456789abcdef",
        "preregistrationHash": "a" * 64,
        "protocolHash": "b" * 64,
        "baselineConfig": deepcopy(BASELINE_CONFIG),
        "candidateConfig": candidate_config,
        "baselineConfigHash": experiment_config_hash(BASELINE_CONFIG),
        "candidateConfigHash": experiment_config_hash(candidate_config),
        "development": {"status": "ready_for_holdout"},
        "holdoutEvaluation": {
            "status": "validated_awaiting_ack",
            "holdout": {"evaluatedOnce": True},
        },
        "status": "validated_awaiting_ack",
        "decision": "CONFIRMADA",
        "ackEligible": True,
        "holdoutAccessed": True,
        "holdoutAccessedOnce": True,
        "integratesAutomatically": False,
        "activationAllowed": False,
        "gates": {"sample": True, "multipleComparisons": True},
        "reasons": [],
    }
    payload["artifactHash"] = experiment_artifact_hash(payload)
    payload["experimentId"] = f"exp-{payload['artifactHash'][:16]}"
    return payload


def test_holdout_fraction_and_embargo_validation() -> None:
    bars = {"AAA": _bars(280), "BBB": _bars(280, step=0.33)}
    with pytest.raises(ValueError, match="holdout_fraction"):
        build_replay_corpus(
            bars,
            corpus_version="replay_corpus_v1",
            code_commit="x",
            calendar_hash="y",
            holdout_fraction=0.9,
        )
    with pytest.raises(ValueError, match="embargo"):
        build_replay_corpus(
            bars,
            corpus_version="replay_corpus_v1",
            code_commit="x",
            calendar_hash="y",
            embargo_bars=5,
        )
    with pytest.raises(ValueError, match="walk-forward"):
        build_replay_corpus(
            bars,
            corpus_version="replay_corpus_v1",
            code_commit="x",
            calendar_hash="y",
            walk_forward_folds=1,
        )
    assert MIN_CLOSED_OPERABLE == 20
