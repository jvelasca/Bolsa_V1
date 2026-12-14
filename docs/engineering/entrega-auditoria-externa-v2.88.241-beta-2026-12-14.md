# Entrega para auditoría externa — `v2.88.241-beta`

> **Objeto entregado:** package `2.11.241-beta` (tag `v2.88.241-beta` cuando CI
> verde). Cierre ADR-056: S5.2 Mode B producto + S6 + deuda fencing/policy.
> **Para quién:** auditor externo desde GitHub sin historia de chat.
> **Base previa (PASS):** tip `v2.88.240-beta` · Release tag CI
> [49323724066](https://github.com/jvelasca/Bolsa_V1/actions/runs/49323724066).

---

## 0. Qué recibe el auditor

| Afirmación | Procedencia |
| --- | --- |
| Package `2.11.241-beta` | `package.json` |
| API acepta `mode=B` | `normalize_sim_run_payload` + tests |
| Pack Mode B + PIT rescore + scoreFailures | `execute_sim_walk_pack` / `run_mode_b` |
| UI A/B + banner walk-forward | `sim-walk-panel` / honesty |
| S6 compare + promote confirmado (armed=false) | `sim-walk-compare` / `sim-walk-promote` |
| Fencing progress/heartbeat | repo + worker + tests |
| Sanitize policy POST | `sanitize_policy_knobs` |
| Sharpe rf=0 / sin TradingCost declarado | metrics notes + UI |
| Worker Sim Walk **OFF** | default config |
| Alembic head `074` | sin migración |

---

## 1. Índice

| Documento | Qué es |
| --- | --- |
| [`evidence/v2.88.241/README.md`](./evidence/v2.88.241/README.md) | Qué sella |
| [`evidence/v2.88.240/README.md`](./evidence/v2.88.240/README.md) | Tip PASS previo |
| [`CHANGELOG.md`](../../CHANGELOG.md) §`2.11.241` | Declaración |
| [`adr/056-dia-d-sim-walk.md`](../adr/056-dia-d-sim-walk.md) | Fases S5.2/S6 cerradas |

---

## 2. Cómo obtener el objeto

```bash
git clone https://github.com/jvelasca/Bolsa_V1.git
cd Bolsa_V1
git fetch --tags
git checkout v2.88.241-beta
```

---

## 5. Gates locales (pre-tag)

```
ruff → OK
mypy → 644 files OK
pytest offline → 7310 passed, 1 skipped
vitest auto-sim-walk → 14 passed
```

---

## 6. Prompt corto

```
Audita v2.88.241-beta (2.11.241-beta). Diff .240→.241:
1) S5.2 Mode B API/UI/pack PIT (score ≠ CPCV; scoreFailures; fail-closed).
2) S6 compare + promote con confirmación (armed=false).
3) Fencing progress/heartbeat; sanitize policy; honesty Sharpe/TradingCost.
Checklist: Ruff/Mypy/Pytest offline; worker OFF; head 074.
Expediente: entrega-auditoria-externa-v2.88.241-beta-2026-12-14.md
Evidence: evidence/v2.88.241/README.md
```

---

## 7. Cita tip (pre-CI)

| Campo | Valor |
| --- | --- |
| Funcional + sello | `913c86f3` — `feat(s5.2+s6): cierre ADR-056…` |
| Tag `v2.88.241-beta` | (pendiente push + Release tag CI) |
