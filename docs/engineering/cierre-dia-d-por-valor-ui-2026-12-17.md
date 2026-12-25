# Cierre de la UI y el flujo DÍA-D por valor (2026-12-17)

- **Rama:** `feat/dia-d-por-valor-simulador`
- **Estado:** cierre funcional de la UI y el flujo DÍA-D por valor. Sin cambio de
  versión, sin sello de evidencia y sin cambio en la autorización de AUTO.
- **Alcance:** recorrido DÍA-D por valor desde Cartera, Estudio, listas y monitor
  hasta `/auto/simular-valor`, con simulación, banner, película, realimentación y
  dictamen.

## Alcance funcional

1. **Entrada — Cartera transmite `diaD`.** Cada posición expone «Simular D→hoy»
   y construye el enlace a `/auto/simular-valor` con `diaD` derivado de la fecha
   de apertura de la posición y `instrumentId` cuando está disponible.
2. **Navegación.** La página `/auto/simular-valor` y el ítem «Simular valor» de
   la navegación AUTO convergen en el mismo simulador por valor; Estudio, listas
   y monitor enlazan a ella.
3. **Simulación.** El banner diferencia la **fecha simulada** del **hoy real**,
   con contador de día, progreso y aviso de honestidad («Dinero virtual», no es
   PAPER ni autoriza dinero real). Incluye película de reproducción día a día y
   realimentación con confirmación explícita.
4. **Dictamen.** El resultado del run incorpora `valueVerdict` con
   `dia_d_confirmed`, `dia_d_refuted` o `INCONCLUSIVE`, motivo, identidad de
   estrategia, acciones propuestas y estado de re-etiquetado cuando aplica.
5. **Aplicación.** El E2E mock recorre Cartera → `/auto/simular-valor` → banner
   → reproducción día a día → resumen → Aplicar con confirmación; el mismo spec
   cubre Estudio (pestaña de simulación, lanzamiento, reproducción y resumen).

## Cambios de cierre

- `.env.example`: `DIA_D_SIM_RUN_WORKER_ENABLED=true` queda **comentado** para
  respetar el default OFF, con nota de independencia respecto a los workers
  AUTO/PAPER y de que no autoriza operativa real.
- `packages/py/infrastructure/src/bolsa_infrastructure/config.py`,
  `apps/api-python/src/bolsa_api/background/dia_d_sim_run_worker.py`,
  `docker-compose.yml` y `docs/adr/056-dia-d-sim-walk.md`: nota explícita de
  separación de controles y `activationAllowed=false` para operativa real.

## Verificación local ejecutada

Todas las comprobaciones son locales sobre el árbol de trabajo actual.

### Pytest (`test_dia_d_sim_value_run.py`)

```powershell
$env:PYTHONPATH="packages/py/application/src;packages/py/domain/src;packages/py/infrastructure/src;apps/api-python/src"
python -m pytest apps/api-python/tests/test_dia_d_sim_value_run.py -q --tb=short --noconftest
```

Resultado: **13 passed** (1.23s en la última ejecución; 13 tests recogidos, el
«13/13» queda confirmado). Cubre adaptador de símbolo único, creación y
ejecución de runs por valor, resolución de estrategia y `valueVerdict`
(`CONFIRMED` / `REFUTED` / `INCONCLUSIVE`, `dia_d_confirmed`, `dia_d_refuted` y
re-etiquetado). `ruff check` sobre los archivos Python modificados: **All checks
passed**.

Nota de entorno: en esta máquina el `conftest.py` de la suite no pudo cargar el
`.env` local por un byte no UTF-8 (`UnicodeDecodeError` en la posición 994), de
modo que la ejecución del archivo objetivo se hizo con `--noconftest`. El `.env`
no está versionado.

### Vitest

```powershell
pnpm --filter @bolsa/web exec vitest run \
  src/features/auto-sim-walk/value-dia-d-simulator.test.tsx \
  src/features/auto-sim-walk/value-dia-d-banner.test.tsx \
  src/features/auto-sim-walk/value-dia-d-feedback-model.test.ts \
  src/features/auto-sim-walk/value-dia-d-feedback-panel.test.tsx \
  src/features/auto-sim-walk/sim-walk-to-replay.test.ts \
  src/features/auto/auto-nav.test.ts \
  src/features/auto/auto-analisis-page.test.tsx \
  src/features/trading/operations-panel-pnl-tone.test.tsx
```

Resultado: **8 archivos, 45 tests passed** (adaptador, banner, feedback y
transmisión de `diaD` desde Cartera incluidas).

### E2E mock

```powershell
$env:E2E_RUN='1'
$env:PLAYWRIGHT_BROWSERS_PATH="$env:LOCALAPPDATA\ms-playwright"
pnpm --filter @bolsa/web e2e -- gp-e2e-value-dia-d-sim-mock.spec.ts
```

Resultado: **2 passed** (ESTUDIO y CARTERA). En este entorno fue necesario
apuntar `PLAYWRIGHT_BROWSERS_PATH` a `%LOCALAPPDATA%\ms-playwright` porque la
ruta de caché del sandbox no contenía los binarios de Chromium.

## Precisión de seguridad

- `DIA_D_SIM_RUN_WORKER_ENABLED=true` habilita **únicamente** el worker de
  simulación DÍA-D por valor (`dia_d_sim_run_worker`). No habilita los workers
  de AUTO (`AUTO_SIMULATION_WORKER_ENABLED`) ni los workers PAPER
  (`PAPER_D_EXECUTE`); son controles independientes.
- Se mantiene `activationAllowed=false` para la operativa real. Un dictamen
  favorable (`dia_d_confirmed`) o un replay del simulador no constituyen
  `PAPER_CONFIRMED` ni autorizan ejecución real.
- El estado de autorización de AUTO no cambia con este cierre.

## Salvedad

Las verificaciones anteriores son comprobaciones locales (Pytest, Vitest y E2E
mock). No constituyen verificación independiente del repositorio ni
certificación de CI remoto. Con esa salvedad, el alcance funcional descrito
queda cerrado sin modificar la autorización de AUTO.
