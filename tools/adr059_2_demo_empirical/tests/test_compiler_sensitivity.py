from __future__ import annotations

import json
import random
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from bolsa_analytics.analysis.compiler_sensitivity_v1 import (  # noqa: E402
    enumerate_registered_configs,
)
from bolsa_analytics.analysis.experimental_v1 import (  # noqa: E402
    BASELINE_CONFIG,
    experiment_config_hash,
)
from bolsa_analytics.indicators.compute import OhlcvBar  # noqa: E402
from tools.adr059_2_demo_empirical import compiler_sensitivity as tool  # noqa: E402


def _walk_bars(seed: int, count: int = 140) -> list[OhlcvBar]:
    rng = random.Random(seed)
    bars: list[OhlcvBar] = []
    day = date(2024, 1, 2)
    price = 100.0
    for index in range(count):
        while day.weekday() >= 5:
            day += timedelta(days=1)
        close = max(1.0, price + rng.uniform(-1.2, 1.1))
        open_ = price
        high = max(open_, close) + rng.uniform(0.0, 0.8)
        low = min(open_, close) - rng.uniform(0.0, 0.8)
        bars.append(
            OhlcvBar(
                timestamp=f"{day.isoformat()}T00:00:00Z",
                open=open_,
                high=high,
                low=low,
                close=close,
                volume=1000 + index,
            )
        )
        price = close
        day += timedelta(days=1)
    return bars


def test_cycle_loader_restricts_to_development_and_never_builds_holdout_bars() -> None:
    context = tool.load_cycle_development(1)
    assert context["assets"] == ["CAT", "IWM", "KO"]
    assert context["development"] == {
        "startDate": "2020-10-07",
        "endDate": "2022-04-08",
    }
    assert context["holdoutBarsLoaded"] == 0
    for asset in context["assets"]:
        bars = context["bars"][asset]
        assert bars
        assert max(bar.timestamp[:10] for bar in bars) <= context["development"]["endDate"]
        assert min(bar.timestamp[:10] for bar in bars) >= context["development"]["startDate"]
        assert context["barsLoaded"][asset] + context["rowsAfterDevelopmentCutoff"][asset] == (
            context["rowsInFile"][asset]
        )
        assert context["rowsAfterDevelopmentCutoff"][asset] > 0
        assert len(context["manifestHashes"][asset]) == 64


def test_development_windows_count_and_bounds_match_the_frozen_protocol() -> None:
    context = tool.load_cycle_development(1)
    total = 0
    for asset in context["assets"]:
        windows = tool.development_windows(
            context["bars"][asset],
            start_date=context["development"]["startDate"],
            end_date=context["development"]["endDate"],
        )
        assert len(windows) == 321
        total += len(windows)
        for bars_count, as_of, window in windows:
            assert bars_count == len(window)
            assert len(window) >= 60
            assert as_of == window[-1].timestamp[:10]
            assert context["development"]["startDate"] <= as_of <= context["development"]["endDate"]
            assert all(bar.timestamp[:10] <= as_of for bar in window)
    assert total == 963


def test_protocol_seal_verification_rejects_tampering(tmp_path: Path) -> None:
    protocol = tmp_path / tool.PROTOCOL_DOCUMENT
    seal = tmp_path / tool.PROTOCOL_SEAL
    protocol.write_text("protocolo v1\n", encoding="utf-8")
    digest = tool.sha256_file(protocol)
    seal.write_text(
        json.dumps({"protocolSha256": digest, "protocolCommit": "abc123"}),
        encoding="utf-8",
    )
    checked = tool.verify_protocol_seal(tmp_path)
    assert checked["protocolSha256"] == digest
    assert checked["protocolCommit"] == "abc123"
    protocol.write_text("protocolo alterado\n", encoding="utf-8")
    with pytest.raises(RuntimeError):
        tool.verify_protocol_seal(tmp_path)


def test_asset_worker_aggregates_traceable_configs_deterministically() -> None:
    bars = _walk_bars(0)[:120]
    registered = enumerate_registered_configs()
    baseline = next(item for item in registered if item["isBaseline"])
    threshold_hash = experiment_config_hash({**BASELINE_CONFIG, "thresholds": [65.0, 35.0]})
    threshold = next(item for item in registered if item["configHash"] == threshold_hash)
    configs = [
        {"configHash": baseline["configHash"], "config": baseline["config"]},
        {"configHash": threshold["configHash"], "config": threshold["config"]},
    ]
    last_date = bars[-1].timestamp[:10]
    payload = {
        "asset": "AAA",
        "bars": bars,
        "startDate": last_date,
        "endDate": last_date,
        "baselineConfigHash": baseline["configHash"],
        "configs": configs,
    }
    first = tool.evaluate_asset_configs(payload)
    second = tool.evaluate_asset_configs(payload)
    assert first == second
    assert first["windowsEvaluated"] == 1
    baseline_state = first["states"][baseline["configHash"]]
    threshold_state = first["states"][threshold["configHash"]]
    assert baseline_state["classificationCounts"]["identical"] == 1
    assert threshold_state["classificationCounts"]["effective_decision"] == 1
    assert threshold_state["decisionChanged"] == 1
    example = threshold_state["examples"]["effective_decision"]
    assert example["configHash"] == threshold["configHash"]
    assert example["asset"] == "AAA"


def test_tool_is_read_only_and_governance_flags_remain_blocked() -> None:
    flags = tool._isolation_flags()
    assert flags["readOnly"] is True
    assert flags["usedHoldout"] is False
    assert flags["holdoutBarsParsed"] is False
    assert flags["holdoutBarsLoaded"] == 0
    assert flags["networkUsed"] is False
    assert flags["writesLiveLedger"] is False
    assert flags["writesDatabase"] is False
    assert flags["mutatesCompiler"] is False
    assert flags["mutatesOperationalProfile"] is False
    assert flags["activationAllowed"] is False
    assert flags["improvementDemonstrated"] is False
    assert flags["profilesPromoted"] == 0
    assert flags["ackEmitted"] == 0
    assert tool.DEFAULT_OUTPUT.name == "compiler-sensitivity.json"
    assert tool.DEFAULT_OUTPUT.parent.name == "adr059-2-compiler-sensitivity-v2-2026-12-28"
