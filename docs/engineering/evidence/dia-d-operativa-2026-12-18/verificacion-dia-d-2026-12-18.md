# DÍA-D operativa — corrección, cobertura por valor y verificación integral (2026-12-18)

## 1. Correcciones entregadas

- **Resolución transparente de sesión DÍA-D** (`resolve_dia_d_session` en `packages/py/application/src/bolsa_application/dia_d_auto.py`, integrada en `v2_89_dia_d_auto_replay.py`): un día sin barra D1 (festivo, fin de semana o posterior a la última barra) se resuelve a la última sesión anterior con contexto. El artefacto conserva `day = requestedDay` y declara `meta.requestedDay`, `meta.sessionDay`, `meta.dayResolution`, motivo y límite explícito. La UI (`dia-d-auto-panel.tsx`) muestra el aviso y `estudio-chain-evidence.tsx` declara sesión y alcance.
- **Sin warnings de asyncio en el error**: `v2_89` usa `asyncio.Runner(loop_factory=asyncio.SelectorEventLoop)` en Windows; `auto_ops_dia_d.py` compacta stderr priorizando `# BLOQUEADO: ...`.
- **Alcance estricto por valor**: `day_durable_chain_counts(..., instrument_ids=...)` y `_read_executed_facts(..., instrument_ids=...)` filtran journal, TOP3, reservas, fills y órdenes de salida por instrumento(s) del watch. El artefacto por valor declara `executedDetail.scope = {kind:"watch", instrumentIds:[...]}` y el límite correspondiente.
- **Sim Walk D→hoy en ESTUDIO**: `diaDValueDay` usa el día real de ciclo o deja `null` si es hoy/ausente para aplicar la fecha de respaldo declarada (-30 días); `ValueDiaDSimulator` mantiene selector editable, resumen completo en tarjeta al completar y enlace a película/pantalla completa.
- **Evidencia DÍA-D completa por valor en ESTUDIO**: 9 pasos declarado/ejecutado/veredicto, OOS, límites, alcance, sesión, identidades durables y errores compactos.
- **Cobertura de tests**: backend (`pytest`), frontend (`Vitest`), E2E mock y spec gráfico Playwright (`gp-e2e-value-dia-d-sim-graphics.spec.ts`) ejecutados en verde durante la implementación.

## 2. Verificación real (contra PostgreSQL + API + UI reales)

### 2.1 DÍA-D global con D = 2025-01-01

- Job real en cola: `35e8ddba75be4372930b761c0` (`dia_d_replay`, cuenta `default-account-seed`), completado en **83,4 s** (exit 0).
- Artefacto canónico: `operability_runs/dia-d-auto/default-account-seed/dia-d-auto-2025-01-01.json`.
- Declarado: `day = 2025-01-01`, `meta.requestedDay = 2025-01-01`, `meta.sessionDay = 2024-12-31`, `dayResolution.reason = prior_session`, límite explícito de sesión y límite de alcance por watch.
- Cadena de 9 pasos presente: `SIGNAL`, `TOP_N`, `RISK`, `RESERVATION`, `ORDER`, `FILL`, `PROTECTION`, `SETTLEMENT`, `CYCLE_CLOSED`; resumen `DIVERGENT` (2 match, 2 divergent, 5 not measured); OOS y límites presentes.
- UI real (`/auto-monitor?mode=dia-d&day=2025-01-01`): aviso visible «D solicitado 2025-01-01 no tiene barra D1 (no es sesión): se verificó la sesión anterior 2024-12-31 · motivo: prior_session» y cadena de 9 pasos renderizada. Captura: `04-real-dia-d-2025-01-01.png`.

### 2.2 DÍA-D por valor (ITX) por cola real

