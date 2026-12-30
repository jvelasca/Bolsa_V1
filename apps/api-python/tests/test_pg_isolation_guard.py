"""Tests unitarios de la guarda fail-closed de aislamiento PostgreSQL (F-01)."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

_TESTS_DIR = Path(__file__).resolve().parent
if str(_TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(_TESTS_DIR))
from _pg_isolation import (  # noqa: E402
    ISOLATED_FLAG_ENV,
    DatabaseIsolationError,
    assert_isolated_test_database,
    database_name_from_url,
    is_ci_environment,
    is_isolated_test_database_name,
)

_DEV_URL = "postgresql://bolsa:bolsa_dev@localhost:5432/bolsa_v1?schema=public"


def test_rejects_shared_development_database() -> None:
    with pytest.raises(DatabaseIsolationError, match="bolsa_v1"):
        assert_isolated_test_database(env={}, database_url=_DEV_URL)


def test_rejects_local_shared_database_even_with_sqlalchemy_driver() -> None:
    url = "postgresql+psycopg://bolsa:bolsa_dev@localhost:5432/bolsa_v1"
    with pytest.raises(DatabaseIsolationError):
        assert_isolated_test_database(env={"CI": "false"}, database_url=url)


def test_rejects_unknown_non_test_database() -> None:
    with pytest.raises(DatabaseIsolationError, match="no aislada"):
        assert_isolated_test_database(
            env={},
            database_url="postgresql://bolsa:bolsa_dev@localhost:5432/produccion",
        )


@pytest.mark.parametrize(
    "name",
    ["bolsa_v1_test_abc123", "bolsa_v1_audit_a01", "bolsa_v1_iso_1"],
)
def test_accepts_declared_test_database_prefixes(name: str) -> None:
    url = f"postgresql://bolsa:bolsa_dev@localhost:5432/{name}"
    assert assert_isolated_test_database(env={}, database_url=url) == name


def test_accepts_explicit_isolated_flag() -> None:
    assert (
        assert_isolated_test_database(
            env={ISOLATED_FLAG_ENV: "1"}, database_url=_DEV_URL
        )
        == "bolsa_v1"
    )


@pytest.mark.parametrize("env", [{"CI": "true"}, {"GITHUB_ACTIONS": "true"}])
def test_accepts_ci_ephemeral_container(env: dict[str, str]) -> None:
    assert assert_isolated_test_database(env=env, database_url=_DEV_URL) == "bolsa_v1"
    assert is_ci_environment(env) is True


def test_accepts_offline_mode_without_database_url() -> None:
    assert assert_isolated_test_database(env={}, database_url="") is None
    assert assert_isolated_test_database(env={}, database_url=None) is None


def test_database_name_from_url_handles_query_and_driver() -> None:
    assert (
        database_name_from_url(
            "postgresql+psycopg://bolsa:bolsa_dev@localhost:5432/bolsa_v1_test_x?sslmode=disable"
        )
        == "bolsa_v1_test_x"
    )
    assert is_isolated_test_database_name("bolsa_v1_test_x") is True
