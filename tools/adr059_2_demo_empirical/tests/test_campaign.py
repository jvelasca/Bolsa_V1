from __future__ import annotations

import csv
import hashlib
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools.adr059_2_demo_empirical import campaign, fetch_bars, sealing  # noqa: E402


def _exp(
    *,
    cycle: int,
    config_hash: str,
    config: dict,
    decision: str,
    status: str,
) -> dict:
    development = {
        "status": "ready_for_holdout" if decision == "CONFIRMADA" else "rejected_by_development_gate",
        "gates": {"sample": decision == "CONFIRMADA"},
        "reasons": [] if decision == "CONFIRMADA" else ["Motivo de prueba."],
        "candidateConfig": config,
        "candidateConfigHash": config_hash,
    }
    holdout = None
    if decision == "CONFIRMADA":
        holdout = {
            "status": "validated_awaiting_ack" if status == "validated_awaiting_ack" else "rejected_by_holdout_gate",
            "gates": {"holdout": decision == "CONFIRMADA"},
            "reasons": [],
            "candidate": {"hitRate": 0.9},
        }
    return {
        "experimentId": f"exp-{cycle}-{config_hash[:8]}",
        "hypothesisId": f"hyp-{cycle}-{config_hash[:8]}",
        "hypothesisFamily": "family_weights",
        "candidateConfig": config,
        "candidateConfigHash": config_hash,
        "decision": decision,
        "status": status,
        "ackEligible": status == "validated_awaiting_ack",
        "development": development,
        "holdout": holdout,
        "artifactHash": f"hash-{cycle}-{config_hash}",
    }


def _cycle_result(cycle: int, experiments: list[dict]) -> dict:
    return {
        "cycle": cycle,
        "cutoff": f"202{cycle}-09-30",
        "corpus": {
            "corpusId": f"replay:test-{cycle}",
            "artifactHash": f"corpus-{cycle}",
        },
        "preregistrationHash": f"prereg-{cycle}",
        "artifactHash": f"result-{cycle}",
        "holdout": {"openedFamilies": []},
        "experiments": experiments,
    }


def test_campaign_dictamen_requires_two_independent_confirmations() -> None:
    config_a = {"familyWeights": {"trend": 1.25}}
    config_b = {"thresholds": [65.0, 35.0]}
    config_c = {"packVersion": "analysis_pack_v3"}
    results = [
        _cycle_result(
            1,
            [
                _exp(
                    cycle=1,
                    config_hash="hash-a",
                    config=config_a,
                    decision="CONFIRMADA",
                    status="validated_awaiting_ack",
                ),
                _exp(
                    cycle=1,
                    config_hash="hash-b",
                    config=config_b,
                    decision="CONFIRMADA",
                    status="validated_awaiting_ack",
                ),
                _exp(
                    cycle=1,
                    config_hash="hash-c",
                    config=config_c,
                    decision="CONFIRMADA",
                    status="validated_awaiting_ack",
                ),
            ],
        ),
        _cycle_result(
            2,
            [
                _exp(
                    cycle=2,
                    config_hash="hash-a",
                    config=config_a,
                    decision="CONFIRMADA",
                    status="validated_awaiting_ack",
                ),
                _exp(
                    cycle=2,
                    config_hash="hash-c",
                    config=config_c,
                    decision="REFUTADA",
                    status="rejected_by_development_gate",
                ),
            ],
        ),
    ]
    first = campaign.build_campaign_dictamen(results, generated_at="t1")
    second = campaign.build_campaign_dictamen(results, generated_at="t2")
    assert first["artifactHash"] == second["artifactHash"]
    assert sealing.sealed_hash(first) == first["artifactHash"]
    verdicts = {item["candidateConfigHash"]: item["status"] for item in first["configVerdicts"]}
    assert verdicts["hash-a"] == "DEMOSTRADA_GENERALIZABLE"
    assert verdicts["hash-b"] == "PARCIAL_EN_UN_CICLO_NO_GENERALIZABLE"
    assert verdicts["hash-c"] == "NO_DEMOSTRADA"
    assert first["dictamen"]["verdict"] == "MEJORA_EMPIRICA_DEMOSTRADA_GENERALIZABLE"
    assert first["dictamen"]["improvementDemonstrated"] is True
    assert first["dictamen"]["profilesPromoted"] == 0
    assert first["dictamen"]["ackEmitted"] == 0
    assert first["dictamen"]["promotionPerformed"] is False
    assert first["dictamen"]["activationAllowed"] is False


