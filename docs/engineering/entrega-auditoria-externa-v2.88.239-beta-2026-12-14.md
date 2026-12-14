# Entrega para auditoría externa — `v2.88.239-beta`

> **Objeto entregado:** package `2.11.239-beta` (tag `v2.88.239-beta` cuando CI
> verde). Evidencia closed-loop por veredicto + skip sid vacío + digest LAB
> fijado (obs. 2–3 del PASS `.238`).
> **Para quién:** auditor externo desde GitHub sin historia de chat.
> **Base previa (PASS):** tip `v2.88.238-beta` · Release tag CI
> [49278200925](https://github.com/jvelasca/Bolsa_V1/actions/runs/49278200925).

---

## 0. Qué recibe el auditor

| Afirmación | Procedencia |
| --- | --- |
| Package `2.11.239-beta` | `package.json` |
| Evidencia por veredicto (no mezclar wins/loss) | `dia_d_sim_walk.py` + `test_closed_loop_evidence_is_per_verdict_not_mixed` |
| sid vacío no acumula bajo `""` | mismo + `test_closed_loop_skips_evidence_without_strategy_id` |
| Digest / reselector id fijados | `test_reselector_id_and_lab_candidates_digest_locked` |
| Sin productor real de `score` | declarado; deuda S5.2+ |
| API/UI Mode A only | sin cambio de exposición Mode B |
| Worker Sim Walk **OFF** | `DIA_D_SIM_RUN_WORKER_ENABLED=false` |
| Alembic head `074_dia_d_sim_runs` | sin migración nueva |
| `.238` PASS heredado | tip docs; este sello cierra obs. 2–3 |

---

## 1. Índice del expediente

| Documento | Qué es |
| --- | --- |
| [`evidence/v2.88.239/README.md`](./evidence/v2.88.239/README.md) | Qué sella |
| [`evidence/v2.88.238/README.md`](./evidence/v2.88.238/README.md) | Tip PASS previo |
| [`CHANGELOG.md`](../../CHANGELOG.md) §`2.11.239` | Declaración |
| [`adr/056-dia-d-sim-walk.md`](../adr/056-dia-d-sim-walk.md) | Decisión + fases |
| Código | `dia_d_sim_walk.py`, `test_dia_d_sim_mode_b_s51.py` |

---

## 2. Cómo obtener el objeto

Cuando el tag esté publicado y el CI verde:

```bash
git clone https://github.com/jvelasca/Bolsa_V1.git
cd Bolsa_V1
git fetch --tags
git checkout v2.88.239-beta
```

---

## 5. Gates locales (pre-tag)

```
uv run ruff check packages/py apps/api-python --config pyproject.toml → OK
uv run mypy … → 643 files OK
pytest job python offline → 7295 passed, 1 skipped
  (Windows local: ignore test_vectorbt_optuna.py / WDAC)
```

---

## 6. Prompt corto

```
Audita v2.88.239-beta (2.11.239-beta). Diff .238→.239 / commit 30138217+:
1) Evidencia closed-loop por veredicto: umbral 3 del mismo signo
   (2 wins + 1 loss NO dispara REFUTED).
2) sid vacío/ausente: no cuenta ni emite señal (no pool bajo "").
3) Test digest LAB score-on-pit-bars-v2 fijado.
Checklist: Ruff/Mypy/Pytest offline; Mode A only; worker OFF; head 074.
Obs. 1 (.238) sigue abierta: sin productor real de score.
Expediente: entrega-auditoria-externa-v2.88.239-beta-2026-12-14.md
Evidence: evidence/v2.88.239/README.md
```

---

## 7. Cita tip (pre-CI)

| Campo | Valor |
| --- | --- |
| Funcional / sello | `(pendiente SHA sello)` — `feat(s5.1): sello 2.11.239-beta — evidencia por veredicto` |
| Tag `v2.88.239-beta` | (pendiente push + Release tag CI) |
