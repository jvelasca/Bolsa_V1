"""Guarda global de aislamiento PostgreSQL para toda la batería de tests (F-01).

Pytest carga este ``conftest.py`` raíz para cualquier ruta de test (``packages/py/**`` y
``apps/api-python/tests``). Antes de que se ejecute cualquier fixture de BD se valida que
``DATABASE_URL`` no apunte a la base compartida de desarrollo. La lógica y sus reglas
viven en ``apps/api-python/tests/_pg_isolation.py``.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parent
_TESTS_DIR = _ROOT / "apps" / "api-python" / "tests"
if str(_TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(_TESTS_DIR))

# Carga el .env de la raíz sin pisar variables ya exportadas (misma convención que
# ``apps/api-python/tests/conftest.py``): así la guarda ve la URL efectiva en local.
_ENV_PATH = _ROOT / ".env"
if _ENV_PATH.exists():
    try:
        from dotenv import load_dotenv

        load_dotenv(_ENV_PATH, override=False)
    except ImportError:
        pass

from _pg_isolation import assert_isolated_test_database  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def _guard_pg_isolation() -> None:
    """Detiene la sesión antes de conectar si la base no está declarada como test."""
    assert_isolated_test_database()
