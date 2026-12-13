# Entrega para auditoría externa — `v2.88.230-beta`

> **Objeto entregado:** package `2.11.230-beta` (tag `v2.88.230-beta` cuando CI
> verde). Sim Walk **S4** UI.
> **Para quién:** auditor externo desde GitHub sin historia de chat.
> **Base previa auditada (PASS):** tag `v2.88.229-beta` · Release tag CI
> [49141631458](https://github.com/jvelasca/Bolsa_V1/actions/runs/49141631458) verde.

---

## 0. Qué recibe el auditor

| Afirmación | Procedencia |
| --- | --- |
| Package `2.11.230-beta` | `package.json` |
| UI AUTO · Sistema `?tab=sim-walk` | `auto-sistema-page.tsx` + `sim-walk-panel.tsx` |
| Banner hindsight siempre visible | `sim-walk-honesty-banner.tsx` |
| Cliente `list/create/get/cancel` | `apps/web/src/lib/api.ts` |
| Worker Sim Walk **OFF** | `DIA_D_SIM_RUN_WORKER_ENABLED=false` |
| Alembic head `074_dia_d_sim_runs` | sin migración nueva |
| Padre PASS | tag `v2.88.229-beta` |

---

## 1. Índice del expediente

| Documento | Qué es |
| --- | --- |
| [`evidence/v2.88.230/README.md`](./evidence/v2.88.230/README.md) | Qué sella / invariantes |
| [`CHANGELOG.md`](../../CHANGELOG.md) §`2.11.230-beta` | Declaración del acto |
| [`CURRENT_SYSTEM.md`](../CURRENT_SYSTEM.md) AsOf tip | Estado vivo |
| [`adr/056-dia-d-sim-walk.md`](../adr/056-dia-d-sim-walk.md) | Decisión + fases |
| Código | `apps/web/src/features/auto-sim-walk/` |
| Tests | `sim-walk-panel.test.tsx`, `sim-walk-model.test.ts` |

---

## 2. Cómo obtener el objeto

Cuando el tag esté publicado y el CI verde:

```bash
git clone https://github.com/jvelasca/Bolsa_V1.git
cd Bolsa_V1
git fetch --tags
git checkout v2.88.230-beta
```

Hasta entonces: tip `main` en el commit del sello (citar SHA en §7 tras el tag).

---

## 3. Qué certifica este acto

1. El usuario puede encolar un run Modo A desde AUTO · Sistema.
2. La etiqueta **Modo A = retrospectiva (hindsight)** es visible en vacío,
   queued y completed; el resultado no se presenta como el de la cuenta real.
3. El reproductor recorre `dailyCurve` del artefacto; no interpola.
4. El progreso se lee de `progress`; métricas ausentes = hueco.
5. `queued` declara que el worker está apagado.
6. No se llama a `simulate_saved_policy`.

---

## 4. Qué no certifica

- Activar el worker en ningún entorno.
- Playwright E2E integrado (opt-in, no ejecutado).
- S5 Modo B; S6 compare / promote-enable.
- Fencing de progreso; `TradingCost`; edge real.
- LIVE / workers AUTO ON.

---

## 5. Gates locales (pre-tag)

```
vitest auto-sim-walk + auto-sistema-page → 17 passed
```

---

## 6. Prompt copiable para el auditor

```
Audita el tag v2.88.230-beta (package 2.11.230-beta) de Bolsa_V1
cuando el Release tag CI esté VERDE.
Base previa PASS: v2.88.229-beta.

Alcance: Sim Walk S4 UI (lanzamiento, lista, reproductor, detalle).
Sin migración (head 074). Worker sigue OFF.

Verifica:
1) AUTO / Sistema ?tab=sim-walk: formulario POST /api/dia-d-sim/runs modo A;
   no envía barsSource ni barsBySymbol.
2) Banner «Modo A = retrospectiva (hindsight)» visible siempre.
3) Progreso desde progress; dailyCurve sin interpolar; métricas hueco ≠ 0.
4) queued declara worker apagado.
5) No se usa simulate_saved_policy.

Expediente: docs/engineering/entrega-auditoria-externa-v2.88.230-beta-2026-12-13.md
Evidence: docs/engineering/evidence/v2.88.230/README.md
ADR: docs/adr/056-dia-d-sim-walk.md
```

---

## 7. Cita POST-TAG

| Campo | Valor |
| --- | --- |
| Funcional / sello | `908a325e` — `feat(sim-walk): sello 2.11.230-beta — S4 UI lanzamiento, reproductor y detalle` |
| Window pin | `c06cde46` |
| Tag `v2.88.230-beta` | https://github.com/jvelasca/Bolsa_V1/releases/tag/v2.88.230-beta |
| Release tag CI | _citar cuando el run del tag esté verde_ |

```bash
git checkout v2.88.230-beta
```

---

## 8. Tras PASS → siguiente acto

1. **Este tip (230):** S4 UI. Pendiente de tag/CI.
2. **No** encender el worker sin criterio operativo.
3. Más adelante: S5 (Modo B), S6 (compare), deudas `TradingCost` / edge / fencing.
