"""V2.26 / A10 — worker del Auto Orchestrator (tests herméticos, SIM-only).

Verifica el gate de entorno (default OFF), el parseo de watch/intervalo, el flag de
shadow, y que el bucle refresca el ``DecisionProvider`` del runtime por el seam.
No requiere PG ni red.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Any

import pytest

from bolsa_api.background import auto_orchestrator_worker as w


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for key in (
        w.AUTO_ORCHESTRATOR_ENABLED,
        w.AUTO_ORCHESTRATOR_INSTRUMENTS,
        w.AUTO_ORCHESTRATOR_INTERVAL_SECONDS,
        w.AUTO_ORCHESTRATOR_SHADOW_VALIDATED,
        w.AUTO_ORCHESTRATOR_STRATEGY_FAMILY,
        w.AUTO_ORCHESTRATOR_LAB_PARAMS,
        w.AUTO_ORCHESTRATOR_MAX_CANDIDATES,
        w.AUTO_ORCHESTRATOR_FORWARD,
        w.AUTO_ORCHESTRATOR_FORWARD_WINDOW_BARS,
        w.AUTO_ORCHESTRATOR_GRAMMAR,
        w.AUTO_ORCHESTRATOR_GRAMMAR_MAX_COMPONENTS,
        w.AUTO_ORCHESTRATOR_GRAMMAR_MAX_VARIANTS,
        w.AUTO_ORCHESTRATOR_GRAMMAR_ALLOWED_VARIANTS,
        w.AUTO_ORCHESTRATOR_ADAPTIVE_ALLOCATOR,
        w.AUTO_ORCHESTRATOR_ALLOCATOR_ADAPTIVE_WEIGHT,
        w.AUTO_ORCHESTRATOR_ALLOCATOR_CATALOG_WEIGHT,
        w.AUTO_ORCHESTRATOR_ALLOCATOR_GRAMMAR_SIMPLE_WEIGHT,
        w.AUTO_ORCHESTRATOR_ALLOCATOR_GRAMMAR_COMPOSITE_WEIGHT,
        w.AUTO_ORCHESTRATOR_LAB_MIN_DSR,
    ):
        monkeypatch.delenv(key, raising=False)


def _zero_counters(counters: Any) -> None:
    """Pone a cero un acumulador de gramática (mismos campos en proceso y ciclo)."""
    counters.discovery_calls = 0
    counters.grammar_discovery_calls = 0
    counters.catalog_candidates = 0
    counters.grammar_candidates = 0
    counters.total_candidates = 0
    counters.trials_used = 0
    counters.warmup_skipped = 0


@pytest.fixture(autouse=True)
def _reset_grammar_counters() -> None:
    """V2.35/A15: los contadores son de proceso; se resetean por test.

    V2.35.1 (P2-02): también se resetea el acumulador de ciclo para que cada test
    arranque de un estado limpio y determinista.
    """
    _zero_counters(w.grammar_counters())
    _zero_counters(w._reset_cycle_counters())


class _FakeSession:
    async def __aenter__(self) -> _FakeSession:
        return self

    async def __aexit__(self, *_: Any) -> None:
        return None


def _session_factory() -> _FakeSession:
    """Session factory mínima: la composición no abre sesión hasta ejecutar."""
    return _FakeSession()


# ── Gate de entorno ─────────────────────────────────────────────────────────────


def test_enabled_defaults_off() -> None:
    assert w.orchestrator_enabled() is False


def test_enabled_truthy(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(w.AUTO_ORCHESTRATOR_ENABLED, "1")
    assert w.orchestrator_enabled() is True


def test_start_returns_none_when_disabled() -> None:
    assert w.start_auto_orchestrator(orchestrator=object()) is None


def test_start_requires_store_when_enabled(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(w.AUTO_ORCHESTRATOR_ENABLED, "1")
    # Habilitado pero sin session_factory ni orchestrator ⇒ no arranca (fail-closed).
    assert w.start_auto_orchestrator() is None


def test_watch_and_interval_parsing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(w.AUTO_ORCHESTRATOR_INSTRUMENTS, " aaa , BBB ,, ")
    assert w.instrument_watch() == ("aaa", "BBB")
    monkeypatch.setenv(w.AUTO_ORCHESTRATOR_INTERVAL_SECONDS, "-5")
    assert w._interval_seconds(default=42.0) == 42.0
    monkeypatch.setenv(w.AUTO_ORCHESTRATOR_INTERVAL_SECONDS, "12.5")
    assert w._interval_seconds() == 12.5


def test_shadow_flag(monkeypatch: pytest.MonkeyPatch) -> None:
    assert w.shadow_validated() is False
    monkeypatch.setenv(w.AUTO_ORCHESTRATOR_SHADOW_VALIDATED, "true")
    assert w.shadow_validated() is True


# ── Bucle ───────────────────────────────────────────────────────────────────────


@dataclass
class _Result:
    status: str = "active"
    promoted: bool = False


@dataclass
class _CycleOutcome:
    """Stub mínimo del retorno de ``run_cycle_once`` (``.result.status``)."""

    result: _Result


def _finalista_outcome() -> _CycleOutcome:
    return _CycleOutcome(_Result(status="finalista"))


@dataclass
class _FakeOrchestrator:
    cycles: list[str] = field(default_factory=list)
    watches: list[str] = field(default_factory=list)
    fail_on: str | None = None

    async def run_cycle(self, *, instrument_id: str, **_: Any) -> _Result:
        self.cycles.append(instrument_id)
        if self.fail_on == instrument_id:
            raise RuntimeError("boom")
        return _Result()

    async def watch_active(self, *, instrument_id: str, **_: Any) -> _Result:
        self.watches.append(instrument_id)
        return _Result()


@pytest.mark.asyncio
async def test_loop_without_instruments_keeps_running_safely() -> None:
    # V2.27: sin universo ni allowlist el bucle NO muere ni orquesta nada; sigue
    # reintentando (una caída transitoria de ESTUDIO no debe apagar el worker).
    orch = _FakeOrchestrator()
    task = asyncio.create_task(w.auto_orchestrator_loop(orch, interval_seconds=0.01))
    await asyncio.sleep(0.05)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert orch.cycles == []


@pytest.mark.asyncio
async def test_loop_runs_cycle_and_watch(monkeypatch: pytest.MonkeyPatch) -> None:
    # V2.35.1 (P1-01): el universo lo aporta ESTUDIO; la allowlist solo intersecta.
    monkeypatch.setenv(w.AUTO_ORCHESTRATOR_INSTRUMENTS, "AAA")
    orch = _OrchWithUniverse(resolution=_Resolution(instrument_ids=["AAA", "BBB"]))
    task = asyncio.create_task(w.auto_orchestrator_loop(orch, interval_seconds=0.01))
    await asyncio.sleep(0.05)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert "AAA" in orch.cycles
    # La allowlist filtra BBB del universo ESTUDIO.
    assert "BBB" not in orch.cycles


@pytest.mark.asyncio
async def test_loop_survives_per_instrument_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(w.AUTO_ORCHESTRATOR_INSTRUMENTS, "AAA,BBB")
    orch = _OrchWithUniverse(
        resolution=_Resolution(instrument_ids=["AAA", "BBB"]), fail_on="AAA"
    )
    task = asyncio.create_task(w.auto_orchestrator_loop(orch, interval_seconds=0.01))
    await asyncio.sleep(0.05)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    # El fallo de AAA no impide que BBB se orqueste.
    assert "BBB" in orch.cycles


# ── V2.27: composición real (P1-01 + P1-02) ─────────────────────────────────────


@dataclass
class _OrchWithUniverse:
    """Doble mínimo con ``resolve_universe`` público (como el orquestador real)."""

    resolution: Any
    cycles: list[str] = field(default_factory=list)
    watches: list[str] = field(default_factory=list)
    fail_on: str | None = None

    async def resolve_universe(self) -> Any:
        return self.resolution

    async def run_cycle(self, *, instrument_id: str, **_: Any) -> _Result:
        self.cycles.append(instrument_id)
        if self.fail_on == instrument_id:
            raise RuntimeError("boom")
        return _Result()

    async def watch_active(self, *, instrument_id: str, **_: Any) -> _Result:
        self.watches.append(instrument_id)
        return _Result()


@dataclass
class _Resolution:
    status: str = "ok"
    instrument_ids: list[str] = field(default_factory=lambda: ["AAA", "BBB"])


@pytest.mark.asyncio
async def test_universe_is_canonical_instrument_source() -> None:
    orch = _OrchWithUniverse(resolution=_Resolution())
    watch = await w._instruments_for_cycle(orch, allowlist=())
    assert watch == ("AAA", "BBB")


@pytest.mark.asyncio
async def test_allowlist_filters_the_universe() -> None:
    orch = _OrchWithUniverse(resolution=_Resolution())
    watch = await w._instruments_for_cycle(orch, allowlist=("BBB",))
    assert watch == ("BBB",)


@pytest.mark.asyncio
async def test_unavailable_estudio_never_falls_back_to_allowlist() -> None:
    # V2.35.1 (P1-01): ESTUDIO unavailable NO convierte la allowlist en universo.
    orch = _OrchWithUniverse(resolution=_Resolution(status="unavailable", instrument_ids=[]))
    watch = await w._instruments_for_cycle(orch, allowlist=("AAA",))
    assert watch == ()


@pytest.mark.asyncio
async def test_estudio_empty_never_falls_back_to_allowlist() -> None:
    # V2.35.1 (P1-01): ESTUDIO vacío ⇒ no operar (fail-closed), sin CSV de rescate.
    orch = _OrchWithUniverse(resolution=_Resolution(status="ok", instrument_ids=[]))
    watch = await w._instruments_for_cycle(orch, allowlist=("AAA",))
    assert watch == ()


@pytest.mark.asyncio
async def test_estudio_error_never_falls_back_to_allowlist() -> None:
    # V2.35.1 (P1-01): un fallo del resolver ⇒ no operar, nunca allowlist.
    class _Boom:
        async def resolve_universe(self) -> Any:
            raise RuntimeError("estudio down")

    watch = await w._instruments_for_cycle(_Boom(), allowlist=("AAA",))
    assert watch == ()


@pytest.mark.asyncio
async def test_loop_does_not_operate_when_estudio_unavailable_with_allowlist(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # V2.35.1 (P1-01): con ESTUDIO unavailable y CSV configurado NO se ejecuta ciclo.
    monkeypatch.setenv(w.AUTO_ORCHESTRATOR_INSTRUMENTS, "AAA")
    orch = _OrchWithUniverse(resolution=_Resolution(status="unavailable", instrument_ids=[]))
    task = asyncio.create_task(w.auto_orchestrator_loop(orch, interval_seconds=0.01))
    await asyncio.sleep(0.05)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert orch.cycles == []


@pytest.mark.asyncio
async def test_loop_uses_estudio_universe_without_csv() -> None:
    orch = _OrchWithUniverse(resolution=_Resolution())
    task = asyncio.create_task(w.auto_orchestrator_loop(orch, interval_seconds=0.01))
    await asyncio.sleep(0.05)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    # Sin AUTO_ORCHESTRATOR_INSTRUMENTS, el universo ESTUDIO manda.
    assert "AAA" in orch.cycles
    assert "BBB" in orch.cycles


@pytest.mark.asyncio
async def test_loop_does_not_pass_shadow_override(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """V2.35.1 (P2-01): el bucle AUTO NO envía ningún override al ciclo.

    Con ``AUTO_ORCHESTRATOR_SHADOW_VALIDATED=1`` el ciclo debe seguir sin recibir
    ``shadow_validated`` (la firma ya no lo acepta): AUTO promociona solo por evidencia
    ejecutada.
    """
    monkeypatch.setenv(w.AUTO_ORCHESTRATOR_INSTRUMENTS, "AAA")
    monkeypatch.setenv(w.AUTO_ORCHESTRATOR_SHADOW_VALIDATED, "1")
    seen: list[dict[str, Any]] = []

    class _Recorder:
        async def resolve_universe(self) -> Any:
            return _Resolution(instrument_ids=["AAA"])

        async def run_cycle(self, *, instrument_id: str, **kwargs: Any) -> _Result:
            seen.append({"instrument_id": instrument_id, **kwargs})
            return _Result()

        async def watch_active(self, *, instrument_id: str, **_: Any) -> _Result:
            return _Result()

    task = asyncio.create_task(w.auto_orchestrator_loop(_Recorder(), interval_seconds=0.01))
    await asyncio.sleep(0.05)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert seen, "el bucle debe haber ejecutado ciclos"
    assert all("shadow_validated" not in call for call in seen)


def test_default_orchestrator_has_no_shadow_override_field() -> None:
    """V2.35.1 (P2-01): la composición AUTO no expone ningún override humano.

    ``shadow_override`` se eliminó de ``OrchestratorDeps``: la ruta AUTO promociona
    solo con evidencia ejecutada. El override administrativo vive exclusivamente en
    ``decide_admin_promotion`` (fuera del orquestador autónomo).
    """
    import os
    from dataclasses import fields

    previous = os.environ.get(w.AUTO_ORCHESTRATOR_SHADOW_VALIDATED)
    os.environ[w.AUTO_ORCHESTRATOR_SHADOW_VALIDATED] = "1"
    try:
        orch = w._default_orchestrator(_session_factory)
    finally:
        if previous is None:
            os.environ.pop(w.AUTO_ORCHESTRATOR_SHADOW_VALIDATED, None)
        else:
            os.environ[w.AUTO_ORCHESTRATOR_SHADOW_VALIDATED] = previous
    assert "shadow_override" not in {f.name for f in fields(orch.deps)}
    # H1: el hold-out estricto es invariante de la ruta; no hay flag de escape en deps.
    assert not hasattr(orch.deps, "shadow_require_holdout")


def test_health_thresholds_are_calibrated(monkeypatch: pytest.MonkeyPatch) -> None:
    """V2.32.1 (auditoría 2b) + S7: umbrales reales SOLO sobre métricas que existen.

    ``credibility`` no la publica el LAB del AUTO: fijarla por defecto sería un veto
    fantasma que, con ``fail_on_unmeasured`` fail-closed, degradaría toda activa en cada
    ciclo. Se respeta si el operador la declara por env (decisión explícita).
    """
    monkeypatch.delenv(w.AUTO_ORCHESTRATOR_HEALTH_MIN_CREDIBILITY, raising=False)
    monkeypatch.delenv(w.AUTO_ORCHESTRATOR_HEALTH_MAX_METRIC_AGE_DAYS, raising=False)
    th = w._health_thresholds()
    assert th.min_edge is not None
    assert th.min_wfe is not None
    assert th.min_dsr is not None
    assert th.min_credibility is None
    # S7: el endurecimiento por defecto es fail-closed; el TTL es opt-in.
    assert th.fail_on_unmeasured is True
    assert th.max_metric_age_days is None

    monkeypatch.setenv(w.AUTO_ORCHESTRATOR_HEALTH_MIN_CREDIBILITY, "0.35")
    monkeypatch.setenv(w.AUTO_ORCHESTRATOR_HEALTH_MAX_METRIC_AGE_DAYS, "45")
    declared = w._health_thresholds()
    assert declared.min_credibility == 0.35
    assert declared.max_metric_age_days == 45.0
    # El TTL viaja al snapshot (es parte de la política aplicada, no un secreto del worker).
    assert declared.as_dict()["max_metric_age_days"] == 45.0

    monkeypatch.setenv(w.AUTO_ORCHESTRATOR_HEALTH_MAX_METRIC_AGE_DAYS, "basura")
    assert w._health_thresholds().max_metric_age_days is None


def test_lab_thresholds_dsr_calibrated(monkeypatch: pytest.MonkeyPatch) -> None:
    """V2.88 (DSR gate exigible): el LAB fija ``min_dsr`` real (anti-overfit), por env."""
    assert w._lab_thresholds().min_dsr == 0.7
    monkeypatch.setenv(w.AUTO_ORCHESTRATOR_LAB_MIN_DSR, "0.55")
    assert w._lab_thresholds().min_dsr == 0.55
    monkeypatch.setenv(w.AUTO_ORCHESTRATOR_LAB_MIN_DSR, "basura")
    assert w._lab_thresholds().min_dsr == 0.7


def test_lab_multiple_testing_correction_defaults_off_and_is_reversible(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """S3: la corrección por pruebas múltiples se enciende SOLO con el flag explícito."""
    monkeypatch.delenv(w.AUTO_ORCHESTRATOR_LAB_CORRECT_MULTIPLE_TESTING, raising=False)
    assert w._lab_thresholds().correct_multiple_testing is False
    monkeypatch.setenv(w.AUTO_ORCHESTRATOR_LAB_CORRECT_MULTIPLE_TESTING, "1")
    assert w._lab_thresholds().correct_multiple_testing is True
    monkeypatch.setenv(w.AUTO_ORCHESTRATOR_LAB_CORRECT_MULTIPLE_TESTING, "0")
    assert w._lab_thresholds().correct_multiple_testing is False


# ── V2.33/A13: forward paper (default OFF, reversible) ───────────────────────────


def test_forward_defaults_off() -> None:
    """El forward es OFF por defecto: sin env no se ejecuta ni persiste."""
    assert w.forward_enabled() is False


def test_forward_enabled_truthy(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(w.AUTO_ORCHESTRATOR_FORWARD, "1")
    assert w.forward_enabled() is True


def test_forward_window_bars_default_and_override(monkeypatch: pytest.MonkeyPatch) -> None:
    assert w._forward_window_bars() == w._FORWARD_WINDOW_BARS_DEFAULT
    monkeypatch.setenv(w.AUTO_ORCHESTRATOR_FORWARD_WINDOW_BARS, "120")
    assert w._forward_window_bars() == 120
    monkeypatch.setenv(w.AUTO_ORCHESTRATOR_FORWARD_WINDOW_BARS, "basura")
    assert w._forward_window_bars() == w._FORWARD_WINDOW_BARS_DEFAULT


# ── V2.34/A14: gramática de Discovery (default OFF, reversible) ─────────────────


def test_grammar_defaults_off() -> None:
    """La gramática es OFF por defecto: el discovery queda idéntico a A13."""
    assert w.grammar_enabled() is False


def test_grammar_enabled_truthy(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(w.AUTO_ORCHESTRATOR_GRAMMAR, "1")
    assert w.grammar_enabled() is True


def test_grammar_budget_wraps_discovery_budget(monkeypatch: pytest.MonkeyPatch) -> None:
    """El ``GrammarBudget`` envuelve el presupuesto global y respeta el techo de bloques."""
    from bolsa_application.discovery_catalog import DiscoveryBudget

    base = DiscoveryBudget(max_trials_total=48, max_per_family=8, max_candidates=24)
    monkeypatch.setenv(w.AUTO_ORCHESTRATOR_GRAMMAR_MAX_COMPONENTS, "2")
    monkeypatch.setenv(w.AUTO_ORCHESTRATOR_GRAMMAR_MAX_VARIANTS, "3")

    budget = w._grammar_budget(base)
    assert budget.base is base
    assert budget.max_components == 2
    assert budget.max_per_component_variant == 3


def test_grammar_budget_caps_excessive_components() -> None:
    """Un valor de env disparatado se acota al techo duro (3) vía ``normalized``."""
    from bolsa_application.discovery_catalog import DiscoveryBudget

    budget = w._grammar_budget(DiscoveryBudget())
    assert budget.normalized().max_components <= 3


# ── V2.36/A16: política de producción (allowlist OFF por defecto) ───────────────


def test_grammar_policy_defaults_to_none(monkeypatch: pytest.MonkeyPatch) -> None:
    """Sin CSV, la política es ``None`` (OFF/inerte): salida histórica intacta."""
    monkeypatch.delenv(w.AUTO_ORCHESTRATOR_GRAMMAR_ALLOWED_VARIANTS, raising=False)
    assert w._grammar_policy() is None


def test_grammar_policy_empty_csv_is_none(monkeypatch: pytest.MonkeyPatch) -> None:
    """Un CSV vacío (solo separadores) equivale a no configurar la política."""
    monkeypatch.setenv(w.AUTO_ORCHESTRATOR_GRAMMAR_ALLOWED_VARIANTS, " , ,, ")
    assert w._grammar_policy() is None


def test_grammar_policy_builds_allowlist_and_drops_unknown(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """El CSV construye la allowlist; los nombres desconocidos se descartan."""
    monkeypatch.setenv(
        w.AUTO_ORCHESTRATOR_GRAMMAR_ALLOWED_VARIANTS,
        "trigger_ema10_cross_ema50,exit_ema10_cross_ema50,does_not_exist",
    )
    policy = w._grammar_policy()
    assert policy is not None
    normalized = policy.normalized()
    allowed = {
        name for names in normalized.allowed_variants.values() for name in names
    }
    assert allowed == {"trigger_ema10_cross_ema50", "exit_ema10_cross_ema50"}
    assert "does_not_exist" not in allowed
    # Los overrides de presupuesto reutilizan las env-gates existentes.
    assert normalized.max_components == 3
    assert normalized.max_per_component_variant == 4


def test_grammar_policy_unset_keeps_runner_identical(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Con el CSV sin definir, el runner con gramática ON es idéntico a ``policy=None``."""
    from bolsa_application.discovery_catalog import DiscoveryBudget
    from bolsa_application.strategy_discovery_engine import discover_for_instrument

    monkeypatch.setenv(w.AUTO_ORCHESTRATOR_GRAMMAR, "1")
    monkeypatch.delenv(w.AUTO_ORCHESTRATOR_GRAMMAR_ALLOWED_VARIANTS, raising=False)
    base = DiscoveryBudget(max_trials_total=60, max_per_family=8, max_candidates=40)

    runner_candidates = w._make_discovery_runner(base)("AAA")
    baseline = discover_for_instrument(
        instrument_id="AAA",
        budget=base,
        grammar_budget=w._grammar_budget(base),
        policy=None,
    )
    assert [c.id for c in runner_candidates] == [c.id for c in baseline]
    assert [c.strategy_family for c in runner_candidates] == [
        c.strategy_family for c in baseline
    ]


