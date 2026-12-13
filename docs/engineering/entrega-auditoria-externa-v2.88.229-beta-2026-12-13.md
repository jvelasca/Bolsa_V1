# Entrega para auditoría externa — `v2.88.229-beta`

> **Objeto entregado:** tag anotado `v2.88.229-beta` sobre `main` (package `2.11.229-beta`).
> **Tip del tag:** `ffaea229` (docs tip); window `d8a9cd9d`; sello `c3038677`; funcional `c3fa5680`.
> **Naturaleza:** cierre obs. **1–3** post-228 (barsSource servidor, topes Postgres,
> fencing de intento, watcher) + ruff I001 en el sello.
> **Para quién:** auditor externo desde GitHub sin historia de chat.
> **Base previa auditada (verde):** tip `2.11.228-beta` / tag `v2.88.228-beta` ·
> Release tag CI verde (14 jobs, incl. `certify`).
> **Cadena S3:** harden `v2.88.227` · corrector I001 `v2.88.228` · este tip.

---

## 0. Qué recibe el auditor

| Afirmación | Procedencia |
| --- | --- |
| Package `2.11.229-beta` | `package.json` (tras bump de sello) |
| Schema `dia-d-sim-walk-v5` | `bolsa_application.dia_d_sim_walk.SCHEMA_VERSION` |
| Alembic head `074_dia_d_sim_runs` | sin migración nueva |
| POST no acepta `barsSource` ≠ `client_supplied` | `_reject_untrusted_bars_source` |
| Worker Postgres fija origen vía parámetro | `execution_bars_source` + `bars_source` |
| Topes 800 barras/símbolo también en OHLCV | `normalize_sim_run_payload` + `_resolve_pack` |
| Fencing `expected_attempt` en terminales | repo + worker `attempt_mismatch` |
| Watcher con log + retry 1 s | `dia_d_sim_run_worker.py` |
| Worker Sim Walk **OFF** por defecto | `DIA_D_SIM_RUN_WORKER_ENABLED=false` |
| Workers AUTO OFF · DINERO VIRTUAL | PROJECT_PREMISES §7.5 |
| Base remota previa | tag `v2.88.228-beta` VERDE |

---

## 1. Índice del expediente

| Documento | Qué es |
| --- | --- |
| [`evidence/v2.88.229/README.md`](./evidence/v2.88.229/README.md) | Qué sella / invariantes / gates |
| [`CHANGELOG.md`](../../CHANGELOG.md) §`2.11.229-beta` | Declaración del acto |
| [`CURRENT_SYSTEM.md`](../CURRENT_SYSTEM.md) AsOf tip | Estado vivo (tras sello) |
| [`adr/056-dia-d-sim-walk.md`](../adr/056-dia-d-sim-walk.md) | Decisión + fases |
| Código | `dia_d_sim_run_repository.py`, `dia_d_sim_run_worker.py`, `dia_d_sim_runs.py` |
| Tests | `test_dia_d_sim_runs.py`, `test_dia_d_sim_run_worker.py` |

---

## 2. Cómo obtener el objeto

Cuando el tag esté publicado y el CI verde:

```bash
git clone https://github.com/jvelasca/Bolsa_V1.git
cd Bolsa_V1
git fetch --tags
git checkout v2.88.229-beta
```

Hasta entonces: tip `main` en el commit del sello (citar SHA en §7).

---

## 3. Qué certifica este acto

1. **Obs. 1 — origen de barras:** el cliente no puede declarar Postgres ni saltarse
   topes vía `barsSource` en el POST.
2. **Topes en servidor:** mismo tope de barras por símbolo cuando el worker carga OHLCV.
3. **Obs. 2 — fencing:** un worker que perdió el lease no sobrescribe el resultado
   del intento actual en `complete`/`fail`/`mark_cancelled`.
4. **Obs. 3 — watcher:** fallos transitorios del vigilante no matan el loop en silencio.
5. **CI hygiene:** ruff I001 corregido con config raíz (misma trampa que 223/227/228).
6. **Invariantes intactos:** worker OFF; Modo A; dinero VIRTUAL; head `074`; sin writes PAP/ledger.

