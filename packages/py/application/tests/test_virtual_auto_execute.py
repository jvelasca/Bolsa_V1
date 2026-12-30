"""Execute AUTO virtual: Capa G cierra; Capa B exige libro persistido."""

from __future__ import annotations

from dataclasses import dataclass

from bolsa_application.virtual_auto_execute import (
    evaluate_layer_g,
    evaluate_protective_exit_execute,
    evaluate_virtual_auto_execute,
    is_protective_paper_auto_exit,
)
from bolsa_domain.operating_book import default_operating_book, normalize_operating_book


@dataclass
class _Acct:
    id: str
    type: str = "simulated"
    status: str = "active"
    is_default: bool = True


def _open_layer_g(monkeypatch) -> None:
    monkeypatch.setenv("PAPER_D_EXECUTE", "1")
    monkeypatch.setattr(
        "bolsa_application.virtual_auto_execute.paper_auto_activation_allowed",
        lambda: True,
    )


def test_legacy_without_book_requires_env(monkeypatch) -> None:
    monkeypatch.delenv("PAPER_D_EXECUTE", raising=False)
    d = evaluate_virtual_auto_execute(_Acct("acc-1"), {})
    assert d.allowed is False
    assert d.reason == "legacy_env_off"


def test_missing_book_denies_even_with_env(monkeypatch) -> None:
    _open_layer_g(monkeypatch)
    monkeypatch.delenv("PAPER_D_ACCOUNT_ID", raising=False)
    d = evaluate_virtual_auto_execute(_Acct("acc-1"), {})
    assert d.allowed is False
    assert d.reason == "book_not_persisted"


def test_missing_account_denies_even_with_env(monkeypatch) -> None:
    _open_layer_g(monkeypatch)
    d = evaluate_virtual_auto_execute(None, {"operatingBook": default_operating_book()})
    assert d.allowed is False
    assert d.reason == "account_missing"


def test_activation_closed_denies_with_env(monkeypatch) -> None:
    monkeypatch.setenv("PAPER_D_EXECUTE", "1")
    monkeypatch.setattr(
        "bolsa_application.virtual_auto_execute.paper_auto_activation_allowed",
        lambda: False,
    )
    book = normalize_operating_book({"mode": "auto", "autoArmed": True})
    d = evaluate_virtual_auto_execute(_Acct("acc-auto"), {"operatingBook": book})
    assert d.allowed is False
    assert d.reason == "activation_closed"


def test_semi_never_auto_executes(monkeypatch) -> None:
    _open_layer_g(monkeypatch)
    settings = {"operatingBook": default_operating_book()}
    d = evaluate_virtual_auto_execute(_Acct("acc-1"), settings)
    assert d.allowed is False
    assert d.reason == "account_not_auto"


def test_armed_auto_simulated_does_not_allow_without_env(monkeypatch) -> None:
    monkeypatch.delenv("PAPER_D_EXECUTE", raising=False)
    book = normalize_operating_book({"mode": "auto", "autoArmed": True})
    d = evaluate_virtual_auto_execute(_Acct("acc-auto"), {"operatingBook": book})
    assert d.allowed is False
    assert d.reason == "legacy_env_off"


def test_armed_auto_active_simulated_allows_with_env(monkeypatch) -> None:
    _open_layer_g(monkeypatch)
    book = normalize_operating_book({"mode": "auto", "autoArmed": True})
    d = evaluate_virtual_auto_execute(_Acct("acc-auto"), {"operatingBook": book})
    assert d.allowed is True
    assert d.reason == "virtual_auto"


def test_auto_blocked_when_not_active_account(monkeypatch) -> None:
    _open_layer_g(monkeypatch)
    book = normalize_operating_book({"mode": "auto", "autoArmed": True})
    d = evaluate_virtual_auto_execute(
        _Acct("acc-auto", is_default=False),
        {"operatingBook": book},
    )
    assert d.allowed is False
    assert d.reason == "not_active"


def test_auto_blocked_for_non_simulated(monkeypatch) -> None:
    _open_layer_g(monkeypatch)
    book = normalize_operating_book({"mode": "auto", "autoArmed": True})
    d = evaluate_virtual_auto_execute(
        _Acct("acc-paper", type="paper"),
        {"operatingBook": book},
    )
    assert d.allowed is False
    assert d.reason == "not_simulated"


def test_kill_switch_blocks_virtual_auto(monkeypatch) -> None:
    _open_layer_g(monkeypatch)
    book = normalize_operating_book({"mode": "auto", "autoArmed": True})
    d = evaluate_virtual_auto_execute(
        _Acct("acc-auto"),
        {"operatingBook": book},
        kill_switch_on=True,
    )
    assert d.allowed is False
    assert d.reason == "kill_switch"


def test_kill_unverified_blocks_virtual_auto(monkeypatch) -> None:
    _open_layer_g(monkeypatch)
    book = normalize_operating_book({"mode": "auto", "autoArmed": True})
    d = evaluate_virtual_auto_execute(
        _Acct("acc-auto"),
        {"operatingBook": book},
        kill_switch_verified=False,
    )
    assert d.allowed is False
    assert d.reason == "kill_switch_unverified"


def test_protective_exit_allows_semi_when_layer_g_open(monkeypatch) -> None:
    _open_layer_g(monkeypatch)
    d = evaluate_protective_exit_execute(
        _Acct("acc-semi"),
        {"operatingBook": default_operating_book()},
    )
    assert d.allowed is True
    assert d.reason == "protective_exit"


def test_protective_exit_blocked_when_layer_g_closed(monkeypatch) -> None:
    monkeypatch.delenv("PAPER_D_EXECUTE", raising=False)
    d = evaluate_protective_exit_execute(_Acct("acc-semi"), None)
    assert d.allowed is False
    assert d.reason == "legacy_env_off"


def test_protective_reasons_s2() -> None:
    assert is_protective_paper_auto_exit(signal_kind="exit", exit_reason="STRUCTURAL_STOP")
    assert is_protective_paper_auto_exit(signal_kind="exit", event_kind="STOP")
    assert is_protective_paper_auto_exit(signal_kind="reduce", immediate_risk=True)
    assert not is_protective_paper_auto_exit(signal_kind="exit", exit_reason="TARGET_1")
    assert not is_protective_paper_auto_exit(signal_kind="exit", event_kind="T1")
    assert not is_protective_paper_auto_exit(signal_kind="exit", event_kind="TIME")
    assert not is_protective_paper_auto_exit(signal_kind="entry_long", exit_reason="STRUCTURAL_STOP")
    assert not is_protective_paper_auto_exit(signal_kind="exit")


def test_layer_g_env_off(monkeypatch) -> None:
    monkeypatch.delenv("PAPER_D_EXECUTE", raising=False)
    d = evaluate_layer_g()
    assert d.allowed is False
    assert d.reason == "legacy_env_off"
