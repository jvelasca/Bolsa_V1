"""Seam tests: v2_90 post-artefacto → portfolio feedback (2b Track C).

No toca PostgreSQL: sólo flag/opt-out y fail-soft cuando el emit no está disponible.
"""

from __future__ import annotations

import argparse
import importlib.util
import pathlib
import sys
from typing import Any

import pytest

_SCRIPTS = pathlib.Path(__file__).resolve().parents[1] / "scripts"


def _load() -> Any:
    path = _SCRIPTS / "v2_90_dia_d_feedback.py"
    spec = importlib.util.spec_from_file_location(f"test_{path.stem}_seam", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def v290() -> Any:
    return _load()


def test_portfolio_feedback_enabled_default_and_opt_out(
    v290: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    args = argparse.Namespace(no_portfolio_feedback=False)
    monkeypatch.delenv("DIA_D_PORTFOLIO_FEEDBACK", raising=False)
    assert v290._portfolio_feedback_enabled(args) is True

    monkeypatch.setenv("DIA_D_PORTFOLIO_FEEDBACK", "0")
    assert v290._portfolio_feedback_enabled(args) is False

    monkeypatch.setenv("DIA_D_PORTFOLIO_FEEDBACK", "off")
    assert v290._portfolio_feedback_enabled(args) is False

    monkeypatch.delenv("DIA_D_PORTFOLIO_FEEDBACK", raising=False)
    assert v290._portfolio_feedback_enabled(
        argparse.Namespace(no_portfolio_feedback=True)
    ) is False


def test_maybe_emit_skips_without_account(v290: Any, capsys: pytest.CaptureFixture[str]) -> None:
    v290._maybe_emit_portfolio_feedback({"meta": {}}, enabled=True)
    out = capsys.readouterr()
    assert out.out == ""
    assert out.err == ""


def test_maybe_emit_fail_soft_on_db_error(
    v290: Any, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    async def _boom(_artifact: dict[str, Any]) -> dict[str, Any] | None:
        raise RuntimeError("db down")

    monkeypatch.setattr(v290, "_apply_portfolio_feedback_after_write", _boom)
    v290._maybe_emit_portfolio_feedback(
        {"meta": {"account": "acc-test"}},
        enabled=True,
    )
    err = capsys.readouterr().err
    assert "feedback cartera no emitido" in err
    assert "RuntimeError" in err