- Job real: `0b9d24d228464f1e8a26dcea8` (`dia_d_value_replay`, `payload.symbol = ITX`), completado; artefacto propio en `operability_runs/dia-d-auto/default-account-seed/values/ITX/dia-d-auto-2025-01-01.json` (no toca el artefacto del día completo).
- `meta.watch = ["ITX"]`, `watchInstrumentIds = ["cmvqgdwd00003xn4gkb75hwsa"]`, alcance `watch` solo con el instrumento de ITX; sesión `2024-12-31`; 9 pasos, OOS y 9 límites.
- UI real ESTUDIO (`/auto-monitor?mode=daily`) tarjeta ITX: al elegir 2025-01-01 y abrir evidencia se muestran 9 filas de pasos, OOS, límites, alcance y sesión. Captura: `06-real-estudio-ITX-dia-d-evidence.png`.

### 2.3 Auditoría de los 81 valores de ESTUDIO

Informe detallado: `estudio-81-audit.md` y `estudio-81-audit.json`.

- **Composición**: 81 entradas = 81 instrumentos, **79 símbolos únicos**; duplicados de catálogo `BBVA` y `SAN` (4 entradas de ESTUDIO, identidad PIT ambigua).
- **Barras D1**: 81/81 con barras (156–1317 barras); 58 valores con barra el 2024-12-31 y 22 resuelven al 2024-12-30 (calendarios de mercado distintos). **ACS** solo tiene datos desde 2026-07-02 → `before_range` para D=2025-01-01.
- **Parte diario ESTUDIO**: 81/81 `no_signal` (`stance:review_strategy`), 0 planes, 0 vínculos de estrategia; cadena durable: 0/81 valores con ciclos (0 ciclos, 0 medidos).
- **Cobertura de estrategia**: `instrument_strategy_tops` 80/81; `research_trials` PIT ≤ t0 de respaldo (2026-11-18) 80/81 (falta en el segundo instrumento `BBVA`, `fe401049c989432dbae2ec3bd`, que además no tiene top ni propuesta durable).
- **Observaciones sectoriales PIT**: 79/81 valores tienen observación, pero **todas las existentes tienen `as_of = 2026-12-18`**, por lo que 0/81 hay ≤ `2026-11-18`; `SU` y el segundo `BBVA` no tienen observación.

#### Replays reales por valor en directorio temporal (81/81)

Lote real ejecutado contra PostgreSQL con `--at 2025-01-01 --watch <símbolo|id>` y salida temporal en `C:\Users\josea\AppData\Local\Temp\dia-d-audit-values` (sin escribir artefactos canónicos ni BD). Resultado: `estudio-81-dia-d-artifacts-audit.json`.

- **80/81 completados** (exit 0): 80/80 con **9 pasos**, **OOS presente**, **9 límites**, `readOnly=true`, `schemaVersion=dia-d-auto-v1`, alcance acotado al instrumento verificado y límite explícito de resolución de sesión.
- Sesiones: **58** → `2024-12-31`, **22** → `2024-12-30`; todos con `prior_session` declarado. Veredicto resumen de los 80: `DIVERGENT` (2 match / 2 divergent / 5 n/d en 77 valores; variantes 3/1/5 y 4/0/5 en 2 y 1 valores).
- **1/81 fallido fail-closed**: `ACS` (`cmvqgdwd80007xn4gqshq1me7`) → `# BLOQUEADO: no se pudo ejercitar el DÍA-D AUTO (RuntimeError: no hay sesión con barra D1 para el día 2025-01-01: before_range (calendario de barras 2026-07-02..2026-12-18))`. Error compacto, sin warnings.

### 2.4 Sim Walk real (muestra representativa) y huecos reales

Runs reales en `/api/dia-d-sim/runs` (dinero virtual, servidor resuelve estrategia/barras):

