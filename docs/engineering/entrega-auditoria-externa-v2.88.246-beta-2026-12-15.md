# Entrega para auditoría externa — `v2.88.246-beta`

> **Objeto entregado:** package `2.11.246-beta` (tag `v2.88.246-beta`).
> Corrector mypy (`pool_k` None narrowing) sobre `.245` + Mode B score
> `LAB_SCORE_METHOD=trial_score_cpcv_v1` (CPCV multi-fold ligero + holdout/IS
> fallback + K penalty) + sync docs/ADR.
> **Para quién:** auditor externo desde GitHub sin historia de chat.
> **Base previa (ROJO citado):** tip `v2.88.245-beta` · python mypy
> (`dia_d_sim_lab_score.py` `arg-type`) — Release tag CI
> [49414044046](https://github.com/jvelasca/Bolsa_V1/actions/runs/49414044046).
> **Premisa:** **DINERO VIRTUAL** · Worker Sim Walk **OFF**.

---

## 0. Qué recibe el auditor

| Afirmación | Procedencia |
| --- | --- |
| Package `2.11.246-beta` | `package.json` |
| mypy `pool_k` narrowing | `dia_d_sim_lab_score` |
| Score Mode B: `trial_score_cpcv_v1` + K penalty | `dia_d_sim_lab_score` + helpers walk |
| Fallback holdout OOS / IS | mismo |
| Docs/ADR tip `.246` | evidence + ADR-056 + CURRENT_SYSTEM |
| Worker Sim Walk **OFF** | default config |
| Alembic head `074` | sin migración |
| DINERO VIRTUAL | PROJECT_PREMISES §7.5 |

---

## 1. Índice

| Documento | Qué es |
| --- | --- |
| [`evidence/v2.88.246/README.md`](./evidence/v2.88.246/README.md) | Qué sella + deuda |
| [`evidence/v2.88.246/residual-out-of-scope.md`](./evidence/v2.88.246/residual-out-of-scope.md) | Residual OUT OF SCOPE + next owners |
| [`evidence/v2.88.245/README.md`](./evidence/v2.88.245/README.md) | Padre (mypy ROJO + honesty) |
| [`CHANGELOG.md`](../../CHANGELOG.md) §`2.11.246` | Declaración |
| [`adr/056-dia-d-sim-walk.md`](../adr/056-dia-d-sim-walk.md) | Score CURRENT CPCV v1 |

---

## 2. Cómo obtener el objeto

```bash
git clone https://github.com/jvelasca/Bolsa_V1.git
cd Bolsa_V1
git fetch --tags
git checkout v2.88.246-beta
```

Diff a revisar: `v2.88.245-beta` → `v2.88.246-beta`.

---

## 3. Diff conceptual `.245` → `.246`

1. Corrector mypy: `pool_k is not None` → `k_eff = int(pool_k)` antes de penalty.
2. Score Mode B sellado: `LAB_SCORE_METHOD=trial_score_cpcv_v1` (media OOS CPCV
   ligera `cpcv_groups=4`) + fallback holdout/IS + K penalty; tests.
3. Sync evidence/entrega/ADR/CURRENT_SYSTEM al tip `.246`.

---

## 4. Qué no certifica

**OUT OF SCOPE for `.246`** (producto follow-on; no parte del sello CPCV/mypy):
[`evidence/v2.88.246/residual-out-of-scope.md`](./evidence/v2.88.246/residual-out-of-scope.md).

- TradingCost venue/broker más allá de `REFERENCE_COSTS` → next: fricción.
- Cerrar residual cupos S3–S6 operativos (fill-day / `reserved≈0`) → next:
  paridad Sim Walk ↔ AUTO.
- Activar worker Sim Walk / cache cross-process (hoy process-local) / workers
  AUTO / LIVE → next: worker-ON.
- LAB optimize completo (grid / PBO CSCV / purge-embargo).

---

## 5. Gates / CI (cita)

```
Padre Release tag CI v2.88.245-beta — run 49414044046 — FAILURE
  python (ruff/imports/mypy/pytest offline) — mypy:
    dia_d_sim_lab_score.py arg-type (int | None → int)
  → corrector esperado en este tip .246
CI de este tip: pendiente tras tag/push (no force-move).
```

---

## 6. Prompt corto

```
Audita v2.88.246-beta (2.11.246-beta). Diff .245→.246:
1) mypy pool_k narrowing en dia_d_sim_lab_score.
2) Score Mode B sellado: trial_score_cpcv_v1 + K penalty; holdout/IS fallback.
3) Docs/ADR tip; worker OFF; DINERO VIRTUAL; head 074.
4) Residual: TradingCost beyond REFERENCE_COSTS; cupos S3–S6; worker-ON cache.
Expediente: entrega-auditoria-externa-v2.88.246-beta-2026-12-15.md
Evidence: evidence/v2.88.246/README.md
```

---

## 7. Cita tip

| Campo | Valor |
| --- | --- |
| Funcional + sello | *(pending commit)* — `feat(sim-walk): seal 2.11.246-beta mypy + CPCV score` |
| Pin window | *(post-commit)* `pnpm window:pin` → `chore(window): re-ancla pin PAPER al tip sello 2.11.246-beta` |
| Tag `v2.88.246-beta` | pendiente tras pin/freeze |
