# Entrega para auditoría externa — `v2.88.227-beta`

> **Objeto entregado:** tag anotado `v2.88.227-beta` sobre `main` (package `2.11.227-beta`).
> **Tip del tag:** `f33105c4` (window); funcional `e052bde7`.
> **Naturaleza:** endurecimiento S3 Sim Walk (obs. **1–4** del veredicto PASS de `v2.88.226-beta`).
> **Para quién:** auditor externo desde GitHub sin historia de chat.
> **Base previa auditada (verde):** tip `2.11.226-beta` / tag `v2.88.226-beta` · CI [49116564643](https://github.com/jvelasca/Bolsa_V1/actions/runs/49116564643).
> **Producto S3 de origen:** `v2.88.223-beta` (cadena correctora 224–226).

---

## 0. Qué recibe el auditor

| Afirmación | Procedencia |
| --- | --- |
| Package `2.11.227-beta` | `package.json` (tras bump de sello) |
| Schema `dia-d-sim-walk-v5` | `bolsa_application.dia_d_sim_walk.SCHEMA_VERSION` |
| Alembic head `074_dia_d_sim_runs` | sin migración nueva |
| `fail_exhausted` antes de `claim_next` | repo + worker |
| Latido periódico (`touch_heartbeat`) | repo + watcher |
| Topes POST + `barsSource` | `normalize_sim_run_payload` + artefacto |
| Estado final por `result.aborted` | `complete` + worker |
| Worker Sim Walk **OFF** por defecto | `DIA_D_SIM_RUN_WORKER_ENABLED=false` |
| Workers AUTO OFF · DINERO VIRTUAL | PROJECT_PREMISES §7.5 |
| Base remota previa | tag `v2.88.226-beta` VERDE |

---

## 1. Índice del expediente

| Documento | Qué es |
| --- | --- |
| [`evidence/v2.88.227/README.md`](./evidence/v2.88.227/README.md) | Qué sella / invariantes / gates |
| [`CHANGELOG.md`](../../CHANGELOG.md) §`2.11.227-beta` | Declaración del acto |
| [`CURRENT_SYSTEM.md`](../CURRENT_SYSTEM.md) AsOf tip | Estado vivo (tras sello) |
| [`adr/056-dia-d-sim-walk.md`](../adr/056-dia-d-sim-walk.md) | Decisión + fases |
| Código | `dia_d_sim_run_repository.py`, `dia_d_sim_run_worker.py`, `dia_d_sim_runs.py` |
| Tests | `test_dia_d_sim_runs.py`, `test_dia_d_sim_run_worker.py`, censo scheduler |

---

## 2. Cómo obtener el objeto

Cuando el tag esté publicado y el CI verde:

```bash
git clone https://github.com/jvelasca/Bolsa_V1.git
cd Bolsa_V1
git fetch --tags
git checkout v2.88.227-beta
```

Hasta entonces: tip `main` en el commit del sello (citar SHA en §7).

---

## 3. Qué certifica este acto

1. **Obs. 1 — no tumba `running`:** un run con intentos agotados y latido caducado
   pasa a `failed` (`max_attempts_exceeded:<n>`) y deja de ocupar el índice único
   de run activo; `enqueue` puede crear otro.
2. **Obs. 2 — lease vivo:** el latido se renueva sin depender de `on_day_progress`
   (resolve OHLCV / día lento no provocan reclamo cruzado bajo `stale_seconds` por defecto).
3. **Obs. 3 — POST acotado + honestidad de barras:** fall-closed por símbolos /
   barras / bytes; `barsSource` distingue cliente vs `postgres:ohlcv_bars` (el
   servidor fija el origen; no es campo aceptado del POST del cliente).
4. **Obs. 4 — desenlace honesto:** si el walk termina sin `aborted`, el status es
   `completed` aunque `cancelRequested` llegara tarde; `cancelled` solo con `aborted`.
5. **Invariantes intactos:** worker OFF; Modo A; dinero VIRTUAL; head `074`; sin writes PAP/ledger.

---

## 4. Qué no certifica

- Activar `DIA_D_SIM_RUN_WORKER_ENABLED` en ningún entorno.
- **S4** UI lanzamiento / reproductor / detalle (siguiente acto de producto).
- S5 Modo B + feedback; S6 compare / promote-enable.
- Obs. 5–7 residuales: huecos/warmup de barras BD; `edge=0.5` / `TradingCost`;
  higiene de tags (proceso, no código).
- LIVE / workers AUTO ON / rentabilidad.
- Cupos ADR-054 residuales; P2, N6, N7, G1.

---

## 5. Gates locales (pre-tag)

```
pytest packages/py/application/tests/test_dia_d_sim_runs.py \
       packages/py/application/tests/test_dia_d_sim_walk.py \
       packages/py/application/tests/test_dia_d_sim_signal_provider.py \
       packages/py/application/tests/test_dia_d_sim_walk_metrics.py \
       apps/api-python/tests/test_dia_d_sim_run_worker.py \
       apps/api-python/tests/test_scheduler_worker.py
→ 74 passed

ruff check (ficheros tocados) OK
mypy (repo/worker/runs) OK
SCHEMA_VERSION == dia-d-sim-walk-v5
alembic head == 074_dia_d_sim_runs
DIA_D_SIM_RUN_WORKER_ENABLED default false (censo scheduler)
```

Higiene pre-tag (obs. 7 del 226): correr ruff/mypy/censo **antes** de etiquetar;
evitar otra cadena 223–225.

---

## 6. Prompt copiable para el auditor

```
Audita el tag v2.88.227-beta (package 2.11.227-beta) de Bolsa_V1
cuando el Release tag CI esté VERDE.
Base previa VERDE: v2.88.226-beta (CI 49116564643). Producto S3 origen: v2.88.223-beta.

Alcance: endurecimiento S3 Sim Walk (obs. 1–4 del veredicto PASS de 226).
Sin migración nueva (head 074). Worker sigue OFF.

Verifica:
1) fail_exhausted cierra queued/running stale con attempt>=max_attempts → failed
   (error max_attempts_exceeded:<n>); no toca running con latido vivo; se llama
   antes de claim_next. El índice único de activo por cuenta queda libre.
2) touch_heartbeat / latido periódico del watcher independiente de on_day_progress;
   el lease no depende solo de set_progress por día.
3) normalize_sim_run_payload: topes (≤64 símbolos, ≤800 barras/símbolo cliente,
   ≤2MB JSON bars+exec); claves ⊆ universe; barsSource en artefacto
   (client_supplied | postgres:ohlcv_bars).
4) complete/worker: status final por result.aborted (no por cancelRequested suelto).
5) Aislamiento intacto: sin writes a portfolio_auto_policy / ledger; Modo A;
   dinero VIRTUAL; worker gated OFF; censo scheduler incluye start_dia_d_sim_run_worker OFF.

Fuera de alcance: activar worker; S4 UI; S5/S6; TradingCost; huecos warmup BD;
edge de ranking real; workers AUTO ON.

Expediente: docs/engineering/entrega-auditoria-externa-v2.88.227-beta-2026-12-13.md
Evidence: docs/engineering/evidence/v2.88.227/README.md
ADR: docs/adr/056-dia-d-sim-walk.md
```

---

## 7. Cita POST-TAG

| Campo | Valor |
| --- | --- |
| Tip commit | `f33105c4` (= tip del tag); funcional `e052bde7`; docs tip `f79fa3bd` |
| Tag `v2.88.227-beta` | https://github.com/jvelasca/Bolsa_V1/releases/tag/v2.88.227-beta |
| Release tag CI | [49137368382](https://github.com/jvelasca/Bolsa_V1/actions/runs/49137368382) **FAILURE** (python ruff I001) |
| Resultado | **ROJO** — tip certificado VERDE = `v2.88.228-beta` (cadena correctora) |

### 7.1 Cadena correctora hasta tip verde

El objeto de producto (harden obs. 1–4) no cambia; el tip **certificado VERDE** para auditar es
`v2.88.228-beta` / package `2.11.228-beta` (cuando su CI esté verde).

| Sello | CI | Cierre |
| --- | --- | --- |
| `v2.88.227-beta` | [49137368382](https://github.com/jvelasca/Bolsa_V1/actions/runs/49137368382) ROJO | ruff I001 en ficheros harden |
| **`v2.88.228-beta`** | _citar cuando verde_ | ruff I001 |

```bash
git checkout v2.88.228-beta
```

---

## 8. Tras PASS → siguiente acto (S4)

No forma parte de este tip. Orden acordado tras el veredicto 226:

1. **Este tip (227):** obs. 1–4 — listo para sello/auditoría.
2. **S4 (ADR-056):** UI de lanzamiento, reproductor día a día y detalle del run.
   - Consumir `GET/POST /dia-d-sim/runs` (+ cancel).
   - Mostrar **siempre** la etiqueta de honestidad Modo A: `honestyLabel=hindsight`
     (y `barsSource` cuando exista).
   - Progreso desde `progress` (días usados / total); no inventar métricas.
   - Dinero VIRTUAL explícito; no presentar Modo A como prueba de calidad de estrategia.
3. **No** encender el worker en ningún entorno hasta PASS de 227 (y criterio operativo).
4. Más adelante: S5 (Modo B + feedback), S6 (compare/promote), deudas 5–6 (`TradingCost`, edge).
