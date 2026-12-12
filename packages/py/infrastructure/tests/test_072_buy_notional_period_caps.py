"""072: guardas herméticas (cadena + límite ``varchar(32)``)."""

from __future__ import annotations

import importlib.util
from pathlib import Path

_PATH = (
    Path(__file__).resolve().parents[1]
    / "alembic"
    / "versions"
    / "072_buy_notional_period_caps.py"
)


def _load():
    spec = importlib.util.spec_from_file_location("migration_072", _PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_072_revision_fits_alembic_version_varchar32() -> None:
    migration = _load()
    assert migration.revision == "072_buy_notional_period_caps"
    assert len(migration.revision) <= 32


def test_072_hangs_from_071_feedback_state() -> None:
    migration = _load()
    assert migration.down_revision == "071_feedback_state"
    assert migration.branch_labels is None
    assert migration.depends_on is None
