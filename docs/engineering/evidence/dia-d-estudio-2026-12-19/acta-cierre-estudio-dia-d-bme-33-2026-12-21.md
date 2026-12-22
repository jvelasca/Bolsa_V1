# Acta de cierre ESTUDIO DÍA-D BME: preflight genérico y PIT de los 33 valores (2026-12-21)

> **Resultado:** el preflight PIT genérico está expuesto en API y consumido por la UI. El universo `estudio` queda en **35 BME listos** (`ACS`, `SAN` + los 33 valores BME incorporados en este cierre) y **45 no-BME bloqueados fail-closed** con «Sin dato todavía». El smoke económico walk-forward se ejecutó para `ITX` (industrial) y `BBVA` (banco): ambos terminan **`REFUTED`** (`negative_net_return` y `lags_buy_and_hold`), dinero virtual. No se emite orden real ni se modifica cartera.

## 1. Objeto y premisas

Cerrar el plan *ESTUDIO DÍA-D: preflight genérico y datos PIT de los 33 valores BME*:

- preflight PIT de solo lectura con estado sectorial y FA, fecha mínima certificable, bloqueantes/warnings legibles y servicio reutilizable CLI+API;
- ruta GET de preflight y bloqueo/explicación en simulador, selector ESTUDIO y panel de feedback;
- datos PIT oficiales de **sector** (CNMV IFC 1S2021) y **FA v2** (cuentas anuales consolidadas auditadas, FY2020–FY2025) para los 33 BME que faltaban;
- verificación integral con evidencia reproducible y acta de cierre.

Premisas respetadas: dinero virtual, sin órdenes reales, sin retrofechado de datos PIT, PDFs solo en caché local (`data/pit-cache/`, ahora ignorada por git), sin editar el plan de trabajo.

## 2. Fase 1 — Preflight PIT genérico, API y UI

- Motor en `packages/py/application/src/bolsa_application/dia_d_sim_pit_preflight.py`: añade estado FA PIT (`faSchemaVersion`, `faPitStatus`, `faPitReady`, `faFirstAvailableAt`, `faRowsTotal`, `faRowsWithAvailableAt`), `warmupDate`, `liquidityDate`, `earliestCertifiableDate` y `earliestCertifiableDateGaps`, además de `blockingGaps`, `warnings`, `messages` y `warningMessages` legibles.
- Servicio de aplicación reutilizable en `apps/api-python/src/bolsa_api/services/dia_d_sim_pit_preflight.py`; el CLI `apps/api-python/scripts/dia_d_sim_pit_preflight.py` lo reutiliza sin duplicar lógica.
- Ruta de solo lectura `GET /api/v1/dia-d-sim/pit-preflight` (`apps/api-python/src/bolsa_api/api/v1/routes/dia_d_sim.py`) con `symbol`/`instrumentId`, `t0` y `allowSectorAsOfFallback`, DTO con desglose por instrumento y resumen para la lista `estudio`.
- UI: `value-dia-d-simulator.tsx` consulta el preflight al cambiar símbolo/fecha/fallback, muestra panel PIT y «Sin dato todavía», deshabilita «Simular DÍA-D → hoy» cuando `ok=false`, clampea la fecha mínima certificable y sustituye el antiguo `2019-01-01` de «Máximo certificado». El selector de `auto-simular-valor-page.tsx` muestra badge por valor y resumen del ESTUDIO; `value-dia-d-feedback-panel.tsx` traduce códigos a copy legible.
- Contrato regenerado (`apps/web/api/openapi.json` y `apps/web/src/api/schema.d.ts`); `pnpm contract:check` en **OK**.
- Tests nuevos/actualizados: `apps/api-python/tests/test_dia_d_sim_pit_preflight_route.py`, `apps/api-python/tests/test_dia_d_sim_value_feedback_route.py`, `packages/py/application/tests/test_dia_d_sim_pit_preflight.py` y suites Vitest del simulador, selector y panel.

## 3. Fase 2 — Sector PIT de los 33 BME

