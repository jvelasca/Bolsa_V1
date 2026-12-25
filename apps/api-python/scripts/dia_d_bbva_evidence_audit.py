"""Verificador offline del paquete de evidencia DÍA-D de BBVA.

Solo usa la biblioteca estándar: no abre base de datos, no llama a la API,
no ejecuta el motor de simulación ni modifica ningún fichero. Recalcula los
hechos auditables desde los JSON/PNG crudos y comprueba el manifiesto SHA-256.

Uso típico (desde la raíz del repositorio o tras descargar el paquete):

    python apps/api-python/scripts/dia_d_bbva_evidence_audit.py
    python dia_d_bbva_evidence_audit.py --evidence-dir ./bbva-evidence

Código de salida: 0 si todos los checks pasan; 2 si falla alguno.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

TICKER = "BBVA"
INSTRUMENT_ID = "cmvqgdwcw0001xn4gctx3pvn0"
WINDOW = {"t0": "2021-12-21", "t1": "2026-12-21"}
SESSIONS = 1279
BUY_HOLD_RETURN_PCT = 320.584769
LEGACY_SMOKE_RUN_ID = "fcdf7e0d9964441496027d81d"
LAST_MATRIX_RUN_ID = "952f4c76be0343c086f1bb67c"
POLICY_ACTIVE_DIGEST = (
    "870b5619e4e39b5cbd6be0144815db9d92f6ba29de3b36f80367d52d121c79bd"
)
POLICY_SAVED_DIGEST = (
    "7b5066452daa40f0cea8afe979d3cc4060eaba031538ff68256346d04665b3c3"
)

DEFAULT_EVIDENCE_DIR = (
    Path(__file__).resolve().parents[3]
    / "docs"
    / "engineering"
    / "evidence"
    / "dia-d-estudio-2026-12-19"
)
DEFAULT_MANIFEST_NAME = "bbva-evidence-manifest.json"
VALIDATION_FILE = "bbva-validacion-dia-d-2026-12-21.md"
SNAPSHOT_FILE = "bbva-policy-snapshot-antes-despues.json"
SMOKE_FILE = "smoke-estudio-BBVA-2026-12-21.json"
UI_FILES = (
    "bbva-ui-aviso-politica-deshabilitada-2026-12-21.png",
    "bbva-ui-sim-A-estudio-concentrado-2026-12-21.png",
    "bbva-ui-sim-B-estudio-concentrado-2026-12-21.png",
)
REQUIRED_FILES = (
    "bbva-sim-A-estudio_20.json",
    "bbva-sim-A-estudio_concentrado.json",
    "bbva-sim-B-estudio_20.json",
    "bbva-sim-B-estudio_concentrado.json",
    SNAPSHOT_FILE,
    SMOKE_FILE,
    *UI_FILES,
    VALIDATION_FILE,
)

BINARY_SUFFIXES = frozenset(
    {".png", ".jpg", ".jpeg", ".gif", ".webp", ".pdf", ".zip", ".woff", ".woff2"}
)

PROFILE_KNOBS: dict[str, dict[str, Any]] = {
    "estudio_20": {
        "enabled": True,
        "buyNotionalMax": 20000.0,
        "maxPositionPct": 20.0,
        "maxSingleNamePct": 20.0,
        "riskBudgetPct": 10.0,
        "maxRiskPerTradePct": 2.0,
    },
    "estudio_concentrado": {
        "enabled": True,
        "buyNotionalMax": 100000.0,
        "maxPositionPct": 95.0,
        "maxSingleNamePct": 95.0,
        "riskBudgetPct": 10.0,
        "maxRiskPerTradePct": 10.0,
        "maxOpenPositions": 1,
        "targetPositions": 1,
        "minNamesTarget": 1,
        "maxSectorExposurePct": 95.0,
        "maxCorrelationClusterExposurePct": 95.0,
        "cashReserveMin": 0.0,
    },
}


@dataclass(frozen=True)
class MatrixCase:
    mode: str
    profile: str
    filename: str
    run_id: str
    fills: int
    buys: int
    sells: int
    closed_round_trips: int
    net_return_pct: float
    max_drawdown_pct: float
    turnover: float
    avg_exposure: float
    exposure_days: int
    objective_pct: float | None
    finalist_preset: str
    study_experiment: str


MATRIX_CASES = (
    MatrixCase(
        mode="A",
        profile="estudio_20",
        filename="bbva-sim-A-estudio_20.json",
        run_id="83213f484666475ab1b3fedd2",
        fills=20,
        buys=7,
        sells=13,
        closed_round_trips=13,
        net_return_pct=1.244108,
        max_drawdown_pct=1.050767,
        turnover=2.337099,
        avg_exposure=0.005301,
        exposure_days=59,
        objective_pct=None,
        finalist_preset="price_above_sma200",
        study_experiment="counterfactual",
    ),
    MatrixCase(
        mode="A",
        profile="estudio_concentrado",
        filename="bbva-sim-A-estudio_concentrado.json",
        run_id="9cd553ffdce14ccf8d56a3e53",
        fills=20,
        buys=7,
        sells=13,
        closed_round_trips=17,
        net_return_pct=6.834771,
        max_drawdown_pct=5.834504,
        turnover=12.911777,
        avg_exposure=0.029279,
        exposure_days=59,
        objective_pct=20.0,
        finalist_preset="price_above_sma200",
        study_experiment="counterfactual",
    ),
    MatrixCase(
        mode="B",
        profile="estudio_20",
        filename="bbva-sim-B-estudio_20.json",
        run_id="d4a4e028dd4a4f98970f0f6e2",
        fills=33,
        buys=14,
        sells=19,
        closed_round_trips=19,
        net_return_pct=4.253728,
        max_drawdown_pct=2.241078,
        turnover=5.171774,
        avg_exposure=0.010757,
        exposure_days=85,
        objective_pct=None,
        finalist_preset="bollinger_lower_bounce",
        study_experiment="walk_forward",
    ),
    MatrixCase(
        mode="B",
        profile="estudio_concentrado",
        filename="bbva-sim-B-estudio_concentrado.json",
        run_id="952f4c76be0343c086f1bb67c",
        fills=33,
        buys=14,
        sells=19,
        closed_round_trips=19,
        net_return_pct=22.535769,
        max_drawdown_pct=9.909182,
        turnover=25.16587,
        avg_exposure=0.05318,
        exposure_days=85,
        objective_pct=15.0,
        finalist_preset="bollinger_lower_bounce",
        study_experiment="walk_forward",
    ),
)


class Audit:
    """Recoge checks deterministas y fallos legibles."""

    def __init__(self) -> None:
        self.checks: list[dict[str, Any]] = []
        self.failures: list[str] = []

    def check(self, check_id: str, condition: object, detail: str = "") -> bool:
        ok = bool(condition)
        self.checks.append({"id": check_id, "ok": ok})
        if not ok:
            label = f"{check_id}: {detail}" if detail else check_id
            self.failures.append(label)
        return ok


def canonical_bytes(path: Path) -> bytes:
    """Bytes canónicos: LF para texto (como Git/GitHub); crudos para binarios."""
    raw = path.read_bytes()
    if path.suffix.lower() in BINARY_SUFFIXES:
        return raw
    return raw.replace(b"\r\n", b"\n")


def file_hash(path: Path) -> tuple[str, int]:
    data = canonical_bytes(path)
    return hashlib.sha256(data).hexdigest(), len(data)


def json_digest(value: Any) -> str:
    """Mismo digest canónico que usa el script que capturó el snapshot."""
    raw = json.dumps(value, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _basename_any(value: Any) -> str:
    """Nombre base de una ruta Windows o POSIX (el snapshot guarda rutas Windows)."""
    text = str(value or "").replace("\\", "/")
    return text.rsplit("/", 1)[-1]


def _close(actual: Any, expected: float, tol: float = 1e-5) -> bool:
    if isinstance(actual, bool) or not isinstance(actual, (int, float)):
        return False
    return abs(float(actual) - float(expected)) <= tol


def _same_scalar(actual: Any, expected: Any) -> bool:
    if isinstance(actual, bool) or isinstance(expected, bool):
        return isinstance(actual, bool) and isinstance(expected, bool) and actual == expected
    if isinstance(actual, (int, float)) and isinstance(expected, (int, float)):
        return abs(float(actual) - float(expected)) <= 1e-9
    return actual == expected


def _check_manifest(
    audit: Audit, evidence_dir: Path, manifest_path: Path
) -> dict[str, Any] | None:
    if not audit.check("manifest.exists", manifest_path.is_file(), str(manifest_path)):
        return None
    try:
        manifest = _read_json(manifest_path)
    except (OSError, ValueError) as exc:
        audit.check("manifest.parse", False, f"{type(exc).__name__}:{exc}")
        return None
    audit.check("manifest.parse", isinstance(manifest, dict), "raíz no es objeto")
    if not isinstance(manifest, dict):
        return None

    audit.check(
        "manifest.schema",
        manifest.get("schemaVersion") == "dia-d-evidence-manifest-v1",
        str(manifest.get("schemaVersion")),
    )
    audit.check("manifest.algorithm", manifest.get("algorithm") == "SHA-256")
    audit.check("manifest.ticker", manifest.get("ticker") == TICKER)
    audit.check("manifest.instrument", manifest.get("instrumentId") == INSTRUMENT_ID)
    audit.check("manifest.window", manifest.get("window") == {**WINDOW, "sessions": SESSIONS})
    files = manifest.get("files")
    if not audit.check("manifest.files", isinstance(files, list), "files no es lista"):
        return manifest
    audit.check("manifest.fileCount", manifest.get("fileCount") == len(files), str(len(files)))
    paths = [
        entry.get("path") if isinstance(entry, dict) else None
        for entry in files
        if isinstance(entry, dict)
    ]
    audit.check(
        "manifest.expectedFiles",
        len(paths) == len(REQUIRED_FILES) and set(paths) == set(REQUIRED_FILES),
        f"paths={sorted(str(p) for p in paths)}",
    )
    audit.check("manifest.noDuplicates", len(paths) == len(set(paths)), "entradas duplicadas")

    root = evidence_dir.resolve()
    for entry in files:
        if not isinstance(entry, dict):
            audit.check("manifest.entry.shape", False, "entrada no es objeto")
            continue
        rel = str(entry.get("path") or "")
        rel_path = Path(rel)
        safe = bool(rel) and not rel_path.is_absolute() and len(rel_path.parts) == 1
        if not audit.check(f"manifest.path[{rel}]", safe, rel):
            continue
        target = (evidence_dir / rel_path).resolve()
        audit.check(
            f"manifest.underRoot[{rel}]",
            target.parent == root,
            str(target),
        )
        if not audit.check(f"file.exists[{rel}]", target.is_file(), str(target)):
            continue
        try:
            digest, size = file_hash(target)
        except OSError as exc:
            audit.check(f"file.hash[{rel}]", False, f"{type(exc).__name__}:{exc}")
            continue
        audit.check(
            f"file.sha256[{rel}]",
            entry.get("sha256") == digest,
            f"manifest={entry.get('sha256')} actual={digest}",
        )
        audit.check(
            f"file.bytes[{rel}]",
            entry.get("bytes") == size,
            f"manifest={entry.get('bytes')} actual={size}",
        )

    digests = manifest.get("policyDigests")
    expected_digests = {
        "activePolicy": POLICY_ACTIVE_DIGEST,
        "savedPolicies": POLICY_SAVED_DIGEST,
    }
    audit.check("manifest.policyDigests", digests == expected_digests, str(digests))
    audit.check("manifest.policyCheck", manifest.get("policyCheck") is True)
    verdict = manifest.get("verdict")
    audit.check(
        "manifest.verdict",
        isinstance(verdict, dict)
        and verdict.get("internalMatrix") == "PASS provisional"
        and verdict.get("comparative") == "REFUTED"
        and verdict.get("reason") == "lags_buy_and_hold"
        and verdict.get("promotionAllowed") is False
        and verdict.get("activationAllowed") is False,
        str(verdict),
    )
    return manifest


def _check_request_payload(
    audit: Audit, prefix: str, case: MatrixCase, payload: dict[str, Any]
) -> None:
    audit.check(f"{prefix}.request.mode", payload.get("mode") == case.mode)
    audit.check(f"{prefix}.request.window", (payload.get("t0"), payload.get("t1")) == (WINDOW["t0"], WINDOW["t1"]))
    audit.check(f"{prefix}.request.symbol", payload.get("valueSymbol") == TICKER)
    audit.check(f"{prefix}.request.instrument", payload.get("valueInstrumentId") == INSTRUMENT_ID)
    audit.check(f"{prefix}.request.capital", _close(payload.get("initialCapital"), 100000.0, 1e-6))
    audit.check(f"{prefix}.request.maxDays", payload.get("maxTradingDays") == 1600)
    audit.check(f"{prefix}.request.slippage", _close(payload.get("slippageBps"), 5.0, 1e-9))
    audit.check(f"{prefix}.request.seed", payload.get("seed") == 0)
    audit.check(f"{prefix}.request.contrast", payload.get("computeContrast") is False)
    audit.check(
        f"{prefix}.request.sectorFallback",
        payload.get("allowSectorAsOfFallback") is False,
    )
    if case.mode == "B":
        audit.check(f"{prefix}.request.labPoolTopK", payload.get("labPoolTopK") == 5)
    policy = payload.get("policy")
    if not audit.check(f"{prefix}.request.policy", isinstance(policy, dict)):
        return
    audit.check(f"{prefix}.request.policyEnabled", policy.get("enabled") is True)
    for key, expected in PROFILE_KNOBS[case.profile].items():
        audit.check(
            f"{prefix}.request.knob[{key}]",
            _same_scalar(policy.get(key), expected),
            f"actual={policy.get(key)!r} expected={expected!r}",
        )


def _check_artifact(
    audit: Audit, evidence_dir: Path, case: MatrixCase
) -> tuple[dict[str, Any] | None, dict[str, Any]]:
    prefix = f"matrix.{case.mode}.{case.profile}"
    path = evidence_dir / case.filename
    facts: dict[str, Any] = {}
    if not audit.check(f"{prefix}.exists", path.is_file(), str(path)):
        return None, facts
    try:
        artifact = _read_json(path)
    except (OSError, ValueError) as exc:
        audit.check(f"{prefix}.parse", False, f"{type(exc).__name__}:{exc}")
        return None, facts
    if not audit.check(f"{prefix}.parse", isinstance(artifact, dict)):
        return None, facts

    audit.check(
        f"{prefix}.schema",
        artifact.get("schemaVersion") == "dia-d-estudio-smoke-api-v1",
        str(artifact.get("schemaVersion")),
    )
    payload = artifact.get("requestPayload") or {}
    run = artifact.get("run") or {}
    result = run.get("result") or {}
    metrics = result.get("metrics") or {}
    summary = artifact.get("summary") or {}

    audit.check(f"{prefix}.payload.type", isinstance(payload, dict))
    if isinstance(payload, dict):
        _check_request_payload(audit, prefix, case, payload)

    audit.check(f"{prefix}.run.id", run.get("id") == case.run_id, str(run.get("id")))
    audit.check(f"{prefix}.run.status", run.get("status") == "completed", str(run.get("status")))
    audit.check(f"{prefix}.run.error", run.get("error") in (None, ""))
    audit.check(f"{prefix}.result.present", isinstance(result, dict) and bool(result))
    audit.check(
        f"{prefix}.experiment",
        result.get("studyExperiment") == case.study_experiment,
        str(result.get("studyExperiment")),
    )
    audit.check(f"{prefix}.valueSymbol", result.get("valueSymbol") == TICKER)
    audit.check(f"{prefix}.truncated", result.get("truncated") is False)
    audit.check(f"{prefix}.declaredGaps", result.get("declaredGaps") == [])
    audit.check(f"{prefix}.requestedWindow", result.get("requestedWindow") == WINDOW)
    audit.check(
        f"{prefix}.effectiveWindow",
        result.get("effectiveWindow") == {**WINDOW, "sessions": SESSIONS},
        str(result.get("effectiveWindow")),
    )
    audit.check(f"{prefix}.usedTradingDays", result.get("usedTradingDays") == SESSIONS)
    audit.check(f"{prefix}.qualityGate", (result.get("qualityGate") or {}).get("passed") is True)
    audit.check(f"{prefix}.feedbackApplied", result.get("feedbackApplied") is True)
    audit.check(f"{prefix}.feedbackJournal", result.get("feedbackJournalRecorded") is True)

    policy_identity = result.get("policyIdentity") or {}
    knobs = policy_identity.get("knobs") if isinstance(policy_identity, dict) else None
    audit.check(f"{prefix}.policy.frozen", policy_identity.get("frozen") is True)
    audit.check(
        f"{prefix}.policy.source",
        policy_identity.get("source") == "policy_frozen_in_run",
        str(policy_identity.get("source")),
    )
    if audit.check(f"{prefix}.policy.knobs", isinstance(knobs, dict)):
        audit.check(f"{prefix}.policy.enabled", knobs.get("enabled") is True)
        for key, expected in PROFILE_KNOBS[case.profile].items():
            audit.check(
                f"{prefix}.policy.knob[{key}]",
                _same_scalar(knobs.get(key), expected),
                f"actual={knobs.get(key)!r} expected={expected!r}",
            )
        requested_policy = payload.get("policy") if isinstance(payload, dict) else None
        if isinstance(requested_policy, dict):
            mismatched = [
                key
                for key, value in requested_policy.items()
                if not _same_scalar(knobs.get(key), value)
            ]
            audit.check(
                f"{prefix}.policy.matchesPayload",
                not mismatched,
                f"claves={mismatched}",
            )

    strategy = result.get("strategyIdentity") or {}
    audit.check(
        f"{prefix}.strategy.mode",
        strategy.get("mode") == case.mode,
        str(strategy.get("mode")),
    )
    audit.check(f"{prefix}.strategy.symbol", strategy.get("symbol") == TICKER)
    expected_strategy_id = f"preset:{case.finalist_preset}"
    verdict = result.get("valueVerdict") or {}
    audit.check(
        f"{prefix}.strategy.definition",
        verdict.get("strategyDefinitionId") == expected_strategy_id,
        str(verdict.get("strategyDefinitionId")),
    )
    if case.mode == "A":
        audit.check(
            f"{prefix}.strategy.frozenFinalist",
            strategy.get("presetKey") == case.finalist_preset
            and strategy.get("selection") == "frozen_finalist_hoy"
            and strategy.get("source") == "finalist_hoy",
            f"{strategy.get('presetKey')}/{strategy.get('selection')}/{strategy.get('source')}",
        )
    else:
        audit.check(
            f"{prefix}.strategy.walkForward",
            strategy.get("source") == "study_funnel_pit"
            and strategy.get("selection") == "headless_funnel_as_of_d",
            f"{strategy.get('source')}/{strategy.get('selection')}",
        )

    curve = result.get("dailyCurve")
    if not audit.check(f"{prefix}.curve.list", isinstance(curve, list)):
        curve = []
    audit.check(f"{prefix}.curve.length", len(curve) == SESSIONS, str(len(curve)))
    rows = [row for row in curve if isinstance(row, dict)]
    audit.check(f"{prefix}.curve.rows", len(rows) == len(curve))
    days = [str(row.get("day") or "") for row in rows]
    audit.check(
        f"{prefix}.curve.window",
        bool(days) and days[0] == WINDOW["t0"] and days[-1] == WINDOW["t1"],
        f"{days[0] if days else None}..{days[-1] if days else None}",
    )
    audit.check(
        f"{prefix}.curve.days",
        len(days) == len(set(days)) and days == sorted(days),
        "días duplicados o fuera de orden",
    )

    raw_fills = [fill for row in rows for fill in (row.get("fills") or [])]
    fills = [fill for fill in raw_fills if isinstance(fill, dict)]
    audit.check(f"{prefix}.fills.shape", len(fills) == len(raw_fills))
    buys = [fill for fill in fills if fill.get("side") == "BUY"]
    sells = [fill for fill in fills if fill.get("side") == "SELL"]
    audit.check(f"{prefix}.fills.count", len(fills) == case.fills, str(len(fills)))
    audit.check(f"{prefix}.fills.buys", len(buys) == case.buys, str(len(buys)))
    audit.check(f"{prefix}.fills.sells", len(sells) == case.sells, str(len(sells)))
    audit.check(
        f"{prefix}.fills.sides",
        len(buys) + len(sells) == len(fills),
        "hay fills con side distinto de BUY/SELL",
    )
    audit.check(
        f"{prefix}.fills.status",
        all(fill.get("status") == "filled" for fill in fills),
        "hay fills no filled",
    )
    audit.check(
        f"{prefix}.fills.symbol",
        all(fill.get("symbol") == TICKER for fill in fills),
        "hay fills de otro símbolo",
    )

    closed = metrics.get("closedRoundTrips")
    if not audit.check(f"{prefix}.closed.list", isinstance(closed, list)):
        closed = []
    audit.check(
        f"{prefix}.closed.count",
        len(closed) == case.closed_round_trips,
        str(len(closed)),
    )
    audit.check(
        f"{prefix}.closed.shape",
        all(
            isinstance(item, dict)
            and item.get("symbol") == TICKER
            and isinstance(item.get("exitDay"), str)
            and isinstance(item.get("entryDay"), str)
            and str(item.get("entryDay")) <= str(item.get("exitDay"))
            for item in closed
        ),
        "round-trip mal formado",
    )
    audit.check(
        f"{prefix}.curve.finalBookEmpty",
        bool(rows) and rows[-1].get("positions") == {} and rows[-1].get("queuedFills") == [],
        "posición o cola abierta al final",
    )

    audit.check(f"{prefix}.metrics.net", _close(metrics.get("netReturnPct"), case.net_return_pct))
    audit.check(
        f"{prefix}.metrics.buyHold",
        _close(metrics.get("buyHoldReturnPct"), BUY_HOLD_RETURN_PCT),
    )
    net = metrics.get("netReturnPct")
    bh = metrics.get("buyHoldReturnPct")
    excess = metrics.get("excessVsBuyHoldPct")
    if isinstance(net, (int, float)) and isinstance(bh, (int, float)):
        audit.check(
            f"{prefix}.metrics.excess",
            _close(excess, float(net) - float(bh), 2e-5),
            f"excess={excess} net-bh={float(net) - float(bh)}",
        )
    audit.check(
        f"{prefix}.metrics.excessNegative",
        _close(excess, case.net_return_pct - BUY_HOLD_RETURN_PCT, 2e-5),
    )
    audit.check(
        f"{prefix}.metrics.drawdown",
        _close(metrics.get("maxDrawdownPct"), case.max_drawdown_pct),
    )
    audit.check(f"{prefix}.metrics.turnover", _close(metrics.get("turnover"), case.turnover))
    audit.check(
        f"{prefix}.metrics.avgExposure",
        _close(metrics.get("avgExposure"), case.avg_exposure),
    )
    audit.check(f"{prefix}.metrics.tradingDays", metrics.get("tradingDays") == SESSIONS)
    audit.check(
        f"{prefix}.metrics.returnBasis",
        metrics.get("returnBasis") == "net_reference_costs",
        str(metrics.get("returnBasis")),
    )
    audit.check(
        f"{prefix}.metrics.curveBasis",
        metrics.get("curveBasis") == "mark_to_market_virtual_book",
        str(metrics.get("curveBasis")),
    )
    cost_model = metrics.get("costModel") or {}
    audit.check(
        f"{prefix}.metrics.costModel",
        cost_model.get("model") == "REFERENCE_COSTS"
        and cost_model.get("commissions") is True
        and cost_model.get("tradingCost") is True
        and _close(cost_model.get("commissionBps"), 10.0, 1e-9)
        and _close(cost_model.get("spreadBps"), 2.0, 1e-9)
        and _close(cost_model.get("slippageBps"), 5.0, 1e-9),
        str(cost_model),
    )
    concentration = metrics.get("concentration") or {}
    audit.check(
        f"{prefix}.metrics.exposureDays",
        concentration.get("measuredDays") == case.exposure_days,
        str(concentration.get("measuredDays")),
    )

    audit.check(
        f"{prefix}.verdict.refuted",
        verdict.get("verdict") == "REFUTED"
        and verdict.get("reason") == "lags_buy_and_hold"
        and verdict.get("signal") == "dia_d_refuted"
        and verdict.get("source") == "server",
        f"{verdict.get('verdict')}/{verdict.get('reason')}/{verdict.get('signal')}/{verdict.get('source')}",
    )
    audit.check(
        f"{prefix}.verdict.counts",
        verdict.get("closedRoundTrips") == case.closed_round_trips
        and verdict.get("minClosedRoundTrips") == 2,
        f"closed={verdict.get('closedRoundTrips')} min={verdict.get('minClosedRoundTrips')}",
    )
    audit.check(
        f"{prefix}.verdict.net",
        _close(verdict.get("netReturnPct"), case.net_return_pct),
    )
    audit.check(
        f"{prefix}.verdict.excess",
        _close(verdict.get("excessVsBuyHoldPct"), case.net_return_pct - BUY_HOLD_RETURN_PCT, 2e-5),
    )
    if case.objective_pct is not None:
        met = case.net_return_pct >= case.objective_pct
        if case.mode == "A":
            audit.check(
                f"{prefix}.objective.notMet",
                case.net_return_pct < case.objective_pct,
                f"{case.net_return_pct} < {case.objective_pct}",
            )
        else:
            audit.check(
                f"{prefix}.objective.met",
                case.net_return_pct >= case.objective_pct,
                f"{case.net_return_pct} >= {case.objective_pct}",
            )
        facts["objectiveMet"] = met
    else:
        facts["objectiveMet"] = None
    audit.check(
        f"{prefix}.metrics.belowBuyHold",
        case.net_return_pct < BUY_HOLD_RETURN_PCT
        and isinstance(net, (int, float))
        and float(net) < float(bh),
    )

    audit.check(
        f"{prefix}.verification.ok",
        (artifact.get("verification") or {}).get("ok") is True
        and (artifact.get("verification") or {}).get("failures") == [],
        str(artifact.get("verification")),
    )
    audit.check(
        f"{prefix}.summary.consistency",
        summary.get("status") == "completed"
        and summary.get("error") is None
        and summary.get("studyExperiment") == case.study_experiment
        and summary.get("policyEnabled") is True
        and summary.get("policyFrozen") is True
        and _close(summary.get("buyNotionalMax"), PROFILE_KNOBS[case.profile]["buyNotionalMax"])
        and _close(summary.get("maxPositionPct"), PROFILE_KNOBS[case.profile]["maxPositionPct"])
        and summary.get("fills") == len(fills)
        and summary.get("buys") == len(buys)
        and summary.get("sells") == len(sells)
        and summary.get("closedRoundTrips") == len(closed)
        and summary.get("sessions") == SESSIONS
        and summary.get("truncated") is False
        and summary.get("declaredGaps") == []
        and summary.get("effectiveWindow") == {**WINDOW, "sessions": SESSIONS}
        and _close(summary.get("netReturnPct"), case.net_return_pct)
        and _close(summary.get("buyHoldReturnPct"), BUY_HOLD_RETURN_PCT)
        and _close(summary.get("excessVsBuyHoldPct"), case.net_return_pct - BUY_HOLD_RETURN_PCT, 2e-5)
        and _close(summary.get("maxDrawdownPct"), case.max_drawdown_pct)
        and _close(summary.get("turnover"), case.turnover)
        and _close(summary.get("avgExposure"), case.avg_exposure)
        and audit_verdict_summary(summary.get("valueVerdict"), case.closed_round_trips),
        "summary difiere del artefacto o de lo esperado",
    )
    facts.update(
        {
            "mode": case.mode,
            "policyProfile": case.profile,
            "runId": case.run_id,
            "fills": len(fills),
            "buys": len(buys),
            "sells": len(sells),
            "closedRoundTrips": len(closed),
            "netReturnPct": metrics.get("netReturnPct"),
            "buyHoldReturnPct": metrics.get("buyHoldReturnPct"),
            "verdict": verdict.get("verdict"),
            "reason": verdict.get("reason"),
        }
    )
    return artifact, facts


def audit_verdict_summary(value: Any, closed_round_trips: int) -> bool:
    if not isinstance(value, dict):
        return False
    return (
        value.get("verdict") == "REFUTED"
        and value.get("reason") == "lags_buy_and_hold"
        and value.get("closedRoundTrips") == closed_round_trips
    )


def _check_snapshot(
    audit: Audit,
    evidence_dir: Path,
    artifacts: dict[str, dict[str, Any]],
    matrix_facts: list[dict[str, Any]],
) -> None:
    path = evidence_dir / SNAPSHOT_FILE
    if not audit.check("snapshot.exists", path.is_file(), str(path)):
        return
    try:
        snapshot = _read_json(path)
    except (OSError, ValueError) as exc:
        audit.check("snapshot.parse", False, f"{type(exc).__name__}:{exc}")
        return
    if not audit.check("snapshot.parse", isinstance(snapshot, dict)):
        return

    audit.check(
        "snapshot.schema",
        snapshot.get("schemaVersion") == "dia-d-estudio-policy-snapshot-v1",
        str(snapshot.get("schemaVersion")),
    )
    audit.check("snapshot.ticker", snapshot.get("ticker") == TICKER)
    audit.check("snapshot.instrument", snapshot.get("instrumentId") == INSTRUMENT_ID)
    before = snapshot.get("before") or {}
    after = snapshot.get("after") or {}
    if not audit.check(
        "snapshot.sections",
        isinstance(before, dict) and isinstance(after, dict) and bool(before) and bool(after),
    ):
        return

    expected_policy_check = {
        "activePolicyUnchanged": True,
        "savedPoliciesUnchanged": True,
        "ok": True,
    }
    audit.check("snapshot.policyCheck", snapshot.get("policyCheck") == expected_policy_check)
    audit.check(
        "snapshot.capturedOrder",
        str(before.get("capturedAt") or "") <= str(after.get("capturedAt") or ""),
    )

    for side_name, side in (("before", before), ("after", after)):
        active = side.get("activePolicy") or {}
        saved = side.get("savedPolicies") or {}
        top = side.get("strategyTop") or {}
        feedback = side.get("valueFeedbackLatest") or {}
        body_active = active.get("body")
        body_saved = saved.get("body")
        digests = side.get("digests") or {}
        audit.check(f"snapshot.{side_name}.active.ok", active.get("ok") is True and active.get("statusCode") == 200)
        audit.check(f"snapshot.{side_name}.saved.ok", saved.get("ok") is True and saved.get("statusCode") == 200)
        audit.check(
            f"snapshot.{side_name}.digest.active",
            digests.get("activePolicy") == json_digest(body_active),
            f"{digests.get('activePolicy')} != {json_digest(body_active)}",
        )
        audit.check(
            f"snapshot.{side_name}.digest.saved",
            digests.get("savedPolicies") == json_digest(body_saved),
            f"{digests.get('savedPolicies')} != {json_digest(body_saved)}",
        )
        audit.check(
            f"snapshot.{side_name}.digest.equalsExpected",
            digests.get("activePolicy") == POLICY_ACTIVE_DIGEST
            and digests.get("savedPolicies") == POLICY_SAVED_DIGEST,
            str(digests),
        )
        audit.check(
            f"snapshot.{side_name}.active.disabled",
            isinstance(body_active, dict)
            and body_active.get("enabled") is False
            and body_active.get("isDefault") is True
            and body_active.get("version") == 1,
            str(body_active),
        )
        audit.check(
            f"snapshot.{side_name}.saved.count",
            isinstance(body_saved, list) and len(body_saved) == 1,
            str(type(body_saved).__name__),
        )
        audit.check(
            f"snapshot.{side_name}.strategyTop.dbFallback",
            top.get("ok") is True and top.get("source") == "db_fallback",
            f"ok={top.get('ok')} source={top.get('source')}",
        )
        top_data = ((top.get("body") or {}).get("data") or {}) if isinstance(top, dict) else {}
        slots = top_data.get("slots") or []
        expected_slots = [
            (1, "price_above_sma200", "preset:price_above_sma200"),
            (2, "ma_stack_bullish", "preset:ma_stack_bullish"),
            (3, "vwap_reclaim", "preset:vwap_reclaim"),
        ]
        actual_slots = [
            (slot.get("rank"), slot.get("presetKey"), slot.get("strategyDefinitionId"))
            for slot in slots
            if isinstance(slot, dict)
        ]
        audit.check(
            f"snapshot.{side_name}.strategyTop.slots",
            top_data.get("symbol") == TICKER
            and top_data.get("status") == "active"
            and top_data.get("version") == 18
            and actual_slots == expected_slots,
            f"version={top_data.get('version')} slots={actual_slots}",
        )
        feedback_data = ((feedback.get("body") or {}).get("data") or {}) if isinstance(feedback, dict) else {}
        audit.check(
            f"snapshot.{side_name}.feedback.activationAllowed",
            feedback.get("ok") is True and feedback_data.get("activationAllowed") is False,
            str(feedback_data.get("activationAllowed")),
        )

    audit.check(
        "snapshot.activeUnchangedBody",
        (before.get("activePolicy") or {}).get("body") == (after.get("activePolicy") or {}).get("body"),
    )
    audit.check(
        "snapshot.savedUnchangedBody",
        (before.get("savedPolicies") or {}).get("body") == (after.get("savedPolicies") or {}).get("body"),
    )
    audit.check(
        "snapshot.strategyTopUnchangedBody",
        (before.get("strategyTop") or {}).get("body") == (after.get("strategyTop") or {}).get("body"),
    )
    after_feedback = (((after.get("valueFeedbackLatest") or {}).get("body") or {}).get("data") or {})
    audit.check(
        "snapshot.after.feedbackRun",
        after_feedback.get("runId") == LAST_MATRIX_RUN_ID,
        str(after_feedback.get("runId")),
    )

    matrix = snapshot.get("matrix")
    if not audit.check("snapshot.matrix.list", isinstance(matrix, list)):
        return
    audit.check("snapshot.matrix.length", len(matrix) == len(MATRIX_CASES), str(len(matrix)))
    for case, entry, facts in zip(MATRIX_CASES, matrix, matrix_facts, strict=False):
        prefix = f"snapshot.matrix.{case.mode}.{case.profile}"
        if not isinstance(entry, dict):
            audit.check(f"{prefix}.shape", False, "entrada no es objeto")
            continue
        summary = entry.get("summary") or {}
        audit.check(f"{prefix}.runId", entry.get("runId") == case.run_id, str(entry.get("runId")))
        audit.check(f"{prefix}.mode", entry.get("mode") == case.mode)
        audit.check(f"{prefix}.profile", entry.get("policyProfile") == case.profile)
        audit.check(f"{prefix}.file", _basename_any(entry.get("out")) == case.filename)
        audit.check(
            f"{prefix}.verification",
            entry.get("verification") == {"ok": True, "failures": []},
            str(entry.get("verification")),
        )
        audit.check(
            f"{prefix}.summary",
            summary.get("status") == "completed"
            and summary.get("policyEnabled") is True
            and summary.get("policyFrozen") is True
            and _close(summary.get("buyNotionalMax"), PROFILE_KNOBS[case.profile]["buyNotionalMax"])
            and _close(summary.get("maxPositionPct"), PROFILE_KNOBS[case.profile]["maxPositionPct"])
            and summary.get("fills") == case.fills
            and summary.get("buys") == case.buys
            and summary.get("sells") == case.sells
            and summary.get("closedRoundTrips") == case.closed_round_trips
            and summary.get("sessions") == SESSIONS
            and summary.get("truncated") is False
            and summary.get("declaredGaps") == []
            and summary.get("effectiveWindow") == {**WINDOW, "sessions": SESSIONS}
            and _close(summary.get("netReturnPct"), case.net_return_pct)
            and _close(summary.get("buyHoldReturnPct"), BUY_HOLD_RETURN_PCT)
            and _close(summary.get("excessVsBuyHoldPct"), case.net_return_pct - BUY_HOLD_RETURN_PCT, 2e-5)
            and _close(summary.get("maxDrawdownPct"), case.max_drawdown_pct)
            and _close(summary.get("turnover"), case.turnover)
            and _close(summary.get("avgExposure"), case.avg_exposure)
            and audit_verdict_summary(summary.get("valueVerdict"), case.closed_round_trips),
            "summary del snapshot difiere del artefacto",
        )
        artifact = artifacts.get(case.run_id)
        if artifact is not None:
            run_summary = artifact.get("summary") or {}
            audit.check(
                f"{prefix}.matchesArtifact",
                summary == run_summary,
                "summary del snapshot distinto al del artefacto",
            )
        facts.setdefault("snapshotListed", True)

    audit.check("snapshot.failures", snapshot.get("failures") == [], str(snapshot.get("failures")))
    verification = snapshot.get("verification") or {}
    audit.check(
        "snapshot.verification",
        verification.get("ok") is True
        and verification.get("failures") == []
        and verification.get("policyCheck") == expected_policy_check,
        str(verification),
    )


def _check_legacy_smoke(audit: Audit, evidence_dir: Path) -> None:
    path = evidence_dir / SMOKE_FILE
    if not audit.check("smoke.exists", path.is_file(), str(path)):
        return
    try:
        smoke = _read_json(path)
    except (OSError, ValueError) as exc:
        audit.check("smoke.parse", False, f"{type(exc).__name__}:{exc}")
        return
    if not audit.check("smoke.parse", isinstance(smoke, dict)):
        return
    run = smoke.get("run") or {}
    result = run.get("result") or {}
    metrics = result.get("metrics") or {}
    policy_knobs = (result.get("policyIdentity") or {}).get("knobs") or {}
    audit.check(
        "smoke.legacyRunId",
        run.get("id") == LEGACY_SMOKE_RUN_ID and run.get("id") not in {c.run_id for c in MATRIX_CASES},
        str(run.get("id")),
    )
    audit.check("smoke.status", run.get("status") == "completed", str(run.get("status")))
    audit.check(
        "smoke.policy",
        policy_knobs.get("enabled") is True
        and _close(policy_knobs.get("buyNotionalMax"), 5000.0),
        f"enabled={policy_knobs.get('enabled')} buyNotionalMax={policy_knobs.get('buyNotionalMax')}",
    )
    audit.check("smoke.net", _close(metrics.get("netReturnPct"), 1.153804))
    audit.check("smoke.avgExposure", _close(metrics.get("avgExposure"), 0.002965))
    audit.check("smoke.turnover", _close(metrics.get("turnover"), 1.407243))
    audit.check("smoke.maxDrawdown", _close(metrics.get("maxDrawdownPct"), 0.594167))
    audit.check("smoke.belowObjective", _close(metrics.get("netReturnPct"), 1.153804) and 1.153804 < 20.0)


def _check_manifest_matrix(audit: Audit, manifest: dict[str, Any] | None, matrix_facts: list[dict[str, Any]]) -> None:
    if manifest is None:
        return
    entries = manifest.get("matrix")
    if not audit.check("manifest.matrix.list", isinstance(entries, list)):
        return
    audit.check("manifest.matrix.length", len(entries) == len(MATRIX_CASES), str(len(entries)))
    if not isinstance(entries, list):
        return
    for case, entry, facts in zip(MATRIX_CASES, entries, matrix_facts, strict=False):
        prefix = f"manifest.matrix.{case.mode}.{case.profile}"
        if not isinstance(entry, dict):
            audit.check(f"{prefix}.shape", False, "entrada no es objeto")
            continue
        audit.check(f"{prefix}.runId", entry.get("runId") == case.run_id, str(entry.get("runId")))
        audit.check(f"{prefix}.file", entry.get("file") == case.filename, str(entry.get("file")))
        audit.check(f"{prefix}.mode", entry.get("mode") == case.mode)
        audit.check(f"{prefix}.profile", entry.get("policyProfile") == case.profile)
        audit.check(f"{prefix}.fills", entry.get("fills") == case.fills)
        audit.check(f"{prefix}.buys", entry.get("buys") == case.buys)
        audit.check(f"{prefix}.sells", entry.get("sells") == case.sells)
        audit.check(
            f"{prefix}.closedRoundTrips",
            entry.get("closedRoundTrips") == case.closed_round_trips,
        )
        audit.check(f"{prefix}.net", _close(entry.get("netReturnPct"), case.net_return_pct))
        audit.check(
            f"{prefix}.buyHold",
            _close(entry.get("buyHoldReturnPct"), BUY_HOLD_RETURN_PCT),
        )
        audit.check(
            f"{prefix}.excess",
            _close(entry.get("excessVsBuyHoldPct"), case.net_return_pct - BUY_HOLD_RETURN_PCT, 2e-5),
        )
        audit.check(f"{prefix}.objectivePct", _same_scalar_optional(entry.get("objectivePct"), case.objective_pct))
        expected_met = facts.get("objectiveMet")
        audit.check(f"{prefix}.objectiveMet", entry.get("objectiveMet") is expected_met)


def _same_scalar_optional(actual: Any, expected: float | None) -> bool:
    if expected is None:
        return actual is None
    return _close(actual, expected)


def audit_evidence(evidence_dir: Path, manifest_path: Path | None = None) -> dict[str, Any]:
    evidence_dir = Path(evidence_dir)
    manifest_file = Path(manifest_path) if manifest_path is not None else evidence_dir / DEFAULT_MANIFEST_NAME
    audit = Audit()
    audit.check("evidence.dir", evidence_dir.is_dir(), str(evidence_dir))
    manifest = _check_manifest(audit, evidence_dir, manifest_file)

    artifacts: dict[str, dict[str, Any]] = {}
    matrix_facts: list[dict[str, Any]] = []
    for case in MATRIX_CASES:
        artifact, facts = _check_artifact(audit, evidence_dir, case)
        if artifact is not None:
            artifacts[case.run_id] = artifact
        matrix_facts.append(facts)

    _check_snapshot(audit, evidence_dir, artifacts, matrix_facts)
    _check_legacy_smoke(audit, evidence_dir)
    _check_manifest_matrix(audit, manifest, matrix_facts)

    ok = not audit.failures and bool(audit.checks)
    return {
        "schemaVersion": "dia-d-bbva-evidence-audit-v1",
        "ok": ok,
        "summary": {
            "checks": len(audit.checks),
            "passed": sum(1 for check in audit.checks if check["ok"]),
            "failed": len(audit.failures),
            "matrixCases": len(MATRIX_CASES),
        },
        "matrix": matrix_facts,
        "checks": audit.checks,
        "failures": audit.failures,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Verifica offline la evidencia cruda DÍA-D de BBVA y su manifiesto SHA-256."
    )
    parser.add_argument(
        "--evidence-dir",
        type=Path,
        default=DEFAULT_EVIDENCE_DIR,
        help="Directorio que contiene los artefactos BBVA y el manifiesto.",
    )
    parser.add_argument(
        "--manifest",
        type=Path,
        default=None,
        help="Ruta del manifiesto JSON (por defecto <evidence-dir>/bbva-evidence-manifest.json).",
    )
    args = parser.parse_args(argv)
    report = audit_evidence(args.evidence_dir, args.manifest)
    sys.stdout.write(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    return 0 if report["ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