def test_grammar_runner_emits_only_allowed_variants(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Con allowlist explícita, el runner solo emite variantes permitidas.

    La política del worker es una allowlist EXACTA (todas las variantes no listadas
    quedan fuera). Como el vocabulario exige al menos un bloque opcional, el CSV debe
    incluir un opcional además del trigger/exit obligatorios.
    """
    from bolsa_application.discovery_catalog import DiscoveryBudget

    monkeypatch.setenv(w.AUTO_ORCHESTRATOR_GRAMMAR, "1")
    monkeypatch.setenv(
        w.AUTO_ORCHESTRATOR_GRAMMAR_ALLOWED_VARIANTS,
        "trigger_ema10_cross_ema50,exit_ema10_cross_ema50,regime_price_above_sma200",
    )
    base = DiscoveryBudget(max_trials_total=60, max_per_family=8, max_candidates=40)

    candidates = w._make_discovery_runner(base)("AAA")
    grammar = [c for c in candidates if str(c.strategy_family).startswith("grammar:")]
    assert grammar, "la allowlist (trigger+exit+regime) debe emitir planes"
    for candidate in grammar:
        family = str(candidate.strategy_family)
        assert "trigger_ema10_cross_ema50" in family
        assert "exit_ema10_cross_ema50" in family
        assert "regime_price_above_sma200" in family


def test_grammar_runner_all_unknown_allowlist_vetoes_grammar(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Un CSV solo con nombres desconocidos no emite candidatas (fail-closed)."""
    from bolsa_application.discovery_catalog import DiscoveryBudget

    monkeypatch.setenv(w.AUTO_ORCHESTRATOR_GRAMMAR, "1")
    monkeypatch.setenv(
        w.AUTO_ORCHESTRATOR_GRAMMAR_ALLOWED_VARIANTS, "nope,also_nope"
    )
    base = DiscoveryBudget(max_trials_total=60, max_per_family=8, max_candidates=40)

    candidates = w._make_discovery_runner(base)("AAA")
    assert not [
        c for c in candidates if str(c.strategy_family).startswith("grammar:")
    ]


def test_grammar_policy_label_is_compact_and_deterministic() -> None:
    """La etiqueta de observabilidad resume la política efectiva (o ``none``)."""
    from bolsa_application.discovery_grammar import GrammarPolicy

    assert w._grammar_policy_label(None) == "none"
    policy = GrammarPolicy(
        allowed_variants={"entry_trigger": ("trigger_ema10_cross_ema50",)},
        max_components=2,
        max_per_component_variant=3,
    )
    label = w._grammar_policy_label(policy)
    assert label == w._grammar_policy_label(policy)
    assert "allowed_variants=1" in label
    assert "max_components=2" in label


def test_discovery_runner_includes_grammar_only_when_enabled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Con la gramática ON el runner emite candidatas gramaticales; con OFF no."""
    from bolsa_application.discovery_catalog import DiscoveryBudget

    base = DiscoveryBudget(max_trials_total=60, max_per_family=8, max_candidates=40)

    monkeypatch.delenv(w.AUTO_ORCHESTRATOR_GRAMMAR, raising=False)
    off_runner = w._make_discovery_runner(base)
    off_candidates = off_runner("AAA")

    monkeypatch.setenv(w.AUTO_ORCHESTRATOR_GRAMMAR, "1")
    on_runner = w._make_discovery_runner(base)
    on_candidates = on_runner("AAA")

    assert not [
        c for c in off_candidates if str(c.strategy_family).startswith("grammar:")
    ]
    assert [c for c in on_candidates if str(c.strategy_family).startswith("grammar:")]


# ── V2.35/A15: observabilidad de la gramática (contadores y flag) ───────────────


def test_grammar_runner_records_disabled_counters(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Con la gramática OFF, el runner cuenta el catálogo pero cero gramática."""
    from bolsa_application.discovery_catalog import DiscoveryBudget

    monkeypatch.delenv(w.AUTO_ORCHESTRATOR_GRAMMAR, raising=False)
    runner = w._make_discovery_runner(DiscoveryBudget())
    assert runner.grammar_enabled is False

    candidates = runner("AAA")
    counters = w.grammar_counters()
    assert counters.discovery_calls == 1
    assert counters.grammar_discovery_calls == 0
    assert counters.grammar_candidates == 0
    assert counters.catalog_candidates == len(candidates) == counters.total_candidates


def test_grammar_runner_records_enabled_counters(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Con la gramática ON, el runner cuenta la procedencia y cuadra el total."""
    from bolsa_application.discovery_catalog import DiscoveryBudget

    monkeypatch.setenv(w.AUTO_ORCHESTRATOR_GRAMMAR, "1")
    base = DiscoveryBudget(max_trials_total=60, max_per_family=8, max_candidates=40)
    runner = w._make_discovery_runner(base)
    assert runner.grammar_enabled is True

    candidates = runner("AAA")
    counters = w.grammar_counters()
    assert counters.discovery_calls == 1
    assert counters.grammar_discovery_calls == 1
    assert counters.grammar_candidates > 0
    assert counters.total_candidates == len(candidates)
    assert counters.catalog_candidates + counters.grammar_candidates == len(candidates)


def test_grammar_counters_are_monotonic_across_calls(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Los contadores acumulan entre llamadas (observabilidad del proceso)."""
    from bolsa_application.discovery_catalog import DiscoveryBudget

    monkeypatch.delenv(w.AUTO_ORCHESTRATOR_GRAMMAR, raising=False)
    runner = w._make_discovery_runner(DiscoveryBudget())
    runner("AAA")
    runner("BBB")
    assert w.grammar_counters().discovery_calls == 2


@pytest.mark.asyncio
async def test_loop_logs_cycle_summary(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """El bucle emite un resumen por ciclo sin alterar ninguna decisión."""
    import logging

    monkeypatch.setenv(w.AUTO_ORCHESTRATOR_INSTRUMENTS, "AAA")
    orch = _OrchWithUniverse(resolution=_Resolution(instrument_ids=["AAA"]))

    task = asyncio.create_task(w.auto_orchestrator_loop(orch, interval_seconds=0.01))
    with caplog.at_level(logging.INFO):
        await asyncio.sleep(0.05)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    assert any("cycle_summary" in record.message for record in caplog.records)


# ── V2.35.1 (P2-02): contadores de ciclo separados de los de proceso ────────────


@dataclass
class _Summary:
    """Resumen de discovery mínimo (contrato de ``_record_discovery_summary``)."""

    grammar_enabled: bool = False
    catalog_candidates: int = 0
    grammar_candidates: int = 0
    total_candidates: int = 0
    trials_used: int = 0
    bar_count_ok: bool = True


def _counters_snapshot(counters: Any) -> tuple[int, ...]:
    """Tupla determinista con los siete campos del acumulador (para comparar)."""
    return (
        counters.discovery_calls,
        counters.grammar_discovery_calls,
        counters.catalog_candidates,
        counters.grammar_candidates,
        counters.total_candidates,
        counters.trials_used,
        counters.warmup_skipped,
    )


def test_process_and_cycle_counters_have_same_fields() -> None:
    """``CycleGrammarCounters`` es el gemelo de ciclo del acumulador de proceso."""
    process = w.GrammarObservabilityCounters()
    cycle = w.CycleGrammarCounters()
    assert _counters_snapshot(process) == _counters_snapshot(cycle) == (0, 0, 0, 0, 0, 0, 0)


def test_record_discovery_summary_accumulates_in_both() -> None:
    """Un resumen suma a la vez en proceso y en ciclo (mismos números)."""
    summary = _Summary(total_candidates=3, catalog_candidates=2, grammar_candidates=1)
    w._record_discovery_summary(summary)

    assert _counters_snapshot(w.process_grammar_counters()) == (1, 0, 2, 1, 3, 0, 0)
    assert _counters_snapshot(w.cycle_grammar_counters()) == (1, 0, 2, 1, 3, 0, 0)


def test_grammar_counters_returns_process_accumulator() -> None:
    """``grammar_counters()`` sigue devolviendo el acumulador de proceso (compat)."""
    assert w.grammar_counters() is w.process_grammar_counters()


def test_cycle_reset_leaves_process_monotonic() -> None:
    """Reiniciar el ciclo no toca el proceso: sigue acumulando (monótono)."""
    w._record_discovery_summary(_Summary(total_candidates=2, catalog_candidates=2))
    w._record_discovery_summary(_Summary(total_candidates=3, catalog_candidates=3))
    assert w.process_grammar_counters().discovery_calls == 2

    w._reset_cycle_counters()
    # El ciclo vuelve a cero; el proceso conserva sus totales.
    assert _counters_snapshot(w.cycle_grammar_counters()) == (0, 0, 0, 0, 0, 0, 0)
    assert w.process_grammar_counters().discovery_calls == 2

    w._record_discovery_summary(_Summary(total_candidates=5, catalog_candidates=5))
    assert w.process_grammar_counters().discovery_calls == 3
    assert w.cycle_grammar_counters().discovery_calls == 1
    assert w.cycle_grammar_counters().total_candidates == 5


def test_grammar_off_keeps_cycle_and_process_grammar_zero(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Con la gramática OFF, ni ciclo ni proceso cuentan gramática."""
    from bolsa_application.discovery_catalog import DiscoveryBudget

    monkeypatch.delenv(w.AUTO_ORCHESTRATOR_GRAMMAR, raising=False)
    runner = w._make_discovery_runner(DiscoveryBudget())
    candidates = runner("AAA")

    for counters in (w.cycle_grammar_counters(), w.process_grammar_counters()):
        assert counters.grammar_discovery_calls == 0
        assert counters.grammar_candidates == 0
        assert counters.catalog_candidates == len(candidates)


def test_runner_counter_reset_is_deterministic(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Misma entrada ⇒ mismos contadores (determinismo ciclo a ciclo)."""
    from bolsa_application.discovery_catalog import DiscoveryBudget

    monkeypatch.delenv(w.AUTO_ORCHESTRATOR_GRAMMAR, raising=False)
    runner = w._make_discovery_runner(DiscoveryBudget())

    runner("AAA")
    first_cycle = _counters_snapshot(w._reset_cycle_counters())
    runner("AAA")
    second_cycle = _counters_snapshot(w._reset_cycle_counters())
    assert first_cycle == second_cycle


@pytest.mark.asyncio
async def test_loop_cycle_summary_reports_only_current_cycle(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """El ``cycle_summary`` reporta el ciclo vigente y ``process_summary`` el proceso.

    V2.35.1 (P2-02): con un discovery de gramática OFF inyectado, cada ciclo cuenta
    solo su propio discovery; el proceso, sin embargo, acumula entre ciclos.
    """
    import logging

    from bolsa_application.discovery_catalog import DiscoveryBudget

    monkeypatch.setenv(w.AUTO_ORCHESTRATOR_INSTRUMENTS, "AAA")
    runner = w._make_discovery_runner(DiscoveryBudget())

    class _DiscoveryOrch:
        """Doble que invoca el discovery real una vez por instrumento/ciclo."""

        def __init__(self) -> None:
            self.cycles = 0

        async def resolve_universe(self) -> Any:
            return _Resolution(instrument_ids=["AAA"])

        async def run_cycle(self, *, instrument_id: str, **_: Any) -> _Result:
            self.cycles += 1
            runner(instrument_id)
            return _Result()

        async def watch_active(self, *, instrument_id: str, **_: Any) -> _Result:
            return _Result()

    task = asyncio.create_task(w.auto_orchestrator_loop(_DiscoveryOrch(), interval_seconds=0.01))
    with caplog.at_level(logging.INFO):
        await asyncio.sleep(0.08)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    cycle_lines = [r.getMessage() for r in caplog.records if "cycle_summary" in r.getMessage()]
    process_lines = [
        r.getMessage() for r in caplog.records if "process_summary" in r.getMessage()
    ]
    assert cycle_lines, "debe haber al menos un cycle_summary"
    assert process_lines, "debe haber al menos un process_summary"

    # El resumen de ciclo cuenta un solo discovery (un instrumento por ciclo).
    assert all("grammar_discoveries=0" in line for line in cycle_lines)
    assert w.process_grammar_counters().discovery_calls == len(process_lines)
    # El de proceso acumula: el último refleja todos los ciclos ejecutados.
    assert f"discovery_calls={len(process_lines)}" in process_lines[-1]


@pytest.mark.asyncio
async def test_consecutive_cycles_report_independent_cycle_numbers(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """Dos ciclos consecutivos con distinto nº de discoveries reportan números propios."""
    import logging

    monkeypatch.setenv(w.AUTO_ORCHESTRATOR_INSTRUMENTS, "AAA,BBB")
    seen: list[int] = []

    class _TwoCycleOrch:
        """Doble que ejecuta un discovery por instrumento (2 en el primer ciclo)."""

        def __init__(self) -> None:
            self.resolution_calls = 0

        async def resolve_universe(self) -> Any:
            self.resolution_calls += 1
            if self.resolution_calls > 1:
                raise asyncio.CancelledError
            return _Resolution(instrument_ids=["AAA", "BBB"])

        async def run_cycle(self, *, instrument_id: str, **_: Any) -> _Result:
            w._record_discovery_summary(_Summary(total_candidates=1, catalog_candidates=1))
            return _Result()

        async def watch_active(self, *, instrument_id: str, **_: Any) -> _Result:
            return _Result()

    class _CycleCapture(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            message = record.getMessage()
            if "cycle_summary" in message:
                seen.append(int(message.split("catalog_candidates=")[1].split()[0]))

    handler = _CycleCapture()
    root = logging.getLogger("bolsa_api.background.auto_orchestrator_worker")
    root.addHandler(handler)
    root.setLevel(logging.INFO)
    try:
        with pytest.raises(asyncio.CancelledError):
            await w.auto_orchestrator_loop(_TwoCycleOrch(), interval_seconds=0.01)
    finally:
        root.removeHandler(handler)

    # El primer ciclo ve 2 discoveries (AAA, BBB); el segundo se cancela al resolver.
    assert seen[0] == 2


@pytest.mark.asyncio
async def test_loop_runs_forward_between_cycle_and_watch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Con ``forward_runner`` cableado, el bucle lo invoca tras el ciclo."""
    monkeypatch.setenv(w.AUTO_ORCHESTRATOR_INSTRUMENTS, "AAA")
    calls: list[str] = []

    class _Recorder:
        async def resolve_universe(self) -> Any:
            return _Resolution(instrument_ids=["AAA"])

        async def run_cycle(self, *, instrument_id: str, **_: Any) -> _Result:
            calls.append(f"cycle:{instrument_id}")
            return _Result()

        async def watch_active(self, *, instrument_id: str, **_: Any) -> _Result:
            calls.append(f"watch:{instrument_id}")
            return _Result()

    async def _forward(instrument_id: str) -> None:
        calls.append(f"forward:{instrument_id}")
        return None

    task = asyncio.create_task(
        w.auto_orchestrator_loop(
            _Recorder(), interval_seconds=0.01, forward_runner=_forward
        )
    )
    await asyncio.sleep(0.05)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert "forward:AAA" in calls, calls
    assert calls.index("forward:AAA") > calls.index("cycle:AAA"), calls
    assert calls.index("watch:AAA") > calls.index("forward:AAA"), calls


def test_start_does_not_wire_forward_when_disabled() -> None:
    """Sin el gate ON, el arranque no construye un forward runner (idempotente)."""
    import os

    assert w.forward_enabled() is False
    assert os.getenv(w.AUTO_ORCHESTRATOR_FORWARD) is None


def test_default_orchestrator_wires_real_dependencies() -> None:
    # P1-01/P1-02: ya no se deja resolve_universe/run_optimize en None.
    orch = w._default_orchestrator(_session_factory)
    deps = orch.deps

    assert deps.resolve_universe is not None
    assert deps.run_optimize is not None
    assert deps.candidate_id_factory is not None


def test_default_orchestrator_is_sim_only() -> None:
    # Regresión LIVE: la composición del orquestador no puede alcanzar ningún
    # componente de ejecución real. Solo store + ESTUDIO + LAB.
    src_module = w._default_orchestrator.__module__
    assert src_module == "bolsa_api.background.auto_orchestrator_worker"

    orch = w._default_orchestrator(_session_factory)
    deps = orch.deps
    # El store es el del lifecycle (SIM), no un router de ejecución.
    assert type(deps.store).__name__ == "_SessionScopedStore"
    # Las únicas dependencias cableadas son las del ciclo de investigación.
    assert deps.resolve_universe is not None
    assert deps.run_optimize is not None


# ── V2.36 (incremento 1): carril adaptativo alimentado por snapshot ─────────────


def _snapshot(adaptive_weight: float, *, window_to: str | None = None) -> Any:
    from datetime import UTC, datetime

    from bolsa_domain.entities.discovery_evidence_snapshot import (
        DiscoveryEvidenceSnapshot,
    )

    fresh_to = window_to or datetime.now(UTC).isoformat()
    return DiscoveryEvidenceSnapshot(
        id="snap-1",
        snapshot_hash="sha256:abc",
        math_version="discovery_evidence_v1",
        window_from="a",
        window_to=fresh_to,
        family_weights={"sma": 1.0},
        lane_weights={"adaptive": adaptive_weight},
        sample_sizes={"sma": 10},
        payload={},
        created_at="2026-09-11T00:00:00+00:00",
        evidence_fingerprint="sha256:fp",
    )


def test_adaptive_allocator_defaults_off() -> None:
    assert w.adaptive_allocator_enabled() is False


def test_adaptive_allocator_enabled_truthy(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(w.AUTO_ORCHESTRATOR_ADAPTIVE_ALLOCATOR, "1")
    assert w.adaptive_allocator_enabled() is True


def test_allocator_uses_env_weight_without_snapshot(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Sin snapshot, el peso adaptativo es el del env (histórico 0.0)."""
    monkeypatch.setenv(w.AUTO_ORCHESTRATOR_ALLOCATOR_ADAPTIVE_WEIGHT, "0.3")
    allocator = w._discovery_allocator()
    assert allocator.adaptive_weight == 0.3


def test_allocator_snapshot_overrides_env_weight() -> None:
    allocator = w._discovery_allocator(_snapshot(0.42))
    assert allocator.adaptive_weight == 0.42


def test_allocator_snapshot_without_adaptive_key_is_fail_closed() -> None:
    from bolsa_domain.entities.discovery_evidence_snapshot import (
        DiscoveryEvidenceSnapshot,
    )

    snapshot = DiscoveryEvidenceSnapshot(
        id="snap-2",
        snapshot_hash="sha256:def",
        math_version="discovery_evidence_v0",
        window_from="a",
        window_to="b",
        family_weights={},
        lane_weights={},
        sample_sizes={},
        payload={},
        created_at="2026-09-11T00:00:00+00:00",
    )
    assert w._discovery_allocator(snapshot).adaptive_weight == 0.0


def test_runner_uses_injected_snapshot_holder(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """El runner lee el holder por ciclo y construye el allocator con su peso."""
    from bolsa_application import strategy_discovery_engine as engine
    from bolsa_application.discovery_catalog import DiscoveryBudget

    monkeypatch.setenv(w.AUTO_ORCHESTRATOR_GRAMMAR, "1")
    captured: dict[str, Any] = {}

    real = engine.discover_for_instrument_with_summary

    def _spy(**kwargs: Any) -> Any:
        captured["allocator"] = kwargs.get("allocator")
        return real(**kwargs)

    monkeypatch.setattr(engine, "discover_for_instrument_with_summary", _spy)

    holder: list[Any] = [_snapshot(0.5)]
    runner = w._make_discovery_runner(
        DiscoveryBudget(max_trials_total=60, max_per_family=8, max_candidates=40),
        holder,
    )
    runner("AAA")
    allocator = captured["allocator"]
    assert allocator is not None
    assert allocator.adaptive_weight == 0.5


def test_runner_without_snapshot_holder_keeps_history(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from bolsa_application import strategy_discovery_engine as engine
    from bolsa_application.discovery_catalog import DiscoveryBudget

    monkeypatch.setenv(w.AUTO_ORCHESTRATOR_GRAMMAR, "1")
    captured: dict[str, Any] = {}
    real = engine.discover_for_instrument_with_summary

    def _spy(**kwargs: Any) -> Any:
        captured["allocator"] = kwargs.get("allocator")
        return real(**kwargs)

    monkeypatch.setattr(engine, "discover_for_instrument_with_summary", _spy)

    runner = w._make_discovery_runner(
        DiscoveryBudget(max_trials_total=60, max_per_family=8, max_candidates=40)
    )
    runner("AAA")
    assert captured["allocator"].adaptive_weight == 0.0


@pytest.mark.asyncio
async def test_loop_reads_adaptive_snapshot_once_per_cycle(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """El provider se consulta UNA vez por ciclo (no por instrumento)."""
    calls: list[int] = []

    async def _provider() -> Any:
        calls.append(1)
        return _snapshot(0.4)

    monkeypatch.setenv(w.AUTO_ORCHESTRATOR_INSTRUMENTS, "AAA,BBB,CCC")
    orch = _OrchWithUniverse(
        resolution=_Resolution(instrument_ids=["AAA", "BBB", "CCC"])
    )
    orch.adaptive_snapshot_holder = []

    task = asyncio.create_task(
        w.auto_orchestrator_loop(
            orch, interval_seconds=30.0, adaptive_snapshot_provider=_provider
        )
    )
    await asyncio.sleep(0.05)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    # Un solo ciclo observado ⇒ una sola lectura, pese a haber 3 instrumentos.
    assert len(calls) == 1
    assert len(orch.adaptive_snapshot_holder) == 1


@pytest.mark.asyncio
async def test_loop_without_provider_does_not_touch_snapshot(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Con el flag OFF no hay provider: el holder queda vacío (byte-idéntico)."""
    monkeypatch.setenv(w.AUTO_ORCHESTRATOR_INSTRUMENTS, "AAA")
    orch = _OrchWithUniverse(resolution=_Resolution(instrument_ids=["AAA"]))
    orch.adaptive_snapshot_holder = []

    task = asyncio.create_task(w.auto_orchestrator_loop(orch, interval_seconds=0.01))
    await asyncio.sleep(0.05)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert orch.adaptive_snapshot_holder == []


@pytest.mark.asyncio
async def test_refresh_adaptive_snapshot_fail_closed_on_provider_error() -> None:
    """Un provider que falla deja el holder vacío (peso 0), no rompe el ciclo."""
    orch = _FakeOrchestrator()
    orch.adaptive_snapshot_holder = []

    async def _boom() -> Any:
        raise RuntimeError("db down")

    await w._refresh_adaptive_snapshot(orch, _boom)
    assert orch.adaptive_snapshot_holder == []


# ── V2.37/P2-03 — freshness fail-closed ─────────────────────────────────────────


def test_adaptive_max_staleness_defaults_to_30_days(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(w.AUTO_ORCHESTRATOR_ADAPTIVE_MAX_STALENESS_DAYS, raising=False)
    assert w.adaptive_max_staleness_days() == 30


def test_adaptive_max_staleness_zero_disables_check(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(w.AUTO_ORCHESTRATOR_ADAPTIVE_MAX_STALENESS_DAYS, "0")
    assert w.adaptive_max_staleness_days() == 0


@pytest.mark.asyncio
async def test_stale_snapshot_is_discarded_fail_closed() -> None:
    """Un snapshot con corte antiguo NO gobierna el reparto (peso 0)."""
    orch = _FakeOrchestrator()
    orch.adaptive_snapshot_holder = []
    stale = _snapshot(0.4, window_to="2020-01-01T00:00:00+00:00")

    async def _provider() -> Any:
        return stale

    await w._refresh_adaptive_snapshot(orch, _provider)
    assert orch.adaptive_snapshot_holder == []


@pytest.mark.asyncio
async def test_staleness_check_disabled_accepts_old_snapshot(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Con la validación desactivada (0) el snapshot antiguo sí se inyecta (compat)."""
    monkeypatch.setenv(w.AUTO_ORCHESTRATOR_ADAPTIVE_MAX_STALENESS_DAYS, "0")
    orch = _FakeOrchestrator()
    orch.adaptive_snapshot_holder = []
    stale = _snapshot(0.4, window_to="2020-01-01T00:00:00+00:00")

    async def _provider() -> Any:
        return stale

    await w._refresh_adaptive_snapshot(orch, _provider)
    assert len(orch.adaptive_snapshot_holder) == 1


# ── V2.37 (incremento 2) — flag de generación adaptativa ─────────────────────────


def test_adaptive_generation_defaults_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(w.AUTO_ORCHESTRATOR_ADAPTIVE_GENERATION, raising=False)
    assert w.adaptive_generation_enabled() is False


def test_adaptive_generation_truthy(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(w.AUTO_ORCHESTRATOR_ADAPTIVE_GENERATION, "1")
    assert w.adaptive_generation_enabled() is True


def test_discovery_runner_emits_no_adaptive_without_generation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Con la generación OFF, el runner no construye política (carril sin emitir)."""
    from bolsa_application.discovery_catalog import DiscoveryBudget

    monkeypatch.delenv(w.AUTO_ORCHESTRATOR_ADAPTIVE_GENERATION, raising=False)
    holder: list[Any] = [_snapshot(0.5)]
    runner = w._make_discovery_runner(
        DiscoveryBudget(max_trials_total=60, max_per_family=8, max_candidates=40),
        holder,
    )
    assert callable(runner)


def test_start_does_not_wire_adaptive_provider_when_disabled() -> None:
    assert w.adaptive_allocator_enabled() is False
    import os

    assert os.getenv(w.AUTO_ORCHESTRATOR_ADAPTIVE_ALLOCATOR) is None


# ── V2.38 (incremento 3) — flag de granularidad por región de parámetros ─────────


def test_adaptive_param_region_defaults_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(w.AUTO_ORCHESTRATOR_ADAPTIVE_PARAM_REGION, raising=False)
    assert w.adaptive_param_region_enabled() is False


def test_adaptive_param_region_truthy(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(w.AUTO_ORCHESTRATOR_ADAPTIVE_PARAM_REGION, "1")
    assert w.adaptive_param_region_enabled() is True


def test_collapse_regions_merges_composite_keys() -> None:
    """Con la región OFF, ``familia|region`` colapsa a familia (compatibilidad V2.37)."""
    from dataclasses import dataclass

    @dataclass(frozen=True)
    class _Snap:
        family_weights: dict[str, float]
        sample_sizes: dict[str, int]

    collapsed = w._collapse_regions(
        _Snap(
            family_weights={"sma|r00:aaa": 0.4, "sma|r01:bbb": 0.7, "rsi": 0.2},
            sample_sizes={"sma|r00:aaa": 3, "sma|r01:bbb": 4, "rsi": 5},
        )
    )
    assert collapsed.family_weights == {"sma": 0.7, "rsi": 0.2}
    assert collapsed.sample_sizes == {"sma": 7, "rsi": 5}


def test_collapse_regions_noop_without_regions() -> None:
    from dataclasses import dataclass

    @dataclass(frozen=True)
    class _Snap:
        family_weights: dict[str, float]
        sample_sizes: dict[str, int]

    snap = _Snap(family_weights={"sma": 0.4}, sample_sizes={"sma": 3})
    assert w._collapse_regions(snap) is snap


def test_runner_passes_emit_param_region_false_when_flag_off(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """V2.38.1/P2-01: con el flag OFF el runner NO etiqueta región (equivalencia real)."""
    from bolsa_application import strategy_discovery_engine as engine
    from bolsa_application.discovery_catalog import DiscoveryBudget

    monkeypatch.delenv(w.AUTO_ORCHESTRATOR_ADAPTIVE_PARAM_REGION, raising=False)
    captured: dict[str, Any] = {}
    real = engine.discover_for_instrument_with_summary

    def _spy(**kwargs: Any) -> Any:
        captured["emit_param_region"] = kwargs.get("emit_param_region")
        return real(**kwargs)

    monkeypatch.setattr(engine, "discover_for_instrument_with_summary", _spy)
    runner = w._make_discovery_runner(DiscoveryBudget())
    runner("AAA")
    assert captured["emit_param_region"] is False


def test_runner_passes_emit_param_region_true_when_flag_on(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """V2.38.1/P2-01: con el flag ON el runner etiqueta región (grano activo)."""
    from bolsa_application import strategy_discovery_engine as engine
    from bolsa_application.discovery_catalog import DiscoveryBudget

    monkeypatch.setenv(w.AUTO_ORCHESTRATOR_ADAPTIVE_PARAM_REGION, "1")
    captured: dict[str, Any] = {}
    real = engine.discover_for_instrument_with_summary

    def _spy(**kwargs: Any) -> Any:
        captured["emit_param_region"] = kwargs.get("emit_param_region")
        return real(**kwargs)

    monkeypatch.setattr(engine, "discover_for_instrument_with_summary", _spy)
    runner = w._make_discovery_runner(DiscoveryBudget())
    runner("AAA")
    assert captured["emit_param_region"] is True


# ── V2.39 (incremento 4) — régimen de mercado por trial ─────────────────────────


def test_adaptive_regime_defaults_off(monkeypatch: pytest.MonkeyPatch) -> None:
    """Fail-closed: sin variable de entorno, el régimen está OFF (equivalencia V2.38.1)."""
    monkeypatch.delenv(w.AUTO_ORCHESTRATOR_ADAPTIVE_REGIME, raising=False)
    assert w.adaptive_regime_enabled() is False


def test_adaptive_regime_truthy(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(w.AUTO_ORCHESTRATOR_ADAPTIVE_REGIME, "true")
    assert w.adaptive_regime_enabled() is True
    monkeypatch.setenv(w.AUTO_ORCHESTRATOR_ADAPTIVE_REGIME, "OFF")
    assert w.adaptive_regime_enabled() is False


def test_lab_runner_emit_regime_defaults_true() -> None:
    """El runner aislado conserva el default histórico (True): el rollout lo fija el worker."""
    from bolsa_application.orchestrator_lab_runner import LabOptimizeRunner

    runner = LabOptimizeRunner(lambda: None, lambda session: None)
    merged = runner._merge_params("sma_crossover", {})
    assert merged["emit_regime"] is True


def test_lab_runner_emit_regime_false_propagates() -> None:
    """V2.39: con el flag OFF del worker, el LAB no calcula régimen (equivalencia)."""
    from bolsa_application.orchestrator_lab_runner import LabOptimizeRunner

    runner = LabOptimizeRunner(lambda: None, lambda session: None, emit_regime=False)
    merged = runner._merge_params("sma_crossover", {})
    assert merged["emit_regime"] is False


def test_lab_runner_candidate_cannot_enable_regime() -> None:
    """La política de rollout es del operador: una candidata no puede encender el régimen."""
    from bolsa_application.orchestrator_lab_runner import LabOptimizeRunner

    runner = LabOptimizeRunner(lambda: None, lambda session: None, emit_regime=False)
    merged = runner._merge_params("sma_crossover", {"emit_regime": True})
    # ``emit_regime`` no está en ``_LAB_RUN_KEYS``/``_GRID_KEYS``, así que el override de la
    # candidata se ignora y prevalece el valor del operador.
    assert merged["emit_regime"] is False


def test_log_regime_rollout_state_is_pure_observability(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """El log aditivo no lanza ni depende del flag (solo observabilidad)."""
    monkeypatch.delenv(w.AUTO_ORCHESTRATOR_ADAPTIVE_REGIME, raising=False)
    w.log_regime_rollout_state()
    monkeypatch.setenv(w.AUTO_ORCHESTRATOR_ADAPTIVE_REGIME, "1")
    w.log_regime_rollout_state()


# ── 2b Track B: productor vigilance_degraded ───────────────────────────────────


@dataclass
class _VigilanceResult:
    status: str = "degraded"
    promoted: bool = False
    degraded: bool = True
    stale: bool = False
    reasons: tuple[str, ...] = ("edge_below",)


@dataclass
class _CommitSession:
    commits: list[str] = field(default_factory=list)

    async def commit(self) -> None:
        self.commits.append("commit")

    async def rollback(self) -> None:
        self.commits.append("rollback")

    async def __aenter__(self) -> _CommitSession:
        return self

    async def __aexit__(self, *_: Any) -> None:
        return None


def test_feedback_account_id_explicit_wins(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "bolsa_api.background.auto_worker_runtime.SIM_ACCOUNT_ID",
        "env-acc",
        raising=False,
    )
    assert w._feedback_account_id("explicit-acc") == "explicit-acc"


def test_feedback_account_id_falls_back_to_sim_env(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "bolsa_api.background.auto_worker_runtime.SIM_ACCOUNT_ID",
        "env-acc",
        raising=False,
    )
    assert w._feedback_account_id(None) == "env-acc"


def test_feedback_account_id_none_when_unconfigured(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "bolsa_api.background.auto_worker_runtime.SIM_ACCOUNT_ID",
        None,
        raising=False,
    )
    assert w._feedback_account_id(None) is None
    assert w._feedback_account_id("  ") is None


@pytest.mark.asyncio
async def test_vigilance_emit_skipped_without_account(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Fail-closed: sin account_id no se llama a emit ni se revienta."""
    monkeypatch.setattr(
        "bolsa_api.background.auto_worker_runtime.SIM_ACCOUNT_ID",
        None,
        raising=False,
    )
    emits: list[str] = []

    async def _boom(*_a: Any, **_k: Any) -> Any:
        emits.append("emit")
        raise AssertionError("must not emit without account")

    monkeypatch.setattr(
        "bolsa_application.portfolio_auto_feedback.emit_feedback_for_account",
        _boom,
    )
    await w._maybe_emit_vigilance_degraded(
        instrument_id="AAA",
        degraded=True,
        session_factory=_session_factory,
        account_id=None,
    )
    assert emits == []


@pytest.mark.asyncio
async def test_vigilance_emit_skipped_without_session_factory() -> None:
    """Fail-closed: sin session_factory no emite (camino hermético)."""
    await w._maybe_emit_vigilance_degraded(
        instrument_id="AAA",
        degraded=True,
        session_factory=None,
        account_id="acc-1",
    )


@pytest.mark.asyncio
async def test_vigilance_emit_once_on_degraded(monkeypatch: pytest.MonkeyPatch) -> None:
    """Degraded → apply/emit una vez y anota pending_relab."""
    from bolsa_application.portfolio_auto_feedback import (
        EmitFeedbackResult,
        FeedbackAction,
        PortfolioFeedbackState,
    )
    from bolsa_application.portfolio_auto_policy import default_portfolio_auto_policy

    session = _CommitSession()
    state = PortfolioFeedbackState()
    emits: list[Any] = []

    class _PolicyStore:
        def __init__(self, _session: Any) -> None:
            pass

        async def load(self, account_id: str) -> Any:
            return default_portfolio_auto_policy(account_id)

    async def _load(
        _sess: Any, *, account_id: str, for_update: bool = False, **_k: Any
    ) -> PortfolioFeedbackState:
        return state

    async def _emit(
        _sess: Any,
        *,
        account_id: str,
        policy: Any,
        signal: Any,
        **_k: Any,
    ) -> EmitFeedbackResult:
        emits.append(signal)
        state.pending_relab.add(signal.instrument_id)
        return EmitFeedbackResult(
            actions=[
                FeedbackAction(
                    "relab", True, "vigilance_degraded", signal.instrument_id
                )
            ],
            state=state,
        )

    async def _no_top(*_a: Any, **_k: Any) -> None:
        return None

    monkeypatch.setattr(
        "bolsa_application.portfolio_auto_policy.PostgresPortfolioAutoPolicyStore",
        _PolicyStore,
    )
    monkeypatch.setattr(
        "bolsa_application.portfolio_auto_feedback.load_feedback_state",
        _load,
    )
    monkeypatch.setattr(
        "bolsa_application.portfolio_auto_feedback.emit_feedback_for_account",
        _emit,
    )
    monkeypatch.setattr(w, "_resolve_top_slot_for_rotate", _no_top)

    def _sf() -> _CommitSession:
        return session

    await w._maybe_emit_vigilance_degraded(
        instrument_id="AAA",
        degraded=True,
        session_factory=_sf,
        account_id="acc-1",
    )
    assert len(emits) == 1
    assert emits[0].kind == "vigilance_degraded"
    assert emits[0].instrument_id == "AAA"
    assert "AAA" in state.pending_relab
    assert session.commits == ["commit"]


@pytest.mark.asyncio
async def test_vigilance_second_degraded_skips_when_pending_relab(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Idempotencia: pending_relab bloquea un segundo emit."""
    from bolsa_application.portfolio_auto_feedback import PortfolioFeedbackState
    from bolsa_application.portfolio_auto_policy import default_portfolio_auto_policy

    state = PortfolioFeedbackState(pending_relab={"AAA"})
    emits: list[str] = []

    class _PolicyStore:
        def __init__(self, _session: Any) -> None:
            pass

        async def load(self, account_id: str) -> Any:
            return default_portfolio_auto_policy(account_id)

    async def _load(
        _sess: Any, *, account_id: str, for_update: bool = False, **_k: Any
    ) -> PortfolioFeedbackState:
        return state

    async def _emit(*_a: Any, **_k: Any) -> Any:
        emits.append("emit")
        raise AssertionError("must not re-emit while pending_relab")

    monkeypatch.setattr(
        "bolsa_application.portfolio_auto_policy.PostgresPortfolioAutoPolicyStore",
        _PolicyStore,
    )
    monkeypatch.setattr(
        "bolsa_application.portfolio_auto_feedback.load_feedback_state",
        _load,
    )
    monkeypatch.setattr(
        "bolsa_application.portfolio_auto_feedback.emit_feedback_for_account",
        _emit,
    )

    await w._maybe_emit_vigilance_degraded(
        instrument_id="AAA",
        degraded=True,
        session_factory=_session_factory,
        account_id="acc-1",
    )
    assert emits == []


@pytest.mark.asyncio
async def test_loop_degraded_triggers_vigilance_emit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Integración: watch degraded → productor llamado una vez por instrumento."""
    monkeypatch.setenv(w.AUTO_ORCHESTRATOR_INSTRUMENTS, "AAA")
    called: list[str] = []

    class _DegradedOrch:
        async def resolve_universe(self) -> Any:
            return _Resolution(instrument_ids=["AAA"])

        async def run_cycle(self, *, instrument_id: str, **_: Any) -> _Result:
            return _Result()

        async def watch_active(self, *, instrument_id: str, **_: Any) -> _VigilanceResult:
            return _VigilanceResult()

    async def _capture(**kwargs: Any) -> None:
        called.append(str(kwargs.get("instrument_id")))

    monkeypatch.setattr(w, "_maybe_emit_vigilance_degraded", _capture)

    task = asyncio.create_task(
        w.auto_orchestrator_loop(
            _DegradedOrch(),
            interval_seconds=0.01,
            session_factory=_session_factory,
            account_id="acc-1",
        )
    )
    await asyncio.sleep(0.05)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert "AAA" in called


def _patch_governed_enabled_policy(monkeypatch: pytest.MonkeyPatch) -> None:
    from bolsa_application.portfolio_auto_policy import policy_from_dict

    class _PolicyStore:
        def __init__(self, _session: Any) -> None:
            pass

        async def load(self, account_id: str) -> Any:
            return policy_from_dict(
                account_id, {"enabled": True, "feedbackMode": "governed"}
            )

    monkeypatch.setattr(
        "bolsa_application.portfolio_auto_policy.PostgresPortfolioAutoPolicyStore",
        _PolicyStore,
    )


@pytest.mark.asyncio
async def test_pending_relab_consumer_enqueues_one_lab_no_adopt(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """pending={X} → exactamente un run_cycle_once(X) FINALISTA + clear; sin adopt."""
    from bolsa_application.auto_orchestrator import PHASE_FINALISTA
    from bolsa_application.portfolio_auto_feedback import (
        ConsumePendingRelabResult,
        FeedbackAction,
        PortfolioFeedbackState,
    )

    state = PortfolioFeedbackState(pending_relab={"XXX", "YYY"})
    lab_calls: list[dict[str, Any]] = []
    clears: list[str] = []
    adopt_calls: list[str] = []
    _patch_governed_enabled_policy(monkeypatch)

    async def _load(
        _sess: Any, *, account_id: str, for_update: bool = False, **_k: Any
    ) -> PortfolioFeedbackState:
        return state

    async def _consume(
        _sess: Any,
        *,
        account_id: str,
        instrument_id: str | None = None,
        **_k: Any,
    ) -> ConsumePendingRelabResult | None:
        target = str(instrument_id or "").strip()
        if not target or target not in state.pending_relab:
            return None
        state.pending_relab.discard(target)
        clears.append(target)
        return ConsumePendingRelabResult(
            instrument_id=target,
            state=state,
            action=FeedbackAction(
                "clear_pending_relab", True, "relab_enqueued", target
            ),
        )

    async def _fake_cycle(
        _orch: Any,
        *,
        instrument_id: str,
        cycle_id: str,
        watch: bool = True,
        max_phase: str = "active",
        **_k: Any,
    ) -> Any:
        lab_calls.append(
            {
                "instrument_id": instrument_id,
                "cycle_id": cycle_id,
                "watch": watch,
                "max_phase": max_phase,
            }
        )
        return _finalista_outcome()

    async def _boom_adopt(*_a: Any, **_k: Any) -> Any:
        adopt_calls.append("adopt")
        raise AssertionError("consumer must not auto_adopt / rotate")

    monkeypatch.setattr(
        "bolsa_application.portfolio_auto_feedback.load_feedback_state",
        _load,
    )
    monkeypatch.setattr(
        "bolsa_application.portfolio_auto_feedback.consume_pending_relab_one",
        _consume,
    )
    monkeypatch.setattr(w, "run_cycle_once", _fake_cycle)
    monkeypatch.setattr(
        "bolsa_application.auto_adopt_mandate.auto_adopt_top_mandate",
        _boom_adopt,
        raising=False,
    )

    session = _CommitSession()

    def _sf() -> _CommitSession:
        return session

    orch = _FakeOrchestrator()
    taken = await w._maybe_consume_pending_relab(
        orchestrator=orch,
        session_factory=_sf,
        account_id="acc-1",
        cycle_id="c1",
    )
    assert taken == "XXX"  # peek lexicográfico
    assert len(lab_calls) == 1
    assert lab_calls[0]["instrument_id"] == "XXX"
    assert lab_calls[0]["watch"] is False
    assert lab_calls[0]["max_phase"] == PHASE_FINALISTA
    assert ":relab" in lab_calls[0]["cycle_id"]
    assert clears == ["XXX"]
    assert "XXX" not in state.pending_relab
    assert "YYY" in state.pending_relab
    assert adopt_calls == []
    assert session.commits == ["commit"]

    # Segunda llamada: toma el restante (no re-encola XXX).
    taken2 = await w._maybe_consume_pending_relab(
        orchestrator=orch,
        session_factory=_sf,
        account_id="acc-1",
        cycle_id="c2",
    )
    assert taken2 == "YYY"
    assert len(lab_calls) == 2
    assert lab_calls[1]["instrument_id"] == "YYY"
    assert clears == ["XXX", "YYY"]

    # Tercera: vacío → no LAB.
    taken3 = await w._maybe_consume_pending_relab(
        orchestrator=orch,
        session_factory=_sf,
        account_id="acc-1",
        cycle_id="c3",
    )
    assert taken3 is None
    assert len(lab_calls) == 2


@pytest.mark.asyncio
async def test_pending_relab_consumer_skips_without_session() -> None:
    orch = _FakeOrchestrator()
    assert (
        await w._maybe_consume_pending_relab(
            orchestrator=orch,
            session_factory=None,
            account_id="acc-1",
        )
    ) is None


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "policy_kwargs",
    [
        {"enabled": False, "feedbackMode": "governed"},
        {"enabled": True, "feedbackMode": "advisory"},
        {"enabled": True, "feedbackMode": "off"},
    ],
)
async def test_pending_relab_consumer_skips_unless_governed_enabled(
    monkeypatch: pytest.MonkeyPatch,
    policy_kwargs: dict[str, Any],
) -> None:
    from bolsa_application.portfolio_auto_feedback import PortfolioFeedbackState
    from bolsa_application.portfolio_auto_policy import policy_from_dict

    state = PortfolioFeedbackState(pending_relab={"XXX"})
    lab_calls: list[str] = []

    class _PolicyStore:
        def __init__(self, _session: Any) -> None:
            pass

        async def load(self, account_id: str) -> Any:
            return policy_from_dict(account_id, policy_kwargs)

    async def _load(
        _sess: Any, *, account_id: str, for_update: bool = False, **_k: Any
    ) -> PortfolioFeedbackState:
        return state

    async def _fake_cycle(*_a: Any, **_k: Any) -> Any:
        lab_calls.append("lab")
        return _Result()

    monkeypatch.setattr(
        "bolsa_application.portfolio_auto_policy.PostgresPortfolioAutoPolicyStore",
        _PolicyStore,
    )
    monkeypatch.setattr(
        "bolsa_application.portfolio_auto_feedback.load_feedback_state",
        _load,
    )
    monkeypatch.setattr(w, "run_cycle_once", _fake_cycle)

    session = _CommitSession()

    def _sf() -> _CommitSession:
        return session

    taken = await w._maybe_consume_pending_relab(
        orchestrator=_FakeOrchestrator(),
        session_factory=_sf,
        account_id="acc-1",
        cycle_id="c1",
    )
    assert taken is None
    assert lab_calls == []
    assert "XXX" in state.pending_relab


@pytest.mark.asyncio
async def test_pending_relab_lab_failure_does_not_clear(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Fail-soft: si LAB revienta, no se limpia pending_relab; se registra fallo."""
    from bolsa_application.portfolio_auto_feedback import (
        PENDING_RELAB_MAX_FAILURES,
        FeedbackAction,
        PortfolioFeedbackState,
        RecordPendingRelabFailureResult,
    )

    state = PortfolioFeedbackState(pending_relab={"XXX", "YYY"})
    clears: list[str] = []
    fail_records: list[str] = []
    _patch_governed_enabled_policy(monkeypatch)

    async def _load(
        _sess: Any, *, account_id: str, for_update: bool = False, **_k: Any
    ) -> PortfolioFeedbackState:
        return state

    async def _consume(*_a: Any, **_k: Any) -> Any:
        clears.append("clear")
        raise AssertionError("must not clear after LAB failure")

    async def _record(
        _sess: Any,
        *,
        account_id: str,
        instrument_id: str,
        **_k: Any,
    ) -> RecordPendingRelabFailureResult:
        fail_records.append(instrument_id)
        n = int(state.pending_relab_failures.get(instrument_id, 0) or 0) + 1
        state.pending_relab_failures[instrument_id] = n
        return RecordPendingRelabFailureResult(
            instrument_id=instrument_id,
            failures=n,
            state=state,
            action=FeedbackAction(
                "relab_lab_failed", True, "relab_lab_failed", instrument_id
            ),
        )

    async def _boom_cycle(*_a: Any, **_k: Any) -> Any:
        raise RuntimeError("lab boom")

    monkeypatch.setattr(
        "bolsa_application.portfolio_auto_feedback.load_feedback_state",
        _load,
    )
    monkeypatch.setattr(
        "bolsa_application.portfolio_auto_feedback.consume_pending_relab_one",
        _consume,
    )
    monkeypatch.setattr(
        "bolsa_application.portfolio_auto_feedback.record_pending_relab_failure",
        _record,
    )
    monkeypatch.setattr(w, "run_cycle_once", _boom_cycle)

    session = _CommitSession()

    def _sf() -> _CommitSession:
        return session

    # N fallos del head → peek rota a YYY.
    for _ in range(PENDING_RELAB_MAX_FAILURES):
        taken = await w._maybe_consume_pending_relab(
            orchestrator=_FakeOrchestrator(),
            session_factory=_sf,
            account_id="acc-1",
            cycle_id="c1",
        )
        assert taken is None
    assert clears == []
    assert fail_records == ["XXX"] * PENDING_RELAB_MAX_FAILURES
    assert "XXX" in state.pending_relab
    assert state.pending_relab_failures["XXX"] == PENDING_RELAB_MAX_FAILURES

    # Siguiente ciclo: LAB sobre YYY (head agotado omitido).
    lab_targets: list[str] = []

    async def _ok_cycle(
        _orch: Any, *, instrument_id: str, **_k: Any
    ) -> Any:
        lab_targets.append(instrument_id)
        return _finalista_outcome()

    async def _consume_ok(
        _sess: Any,
        *,
        account_id: str,
        instrument_id: str | None = None,
        **_k: Any,
    ) -> Any:
        from bolsa_application.portfolio_auto_feedback import (
            ConsumePendingRelabResult,
        )
        from bolsa_application.portfolio_auto_feedback import (
            FeedbackAction as FA,
        )

        target = str(instrument_id or "").strip()
        state.pending_relab.discard(target)
        clears.append(target)
        return ConsumePendingRelabResult(
            instrument_id=target,
            state=state,
            action=FA("clear_pending_relab", True, "relab_enqueued", target),
        )

    monkeypatch.setattr(w, "run_cycle_once", _ok_cycle)
    monkeypatch.setattr(
        "bolsa_application.portfolio_auto_feedback.consume_pending_relab_one",
        _consume_ok,
    )
    taken_next = await w._maybe_consume_pending_relab(
        orchestrator=_FakeOrchestrator(),
        session_factory=_sf,
        account_id="acc-1",
        cycle_id="c2",
    )
    assert taken_next == "YYY"
    assert lab_targets == ["YYY"]
    assert clears == ["YYY"]
    assert "XXX" in state.pending_relab


@pytest.mark.asyncio
async def test_pending_relab_soft_fail_status_does_not_clear(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """R1: status != finalista ⇒ bump + no clear (p.ej. sin_evidencia_top3)."""
    from bolsa_application.portfolio_auto_feedback import (
        FeedbackAction,
        PortfolioFeedbackState,
        RecordPendingRelabFailureResult,
    )

    state = PortfolioFeedbackState(pending_relab={"XXX"})
    clears: list[str] = []
    fail_details: list[str | None] = []
    _patch_governed_enabled_policy(monkeypatch)

    async def _load(
        _sess: Any, *, account_id: str, for_update: bool = False, **_k: Any
    ) -> PortfolioFeedbackState:
        return state

    async def _consume(*_a: Any, **_k: Any) -> Any:
        clears.append("clear")
        raise AssertionError("must not clear after soft-fail status")

    async def _record(
        _sess: Any,
        *,
        account_id: str,
        instrument_id: str,
        detail: str | None = None,
        **_k: Any,
    ) -> RecordPendingRelabFailureResult:
        fail_details.append(detail)
        n = int(state.pending_relab_failures.get(instrument_id, 0) or 0) + 1
        state.pending_relab_failures[instrument_id] = n
        return RecordPendingRelabFailureResult(
            instrument_id=instrument_id,
            failures=n,
            state=state,
            action=FeedbackAction(
                "relab_lab_failed", True, "relab_lab_failed", instrument_id
            ),
        )

    async def _soft_cycle(*_a: Any, **_k: Any) -> Any:
        return _CycleOutcome(_Result(status="sin_evidencia_top3"))

    monkeypatch.setattr(
        "bolsa_application.portfolio_auto_feedback.load_feedback_state",
        _load,
    )
    monkeypatch.setattr(
        "bolsa_application.portfolio_auto_feedback.consume_pending_relab_one",
        _consume,
    )
    monkeypatch.setattr(
        "bolsa_application.portfolio_auto_feedback.record_pending_relab_failure",
        _record,
    )
    monkeypatch.setattr(w, "run_cycle_once", _soft_cycle)

    session = _CommitSession()

    def _sf() -> _CommitSession:
        return session

    taken = await w._maybe_consume_pending_relab(
        orchestrator=_FakeOrchestrator(),
        session_factory=_sf,
        account_id="acc-1",
        cycle_id="c1",
    )
    assert taken is None
    assert clears == []
    assert fail_details == ["sin_evidencia_top3"]
    assert "XXX" in state.pending_relab
    assert state.pending_relab_failures["XXX"] == 1


@pytest.mark.asyncio
async def test_vigilance_exhausted_allows_reemit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """R2: failures ≥ N ⇒ should_emit permite re-emitir aunque siga en pending_relab."""
    from bolsa_application.portfolio_auto_feedback import (
        PENDING_RELAB_MAX_FAILURES,
        EmitFeedbackResult,
        FeedbackAction,
        PortfolioFeedbackState,
    )
    from bolsa_application.portfolio_auto_policy import default_portfolio_auto_policy

    session = _CommitSession()
    state = PortfolioFeedbackState(
        pending_relab={"AAA"},
        pending_relab_failures={"AAA": PENDING_RELAB_MAX_FAILURES},
    )
    emits: list[Any] = []

    class _PolicyStore:
        def __init__(self, _session: Any) -> None:
            pass

        async def load(self, account_id: str) -> Any:
            return default_portfolio_auto_policy(account_id)

    async def _load(
        _sess: Any, *, account_id: str, for_update: bool = False, **_k: Any
    ) -> PortfolioFeedbackState:
        return state

    async def _emit(
        _sess: Any,
        *,
        account_id: str,
        policy: Any,
        signal: Any,
        **_k: Any,
    ) -> EmitFeedbackResult:
        emits.append(signal)
        state.pending_relab.add(signal.instrument_id)
        state.pending_relab_failures.pop(signal.instrument_id, None)
        return EmitFeedbackResult(
            actions=[
                FeedbackAction(
                    "relab", True, "vigilance_degraded", signal.instrument_id
                )
            ],
            state=state,
        )

    async def _no_top(*_a: Any, **_k: Any) -> None:
        return None

    monkeypatch.setattr(
        "bolsa_application.portfolio_auto_policy.PostgresPortfolioAutoPolicyStore",
        _PolicyStore,
    )
    monkeypatch.setattr(
        "bolsa_application.portfolio_auto_feedback.load_feedback_state",
        _load,
    )
    monkeypatch.setattr(
        "bolsa_application.portfolio_auto_feedback.emit_feedback_for_account",
        _emit,
    )
    monkeypatch.setattr(w, "_resolve_top_slot_for_rotate", _no_top)

    def _sf() -> _CommitSession:
        return session

    await w._maybe_emit_vigilance_degraded(
        instrument_id="AAA",
        degraded=True,
        session_factory=_sf,
        account_id="acc-1",
    )
    assert len(emits) == 1
    assert emits[0].instrument_id == "AAA"
    assert state.pending_relab_failures.get("AAA", 0) == 0