- Mapa verificable `ticker ↔ entidad CNMV/IFC` en [mapa-cnmv-ifc-estudio-bme.json](sector-estudio-bme-pit-2026-12-21/mapa-cnmv-ifc-estudio-bme.json): **33 entradas**, con página y bloque de `CNMV_IFC_1Semestre2021.pdf` (SHA-256 `2e945e435ac9a22c631e5718801f3927184b82e3d34cb31cf50a24001ecc58df`).
- Observaciones PIT en [observaciones-sector-estudio-bme-2026-12-21.json](sector-estudio-bme-pit-2026-12-21/observaciones-sector-estudio-bme-2026-12-21.json): `as_of=2021-11-11`, `source=cnmv_ifc_sector_classification`, `source_version=CNMV-IFC-Primer-Semestre-2021`, `retrieved_at=2026-12-20T13:23:47Z` real. Se reutilizó el PDF oficial ya descargado (sin duplicarlo); extractos y manifiesto por valor en `sector-estudio-bme-pit-2026-12-21/por-valor/` y `obtencion-log.json`.
- Importación aplicada: **33 insertadas, 0 conflictos** ([import-sector-estudio-bme-applied.json](sector-estudio-bme-pit-2026-12-21/import-sector-estudio-bme-applied.json)); `dry-run` previo registrado en `sector-estudio-bme-pit-2026-12-21/`.
- Tests del generador: `packages/py/application/tests/test_dia_d_sector_ifc_estudio.py` (33/33, ticker desconocido rechazado, taxonomía válida).

## 4. Fase 3 — FA PIT v2 de los 33 BME

- Generador reproducible `apps/api-python/scripts/dia_d_fa_estudio_bme_generate.py` (CNMV IFA + AFM ESEF para `FER`, caché local y validaciones fail-closed). Paquetes por valor en `fa-estudio-bme-pit-2026-12-21/<TICKER>/`; sin PDFs en el repo.
- Manifiesto de lote [manifiesto-lote-fa-estudio-bme-2026-12-21.json](fa-estudio-bme-pit-2026-12-21/manifiesto-lote-fa-estudio-bme-2026-12-21.json): `okCount=33`, `gapCount=0`, 33 tickers.
- Importación y auditoría: **33 valores**, **990 filas totales** (30 por ticker) con **594 filas con `availableAt` oficial** (18 por ticker, 6 ejercicios). Casos especiales tratados: `SCYR` y `TEF` con partidas de capex extensión propia; `FER` con domicilio neerlandés desde 2023 y fecha oficial AFM ESEF (`afm_esef_nl_official_publication`).
- Cobertura diaria `evaluate_fa_as_of` ([cobertura-fa-estudio-bme-2026-12-21.json](fa-estudio-bme-pit-2026-12-21/cobertura-fa-estudio-bme-2026-12-21.json), SHA-256 `53b53a3b96457f1e5364403a29d3522569ef328b940bac65970e6b2139676b60` en checkout Windows): 33 auditados con sesiones del calendario BME `2021-12-21 → 2026-12-21`, **1.279 sesiones por ticker** (`sessionBasis="bme_calendar"`, `calendarSessions=1279`, `window={t0:"2021-12-21",t1:"2026-12-21"}`), `missingTotal=0`, `distressTotal=0`, `allMissingFalse=true`. En `2026-12-21` solo `BBVA` e `ITX` tienen barra OHLCV (`sessionsWithOhlcv=1279`); los otros 31 se evalúan sin barra (`close_price=None`, `sessionsWithOhlcv=1278`, `sessionsWithoutOhlcv=["2026-12-21"]`) y quedan registrados en `sessionsWithoutOhlcvCount`.
- Warmup del embudo: faltaban sesiones previas a `t0=2021-12-21` (solo había desde `2021-10-27`). Se ejecutó backfill OHLCV 2021-01-01 → 2021-10-26 con `BackfillInstrumentDailyBars` ([ohlcv-warmup-bme-2026-12-21.json](ohlcv-warmup-bme-2026-12-21.json)): 33/33 `success`, 6.930 barras solicitadas, 6.720 insertadas; primera barra `2021-01-04`.
- Tests del generador: `apps/api-python/tests/test_dia_d_fa_estudio_bme_generate.py` (normalización ESEF, duplicados conflictivos rechazados, validación ISO de fecha oficial).