def test_campaign_dictamen_reports_no_improvement_without_confirmations() -> None:
    results = [
        _cycle_result(1, []),
        _cycle_result(2, []),
        _cycle_result(3, []),
    ]
    payload = campaign.build_campaign_dictamen(results, generated_at="t")
    assert payload["dictamen"]["verdict"] == "MEJORA_EMPIRICA_NO_DEMOSTRADA"
    assert payload["dictamen"]["improvementDemonstrated"] is False
    assert payload["dictamen"]["activationAllowed"] is False


def test_protocol_seal_detects_tampering(tmp_path: Path) -> None:
    doc = tmp_path / "preregistro-protocolo.md"
    doc.write_text("protocolo v1\n", encoding="utf-8")
    seal_path = tmp_path / "protocolo-seal.json"
    sealing.write_json(
        seal_path,
        {
            "protocolSha256": sealing.sha256_file(doc),
            "protocolCommit": "abc123",
        },
    )
    assert campaign.load_protocol_seal(tmp_path)["protocolCommit"] == "abc123"
    doc.write_text("protocolo alterado\n", encoding="utf-8")
    with pytest.raises(RuntimeError):
        campaign.load_protocol_seal(tmp_path)


def test_select_common_rows_uses_last_common_sessions() -> None:
    rows_by_symbol = {
        "AAA": [
            {"date": "2024-01-01", "timestamp": "x", "open": 1.0, "high": 1.0, "low": 1.0, "close": 1.0, "volume": 1.0},
            {"date": "2024-01-02", "timestamp": "x", "open": 1.0, "high": 1.0, "low": 1.0, "close": 1.0, "volume": 1.0},
            {"date": "2024-01-03", "timestamp": "x", "open": 1.0, "high": 1.0, "low": 1.0, "close": 1.0, "volume": 1.0},
            {"date": "2024-01-04", "timestamp": "x", "open": 1.0, "high": 1.0, "low": 1.0, "close": 1.0, "volume": 1.0},
            {"date": "2024-01-05", "timestamp": "x", "open": 1.0, "high": 1.0, "low": 1.0, "close": 1.0, "volume": 1.0},
        ],
        "BBB": [
            {"date": "2024-01-01", "timestamp": "x", "open": 2.0, "high": 2.0, "low": 2.0, "close": 2.0, "volume": 2.0},
            {"date": "2024-01-03", "timestamp": "x", "open": 2.0, "high": 2.0, "low": 2.0, "close": 2.0, "volume": 2.0},
            {"date": "2024-01-04", "timestamp": "x", "open": 2.0, "high": 2.0, "low": 2.0, "close": 2.0, "volume": 2.0},
            {"date": "2024-01-05", "timestamp": "x", "open": 2.0, "high": 2.0, "low": 2.0, "close": 2.0, "volume": 2.0},
            {"date": "2024-01-06", "timestamp": "x", "open": 2.0, "high": 2.0, "low": 2.0, "close": 2.0, "volume": 2.0},
        ],
    }
    sessions, selected = fetch_bars.select_common_rows(
        rows_by_symbol, cutoff="2024-01-05", bars_per_asset=3
    )
    assert sessions == ["2024-01-03", "2024-01-04", "2024-01-05"]
    assert set(selected) == {"AAA", "BBB"}
    assert [row["date"] for row in selected["AAA"]] == sessions


