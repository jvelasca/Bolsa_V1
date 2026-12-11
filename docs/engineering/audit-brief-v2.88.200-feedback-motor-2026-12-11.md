# Brief de auditoría externa — `2.11.200-beta` / `v2.88.200`

> **Objeto:** sello **Fase 2 slice A** — Feedback → motor AUTO (ADR-054).
> **Naturaleza:** guía de ataque read-only para el auditor. **No** es el veredicto.
> **Premisas:** DINERO VIRTUAL · workers AUTO **OFF** · sin broker real.

---

## 0. Cómo obtener el objeto

```bash
git fetch origin
git checkout origin/main   # tip debe ser el commit del sello 2.11.200 (+ eventual chore window)
# package.json → "2.11.200-beta"
```

Diff útil: `git log --oneline origin/main ^<commit-prev-199>` y
`git diff c68896a4..HEAD` (o el tip previo a este sello).

Expediente en árbol:

| Doc | Rol |
| --- | --- |
| [evidence/v2.88.200](./evidence/v2.88.200/README.md) | Qué sella / gates |
| [ADR-054](../adr/054-portfolio-auto-self-feeding.md) | Decisión + roadmap + nota G1 |
| [CHANGELOG](../../CHANGELOG.md) §`2.11.200-beta` | Declaración del acto |

---

## 1. Qué declara el sello (atacar esto)

1. **Rehidratación durable:** `rehydrate_feedback_state` / `load_feedback_state` reconstruyen
   `buy_frozen`, `weights` y `pending_relab` solo desde eventos `applied=True`, orden ASC.
2. **Motor consume freeze:** `plan_v2_tick(..., portfolio_feedback=…)` veta BUY con
   `portfolio_buy_frozen` (estrategia, instrumento o `__portfolio__`).
3. **Motor consume pesos:** `weight_for` → `feedback_weight_multiplier` escala
   `max_risk_per_trade_pct`; bandas EUR de la política siguen clipando.
4. **Fail-closed:** `portfolio_feedback_load_failed` → `portfolio_auto_feedback_unavailable`.
5. **`feedbackMode=off`:** estado ignorado (Δ = Fase 0).
6. **Worker:** rehidrata por tick (misma sesión que la política) y pasa el estado al plan.
7. **API:** primera carga ya no parte de dict vacío; rehidrata desde BD.
8. **UI:** banner si `enabled=false` («AUTO sin política activa»).

**No declara:** productores automáticos; presupuesto día/semana; rebalanceo; optimizador ON;
hotfix G1 allowlist; simulador multi-día.

---

## 2. Puntos de ataque (prioridad)

| ID | Pregunta | Rutas |
| --- | --- | --- |
| A1 | ¿El fold de rehydrate coincide con lo que `apply_feedback_signal` escribe en BD (claves sid / `__portfolio__` / payload.weightMultiplier)? | `portfolio_auto_feedback.py` |
| A2 | ¿El worker lee de verdad la sesión y falla cerrado si revienta? ¿Camino hermético sigue Δ=0? | `auto_simulation_worker.py` `_v2_load_portfolio_feedback` |
| A3 | ¿`plan_v2_tick` aplica freeze **antes** de reservar/aprobar y el peso **después** del merge de política? | `auto_v2_entry.py` |
| A4 | ¿`strategy_version` de la señal cuadra con `strategyDefinitionId` del freeze? Hueco de identidad. | `entry_is_buy_frozen` + `V2Signal` |
| A5 | ¿`feedbackMode=off` / `advisory` (eventos `applied=False`) no mueven el motor? | apply + rehydrate + tick |
| A6 | ¿La caché API `_FEEDBACK_HYDRATED` puede quedar **stale** frente a otro proceso/worker que aplique señales? | `routes/portfolio_auto_feedback.py` |
| A7 | G1 (deuda declarada): ¿sigue sin haber path de venta por `opening_decision`+política? Confirmar que no hay regresión. | `opening_permission.py` + callers |
| A8 | Tests: ¿cubren freeze, load_failed, mode=off, peso escala notional, rehydrate? ¿Falta integración worker? | `test_portfolio_auto_feedback*.py` |

---

## 3. Comandos sugeridos (local)

```bash
uv run --no-sync pytest \
  packages/py/application/tests/test_portfolio_auto_feedback.py \
  packages/py/application/tests/test_portfolio_auto_feedback_motor_wire.py \
  packages/py/application/tests/test_portfolio_auto_policy_motor_wire.py -q

# Opcional más ancho:
uv run --no-sync pytest packages/py/application/tests -k "auto or opening or portfolio" -q
```

No exigen suite completa ni web ni gates de ventana para el brief; el auditor decide.

---

## 4. Preguntas abiertas al propietario (no bloquean el veredicto del sello)

1. ¿Prioridad siguiente: productores (2b), sizing Fase 1, o simulador DÍA-D (Fase 3)?
2. ¿La identidad freeze debe anclarse a `strategy_definition_id` durable o basta `strategy_version`?
3. ¿Caché in-process de la API es aceptable o hace falta invalidación / SoT solo-BD por request?

---

## 5. Formato de respuesta pedido al auditor

- Veredicto del alcance declarado (PASS / PASS con observaciones / FAIL).
- Hallazgos numerados con `ruta:línea` y severidad.
- Qué ejecutó (tests / solo lectura).
- Qué queda abierto respecto a ADR-054 (1, 2b, 3–5, G1).