## 5. Fase 4 — Verificación integral

### 5.1 Preflight real ESTUDIO (`t0=2021-12-21`)

Evidencia: [preflight-estudio-2026-12-21.json](preflight-estudio-2026-12-21.json) (SHA-256 `b080def93ea3defc5a039f8ccce83c4dd9f05332ccb9b8349d846a49744e6604` en checkout Windows), regenerado con el preflight ampliado: `summary.readySymbols` enumera los 35 listos y cada fila expone `faAvailableAtSources`, `faOfficialAvailableAtRows` y `faCapturedAt` además de la procedencia sectorial.

- Global `ok=false` (fail-closed esperado), `universeMode=estudio`, `universeSource=lista:estudio`.
- Resumen: **80 total · 35 ready · 45 blocked**.
- BME: **35/35 listos** (`ACS`, `SAN` + `ACX, AENA, ALM, AMS, ANA, BBVA, BKT, CABK, CAF, CLNX, COL, ELE, ENG, FDR, FER, GRF, IAG, IBE, IDR, ITX, LOG, MAP, MEL, NTGY, PHM, RED, REP, ROVI, SAB, SCYR, TEF, UNI, VIS`).
- No-BME bloqueados por falta de fuente oficial incorporada: `EURONEXT_PARIS` 16, `XETRA` 16, `BORSA_ITALIANA` 5, `EURONEXT_AMSTERDAM` 5, `EURONEXT_BRUSSELS` 2, `NASDAQ_HELSINKI` 1. Mensajes legibles del tipo «Sin dato todavía: falta observación sectorial PIT con fecha ≤ DÍA-D.» y «Sin dato todavía: fuente FA PIT oficial no incorporada para este mercado.».

### 5.2 Navegador (`/auto/simular-valor`)

- Selector ESTUDIO: resumen `Preflight PIT de Estudio (2026-12-21): 35/80 listos · 45 con «Sin dato todavía»`; opciones BME con badge `Listo PIT · desde 2021-11-11`; no-BME (p. ej. `OR`) con «Sin dato todavía» y lanzamiento bloqueado. Captura: [estudio-bme-ui-selector-preflight-2026-12-21.png](estudio-bme-ui-selector-preflight-2026-12-21.png).
- BME nuevo `ITX`: `Preflight PIT: listo para lanzar`, fecha mínima certificable `2021-11-11` con fallback sectorial desmarcado, sector `Industria (asOf 2021-11-11)`, FA PIT `ok (desde 2021-03-18)`. Captura: [estudio-bme-ui-ITX-preflight-2026-12-21.png](estudio-bme-ui-ITX-preflight-2026-12-21.png).
- No-BME `OR`: `Preflight PIT: Sin dato todavía · lanzamiento bloqueado`, botón «Simular DÍA-D → hoy» deshabilitado y copy legible de los cuatro huecos. Captura: [estudio-ui-OR-bloqueado-2026-12-21.png](estudio-ui-OR-bloqueado-2026-12-21.png).
- Nota de diseño observada: si el usuario deja marcado «Permitir fallback sectorial declarado», la fecha mínima certificable baja al warmup (`2021-03-26` para `ITX`) y el fallback queda declarado como warning; con el fallback desmarcado (captura de evidencia) la mínima es `2021-11-11` (máximo de sector PIT, FA y warmup).

### 5.3 Smoke económico walk-forward (dinero virtual)

Ejecutado con código fresco ejecutando el mismo worker (`run_dia_d_sim_run`) y aplicando realimentación (`persist_study_feedback_after_run`), ventana solicitada y efectiva `2021-12-21 → 2026-12-21`, 1.279 sesiones, `barsSource=postgres:ohlcv_bars`, `qualityGate.passed=true` (1.528 barras, `gaps=[]`), costes de referencia 10 bps comisión + 5 bps slippage + 2 bps spread.

