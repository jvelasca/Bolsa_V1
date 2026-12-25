"""Deriva el dictamen de generalización 2026-12-25 desde el replay existente.

Script de solo lectura sobre el artefacto histórico ``replay-bbva-san.json``
(2026-12-23). No consulta BD, no ejecuta backtests, no optimiza parámetros ni
modifica el replay. Escribe el dictamen reproducible en su propio directorio.

Uso:
    .\\.venv\\Scripts\\python.exe docs\\engineering\\evidence\\generalizacion-2026-12-25\\derive_generalization_evidence.py
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

OUT_DIR = Path(__file__).resolve().parent
SOURCE_PATH = OUT_DIR.parent / "ficha-analisis-v2-2026-12-23" / "replay-bbva-san.json"
OUT_PATH = OUT_DIR / "dictamen-generalizacion-2026-12-25.json"


def _asset_summary(symbol: str, payload: dict[str, Any]) -> dict[str, Any]:
    scorecard = payload.get("scorecard") or {}
    non_conclusive = scorecard.get("nonConclusive") or {}
    return {
        "symbol": payload.get("symbol", symbol),
        "instrumentId": payload.get("instrumentId"),
        "bars": payload.get("bars"),
        "hourlyBars": payload.get("hourlyBars"),
        "rawPublishedOperable": payload.get("publishedOperable"),
        "closeTargetCards": payload.get("closeTargetCards"),
        "meanRewardRiskR": payload.get("meanRewardRiskR"),
        "closedOperable": scorecard.get("closedOperable"),
        "inProgress": scorecard.get("inProgress"),
        "targetHit": scorecard.get("targetHit"),
        "thresholdHeld": scorecard.get("thresholdHeld"),
        "thresholdPierced": scorecard.get("thresholdPierced"),
        "invalidated": scorecard.get("invalidated"),
        "inconclusive": scorecard.get("inconclusive"),
        "hitRate": scorecard.get("hitRate"),
        "referenceExpectancyR": scorecard.get("referenceExpectancyR"),
        "nonConclusive": {
            "inconclusive": non_conclusive.get("inconclusive"),
            "neutral": non_conclusive.get("neutral"),
            "no_invalidation": non_conclusive.get("no_invalidation"),
            "no_target": non_conclusive.get("no_target"),
            "threshold_pierced": non_conclusive.get("threshold_pierced"),
        },
        "lastCard": payload.get("lastCard"),
    }


def derive(source: dict[str, Any]) -> dict[str, Any]:
    symbols = source.get("symbols") or {}
    assets = {symbol: _asset_summary(symbol, payload) for symbol, payload in symbols.items()}
    improvement = source.get("improvement") or {}
    baseline = improvement.get("baseline") or {}
    candidate = improvement.get("candidate") or {}
    candidate_equals_baseline = baseline == candidate and bool(baseline)

    expectancy_values = {
        symbol: data.get("referenceExpectancyR")
        for symbol, data in assets.items()
        if data.get("referenceExpectancyR") is not None
    }
    positive_expectancy_all = bool(expectancy_values) and all(
        value > 0 for value in expectancy_values.values()
    )
    assets_with_closed_operable = [
        symbol
        for symbol, data in assets.items()
        if (data.get("closedOperable") or 0) > 0
    ]
    hourly_available = any((data.get("hourlyBars") or 0) > 0 for data in assets.values())
    reasons = list(improvement.get("reasons") or [])

    criteria = {
        "outOfSampleTruthfulness": {
            "sourceSample": improvement.get("sample"),
            "oosPublishFrom": improvement.get("oosPublishFrom"),
            "baselineHitRate": baseline.get("hitRate"),
            "candidateHitRate": candidate.get("hitRate"),
            "improved": bool(baseline and candidate and candidate.get("hitRate") is not None and baseline.get("hitRate") is not None and candidate["hitRate"] > baseline["hitRate"]),
        },
        "referenceExpectancy": {
            "baselineExpectancyR": baseline.get("referenceExpectancyR"),
            "candidateExpectancyR": candidate.get("referenceExpectancyR"),
            "improved": bool(baseline and candidate and candidate.get("referenceExpectancyR") is not None and baseline.get("referenceExpectancyR") is not None and candidate["referenceExpectancyR"] > baseline["referenceExpectancyR"]),
            "perAssetExpectancyR": expectancy_values,
            "positiveInAllAssets": positive_expectancy_all,
        },
        "temporalRobustness": {
            "walkForward": improvement.get("walkForward"),
            "walkForwardRejected": any("walk-forward" in reason.lower() for reason in reasons),
            "oosWindowDeclared": improvement.get("oosPublishFrom") is not None,
            "twoSegmentMetricsPresent": False,
            "hourlyBarsAvailable": hourly_available,
        },
        "crossAssetGeneralization": {
            "instrumentCount": improvement.get("instrumentCount"),
            "assetsWithClosedOperable": sorted(assets_with_closed_operable),
            "candidateEqualsBaseline": candidate_equals_baseline,
            "robustnessRejected": any("robustez" in reason.lower() or "otro valor" in reason.lower() for reason in reasons),
            "generalizesAcrossAssets": bool(
                len(assets_with_closed_operable) >= 2
                and positive_expectancy_all
                and not candidate_equals_baseline
            ),
        },
        "overfittingAbsence": {
            "newHypothesesOpened": False,
            "gateAdr0592Open": False,
            "liveClosedOperable": 0,
            "optimizationAccepted": improvement.get("status") not in {"rejected_by_gate"},
            "integratesAutomatically": bool(improvement.get("integratesAutomatically")),
        },
    }

    return {
        "generatedAt": "2026-12-25",
        "source": str(SOURCE_PATH.relative_to(OUT_DIR.parent.parent.parent.parent)).replace("\\", "/"),
        "sourceGeneratedAt": source.get("generatedAt"),
        "engineVersion": source.get("engineVersion"),
        "scope": "evidencia histórica existente; sin nueva muestra cerrada viva",
        "assets": assets,
        "improvement": {
            "status": improvement.get("status"),
            "sample": improvement.get("sample"),
            "oosPublishFrom": improvement.get("oosPublishFrom"),
            "baseline": baseline,
            "candidate": candidate,
            "candidateThresholds": improvement.get("candidateThresholds"),
            "reasons": reasons,
            "integratesAutomatically": improvement.get("integratesAutomatically"),
            "promotableToGlobal": improvement.get("promotableToGlobal"),
            "instrumentCount": improvement.get("instrumentCount"),
            "walkForward": improvement.get("walkForward"),
        },
        "criteria": criteria,
        "observations": [
            "La tasa de OBJETIVO ALCANZADO mide veracidad técnica, no rentabilidad.",
            "BBVA y SAN tienen muestra diaria suficiente (500 barras), pero SAN presenta expectancy de referencia negativa (-0.0229 R) pese a hit rate 85.83%.",
            "El candidato 55/45 reproduce exactamente las métricas fuera de muestra del baseline 60/40: no hay mejora estricta.",
            "No hay métricas separadas de dos tramos walk-forward en el artefacto; el gate ya lo declaró no sostenido.",
            "No existen barras 1h en el replay (hourlyBars=0 en ambos valores).",
            "La muestra viva del 2026-12-25 tiene 0 fichas cerradas operables: no hay evidencia longitudinal nueva.",
            "Solo hay 2 activos en el replay; no se ha reservado un activo no usado para diseñar hipótesis.",
        ],
        "dictamen": "NO DEMOSTRADA",
        "dictamenLabel": "MEJORA NO DEMOSTRADA",
        "dictamenReasons": [
            "Veracidad fuera de muestra: candidato igual al baseline (0.9231 vs 0.9231), sin mejora.",
            "Expectancy de referencia: candidato igual al baseline (0.0610 R vs 0.0610 R); SAN es negativa (-0.0229 R).",
            "Robustez temporal: walk-forward no sostiene la mejora en dos tramos.",
            "Generalización entre activos: no se sostiene en otro valor y solo hay 2 activos en la fuente.",
            "Ausencia de sobreajuste: no hay hipótesis nuevas (ADR-059.2 cerrada) ni muestra cerrada viva (closedOperable=0).",
        ],
        "invariants": {
            "readOnly": True,
            "activationAllowed": False,
            "autoPaperLive": "OFF",
            "adr058MeasurementReopened": False,
            "analysisPackV2Modified": False,
            "ordersSent": False,
        },
    }


def main() -> None:
    source = json.loads(SOURCE_PATH.read_text(encoding="utf-8"))
    result = derive(source)
    OUT_PATH.write_text(
        json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                "dictamen": result["dictamen"],
                "dictamenLabel": result["dictamenLabel"],
                "assets": result["assets"],
                "criteria": result["criteria"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
