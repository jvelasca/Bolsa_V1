"""071: guardas herméticas (cadena + límite ``varchar(32)``).

El id largo ``071_portfolio_auto_feedback_state`` (35) reventaba
``upgrade head`` con ``StringDataRightTruncation``; se acortó a
``071_feedback_state`` (18) en el sello ``2.11.203``.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

_PATH = (
    Path(__file__).resolve().parents[1]
    / "alembic"
    / "versions"
    / "071_portfolio_auto_feedback_state.py"
)


def _load():
    spec = importlib.util.spec_from_file_location("migration_071", _PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_071_revision_fits_alembic_version_varchar32() -> None:
    migration = _load()
    assert migration.revision == "071_feedback_state"
    assert len(migration.revision) <= 32


def test_071_hangs_from_070_portfolio_auto_feedback() -> None:
    migration = _load()
    assert migration.down_revision == "070_portfolio_auto_feedback"
    assert migration.branch_labels is None
    assert migration.depends_on is None


def test_071_is_linear_and_single_head() -> None:
    versions = _PATH.parent
    parents = []
    for path in versions.glob("*.py"):
        text = path.read_text(encoding="utf-8")
        for line in text.splitlines():
            stripped = line.strip()
            if stripped.startswith(
                'down_revision = "070_portfolio_auto_feedback"'
            ):
                parents.append(path.name)
    assert parents == ["071_portfolio_auto_feedback_state.py"]