| Run | Símbolo | t0 → t1 | Resultado real |
| --- | --- | --- | --- |
| `ddf6eb5e46404826af95ab658` (previo) | BBVA | 2024-11-01 → 2026-12-18 | `failed`: `pit_instrument_ambiguous:BBVA` |
| `5e257a8c89504e7b83be06a10` | ACS (sin ciclo) | 2026-11-18 → 2026-12-18 | `failed`: `pit_sector_missing:ACS` |
| `9f69398ae822425e83f9bd599` | ITX (sin ciclo) | 2026-11-18 → 2026-12-18 | `failed`: `pit_sector_missing:ITX` |
| `54c3ba4f5db34206ae4be680b` | ITX (D festivo) | 2025-01-01 → 2025-01-31 | `failed`: `pit_sector_missing:ITX` |
| `0987b6846a864cb69d872c25b` (lanzado desde UI real) | ITX | 2026-11-18 → 2026-12-18 | `failed`: `pit_sector_missing:ITX` |

- La tarjeta real de ITX en ESTUDIO abre Sim Walk con fecha por defecto **2026-11-18** (pasada y válida) y botón habilitado (`07-real-estudio-ITX-sim-walk-default.png`); al lanzar, el run real falla cerrado y la UI muestra el error (`08-real-estudio-ITX-sim-walk-real-error.png`).
- **No existe ningún valor de ESTUDIO con ciclo durable en la cadena real actual (0/81)**, por lo que no se puede ejecutar una muestra real «con ciclo» sin fabricar estado.
- El bloqueo real del Sim Walk hoy es de **datos PIT**: todas las observaciones sectoriales son del mismo día (`as_of = 2026-12-18`), mientras el Sim Walk exige contexto PIT `≤ t0` y la UI exige `t0 < hoy` (2026-12-18). Además `BBVA`/`SAN` tienen identidad duplicada (`pit_instrument_ambiguous`) y ACS no tiene historial de barras anterior a 2026-07-02.

### 2.5 Sim Walk real de SAN (identidad canónica + fallback PIT declarado)

- **Catalogo tras limpieza idempotente** (`scripts/ops/cleanup_duplicate_instruments_2026_12_18.py --apply`): Banco Santander `cmvqgdwcp0000xn4gvuf7pqvl` conserva `symbol=SAN` activo y es el único `SAN` activo; `a602b52b7b3a4c2486b0e6c60` pasa a `symbol=SAN.PA`, `name=Sanofi` (mismo id, activo); `fe401049c989432dbae2ec3bd` queda `is_active=false` y fuera de `instrument_list_items` (`estudio`). Una segunda ejecución reportó `0` cambios (idempotente).
- **Resolución por identidad**: el run envía `valueInstrumentId` y el `ValueDiaDSimulator` lo propaga desde `AutoSimularValorPage`/ESTUDIO; el backend resuelve la fila canónica activa por `instruments.id` sin ambigüedad de ticker. Si el ticker de la tarjeta fuera obsoleto, manda el símbolo canónico y se declara `pit_instrument_symbol_mismatch`; sin `valueInstrumentId` la ambigüedad de ticker sigue siendo fail-closed.
- **Fallback PIT declarado**: opt-in explícito `allowSectorAsOfFallback`; si no hay observación sectorial `<= t0` se usa la última disponible conservando su fecha real y se añade `pit_sector_missing_as_of_fallback` a `declaredGaps`. La liquidez sigue siendo estrictamente `<= t0`; sin opt-in sigue fallando `pit_sector_missing`, y con opt-in sin ninguna observación sigue fallando cerrado. No se fabrican observaciones históricas.
- **Run real lanzado por API** (`5e90fc0a292f4e299e5c762c8`): `valueSymbol=SAN`, `valueInstrumentId=cmvqgdwcp0000xn4gvuf7pqvl`, `t0=2026-11-18`, `t1=2026-12-18`, `allowSectorAsOfFallback=true` → `completed` en ~1 s, `declaredGaps = ["pit_sector_missing_as_of_fallback", "strategy_version_not_declared"]`, `bindingContext.SAN = {sector: "Financial Services", sectorAsOf: "2026-12-18", liquidityAsOf: "2026-11-18", ...}`.
- **Run real lanzado desde la UI real** (`f22ab6308e97473c9df858cfd`, `/auto/simular-valor?symbol=SAN&instrumentId=cmvqgdwcp0000xn4gvuf7pqvl&diaD=2026-11-18&from=estudio`, checkbox de fallback marcado): `completed`, 23/23 días; la UI muestra `Estado: Terminado`, `Progreso: 23 / 23 días · último día 2026-12-18`, aviso ámbar «Hueco PIT declarado: sector sin observación ≤ DÍA-D… sectorAsOf: 2026-12-18… liquidez PIT ≤ DÍA-D», resumen final (retorno neto 0,00 %, B&H −3,65 %, exceso +3,65 %, 0 fills, 0 operaciones cerradas, veredicto `INCONCLUSIVE` por `insufficient_closed_round_trips`) y `Huecos declarados: pit_sector_missing_as_of_fallback, strategy_version_not_declared`. Sin «Estado: Fallido» ni «Progreso: Sin dato todavía». Captura: `09-real-estudio-SAN-sim-walk-declarado.png`.
- **Alcance de la corrección**: este run de SAN es una simulación real completada con dinero virtual y contexto PIT declarado; no implica señal operativa ni historial sectorial retroactivo. El resto de valores de ESTUDIO con la misma carencia sectorial pueden usar el mismo opt-in declarado desde la UI.

