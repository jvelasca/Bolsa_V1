# Entrega para auditoría externa — `v2.88.235-beta`

> **Objeto entregado:** package `2.11.235-beta` (tag `v2.88.235-beta` cuando CI
> verde). Corrector CI sobre S5.1 (Ruff F401 + mypy).
> **Para quién:** auditor externo desde GitHub sin historia de chat.
> **Base previa (producto S5.1, tag NO certificable):** tag `v2.88.234-beta` ·
> Release tag CI
> [49243994333](https://github.com/jvelasca/Bolsa_V1/actions/runs/49243994333)
> (rojo en Ruff). Padre PASS: `v2.88.233-beta` ·
> [49237380576](https://github.com/jvelasca/Bolsa_V1/actions/runs/49237380576).

---

## 0. Qué recibe el auditor

| Afirmación | Procedencia |
| --- | --- |
| Package `2.11.235-beta` | `package.json` |
| F401 corregido | `test_dia_d_sim_mode_b_s51.py` (sin import muerto) |
| Mypy limpio | `run_mode_b` notes tipadas + Redis `close()` |
| Semántica S5.1 intacta | mismo LAB PIT + feedback cerrado que `.234` |
| API/UI Mode A only | sin cambio de exposición Mode B |
| Worker Sim Walk **OFF** | `DIA_D_SIM_RUN_WORKER_ENABLED=false` |
| Alembic head `074_dia_d_sim_runs` | sin migración nueva |
| `.234` ROJO citado | no force-move; supersede con `.235` |

---

## 1. Índice del expediente

| Documento | Qué es |
| --- | --- |
| [`evidence/v2.88.235/README.md`](./evidence/v2.88.235/README.md) | Corrector qué sella |
| [`evidence/v2.88.234/README.md`](./evidence/v2.88.234/README.md) | S5.1 (tag rojo citado) |
| [`CHANGELOG.md`](../../CHANGELOG.md) §`2.11.235` | Declaración |
| [`adr/056-dia-d-sim-walk.md`](../adr/056-dia-d-sim-walk.md) | Decisión + fases |
| Código | `test_dia_d_sim_mode_b_s51.py`, `dia_d_sim_walk.py`, Redis queue/cache/health |

---

## 2. Cómo obtener el objeto

Cuando el tag esté publicado y el CI verde:

```bash
git clone https://github.com/jvelasca/Bolsa_V1.git
cd Bolsa_V1
git fetch --tags
git checkout v2.88.235-beta
```

Diff a revisar: `v2.88.234-beta` → `v2.88.235-beta` (corrector CI).

---

## 3. Qué certifica este acto

1. El job `python` del Release tag CI ya no muere en Ruff por F401 del test S5.1.
2. Mypy del mismo job pasa (tipado Mode B + stubs Redis alineados).
3. Producto S5.1 (LAB PIT + feedback cerrado headless) sin cambio de semántica.
4. Producto cerrado: API/`normalize`/UI siguen Mode A; worker OFF; sin migración.

---

## 4. Qué no certifica

- Hallazgos 2–3 del veredicto `.234` (LAB como CPCV; evidencia multi-trip).
- API o UI `mode=B` / banner walk-forward (S5.2).
- `select_top3` / `auto_adopt` durable en PG.
- Play/pausa, vista `decisionContrast`, S6 compare/promote.
- Activar workers; LIVE; `TradingCost`.

---

## 5. Gates locales (pre-tag)

**Obligatorios** (higiene: el checklist `.234` omitió ruff y el tag quedó rojo):

```
pnpm lint:py
→ All checks passed

pnpm types:py
→ Success: no issues found in 643 source files
```

Confianza (Suite S5):

```
pytest test_dia_d_sim_mode_b_s51 + s50 + test_dia_d_sim_walk
     + test_normalize_rejects_mode_b
→ 42 passed
```

---

## 6. Prompt corto para el auditor

```
Audita el tag v2.88.235-beta (package 2.11.235-beta) de Bolsa_V1

Diff: v2.88.234-beta → v2.88.235-beta (corrector CI: Ruff F401 + mypy).

Checklist:
1) test_dia_d_sim_mode_b_s51 sin import F401 PortfolioFeedbackState.
2) run_mode_b honesty_notes/hash_extra tipados; Redis close() vs aclose.
3) Semántica S5.1 intacta (LAB PIT + feedback cerrado); Mode A only.
4) Gates pre-tag documentan lint:py + types:py.
5) Tag v2.88.234-beta queda ROJO citado (no force-move).
6) Cero writes PG feedback/mandatos; worker OFF; sin migración.

Expediente: docs/engineering/entrega-auditoria-externa-v2.88.235-beta-2026-12-14.md
Evidence: docs/engineering/evidence/v2.88.235/README.md
ADR: docs/adr/056-dia-d-sim-walk.md
```

---

## 7. Cita tip (pre-CI)

| Campo | Valor |
| --- | --- |
| Funcional / sello | `d2dbb11f` — `fix(ci): sello 2.11.235-beta — ruff F401 + mypy S5.1/Redis` |
| Window pin | `d3fbbdba` |
| Tag `v2.88.235-beta` | (pendiente push + Release tag CI) |

```bash
git checkout v2.88.235-beta
```
