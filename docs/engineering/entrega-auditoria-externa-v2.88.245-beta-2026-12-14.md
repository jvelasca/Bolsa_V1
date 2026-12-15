# Entrega para auditoría externa — `v2.88.245-beta`

> **Objeto entregado:** package `2.11.245-beta` (tag `v2.88.245-beta`).
> Corrector `contract:check` (OpenAPI `is_score`) sobre `.244` + roadmap
> Mode B honesty (walk `REFERENCE_COSTS` / schema v6; score holdout OOS + K
> penalty; `SHARPE_RF=0`; UI `labPoolTopK`).
> **Para quién:** auditor externo desde GitHub sin historia de chat.
> **Base previa (ROJO citado):** tip `v2.88.244-beta` · frontend contract
> (`ResearchTrialSort` / `is_score`) — Release tag CI del padre no certifica
> el contract drift cerrado aquí.
> **Estado CI de este tip:** **ROJO citado** — job python
> (ruff/imports/**mypy**/pytest offline) en Release tag CI
> [49414044046](https://github.com/jvelasca/Bolsa_V1/actions/runs/49414044046)
> (`dia_d_sim_lab_score.py` `arg-type` `int | None`). Próximo corrector:
> **`2.11.246-beta` / `v2.88.246-beta`**.

---

## 0. Qué recibe el auditor

| Afirmación | Procedencia |
| --- | --- |
| Package `2.11.245-beta` | `package.json` |
| `contract:gen` / OpenAPI tras `is_score` | `openapi.json` / `schema.d.ts` |
| Walk fills = `REFERENCE_COSTS` | `dia_d_sim_walk` + metrics |
| Schema `dia-d-sim-walk-v6` | `SCHEMA_VERSION` |
| `returnBasis=net_reference_costs` | metrics + artefacto |
| Score Mode B al sello: `trial_score_holdout_oos_v1` + K penalty | `dia_d_sim_lab_score` @ tip `5f2e7619` |
| Holdout OOS (25%) / IS fallback | mismo |
| `SHARPE_RF=0` + notas residuales cupos S3–S6 | `dia_d_sim_walk_metrics` |
| UI `labPoolTopK` en create Mode B | `sim-walk-panel` / API |
| Worker Sim Walk **OFF** | default config |
| Alembic head `074` | sin migración |
| Tag **ROJO** mypy | CI [49414044046](https://github.com/jvelasca/Bolsa_V1/actions/runs/49414044046) |

---

## 1. Índice

| Documento | Qué es |
| --- | --- |
| [`evidence/v2.88.245/README.md`](./evidence/v2.88.245/README.md) | Qué sella + deuda |
| [`evidence/v2.88.244/README.md`](./evidence/v2.88.244/README.md) | Padre (contract ROJO) |
| [`CHANGELOG.md`](../../CHANGELOG.md) §`2.11.245` | Declaración |
| [`adr/056-dia-d-sim-walk.md`](../adr/056-dia-d-sim-walk.md) | Schema v6 + honesty |

---

## 2. Cómo obtener el objeto

```bash
git clone https://github.com/jvelasca/Bolsa_V1.git
cd Bolsa_V1
git fetch --tags
git checkout v2.88.245-beta
```

Diff a revisar: `v2.88.244-beta` → `v2.88.245-beta`.

---

## 3. Diff conceptual `.244` → `.245`

1. Regenera contrato OpenAPI/`schema.d.ts` tras sort `is_score` (cierra ROJO
   frontend contract de `.244`).
2. Unifica fricción walk = `REFERENCE_COSTS`; schema `dia-d-sim-walk-v6`;
   `returnBasis=net_reference_costs`.
3. Score Mode B: holdout OOS `trial_score` (+ IS fallback) + K penalty
   `0.25·log(K)`; cache process-local.
4. Contrato Sharpe `SHARPE_RF=0`; notas residuales cupos S3–S6.
5. UI/API: `labPoolTopK` en create Mode B.

---

## 4. Qué no certifica

- CI Release tag **verde** (mypy ROJO; no force-move tip).
- `trial_score_cpcv_v1` (si aparece en working tree post-checkout: **fuera del
  sello** `.245` hasta tip `.246`).
- LAB optimize completo (grid / PBO CSCV / purge-embargo).
- Activar worker Sim Walk / workers AUTO / LIVE.
- Cerrar residual de atribución de cupos S3–S6 (declarado, no resuelto).

### Residual OUT OF SCOPE también para `.246` (producto follow-on)

El tip `.246` cierra mypy + `trial_score_cpcv_v1` / K penalty. **No** cierra:

1. **True `TradingCost`** beyond `REFERENCE_COSTS` / `net_reference_costs`.
2. **Cupos S3–S6** paridad operacional (fill-day / `reserved≈0` vs reserva en
   decisión).
3. **Score cache process-local** → shared/cross-process al encender worker.

Stamp: [`evidence/v2.88.246/residual-out-of-scope.md`](./evidence/v2.88.246/residual-out-of-scope.md).

---

## 5. Gates / CI (cita)

```
Release tag CI v2.88.245-beta — run 49414044046 — FAILURE
  python (ruff/imports/mypy/pytest offline) — mypy:
    dia_d_sim_lab_score.py:181 arg-type (int | None → int)
  certify — skipped/failed por arrastre
  frontend / shared / lifecycle-pg / … — success
```

---

## 6. Prompt corto

```
Audita v2.88.245-beta (2.11.245-beta). Diff .244→.245:
1) contract:gen tras is_score; walk REFERENCE_COSTS; schema dia-d-sim-walk-v6;
   returnBasis=net_reference_costs.
2) Score Mode B sellado: trial_score_holdout_oos_v1 + K penalty; holdout/IS.
3) SHARPE_RF=0; cupos S3–S6 residual declarados; UI labPoolTopK; worker OFF; head 074.
4) Tag ROJO citado: python mypy (run 49414044046). Próximo corrector = 246.
   CPCV v1 en working tree ≠ sello 245.
Expediente: entrega-auditoria-externa-v2.88.245-beta-2026-12-14.md
Evidence: evidence/v2.88.245/README.md
```

---

## 7. Cita tip

| Campo | Valor |
| --- | --- |
| Funcional + sello | `5f2e7619` — `feat(sim-walk): seal 2.11.245-beta contract fix + Mode B honesty roadmap` |
| Pin window | `26dd8737` — `chore(window): re-ancla pin PAPER al tip sello 2.11.245-beta` |
| Tag `v2.88.245-beta` | ROJO mypy · Release tag CI [49414044046](https://github.com/jvelasca/Bolsa_V1/actions/runs/49414044046) |
| Próximo corrector | `2.11.246-beta` / `v2.88.246-beta` |
