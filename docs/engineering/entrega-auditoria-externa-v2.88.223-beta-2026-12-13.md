# Entrega para auditoría externa — `v2.88.223-beta`

> **Objeto entregado:** tag anotado `v2.88.223-beta` sobre `main` (package `2.11.223-beta`).
> **Naturaleza:** Sim Walk **pre-S3** (deuda 219 puntos 3+6) + **S3** API async (ADR-056).
> **Para quién:** auditor externo desde GitHub sin historia de chat.
> **Base previa auditada:** tip `2.11.222-beta` / commit `4335126e` (PASS higiene CI; sin API S3).
> **Tip del tag:** `54174bfa` (docs + window); funcional `8ce556d3`; window `13321d58`.

---

## 0. Qué recibe el auditor

| Afirmación | Procedencia |
| --- | --- |
| Package `2.11.223-beta` | `package.json` |
| Schema `dia-d-sim-walk-v5` | `bolsa_application.dia_d_sim_walk.SCHEMA_VERSION` |
| Alembic head `074_dia_d_sim_runs` | migración `074` + pins PG |
| `edge_basis=constant_binding` | notas artefacto + `signal_eval_stats.edgeBasis` |
| `signal_eval_stats` (fallos por símbolo) | `FrozenExecutableSimSignalProvider` + artefacto |
| API `/dia-d-sim/runs` create/get/list/cancel | rutas + OpenAPI |
| Worker Sim Walk **OFF** por defecto | `DIA_D_SIM_RUN_WORKER_ENABLED=false` |
| Workers AUTO OFF · DINERO VIRTUAL | PROJECT_PREMISES §7.5 |
| Base remota previa | `4335126e` / tip `2.11.222` · tag `v2.88.222-beta` |

---

## 1. Índice del expediente

| Documento | Qué es |
| --- | --- |
| [`evidence/v2.88.223/README.md`](./evidence/v2.88.223/README.md) | Qué sella / invariantes |
| [`CHANGELOG.md`](../../CHANGELOG.md) §`2.11.223-beta` | Declaración del acto |
| [`CURRENT_SYSTEM.md`](../CURRENT_SYSTEM.md) AsOf tip | Estado vivo |
| [`adr/056-dia-d-sim-walk.md`](../adr/056-dia-d-sim-walk.md) | Decisión S3 + límites |
| Código pre-S3 | `dia_d_sim_signal_provider.py`, `dia_d_sim_walk.py` |
| Código S3 | `dia_d_sim_runs.py`, `dia_d_sim_run_repository.py`, `routes/dia_d_sim.py`, `dia_d_sim_run_worker.py` |
| Migración | `074_dia_d_sim_runs.py` |

---

## 2. Cómo obtener el objeto

Cuando el tag esté publicado y el CI verde:

```bash
git clone https://github.com/jvelasca/Bolsa_V1.git
cd Bolsa_V1
git fetch --tags
git checkout v2.88.223-beta
```

Hasta entonces: tip `main` en el commit del sello (ver §7 cuando se cite SHA).

---

## 3. Qué certifica este acto

1. **Punto 3 del 219 (edge):** honestidad `edge_basis=constant_binding` — edge del binding (default 0.5); no mide ranking en Modo A.
2. **Punto 6 del 219 (fallos):** `signal_eval_stats` con `byReason` / `failedSymbols` (`evaluation_failed`, warmup, `no_binding`, …); fail-closed sin BUY inventado.
3. **Schema v5:** `signal_eval_stats`, `aborted`, notas de edge; `run_mode_a(..., should_abort=...)`.
4. **S3 — tabla `dia_d_sim_runs`:** estados queued/running/completed/failed/cancelled; una activa por cuenta.
5. **S3 — API:** `POST/GET /dia-d-sim/runs`, `GET …/{id}`, `POST …/{id}/cancel`; fail-closed cross-account (404).
6. **S3 — worker:** OFF por defecto; cancel cooperativo entre días; cero writes a política activa / libro durable.
7. **Contrato HTTP** regenerado (`openapi.json` + `schema.d.ts`).

---

## 4. Qué no certifica

- S4 UI / reproductor.
- S5 Modo B + feedback cerrado; S6 compare / promote-enable.
- `TradingCost` / comisiones (límite 5).
- Paridad de ranking real del `edge` (declarado stub a propósito).
- Paridad de señales con la ruta operativa completa (punto 4 del 219; fuera de alcance).
- LIVE / workers AUTO ON / rentabilidad.
- Cupos ADR-054 residuales S3–S6; P2, N6, N7, G1.

---

## 5. Gates locales (pre-tag)

