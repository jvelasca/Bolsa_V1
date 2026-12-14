# Entrega para auditoría externa — `v2.88.234-beta`

> **Objeto entregado:** package `2.11.234-beta` (tag `v2.88.234-beta` cuando CI
> verde). Sim Walk **S5.1** — Modo B LAB PIT + feedback cerrado (headless).
> **Para quién:** auditor externo desde GitHub sin historia de chat.
> **Base previa auditada (PASS con observaciones):** tag `v2.88.233-beta` ·
> Release tag CI
> [49237380576](https://github.com/jvelasca/Bolsa_V1/actions/runs/49237380576).

---

## 0. Qué recibe el auditor

| Afirmación | Procedencia |
| --- | --- |
| Package `2.11.234-beta` | `package.json` |
| LAB PIT semanal | `dia_d_sim_lab_reselect` + `run_mode_b(lab_candidates=…)` |
| Feedback cerrado mid-walk | `_apply_closed_loop_on_sell` + `apply_feedback_signal_sync` |
| Stub solo legacy | `rebind_schedule` si no hay `lab_candidates` |
| Bindings UPPER | lookup en proveedor PIT / `rebind` |
| Gate pesos Mode B | `test_run_mode_b_feedback_weights_scale_queued_qty` |
| API/UI Mode A only | `normalize` rechaza `mode=B` |
| Worker Sim Walk **OFF** | `DIA_D_SIM_RUN_WORKER_ENABLED=false` |
| Alembic head `074_dia_d_sim_runs` | sin migración nueva |
| Padre PASS | tag `v2.88.233-beta` |

---

## 1. Índice del expediente

| Documento | Qué es |
| --- | --- |
| [`evidence/v2.88.234/README.md`](./evidence/v2.88.234/README.md) | S5.1 qué sella |
| [`evidence/v2.88.233/README.md`](./evidence/v2.88.233/README.md) | S5.0 skeleton |
| [`CHANGELOG.md`](../../CHANGELOG.md) §`2.11.234` | Declaración |
| [`adr/056-dia-d-sim-walk.md`](../adr/056-dia-d-sim-walk.md) | Decisión + fases |
| Código | `dia_d_sim_lab_reselect.py`, `dia_d_sim_walk.py`, `portfolio_auto_feedback.py` |
| Tests | `test_dia_d_sim_mode_b_s51.py`, `test_dia_d_sim_mode_b_s50.py` |

---

## 2. Cómo obtener el objeto

Cuando el tag esté publicado y el CI verde:

```bash
git clone https://github.com/jvelasca/Bolsa_V1.git
cd Bolsa_V1
git fetch --tags
git checkout v2.88.234-beta
```

Diff a revisar: `v2.88.233-beta` → `v2.88.234-beta` (S5.1).

---

## 3. Qué certifica este acto

1. En frontera de semana ISO, Mode B reselecciona bindings con datos `≤ D`
   (LAB PIT ligero); no depende del schedule stub en el camino nominal.
2. Un round-trip virtual perdedor/ganador muta pesos in-memory vía el mismo
   mapper DÍA-D → `apply_feedback_signal` (sync, sin PG).
3. Artefacto declara LAB PIT (no STUB) + `feedbackActions` cuando aplica.
4. Producto cerrado: API/`normalize`/UI siguen Mode A; worker OFF; sin migración.

---

## 4. Qué no certifica

- API o UI `mode=B` / banner walk-forward (S5.2).
- `select_top3` / `auto_adopt` durable en PG.
- CPCV/LAB completo de producción por semana.
- Play/pausa, vista `decisionContrast`, S6 compare/promote.
- Activar workers; LIVE; `TradingCost`.

---

## 5. Gates locales (pre-tag)

```
pytest test_dia_d_sim_mode_b_s51 + s50 + test_dia_d_sim_walk
     + test_normalize_rejects_mode_b
→ 42 passed
```

---

## 6. Prompt corto para el auditor

```
Audita el tag v2.88.234-beta (package 2.11.234-beta) de Bolsa_V1

Diff: v2.88.233-beta → v2.88.234-beta (S5.1 Mode B LAB PIT + closed-loop feedback).

Checklist:
1) apply_weekly_lab_rebind / ScoreOnPitBarsReselector con barras ≤ D.
2) run_mode_b con lab_candidates: notas LAB PIT, no STUB; digest en hash.
3) Round-trip SELL → reweight_down/up in-memory; feedbackActions en artefacto.
4) Mode A intacto (portfolioFeedback null).
5) normalize/API rechazan mode=B; UI no lanza Modo B.
6) Cero writes PG feedback/mandatos; worker OFF; sin migración.

Expediente: docs/engineering/entrega-auditoria-externa-v2.88.234-beta-2026-12-14.md
Evidence: docs/engineering/evidence/v2.88.234/README.md
ADR: docs/adr/056-dia-d-sim-walk.md
```

---

## 7. Cita tip (pre-CI)

| Campo | Valor |
| --- | --- |
| Funcional / sello | `5aa43f52` — `feat(sim-walk): sello 2.11.234-beta — S5.1 Modo B LAB PIT + feedback cerrado` |
| Window pin | `40b570ea` |
| Tag `v2.88.234-beta` | (pendiente push + Release tag CI) |

```bash
git checkout v2.88.234-beta
```