## 3. Huecos reales a resolver (sin fabricar resultados)

1. **Historial sectorial PIT**: ingerir observaciones sectoriales históricas (o snapshots con `as_of ≤ t0`) para que el Sim Walk por valor pueda pasar `_attach_pit_context` en fechas pasadas. Mientras tanto, cualquier run real de valor falla cerrado por `pit_sector_missing`.
2. **Duplicados de instrumento**: unificar/asignar identidad canónica para `BBVA` y `SAN` (4 entradas de ESTUDIO, 2 instrumentos duplicados); el segundo `BBVA` (`fe401049c989432dbae2ec3bd`) carece además de top de estrategia, trials PIT y observación sectorial.
3. **ACS sin histórico**: solo 156 barras D1 desde 2026-07-02; no se puede verificar D=2025-01-01 (fail-closed `before_range`). Requiere backfill de barras o elegir un D dentro de su rango.
4. **Sin ciclos durables en ESTUDIO**: 0/81 valores con ciclo en la cadena durable actual y 0 planes diarios; se necesita ejecutar la operativa diaria/propuestas para poblar ciclos y hechos ejecutados. Mientras tanto los artefactos DÍA-D son honestamente `DIVERGENT` con 5 pasos no medidos.

## 4. Capturas de evidencia

- `01-estudio-sim-svg-player.png` — reproductor SVG del Sim Walk en ESTUDIO (mock gráfico, curva + cursor).
- `02-value-dia-d-movie-inicial.png` / `03-value-dia-d-movie-hoy.png` — película de velas, HUD, curva de equity, operaciones y resumen final (mock gráfico).
- `04-real-dia-d-2025-01-01.png` — UI real DÍA-D con aviso de sesión resuelta y cadena de 9 pasos.
- `06-real-estudio-ITX-dia-d-evidence.png` — UI real ESTUDIO ITX con evidencia DÍA-D completa.
- `07-real-estudio-ITX-sim-walk-default.png` — UI real ESTUDIO ITX, Sim Walk con fecha válida por defecto.
- `08-real-estudio-ITX-sim-walk-real-error.png` — UI real del Sim Walk tras lanzamiento real (hueco PIT declarado).
- `09-real-estudio-SAN-sim-walk-declarado.png` — UI real del Sim Walk por valor de SAN (Banco Santander) completado con `valueInstrumentId` y fallback sectorial declarado: estado terminado, aviso ámbar y resumen final.