```
pytest packages/py/application/tests/test_dia_d_sim_signal_provider.py \
       packages/py/application/tests/test_dia_d_sim_walk.py \
       packages/py/application/tests/test_dia_d_sim_walk_metrics.py \
       packages/py/application/tests/test_dia_d_sim_runs.py \
       packages/py/infrastructure/tests/test_alembic_global_head_and_revision_id_length.py \
       apps/api-python/tests/test_dia_d_bump_guard.py
→ 57 passed

SCHEMA_VERSION == dia-d-sim-walk-v5
alembic head == 074_dia_d_sim_runs
```

---

## 6. Prompt copiable para el auditor

```
Audita el tag v2.88.223-beta (package 2.11.223-beta) de Bolsa_V1
cuando el Release tag CI esté VERDE. Base previa: 4335126e (v2.88.222-beta PASS).

Alcance: Sim Walk pre-S3 + S3 (ADR-056).
- Pre-S3: edge_basis=constant_binding (honestidad, no paridad de ranking);
  signal_eval_stats con fallos por símbolo; schema dia-d-sim-walk-v5.
- S3: migración 074 dia_d_sim_runs; API /dia-d-sim/runs create/get/list/cancel;
  worker OFF por defecto; cancel cooperativo; cero writes a PAP activa / ledger.

Verifica:
1) Puntos 3 y 6 del 219 cerrados de verdad (notas + stats en artefacto; tests).
2) Aislamiento: enqueue/run no muta portfolio_auto_policy ni libro durable.
3) Cancel: queued→cancelled; running→cancelRequested y abort entre días.
4) Idempotencia: una corrida activa por account_id; re-POST no duplica.
5) Fail-closed cross-account (404).
6) Worker gated OFF; Modo A only; dinero VIRTUAL.
7) ORM/tablas alineados con 074 (sin drift de esquema).

Fuera de alcance: S4 UI, S5/S6, TradingCost, edge de ranking real, workers AUTO ON.

Expediente: docs/engineering/entrega-auditoria-externa-v2.88.223-beta-2026-12-13.md
Evidence: docs/engineering/evidence/v2.88.223/README.md
ADR: docs/adr/056-dia-d-sim-walk.md
```

---

## 7. Cita POST-TAG

| Campo | Valor |
| --- | --- |
| Tip commit | `54174bfa` (= tip del tag); funcional `8ce556d3`; window `13321d58` |
| Tag `v2.88.223-beta` | https://github.com/jvelasca/Bolsa_V1/releases/tag/v2.88.223-beta |
| Release tag CI | [49107960202](https://github.com/jvelasca/Bolsa_V1/actions/runs/49107960202) **FAILURE** |
| Resultado | **ROJO** — `python` ruff I001 (8) en ficheros S3; `frontend` timeout flake `dia-d-auto-run.test.tsx` (ajeno) |

### 7.1 Cadena correctora hasta tip verde

El objeto de producto (pre-S3+S3) no cambia; el tip **certificado VERDE** para auditar es
`v2.88.226-beta` / package `2.11.226-beta`.

| Sello | CI | Cierre |
| --- | --- | --- |
| `v2.88.223-beta` | [49107960202](https://github.com/jvelasca/Bolsa_V1/actions/runs/49107960202) ROJO | ruff I001 S3 + flake frontend |
| `v2.88.224-beta` | [49111064690](https://github.com/jvelasca/Bolsa_V1/actions/runs/49111064690) ROJO | mypy `dia_d_sim_runs` |
| `v2.88.225-beta` | [49112974463](https://github.com/jvelasca/Bolsa_V1/actions/runs/49112974463) ROJO | censo scheduler sin `start_dia_d_sim_run_worker` |
| **`v2.88.226-beta`** | [49116564643](https://github.com/jvelasca/Bolsa_V1/actions/runs/49116564643) **VERDE** | tip funcional `b98d99b9` · tip tag `11dd4ade` · certify success |

```bash
git checkout v2.88.226-beta
```

### 7.1 Cadena correctora hasta tip verde

El objeto de producto (pre-S3+S3) no cambia; el tip **certificado VERDE** para auditar es
`v2.88.226-beta` / package `2.11.226-beta`.

| Sello | CI | Cierre |
| --- | --- | --- |
| `v2.88.223-beta` | [49107960202](https://github.com/jvelasca/Bolsa_V1/actions/runs/49107960202) ROJO | ruff I001 S3 + flake frontend |
| `v2.88.224-beta` | [49111064690](https://github.com/jvelasca/Bolsa_V1/actions/runs/49111064690) ROJO | mypy `dia_d_sim_runs` |
| `v2.88.225-beta` | [49112974463](https://github.com/jvelasca/Bolsa_V1/actions/runs/49112974463) ROJO | censo scheduler sin `start_dia_d_sim_run_worker` |
| **`v2.88.226-beta`** | [49116564643](https://github.com/jvelasca/Bolsa_V1/actions/runs/49116564643) **VERDE** | tip funcional `b98d99b9` · tip tag `11dd4ade` · certify success |

```bash
git checkout v2.88.226-beta
```