| Valor | Run | Estrategia (valueVerdict) | Neto | Buy&Hold | Exceso | MaxDD | Sharpe | HitRate | Lotes cerrados | FA veto días | Dictamen |
|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `ITX` | `063c149a12c6416eae1ea8b6b` | `preset:rsi_oversold_bounce` | -0,643170 % | 113,941793 % | -114,584963 p.p. | 0,793773 % | -0,501803 | 0,500000 | 24 | 0 | **REFUTED** (`negative_net_return`) |
| `BBVA` | `fcdf7e0d9964441496027d81d` | `preset:bollinger_lower_bounce` | 1,153804 % | 319,992098 % | -318,838294 p.p. | 0,594167 % | 0,659201 | 0,789474 | 19 | 1 | **REFUTED** (`lags_buy_and_hold`) |

- Artefactos: [smoke-estudio-ITX-2026-12-21.json](smoke-estudio-ITX-2026-12-21.json) (5.804.435 bytes, SHA-256 `e04b5cc1d9da21e7bf1a6cb5871d7702106b47d6632e826934dae79864ac2156`) y [smoke-estudio-BBVA-2026-12-21.json](smoke-estudio-BBVA-2026-12-21.json) (4.110.212 bytes, SHA-256 `1ad2fc55239bc78c6edf15276fbd19d8b25e86839da2126c0dcdd95fdee1d0b3`).
- Realimentación: ambos runs `feedbackApplied=true`, `feedbackJournalRecorded=true`, `studyExperiment=walk_forward`, 5 entradas de diario cada uno (`reweight_down`, `freeze_buys`, `enqueue_relab` por `dia_d_refuted`, `replace_finalist_1` y `open_position_advice` propuesto `NO_OPEN_POSITION`, virtualOnly, sin mutar cartera). En ambos, el dictamen documenta `dia_d_study_feedback` e `invalidatedAsOf=2026-12-21`.
- Dictamen honesto: la operativa walk-forward queda económicamente **refutada** en ambos valores (ITX pierde dinero en un mercado alcista; BBVA gana muy poco frente a comprar y mantener). Sin base para operativa real con estos parámetros.

### 5.4 Pruebas, tipado y estática

- `pytest` dirigido de la conciliación (preflight, rutas, importadores, sim walk, calendario BME, feedback y sector/FA estudio): **160 passed** en 3,19 s (incluye las 2 regresiones nuevas de preflight y `test_dia_d_sim_calendar_manifest.py`); la pasada previa del cierre tenía **152 passed** en 2,79 s.
- `vitest` dirigido de simulador y selector: **45 passed** (36 + 9) en 4,53 s; la suite web completa previa del cierre fue **426 test files, 3.221 tests passed** en 55,71 s (no re-ejecutada en esta conciliación).
- `ruff check packages/py apps/api-python --config pyproject.toml`: **All checks passed!**
- `mypy packages/py/domain/src packages/py/market/src packages/py/infrastructure/src packages/py/application/src apps/api-python/src --follow-imports=silent` (vía `python -m mypy`): **Success: no issues found in 674 source files**.
- `tsc -b --noEmit` (`@bolsa/web`): **0 errores**.
- `eslint src/lib/api.ts` (`@bolsa/web`): **0 errores** (solo warning de entorno `MODULE_TYPELESS_PACKAGE_JSON`).
- `pnpm contract:check`: **OK** (`openapi.json` y `schema.d.ts` sincronizados, incluido `readySymbols`).

## 6. Caché y salvaguardas

- `data/pit-cache/` contiene PDFs/XBRL/borradores locales y se añadió a `.gitignore`; en los paquetes de evidencia FA BME no hay PDFs duplicados.
- El preflight no altera el fail-closed del worker: el bloqueo de lanzamiento se realiza en API/UI antes de lanzar; el worker mantiene sus salvaguardas PIT y de cuenta.
- Los 45 valores no-BME permanecen explícitamente bloqueados con «Sin dato todavía» hasta disponer de fuente oficial propia; no se rellenan con v1 legacy ni fechas inferidas.

## 7. Conclusión

