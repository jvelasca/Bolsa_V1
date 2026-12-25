"""Guardas offline globales de la cadena Alembic (sin PostgreSQL).

Invariantes P3:
- exactamente una head lineal (``ScriptDirectory.get_heads``);
- la head actual es ``086_analysis_profile_versions`` (y coincide con ``alembic_head()``);
- todo ``revision`` id cabe en ``alembic_version.version_num`` (``varchar(32)``).
"""

from __future__ import annotations

from alembic.script import ScriptDirectory

from bolsa_infrastructure.database.migrations import _alembic_config, alembic_head

_EXPECTED_HEAD = "086_analysis_profile_versions"
_VARCHAR32 = 32


def test_alembic_exactly_one_global_head() -> None:
    script = ScriptDirectory.from_config(_alembic_config())
    heads = script.get_heads()
    assert len(heads) == 1, heads
    assert heads[0] == _EXPECTED_HEAD
    assert heads[0] == alembic_head()


def test_every_alembic_revision_id_fits_varchar32() -> None:
    script = ScriptDirectory.from_config(_alembic_config())
    too_long = [
        rev.revision
        for rev in script.walk_revisions()
        if len(rev.revision) > _VARCHAR32
    ]
    assert too_long == [], too_long
