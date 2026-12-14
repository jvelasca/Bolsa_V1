# Entrega para auditoría externa — `v2.88.240-beta`

> **Objeto entregado:** package `2.11.240-beta` (tag `v2.88.240-beta` cuando CI
> verde). Productor headless `score` PIT + closed-loop obs. bajas
> (`79251503`) + corrector mypy. **Sin cable pack/API** (S5.2).
> **Para quién:** auditor externo desde GitHub sin historia de chat.
> **Base previa (PASS):** tip `v2.88.239-beta` · Release tag CI
> [49314413235](https://github.com/jvelasca/Bolsa_V1/actions/runs/49314413235).

---

## 0. Qué recibe el auditor

| Afirmación | Procedencia |
| --- | --- |
| Package `2.11.240-beta` | `package.json` |
| Productor PIT `build_sim_lab_candidates_scored_on_pit_bars` | `dia_d_sim_lab_score.py` + `test_dia_d_sim_lab_score.py` |
| Sin look-ahead (`clamp_bars_as_of` ≤ as_of) | mismo |
| Fail-closed → `score=None`; edge no rankea | mismo + reselector v2 |
| Reset evidencia solo del veredicto tras reweight | `dia_d_sim_walk.py` |
| Lote sin sid → `skipped`/`no_strategy_id` | mismo |
| `ClosedLoopVerdict` Literal; `feedbackActions` aditivo | walk + `dia_d_sim_runs.py` |
| Builder **no** cableado a pack/API | declarado; deuda S5.2 |
| API/UI Mode A only | sin cambio de exposición Mode B |
| Worker Sim Walk **OFF** | `DIA_D_SIM_RUN_WORKER_ENABLED=false` |
| Alembic head `074_dia_d_sim_runs` | sin migración nueva |
| `.239` PASS heredado | tip docs; este sello cierra obs. 1 productor |

---

## 1. Índice del expediente

| Documento | Qué es |
| --- | --- |
| [`evidence/v2.88.240/README.md`](./evidence/v2.88.240/README.md) | Qué sella |
| [`evidence/v2.88.239/README.md`](./evidence/v2.88.239/README.md) | Tip PASS previo |
| [`CHANGELOG.md`](../../CHANGELOG.md) §`2.11.240` | Declaración |
| [`adr/056-dia-d-sim-walk.md`](../adr/056-dia-d-sim-walk.md) | Decisión + fases |
| Código | `dia_d_sim_lab_score.py`, `dia_d_sim_walk.py`, tests |

---

## 2. Cómo obtener el objeto

Cuando el tag esté publicado y el CI verde:

```bash
git clone https://github.com/jvelasca/Bolsa_V1.git
cd Bolsa_V1
git fetch --tags
git checkout v2.88.240-beta
```

---

## 5. Gates locales (pre-tag)

```
uv run ruff check packages/py apps/api-python --config pyproject.toml → OK
uv run mypy … → 644 files OK
pytest job python offline → 7301 passed, 1 skipped
  (Windows local: ignore test_vectorbt_optuna.py / WDAC;
   lint-imports: WDAC local — CI Linux)
```

---

## 6. Prompt corto

```
Audita v2.88.240-beta (2.11.240-beta). Diff .239→.240 / commit 79251503+:
1) Productor PIT score: clamp_bars_as_of ≤ as_of; fail-closed; ≠ CPCV.
2) Closed-loop: reset solo veredicto aplicado; skip sid; Literal; feedbackActions.
3) Builder solo tests — sin cable pack/API (S5.2).
Checklist: Ruff/Mypy/Pytest offline; Mode A only; worker OFF; head 074.
Obs. medias/bajas: in-sample score, scoreFailures, digest cash/costes, perf.
Expediente: entrega-auditoria-externa-v2.88.240-beta-2026-12-14.md
Evidence: evidence/v2.88.240/README.md
```

---

## 7. Cita tip (pre-CI)

| Campo | Valor |
| --- | --- |
| Funcional | `79251503` — productor score PIT headless + closed-loop obs. bajas |
| Sello / bump | `e995ceee` — `feat(s5.1): sello 2.11.240-beta — productor score PIT headless` |
| Tag `v2.88.240-beta` | (pendiente push + Release tag CI) |