Los 33 valores BME restantes del ESTUDIO quedan habilitados para el Viaje DÍA-D desde `2021-12-21` con preflight PIT real, sector CNMV IFC y FA v2 auditada con `availableAt` oficial y cobertura diaria sin huecos. El preflight genérico bloquea y explica los 45 no-BME sin fuente oficial. Los dos smokes económicos representativos concluyen `REFUTED` en dinero virtual, por lo que no existe evidencia para operativa real con esta configuración; toda ejecución real queda fuera de este cierre y de las premisas del producto. Las diferencias 1.278/1.279 sesiones y 35/33 señaladas por auditoría quedan conciliadas con evidencia por ticker en §8.

## 8. Conciliación de auditoría (2026-12-21)

### 8.1 `1.278` frente a `1.279` sesiones

- No es warmup ni un inicio distinto: ambas cifras comparten `t0=2021-12-21`. La única diferencia es la sesión final `2026-12-21`: el calendario BME (`config/market-calendars/bme.json`) da **1.278** sesiones entre `2021-12-21` y `2026-12-18`, y **1.279** entre `2021-12-21` y `2026-12-21`.
- La cobertura FA anterior (`generatedAt=2026-12-21T13:16:38Z`) enumeraba solo las sesiones con barra OHLCV en BD y su ventana efectiva terminaba el `2026-12-18`. Por tanto, la sesión no incluida en la cobertura FA comunicada era **`2026-12-21`**.
- Los smokes se ejecutaron después (`ITX`: inicio `2026-12-21T13:32:25Z`, fin `2026-12-21T13:37:25Z`; `BBVA`: inicio `2026-12-21T13:37:41Z`, fin `2026-12-21T13:41:32Z`) y sus artefactos reportan `effectiveWindow={t0:"2021-12-21",t1:"2026-12-21",sessions:1279}`, `qualityGate.firstBar=2021-01-04`, `qualityGate.lastBar=2026-12-21`, `qualityGate.barCount=1528`, `qualityGate.passed=true`, con `barsSource=postgres:ohlcv_bars`.
- La cobertura regenerada ([cobertura-fa-estudio-bme-2026-12-21.json](fa-estudio-bme-pit-2026-12-21/cobertura-fa-estudio-bme-2026-12-21.json), SHA-256 `53b53a3b96457f1e5364403a29d3522569ef328b940bac65970e6b2139676b60` en checkout Windows) ya usa el calendario BME: `sessionBasis="bme_calendar"`, `calendarSessions=1279`, `window={t0:"2021-12-21",t1:"2026-12-21"}`, `tickersAudited=33`, `allMissingFalse=true`, `missingTotal=0`, `distressTotal=0`, y `sessionsChecked=1279` en los 33 tickers. En `2026-12-21` 31 tickers aún no tienen barra OHLCV (`sessionsWithOhlcv=1278`, `sessionsWithoutOhlcv=["2026-12-21"]`, `sessionsWithoutOhlcvCount=1`) y se evaluaron igualmente con `close_price=None`; solo `BBVA` e `ITX` tienen barra ese día (`sessionsWithOhlcv=1279`, `sessionsWithoutOhlcvCount=0`).

### 8.2 `35` BME listos frente a `33` importaciones nuevas

