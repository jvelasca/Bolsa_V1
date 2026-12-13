# Entrega para auditoría externa — `v2.88.231-beta`

> **Objeto entregado:** package `2.11.231-beta` (tag `v2.88.231-beta` cuando CI
> verde). Sim Walk **S4.1** (harden post-S4).
> **Para quién:** auditor externo desde GitHub sin historia de chat.
> **Base previa auditada (PASS):** tag `v2.88.230-beta` · Release tag CI
> [49144819441](https://github.com/jvelasca/Bolsa_V1/actions/runs/49144819441) verde
> (frontend + certify).

---

## 0. Qué recibe el auditor

| Afirmación | Procedencia |
| --- | --- |
| Package `2.11.231-beta` | `package.json` |
| Política activa resuelta en worker | `dia_d_sim_run_worker._resolve_pack` |
| POST sin policy válido | `normalize_sim_run_payload` |
| Selector saved + 404 | `sim-walk-panel.tsx` + `create_dia_d_sim_run` |
| Polling acotado | `simWalkRefetchIntervalMs` |
| Cancel con error | `sim-walk-cancel` / `sim-walk-cancel-error` |
| Worker Sim Walk **OFF** | `DIA_D_SIM_RUN_WORKER_ENABLED=false` |
| Alembic head `074_dia_d_sim_runs` | sin migración nueva |
| Padre PASS | tag `v2.88.230-beta` |

---

## 1. Índice del expediente

| Documento | Qué es |
| --- | --- |
| [`evidence/v2.88.231/README.md`](./evidence/v2.88.231/README.md) | Qué sella / invariantes |
| [`CHANGELOG.md`](../../CHANGELOG.md) §`2.11.231-beta` | Declaración del acto |
| [`CURRENT_SYSTEM.md`](../CURRENT_SYSTEM.md) AsOf tip | Estado vivo |
| [`adr/056-dia-d-sim-walk.md`](../adr/056-dia-d-sim-walk.md) | Decisión + fases |
| Código | `apps/web/src/features/auto-sim-walk/` + worker/route |
| Tests | `sim-walk-panel.test.tsx`, `sim-walk-model.test.ts`, pytest normalize/worker |

---

## 2. Cómo obtener el objeto

Cuando el tag esté publicado y el CI verde:

```bash
git clone https://github.com/jvelasca/Bolsa_V1.git
cd Bolsa_V1
git fetch --tags
git checkout v2.88.231-beta
```

Hasta entonces: tip `main` en el commit del sello (citar SHA en §7 tras el tag).

---

## 3. Qué certifica este acto

1. El cliente puede encolar Modo A **sin** copiar la política activa; el servidor
   la resuelve al ejecutar.
2. El selector de políticas guardadas evita IDs libres; un ID inexistente falla
   en el POST (404), no solo en el worker.
3. Un run `queued` no provoca poll infinito: tras 5 min se pausa el refetch.
4. Cancelar un run muestra error si falla y deshabilita el botón mientras corre.
5. Se mantiene S4: banner hindsight, no `simulate_saved_policy`, worker OFF.

---

## 4. Qué no certifica

- Activar el worker en ningún entorno.
- Play/pausa automático del reproductor.
- Vista de `decisionContrast` / contraste libro real en UI.
- S5 Modo B; S6 compare / promote-enable.
- Fencing de progreso; `TradingCost`; edge real.
- LIVE / workers AUTO ON.

---

## 5. Gates locales (pre-tag)

```
vitest auto-sim-walk + auto-sistema-page → 20 passed
pytest normalize missing policy + resolve_pack active → 2 passed
```

---

## 6. Premisas

DINERO VIRTUAL · [PROJECT_PREMISES §7.5](../PROJECT_PREMISES.md).

---

## 6b. Prompt copiable para el auditor

```
Audita el tag v2.88.231-beta (package 2.11.231-beta) de Bolsa_V1
cuando el Release tag CI esté VERDE.
Base previa PASS: v2.88.230-beta (certify 49144819441).

Alcance: Sim Walk S4.1 (política activa en servidor, selector saved,
tope de polling, cancel con error). Sin migración (head 074). Worker OFF.

Verifica:
1) POST sin policy/savedPolicyId válido; worker resuelve política activa.
2) Selector de políticas guardadas; ID desconocido → 404 en POST.
3) Polling de queued/running acotado; aviso si se pausa en cola.
4) Cancel con error visible y botón disabled en pending.
5) Cliente no copia DTO de política activa; no usa simulate_saved_policy.

Expediente: docs/engineering/entrega-auditoria-externa-v2.88.231-beta-2026-12-13.md
Evidence: docs/engineering/evidence/v2.88.231/README.md
ADR: docs/adr/056-dia-d-sim-walk.md
```

---

## 7. Cita POST-TAG

| Campo | Valor |
| --- | --- |
| Funcional / sello | `1b7da50b` — `feat(sim-walk): sello 2.11.231-beta — S4.1 política servidor, selector, poll y cancel` |
| Window pin | `1b35a648` |
| Tag `v2.88.231-beta` | https://github.com/jvelasca/Bolsa_V1/releases/tag/v2.88.231-beta |
| Release tag CI | [49163977236](https://github.com/jvelasca/Bolsa_V1/actions/runs/49163977236) **Success** (certify verde) |

```bash
git checkout v2.88.231-beta
```
