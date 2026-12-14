# Entrega para auditoría externa — `v2.88.233-beta`

> **Objeto entregado:** package `2.11.233-beta` (tag `v2.88.233-beta` cuando CI
> verde). Sim Walk **S4.2** (freeze política al encolar) + **S5.0** (Modo B
> skeleton headless).
> **Para quién:** auditor externo desde GitHub sin historia de chat.
> **Base previa auditada (PASS):** tag `v2.88.231-beta` · Release tag CI
> [49163977236](https://github.com/jvelasca/Bolsa_V1/actions/runs/49163977236) verde
> (frontend + certify). Evidence S4.2 intermedia: [`v2.88.232`](./evidence/v2.88.232/README.md).

---

## 0. Qué recibe el auditor

| Afirmación | Procedencia |
| --- | --- |
| Package `2.11.233-beta` | `package.json` |
| Freeze política en POST | `create_dia_d_sim_run` + `policy_knobs_from_active` |
| Strip meta completo | `armedAt`/`updatedAt`/`actor` + cuenta/versión |
| Worker fallback legacy | `_resolve_pack` si payload sin `policy` |
| `run_mode_b` headless | `dia_d_sim_walk.run_mode_b` |
| Rebind stub semanal | `RebindingExecutableSimSignalProvider` + `apply_weekly_rebind_stub` |
| Feedback in-memory | `portfolioFeedback` no null; cero writes PG |
| API/UI Mode A only | `normalize` rechaza `mode=B` |
| Worker Sim Walk **OFF** | `DIA_D_SIM_RUN_WORKER_ENABLED=false` |
| Alembic head `074_dia_d_sim_runs` | sin migración nueva |
| Padre PASS | tag `v2.88.231-beta` |

---

## 1. Índice del expediente

| Documento | Qué es |
| --- | --- |
| [`evidence/v2.88.233/README.md`](./evidence/v2.88.233/README.md) | S5.0 qué sella |
| [`evidence/v2.88.232/README.md`](./evidence/v2.88.232/README.md) | S4.2 freeze |
| [`CHANGELOG.md`](../../CHANGELOG.md) §`2.11.232` + §`2.11.233` | Declaración |
| [`adr/056-dia-d-sim-walk.md`](../adr/056-dia-d-sim-walk.md) | Decisión + fases |
| Código | `dia_d_sim.py`, worker, `dia_d_sim_walk.py`, `dia_d_sim_signal_provider.py` |
| Tests | `test_dia_d_sim_route_freeze.py`, `test_dia_d_sim_mode_b_s50.py` |

---

## 2. Cómo obtener el objeto

Cuando el tag esté publicado y el CI verde:

```bash
git clone https://github.com/jvelasca/Bolsa_V1.git
cd Bolsa_V1
git fetch --tags
git checkout v2.88.233-beta
```

Diff a revisar: `v2.88.231-beta` → `v2.88.233-beta` (incluye S4.2 + S5.0).

---

## 3. Qué certifica este acto

1. La política activa (o saved) se **congela en el POST** y viaja en el payload;
   el worker no depende del valor activo al ejecutar (salvo filas legacy).
2. `policy_knobs_from_active` elimina metadatos de cuenta/auditoría.
3. Existe `run_mode_b` headless con honesty `walk-forward`, rebind semanal
   **stub** (fail-closed `asOf ≤ D`) y `portfolioFeedback` in-memory.
4. El artefacto Mode B declara stub (no mide calidad LAB todavía).
5. Producto cerrado: API/`normalize`/UI siguen Mode A; worker OFF; sin migración.

---

## 4. Qué no certifica

- LAB real / `select_top3` / `auto_adopt` en el hook semanal (S5.1+).
- API o UI `mode=B` / banner walk-forward de producto.
- Round-trip virtual → veredicto DÍA-D → `apply_feedback_signal` completo.
- Play/pausa, vista `decisionContrast`, S6 compare/promote.
- Activar workers; LIVE; `TradingCost`; edge real.

---

## 5. Gates locales (pre-tag)

```
pytest test_dia_d_sim_mode_b_s50 + test_dia_d_sim_walk + signal_provider
     + route_freeze + worker resolve_pack
→ 53 passed
normalize sigue rechazando mode=B
```

---

## 6. Premisas

DINERO VIRTUAL · [PROJECT_PREMISES §7.5](../PROJECT_PREMISES.md).

---

## 6b. Prompt copiable para el auditor

```
Audita el tag v2.88.233-beta (package 2.11.233-beta) de Bolsa_V1
cuando el Release tag CI esté VERDE.
Base previa PASS: v2.88.231-beta (certify 49163977236).
Diff: v2.88.231-beta → v2.88.233-beta (S4.2 freeze + S5.0 Mode B skeleton).

Alcance:
- S4.2: congelar política activa/saved en el POST; strip meta; worker fallback.
- S5.0: run_mode_b headless, rebind semanal stub, portfolioFeedback in-memory.
Sin migración (head 074). Worker OFF. API/UI Mode A only.

Verifica:
1) POST sin policy congela knobs de la activa en el payload al encolar.
2) savedPolicyId válido también congela payload; 404 si no existe.
3) policy_knobs_from_active quita accountId/version/isDefault/armedAt/updatedAt/actor.
4) run_mode_b → honesty walk-forward; Mode A sigue hindsight + feedback null.
5) Rebind solo en frontera ISO; asOf > D no aplica; rebindDigest en hash/notas.
6) Feedback freeze in-memory bloquea approvedBuys; cero writes PG.
7) normalize/API rechazan mode=B; UI no lanza Modo B.

Expediente: docs/engineering/entrega-auditoria-externa-v2.88.233-beta-2026-12-14.md
Evidence: docs/engineering/evidence/v2.88.233/README.md (+ v2.88.232)
ADR: docs/adr/056-dia-d-sim-walk.md
```

---

## 7. Cita POST-TAG

| Campo | Valor |
| --- | --- |
| Funcional / sello | `c9167496` — `feat(sim-walk): sello 2.11.233-beta — S4.2 freeze + S5.0 Modo B skeleton` |
| Corrector CI | `36b24ae2` — BOM UTF-8 + ruff UP037/I001 |
| Window pin | `40e68618` |
| Tag `v2.88.233-beta` | https://github.com/jvelasca/Bolsa_V1/releases/tag/v2.88.233-beta |
| Release tag CI | [49237380576](https://github.com/jvelasca/Bolsa_V1/actions/runs/49237380576) **Success** (certify verde) |

```bash
git checkout v2.88.233-beta
```