- **`35 = 33 del lote BME + ACS + SAN`**; `80 = 35 BME + 45 no-BME bloqueados`. Los 35 listos son todos BME: `ACS, ACX, AENA, ALM, AMS, ANA, BBVA, BKT, CABK, CAF, CLNX, COL, ELE, ENG, FDR, FER, GRF, IAG, IBE, IDR, ITX, LOG, MAP, MEL, NTGY, PHM, RED, REP, ROVI, SAB, SAN, SCYR, TEF, UNI, VIS` (`summary.readySymbols` del preflight regenerado). `ACS` y `SAN` tenían cobertura PIT previa (sector + FA v2 oficial) y no forman parte del lote de 33 importaciones nuevas; por eso no hay inconsistencia entre 35 listos y 33 importaciones.
- En el preflight regenerado ([preflight-estudio-2026-12-21.json](preflight-estudio-2026-12-21.json), SHA-256 `b080def93ea3defc5a039f8ccce83c4dd9f05332ccb9b8349d846a49744e6604` en checkout Windows): `summary={total:80, ready:35, blocked:45, readySymbols:[...]}` (35 símbolos), `ok=false` global fail-closed, los 35 listos declaran `faSchemaVersion="fa_statement_pack_v2"`, `faPitReady=true`, 18 filas con `availableAt` oficial por ticker y procedencia sectorial `cnmv_ifc_sector_classification` / `CNMV-IFC-Primer-Semestre-2021`; los 45 no-BME siguen bloqueados (`OR` y resto con `sector_missing` y `fa_pit_missing`, sin fuente oficial incorporada).
- **Fuentes FA por fila:** los 35 listos usan `cnmv_ifa_official_publication`; `FER` añade `afm_esef_nl_official_publication` por su domicilio neerlandés desde FY2023 (`faAvailableAtSources=["afm_esef_nl_official_publication","cnmv_ifa_official_publication"]`, `faOfficialAvailableAtRows=18`). El resto declara `faAvailableAtSources=["cnmv_ifa_official_publication"]` y `faOfficialAvailableAtRows=18`; `faCapturedAt` refleja la captura real por ticker (por ejemplo `2026-12-21T13:07:32Z` para `ITX`, `2026-12-21T13:03:56Z` para `FER`, `2026-12-20T13:41:13Z` para `ACS`).
- **Evidencia por ticker:** rutas relativas a esta carpeta de evidencia. Para los 33 del lote, la evidencia sectorial está bajo el prefijo `sector-estudio-bme-pit-2026-12-21/` y la FA bajo `fa-estudio-bme-pit-2026-12-21/`; la aplicación sectorial del lote está en `sector-estudio-bme-pit-2026-12-21/import-sector-estudio-bme-applied.json` (33 insertadas, 0 conflictos) y cada `_import-reports/<TICKER>.apply.json` acredita 18 filas añadidas y 0 conflictos en el pack FA.