---

## 4. Qué no certifica

- Activar `DIA_D_SIM_RUN_WORKER_ENABLED` en ningún entorno.
- **S4** UI lanzamiento / reproductor / detalle (siguiente acto de producto).
- S5 Modo B + feedback; S6 compare / promote-enable.
- Fencing en `set_progress` / `touch_heartbeat`; `expected_attempt` obligatorio en API.
- `edge` / `TradingCost` / recuento fallos proveedor (219).
- LIVE / workers AUTO ON / rentabilidad.
- Cupos ADR-054 residuales; P2, N6, N7, G1.

---

## 5. Gates locales (pre-tag)

```
pnpm lint:py           → All checks passed!
pnpm imports:py        → 4 kept, 0 broken
pytest test_dia_d_sim_runs.py test_dia_d_sim_run_worker.py → 21 passed
```

El commit `c3fa5680` dejó el Release tag CI rojo solo por ruff I001
([run 49140115392](https://github.com/jvelasca/Bolsa_V1/actions/runs/49140115392));
la lógica ya pasó revisión PASS.

---

## 6. Prompt copiable para el auditor

```
Audita el tag v2.88.229-beta (package 2.11.229-beta) de Bolsa_V1
cuando el Release tag CI esté VERDE.
Base previa VERDE: v2.88.228-beta (certify verde en cadena 228).

Alcance: obs. 1–3 post-228 Sim Walk S3 + ruff I001 en sello.
Sin migración nueva (head 074). Worker sigue OFF.

Verifica:
1) POST rechaza barsSource distinto de client_supplied; worker/execute_sim_walk_pack
   reciben origen por parámetro servidor (postgres solo vía worker).
2) MAX_BARS_PER_SYMBOL aplica también a barras cargadas desde Postgres.
3) complete/fail/mark_cancelled con expected_attempt: no escriben si intento/estado no coincide.
4) Watcher: except registra y reintenta (sleep 1s).
5) ruff I001 verde en python job del Release tag CI.
6) Aislamiento intacto: sin writes PAP/ledger; Modo A; dinero VIRTUAL; worker OFF.

Fuera de alcance: activar worker; S4 UI; set_progress fencing; TradingCost; edge real.

Expediente: docs/engineering/entrega-auditoria-externa-v2.88.229-beta-2026-12-13.md
Evidence: docs/engineering/evidence/v2.88.229/README.md
ADR: docs/adr/056-dia-d-sim-walk.md
```

---

## 7. Cita POST-TAG

| Campo | Valor |
| --- | --- |
| Funcional producto | `c3fa5680` — `fix(sim-walk): barsSource servidor y cierre obs post-228` |
| Sello bump/docs | `c3038677` — `feat(sim-walk): sello 2.11.229-beta` |
| Tip commit | `ffaea229` (= tip del tag) |
| Window pin | `d8a9cd9d` |
| Tag `v2.88.229-beta` | https://github.com/jvelasca/Bolsa_V1/releases/tag/v2.88.229-beta |
| Release tag CI | [49141631458](https://github.com/jvelasca/Bolsa_V1/actions/runs/49141631458) **SUCCESS** (14 jobs + certify) |
| Resultado | **PASS** (sello cerrado) — ruff / mypy / pytest OK en job `python`; diff post-`c3fa5680` = I001 |

```bash
git checkout v2.88.229-beta
```

---

## 8. Tras PASS → siguiente acto (S4)

Sello **229 cerrado** (veredicto PASS). Orden:

1. **Este tip (229):** obs. post-228 + CI verde + I001. Cerrado.
2. **S4 (ADR-056):** UI de lanzamiento, reproductor día a día y detalle del run.
   Etiqueta **Modo A = retrospectiva (hindsight)** visible siempre.
3. **No** encender el worker sin criterio operativo explícito.
4. Más adelante: S5, S6, deudas `TradingCost` / edge / fencing de progreso / cupos / P2 / N6 / N7 / G1.