def _business_days(end: date, count: int) -> list[date]:
    days: list[date] = []
    cursor = end
    while len(days) < count:
        if cursor.weekday() < 5:
            days.append(cursor)
        cursor -= timedelta(days=1)
    return sorted(days)


def _synthetic_cycle_evidence(tmp_path: Path) -> None:
    base = tmp_path / "evidence"
    base.mkdir(parents=True)
    protocol_doc = base / "preregistro-protocolo.md"
    protocol_doc.write_text("protocolo de prueba\n", encoding="utf-8")
    sealing.write_json(
        base / "protocolo-seal.json",
        {
            "protocolSha256": sealing.sha256_file(protocol_doc),
            "protocolCommit": "test-commit",
        },
    )
    cycle = 1
    corpus_dir = base / "corpus" / "ciclo-1"
    corpus_dir.mkdir(parents=True)
    sessions = _business_days(date(2022, 9, 30), 220)
    assets = []
    for offset, symbol in enumerate(("KO", "CAT", "IWM")):
        rows = []
        for index, session in enumerate(sessions):
            base_price = 100.0 + offset * 10.0 + 8.0 * __import__("math").sin(index / 9.0)
            close = base_price + 0.03 * index
            open_ = close - 0.5
            high = close + 1.0
            low = close - 1.0
            rows.append(
                {
                    "timestamp": f"{session.isoformat()}T00:00:00Z",
                    "open": f"{open_:.4f}",
                    "high": f"{high:.4f}",
                    "low": f"{low:.4f}",
                    "close": f"{close:.4f}",
                    "volume": "1000.0",
                }
            )
        csv_path = corpus_dir / f"{symbol}.csv"
        with csv_path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=fetch_bars.FIELDNAMES)
            writer.writeheader()
            writer.writerows(rows)
        assets.append(
            {
                "symbol": symbol,
                "file": f"{symbol}.csv",
                "bars": len(rows),
                "firstDate": sessions[0].isoformat(),
                "lastDate": sessions[-1].isoformat(),
                "sha256": hashlib.sha256(csv_path.read_bytes()).hexdigest(),
            }
        )
    sealing.write_json(
        corpus_dir / "manifest.json",
        {
            "cycle": cycle,
            "cutoff": "2022-09-30",
            "barsPerAsset": 220,
            "datasetVersion": "test",
            "source": "synthetic",
            "sourceUrlTemplate": "unused",
            "fetchedAt": "2026-12-28T00:00:00+00:00",
            "closedBeforeDate": "2026-12-28",
            "commonStartDate": sessions[0].isoformat(),
            "commonEndDate": sessions[-1].isoformat(),
            "sessions": len(sessions),
            "calendarHash": "test-calendar",
            "assets": assets,
        },
    )


def test_preregister_does_not_evaluate_and_detects_tampering(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _synthetic_cycle_evidence(tmp_path)
    base = tmp_path / "evidence"

    def _forbidden(*args: object, **kwargs: object) -> None:
        raise AssertionError("El prerregistro no debe evaluar desarrollo ni hold-out.")

    monkeypatch.setattr(campaign, "evaluate_development", _forbidden)
    monkeypatch.setattr(campaign, "evaluate_holdout", _forbidden)
    first = campaign.preregister_cycle(base, 1, generated_at="t1")
    second = campaign.preregister_cycle(base, 1, generated_at="t2")
    assert first["preregistrationHash"] == second["preregistrationHash"]
    assert first["preregistrationHash"] == sealing.sealed_hash(
        first, extra_excluded=("preregistrationHash",)
    )
    prereg_path = base / "ciclos" / "ciclo-1" / "preregistro.json"
    assert prereg_path.exists()
    assert not (base / "ciclos" / "ciclo-1" / "resultado.json").exists()
    assert "bars" not in first["corpus"]
    stored = sealing.read_json(prereg_path)
    stored["hypotheses"] = []
    sealing.write_json(prereg_path, stored)
    with pytest.raises(RuntimeError):
        campaign.evaluate_cycle(base, 1)
