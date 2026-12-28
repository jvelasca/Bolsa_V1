from __future__ import annotations

import copy
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from bolsa_analytics.analysis.experiment_v1 import hypothesis_preregistration_hash  # noqa: E402
from bolsa_analytics.analysis.experimental_v1 import normalize_experiment_config  # noqa: E402
from tools.adr059_2_demo_empirical import proposal_policy  # noqa: E402


def _diagnosis() -> dict:
    return {
        "n": 500,
        "technical": {"closedOperable": 200, "hitRate": 0.80},
        "overlap": {"nonOverlappingEpisodes": 20},
        "byDirection": {"bullish": {}, "bearish": {}},
        "byRegime": {
            "range": {
                "technical": {"closedOperable": 40, "hitRate": 0.65},
                "overlap": {"nonOverlappingEpisodes": 8},
            },
            "trend_up": {
                "technical": {"closedOperable": 100, "hitRate": 0.86},
                "overlap": {"nonOverlappingEpisodes": 12},
            },
        },
        "byFamily": {
            "trend": {
                "alignedWithDirection": {
                    "technical": {"closedOperable": 100, "hitRate": 0.90},
                    "overlap": {"nonOverlappingEpisodes": 10},
                }
            },
            "momentum": {
                "alignedWithDirection": {
                    "technical": {"closedOperable": 80, "hitRate": 0.70},
                    "overlap": {"nonOverlappingEpisodes": 8},
                }
            },
            "structure": {
                "alignedWithDirection": {
                    "technical": {"closedOperable": 60, "hitRate": 0.80},
                    "overlap": {"nonOverlappingEpisodes": 7},
                }
            },
        },
    }


def _corpus_meta() -> dict:
    return {
        "corpusKind": "replay",
        "corpusId": "replay:test",
        "artifactHash": "test-corpus-hash",
        "construction": {"assets": ["A", "B"], "embargoBars": 20},
        "slices": {
            "development": {"startDate": "2020-01-01", "endDate": "2021-01-01"},
            "holdout": {
                "sealed": True,
                "startDate": "2021-02-01",
                "endDate": "2021-06-01",
                "sealHash": "test-seal",
            },
        },
    }


def test_policy_is_deterministic_and_uses_declared_catalog() -> None:
    diagnosis = _diagnosis()
    first = proposal_policy.build_hypotheses_for_cycle(
        diagnosis, _corpus_meta(), cycle=1
    )
    second = proposal_policy.build_hypotheses_for_cycle(
        copy.deepcopy(diagnosis), _corpus_meta(), cycle=1
    )
    assert first == second
    assert first["status"] == "hypotheses_generated"
    assert first["declaredCandidates"] == len(first["hypotheses"]) <= 3
    assert first["declaredByFamily"]

    changes = [h["proposedChange"] for h in first["hypotheses"]]
    assert any(item["familyWeights"] == {"trend": 1.25} for item in changes)
    assert any(item["familyWeights"] == {"momentum": 0.75} for item in changes)
    assert any(item["indicatorPeriods"] == {"rsi": 21} for item in changes)
    for hypothesis in first["hypotheses"]:
        assert hypothesis["hypothesisId"].startswith("hyp-")
        assert (
            hypothesis_preregistration_hash(hypothesis)
            == hypothesis["preregistrationHash"]
        )
        normalized = normalize_experiment_config(hypothesis["proposedChange"])
        assert normalized == hypothesis["proposedChange"]
        assert hypothesis["protocol"]["usedHoldoutForDesign"] is False
        assert hypothesis["protocol"]["preregisteredBeforeEvaluation"] is True
        assert hypothesis["protocol"]["multipleComparisons"]["method"] == "bonferroni"
        assert hypothesis["scope"]["assets"] == ["A", "B"]


def test_policy_carries_replication_candidates_first() -> None:
    carried = (
        {
            "candidateConfig": {"thresholds": [65.0, 35.0]},
            "hypothesisFamily": "thresholds",
            "sourceCycle": 1,
            "sourceHitRate": 0.91,
            "sourceClosedOperable": 120,
            "sourceEpisodes": 10,
        },
    )
    generated = proposal_policy.build_hypotheses_for_cycle(
        _diagnosis(), _corpus_meta(), cycle=2, carried=carried, max_candidates=3
    )
    assert generated["hypotheses"][0]["origin"] == "replication_cycle_1"
    assert generated["hypotheses"][0]["family"] == "thresholds"
    assert generated["hypotheses"][0]["proposedChange"]["thresholds"] == [65.0, 35.0]


def test_policy_returns_no_hypotheses_without_minimum_sample() -> None:
    diagnosis = _diagnosis()
    diagnosis["technical"]["closedOperable"] = 5
    generated = proposal_policy.build_hypotheses_for_cycle(
        diagnosis, _corpus_meta(), cycle=1
    )
    assert generated["status"] == "sin_hipotesis"
    assert generated["hypotheses"] == []
    assert generated["reasons"]