| Ticker | Origen | Evidencia sectorial PIT | Evidencia FA PIT |
| --- | --- | --- | --- |
| `ACS` | previo (`2026-12-20`) | `sector-acs-pit-2026-12-20/observacion-sector-acs-pit.json` | `fa-acs-pit-2026-12-20/fa-acs-pit-import.json` + `fa-acs-pit-2026-12-20/import-fa-acs-applied.json` |
| `ACX` | lote 33 | `por-valor/ACX.json` | `ACX/fa-acx-pit-import.json` + `_import-reports/ACX.apply.json` |
| `AENA` | lote 33 | `por-valor/AENA.json` | `AENA/fa-aena-pit-import.json` + `_import-reports/AENA.apply.json` |
| `ALM` | lote 33 | `por-valor/ALM.json` | `ALM/fa-alm-pit-import.json` + `_import-reports/ALM.apply.json` |
| `AMS` | lote 33 | `por-valor/AMS.json` | `AMS/fa-ams-pit-import.json` + `_import-reports/AMS.apply.json` |
| `ANA` | lote 33 | `por-valor/ANA.json` | `ANA/fa-ana-pit-import.json` + `_import-reports/ANA.apply.json` |
| `BBVA` | lote 33 | `por-valor/BBVA.json` | `BBVA/fa-bbva-pit-import.json` + `_import-reports/BBVA.apply.json` |
| `BKT` | lote 33 | `por-valor/BKT.json` | `BKT/fa-bkt-pit-import.json` + `_import-reports/BKT.apply.json` |
| `CABK` | lote 33 | `por-valor/CABK.json` | `CABK/fa-cabk-pit-import.json` + `_import-reports/CABK.apply.json` |
| `CAF` | lote 33 | `por-valor/CAF.json` | `CAF/fa-caf-pit-import.json` + `_import-reports/CAF.apply.json` |
| `CLNX` | lote 33 | `por-valor/CLNX.json` | `CLNX/fa-clnx-pit-import.json` + `_import-reports/CLNX.apply.json` |
| `COL` | lote 33 | `por-valor/COL.json` | `COL/fa-col-pit-import.json` + `_import-reports/COL.apply.json` |
| `ELE` | lote 33 | `por-valor/ELE.json` | `ELE/fa-ele-pit-import.json` + `_import-reports/ELE.apply.json` |
| `ENG` | lote 33 | `por-valor/ENG.json` | `ENG/fa-eng-pit-import.json` + `_import-reports/ENG.apply.json` |
| `FDR` | lote 33 | `por-valor/FDR.json` | `FDR/fa-fdr-pit-import.json` + `_import-reports/FDR.apply.json` |
| `FER` | lote 33 | `por-valor/FER.json` | `FER/fa-fer-pit-import.json` + `_import-reports/FER.apply.json` |
| `GRF` | lote 33 | `por-valor/GRF.json` | `GRF/fa-grf-pit-import.json` + `_import-reports/GRF.apply.json` |
| `IAG` | lote 33 | `por-valor/IAG.json` | `IAG/fa-iag-pit-import.json` + `_import-reports/IAG.apply.json` |
| `IBE` | lote 33 | `por-valor/IBE.json` | `IBE/fa-ibe-pit-import.json` + `_import-reports/IBE.apply.json` |
| `IDR` | lote 33 | `por-valor/IDR.json` | `IDR/fa-idr-pit-import.json` + `_import-reports/IDR.apply.json` |
| `ITX` | lote 33 | `por-valor/ITX.json` | `ITX/fa-itx-pit-import.json` + `_import-reports/ITX.apply.json` |
| `LOG` | lote 33 | `por-valor/LOG.json` | `LOG/fa-log-pit-import.json` + `_import-reports/LOG.apply.json` |
| `MAP` | lote 33 | `por-valor/MAP.json` | `MAP/fa-map-pit-import.json` + `_import-reports/MAP.apply.json` |
| `MEL` | lote 33 | `por-valor/MEL.json` | `MEL/fa-mel-pit-import.json` + `_import-reports/MEL.apply.json` |
| `NTGY` | lote 33 | `por-valor/NTGY.json` | `NTGY/fa-ntgy-pit-import.json` + `_import-reports/NTGY.apply.json` |
| `PHM` | lote 33 | `por-valor/PHM.json` | `PHM/fa-phm-pit-import.json` + `_import-reports/PHM.apply.json` |
| `RED` | lote 33 | `por-valor/RED.json` | `RED/fa-red-pit-import.json` + `_import-reports/RED.apply.json` |
| `REP` | lote 33 | `por-valor/REP.json` | `REP/fa-rep-pit-import.json` + `_import-reports/REP.apply.json` |
| `ROVI` | lote 33 | `por-valor/ROVI.json` | `ROVI/fa-rovi-pit-import.json` + `_import-reports/ROVI.apply.json` |
| `SAB` | lote 33 | `por-valor/SAB.json` | `SAB/fa-sab-pit-import.json` + `_import-reports/SAB.apply.json` |
| `SAN` | previo (`2026-12-21`) | `sector-san-pit-2026-12-21/observacion-sector-san-pit.json` | `fa-san-pit-2026-12-21/fa-san-pit-import.json` + `fa-san-pit-2026-12-21/import-fa-san-applied.json` |
| `SCYR` | lote 33 | `por-valor/SCYR.json` | `SCYR/fa-scyr-pit-import.json` + `_import-reports/SCYR.apply.json` |
| `TEF` | lote 33 | `por-valor/TEF.json` | `TEF/fa-tef-pit-import.json` + `_import-reports/TEF.apply.json` |
| `UNI` | lote 33 | `por-valor/UNI.json` | `UNI/fa-uni-pit-import.json` + `_import-reports/UNI.apply.json` |
| `VIS` | lote 33 | `por-valor/VIS.json` | `VIS/fa-vis-pit-import.json` + `_import-reports/VIS.apply.json` |

- Los `ACS`/`SAN` aplicados constan en `sector-acs-pit-2026-12-20/import-sector-acs-applied.json` / `fa-acs-pit-2026-12-20/import-fa-acs-applied.json` y `sector-san-pit-2026-12-21/import-sector-san-applied.json` / `fa-san-pit-2026-12-21/import-fa-san-applied.json`. El preflight y el presente acta dejan así identificados los 35 listos y la procedencia de la evidencia de cada uno.
