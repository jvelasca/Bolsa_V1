# Entrega para auditoría externa — `v2.88.219-beta`

> **Objeto entregado:** tag anotado `v2.88.219-beta` sobre `main` (package `2.11.219-beta`).
> **Naturaleza:** sello **Sim Walk S2.1** ADR-056 — proveedor PIT + métricas de reparto/vetos + decision-diff.
> **Para quién:** auditor externo desde GitHub sin historia de chat.
> **Base previa auditada:** tip `2.11.218` / commit `7b9a73a8` (S1.1+S2 PASS con observaciones; límite 6 abierto).

---

## 0. Qué recibe el auditor

| Afirmación | Procedencia |
| --- | --- |
| Package `2.11.219-beta` | `package.json` |
| Schema `dia-d-sim-walk-v4` | `bolsa_application.dia_d_sim_walk.SCHEMA_VERSION` |
| Alembic head `073_pap_policy_saved` | tip vigente (sin migración en este sello) |
| Límite 6 ADR-056 cerrado (PIT prod) | ADR-056 · evidence `v2.88.219` |
| Workers AUTO OFF · DINERO VIRTUAL | PROJECT_PREMISES §7.5 |
| Base remota previa | `7b9a73a8` / tip `2.11.218` (tags `v2.88.217`/`v2.88.218` no existían al auditar S1.1+S2) |

---

## 1. Índice del expediente

| Documento | Qué es |
| --- | --- |
| [`evidence/v2.88.219/README.md`](./evidence/v2.88.219/README.md) | Qué sella / fuera de alcance / gates |
| [`CHANGELOG.md`](../../CHANGELOG.md) §`2.11.219-beta` | Declaración del acto |
| [`CURRENT_SYSTEM.md`](../CURRENT_SYSTEM.md) AsOf tip | Estado vivo |
| [`adr/056-dia-d-sim-walk.md`](../adr/056-dia-d-sim-walk.md) | Decisión S2.1 + límites |
| [`adr/054-portfolio-auto-self-feeding.md`](../adr/054-portfolio-auto-self-feeding.md) | Roadmap padre (queda S3–S6) |
| Código | `dia_d_sim_signal_provider.py`, `dia_d_sim_walk_metrics.py`, `dia_d_sim_walk.py` |
| Runner | `apps/api-python/scripts/v2_219_dia_d_sim_walk_s21.py` |

---

## 2. Cómo obtener el objeto

```bash
git clone https://github.com/jvelasca/Bolsa_V1.git
cd Bolsa_V1
git fetch --tags
git checkout v2.88.219-beta
```

---

## 3. Qué certifica este acto

1. **`FrozenExecutableSimSignalProvider`:** señales PIT con executables congelados Mode A vía `evaluate_strategy_last_bar` + warmup fail-closed; no-lookahead sobre barras `≤ D`.
2. **Métricas S2.1 en artefacto:** turnover, hitRate, avgExposure/avgCashWeight, concentration (HHI + maxWeight valor/sector), vetoHistogram, quotaUtilization, closedRoundTrips; huecos → `None` / `available=false`.
3. **`decisionContrast`:** diff fills sim vs fills reales alineado por **día de fill** (no decide-vs-decide).
4. **Honestidad:** `rf=0` en Sharpe; cupos al día de fill + `reserved≈0`; stop → SELL en `open(D+1)` (gap).
5. **Runner headless** operable (`--demo` / `--input-json` / `--account-id`) sin API/UI.
6. **Schema** `dia-d-sim-walk-v4`; hereda S2 (retorno/DD/Sharpe/B&H/contraste C equity).

---

## 4. Qué no certifica

- `TradingCost` / comisiones (límite 5; solo slippage bps).
- S3 API async / tabla runs, S4 UI, S5 Mode B + feedback, S6 compare/promote-enable.
- Calidad de selección de estrategias en Mode A (`hindsight`).
- Decide-vs-decide real (no hay journal `approved*` durable).
- LIVE / workers ON / rentabilidad.
- Cierre de P2, N6, N7, G1, Q3, Q4, Q6 ni S3–S6 de cupos reales.

### Ruido conocido del filtro amplio (ajeno a S2.1)

| Fallo | Nota |
| --- | --- |
| `test_every_owner_reason_code_is_declared_exactly_once` (`portfolio_feedback_weight_noop`) | Preexistente / no tocado por este sello |
| `test_alembic_exactly_one_global_head` espera `072` vs head real `073` | Ancla stale; tip ya declara `073` desde sellos previos |

---

## 5. Gates locales (pre-tag)

```
pytest test_dia_d_sim_walk.py + test_dia_d_sim_walk_metrics.py + test_dia_d_sim_signal_provider.py
(+ test_portfolio_auto_policy_saved.py en la misma corrida de sello)
→ 45 passed

uv run --no-sync python apps/api-python/scripts/v2_219_dia_d_sim_walk_s21.py --demo
→ schemaVersion dia-d-sim-walk-v4
```

---

## 6. Prompt copiable para el auditor

```
Audita el tag v2.88.219-beta (package 2.11.219-beta) de Bolsa_V1.

Alcance: Sim Walk S2.1 (ADR-056) — FrozenExecutableSimSignalProvider PIT,
métricas de reparto/vetos/round-trips, decisionContrast fill-day, schema v4,
runner headless. Base previa: 7b9a73a8 (S1.1+S2 PASS con observaciones; límite 6 abierto).

Verifica:
1) Límite 6 cerrado de verdad (proveedor prod + tests no-lookahead/warmup).
2) Métricas S2.1 no inventan ceros (None / available=false).
3) decisionContrast alinea por fill-day y lo declara.
4) Honestidad rf=0, cupos fill-day, stop open(D+1).
5) No hay API/UI ni TradingCost colados como cerrados.
6) Evidence v2.88.219 + CHANGELOG 2.11.219 coherentes con el tip.

Fuera de alcance: S3–S6, TradingCost, Mode B, LIVE, los 2 fallos ajenos del filtro amplio.

Devuelve: PASS / PASS con observaciones / FAIL, con hallazgos priorizados.
```

---

## 7. Publicación (POST-TAG)

| Paso | Valor |
| --- | --- |
| Tag anotado | `v2.88.219-beta` |
| Commit | sello funcional `cd303f25`; tip del tag = `git rev-list -n1 v2.88.219-beta` |
| GitHub Release | https://github.com/jvelasca/Bolsa_V1/releases/tag/v2.88.219-beta |
| Release tag CI | _(citar run `certify` cuando GREEN)_ |
