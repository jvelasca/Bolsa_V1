"""Configuración sellada de la campaña empírica ADR-059.2."""

from __future__ import annotations

from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
EVIDENCE_DIR = (
    REPO_ROOT / "docs/engineering/evidence/adr059-2-demo-empirica-2026-12-28"
)
PROTOCOL_DOC = EVIDENCE_DIR / "preregistro-protocolo.md"
PROTOCOL_SEAL = EVIDENCE_DIR / "protocolo-seal.json"

CAMPAIGN_ID = "adr059-2-demo-empirica-2026-12-28"
CAMPAIGN_VERSION = "adr059_2_demo_empirical_v1"
PROTOCOL_VERSION = "adr059_2_demo_empirical_protocol_v1"
POLICY_VERSION = "diagnosis_policy_v1"

BARS_PER_ASSET = 500
HOLDOUT_FRACTION = 0.2
EMBARGO_BARS = 20
WALK_FORWARD_FOLDS = 3
ALPHA = 0.05

SOURCE = "yahoo_finance_chart_api_public_ohlcv"
SOURCE_URL_TEMPLATE = (
    "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?range=10y&interval=1d"
)
DATASET_VERSION = "replay_bars_empirical_v1"

CYCLES: tuple[dict[str, Any], ...] = (
    {
        "cycle": 1,
        "cutoff": "2022-09-30",
        "assets": ("KO", "CAT", "IWM"),
        "label": "Ciclo 1 — corte 2022-09-30 (KO, CAT, IWM)",
        "directory": "ciclo-1",
    },
    {
        "cycle": 2,
        "cutoff": "2024-09-30",
        "assets": ("JPM", "XOM", "GOOGL"),
        "label": "Ciclo 2 — corte 2024-09-30 (JPM, XOM, GOOGL)",
        "directory": "ciclo-2",
    },
    {
        "cycle": 3,
        "cutoff": "2026-12-24",
        "assets": ("NVDA", "AMZN", "META"),
        "label": "Ciclo 3 — corte 2026-12-24 (NVDA, AMZN, META)",
        "directory": "ciclo-3",
    },
)

MAX_CANDIDATES_PER_CYCLE = 3
MIN_FAMILY_CLOSED = 30
MIN_FAMILY_EPISODES = 5
FAMILY_GAP = 0.03
UPWEIGHT = 1.25
DOWNWEIGHT = 0.75


def cycle_spec(cycle: int) -> dict[str, Any]:
    for item in CYCLES:
        if int(item["cycle"]) == int(cycle):
            return item
    raise ValueError(f"Ciclo desconocido: {cycle!r}")


def corpus_dir(cycle: int, *, evidence_dir: Path | None = None) -> Path:
    base = EVIDENCE_DIR if evidence_dir is None else Path(evidence_dir)
    return base / "corpus" / str(cycle_spec(cycle)["directory"])


def cycle_evidence_dir(cycle: int, *, evidence_dir: Path | None = None) -> Path:
    base = EVIDENCE_DIR if evidence_dir is None else Path(evidence_dir)
    return base / "ciclos" / str(cycle_spec(cycle)["directory"])
