# Dictamen independiente — recorte de gobernanza AUTO virtual

- **Campaña:** `validation_campaigns/auto-gobernanza-auto-virtual-2026-12-30/`
- **Fecha:** 2026-12-30 (UTC)
- **Árbol:** `HEAD=442c6dabe5c6f0d9961d45f14e8174d88ac99dca`, rama `feat/adr-059-2-demo-empirica`; cambios locales sin commit ni push.
- **Naturaleza:** auditoría independiente de solo lectura, con sondas HTTP fail-closed. El PASS comunicado del recorte queda sustituido por este dictamen. Esta pasada no corrige código, no enciende `PAPER_D_EXECUTE`, worker AUTO ni kill switch, y no reescribe campañas históricas, `.env`, P0, Gate 0 ni la matriz de Ola 1.

## 1. Dictamen

**PASS CON RESERVAS** — el recorte mantiene el candado de ejecución y la ficha honesta de PAPER-VENTANA. El armado AUTO de esa cuenta coexiste con `activationAllowed=false` porque el armado no ejecuta.

| Control | Resultado |
| --- | --- |
| Runtime: worker AUTO off, `PAPER_D_EXECUTE` off, kill off | PASS |
| Cuenta demo EUR Activa, SEMI, predeterminada | PASS |
| PAPER-VENTANA AUTO armado, no predeterminada | PASS |
| Sondas HTTP fail-closed sin fills | PASS |
| Ficha `AUTO armado · ejecución off` | PASS |
| Tests focalizados de gate, perfiles y postura | PASS |
| Afirmación global «sin eventos desde el 23/12» | NO SOSTENIDA |
| Residuales de copy y gates | RESERVA |

Un PASS de este recorte no autoriza AUTO, PAPER, workers, execute HTTP ni campañas nuevas de activación. P0 sigue sin certificar. Gate 0 PIT sigue `BLOCKED`. Ola 1 sigue en cierre parcial 3/7. Ruta B y Ola 2 siguen no autorizadas.

## 2. Runtime releído

Snapshot inicial: `artifacts/health.json` (`2026-12-30T17:07:03Z`). Relectura posterior: `artifacts/health-reread.json` (`2026-12-30T17:11:10Z`).

- `auto_runtime.worker_enabled=false`
- `PAPER_D_EXECUTE` off (`risk.paperDExecuteEnv=false`)
- Kill switch off
- Worker DÍA-D habilitado, con `activationAllowed=false`. Ese worker no es el worker AUTO.
- Cuenta demo EUR (`default-account-seed`): simulated, active, `isDefault=true`, `operatingBook.mode=semi`, `autoArmed=false`
- PAPER-VENTANA-a9c515 (`1484e253d2d54645945a6b1d7`): simulated, active, `isDefault=false`, `operatingBook.mode=auto`, `autoArmed=true` desde `2026-12-30T16:38:23.913Z`

Actividad de `bolsa_v1` (`artifacts/runtime-db.json`, conteos posteriores en `artifacts/runtime-counts-after.json`):

| Serie | Hecho |
| --- | --- |
| Ticks AUTO desde el 29/12 | 0 |
| Eventos y ticks el 30/12 | 0 |
| Último tick | `2026-12-28T21:58:02Z` |
| Asientos de ledger desde el 23/12 | 0 |
| Último ledger de PAPER-VENTANA | `2026-12-22T17:42:15Z` |
| Último ledger de Cuenta demo EUR | `2026-12-10T20:17:01Z` |
| Conteos tras la auditoría | events 2730, ledger 128, ticks 13198, perfiles 4 |

### Caracterización de los 47 eventos del 28/12

La frase comunicada «no hay eventos de ejecución desde el 23/12» no se sostiene como afirmación global. En `bolsa_v1` hay 47 `execution_events` el `2026-12-28` (44 `APPLIED`, 3 `FAILED`), todos en venue `SIMULATED`, y 80 ticks AUTO el mismo día.

Esos 47 eventos pertenecen a 10 `account_id` que ya no existen en `investment_accounts`. Los `execution_id` y ticks llevan motores de ensayo (`auto-a9proc-*`, `auto-a9restart-*`, `auto-gd2-*`, `auto-idch-*`, `auto-cert-*`, `auto-v2*`, etc.). Quedan residuos solo en `execution_events`; no hay ledger, `position_states` ni `execution_policies` de esas cuentas.

Ninguno de esos 47 eventos tocó PAPER-VENTANA ni Cuenta demo EUR. PAPER-VENTANA conserva 59 eventos `APPLIED` históricos, el último el `2026-12-22T17:42:15Z`. La demo tiene 0 `execution_events`.

Esa actividad del 28/12 no reactiva PAPER-VENTANA y no demuestra fills nuevos del recorte del 30/12. Obliga a separar cuentas vivas, residuos de ensayos y ausencia de actividad el 30/12.

## 3. Candado de ejecución

Código: `packages/py/application/src/bolsa_application/virtual_auto_execute.py`.

Orden del gate con libro persistido: kill switch, simulated, status active, `is_default`, libro AUTO virtual, y después `PAPER_D_EXECUTE`. Sin libro, se conserva el candado legado de env.

Decisiones vivas (`artifacts/execute-lock-probes.json`):

- PAPER-VENTANA armada y no predeterminada → `allowed=false`, `reason=not_active`
- Cuenta demo SEMI predeterminada → `allowed=false`, `reason=account_not_auto`
- Hipótesis PAPER-VENTANA predeterminada, armada, env off → `allowed=false`, `reason=legacy_env_off`

El plan pedía confirmar `legacy_env_off` con `autoArmed=true` y env off. Esa razón aparece cuando la cuenta armada es la Activa (`is_default=true`). En el runtime actual PAPER-VENTANA queda bloqueada antes, por no ser la cuenta Activa. Ambos caminos niegan el fill.

Siguen bloqueando SEMI/MANUAL (`account_not_auto`), cuenta no simulated (`not_simulated`), status distinto de active (`inactive`) y kill switch (`kill_switch`) en `evaluate_virtual_auto_execute`.

Sondas HTTP con `PAPER_D_EXECUTE` off:

| Sonda | Resultado | Fill |
| --- | --- | --- |
| `POST /api/paper-desk/cycle` `dryRun=false`, demo y PAPER-VENTANA | 403 `paper_auto_env_blocked` | no |
| Paper D `execute=true` | HTTP 200, `executeStatus=blocked_env`, `execution=null` | no |
| Estudio AUTO `execute=true` | HTTP 200, `executeStatus=blocked_env`, reason `not_active` | no |
| `POST /api/position-automation/execute-auto` `dryRun=false` | 403 `paper_auto_env_blocked` | no |
| Route de execution policy inexistente | 404 | no |

PaperDesk HTTP rechaza `dryRun=false` por env antes de entrar al ciclo. Paper D y Estudio evalúan libro + env en el primer gate y omiten `kill_switch_on`; `ExecutionRouter.execute()` sí carga el kill efectivo. Con kill off en este runtime, esa omisión no abrió ejecución.

`require_http_paper_auto_env` solo vive en tests; las rutas de producción usan `require_paper_auto_execute` / el gate HTTP de PaperDesk.

Tras las sondas, los conteos de events, ledger, ticks y perfiles no cambiaron. No se encendió env, worker ni kill switch.

## 4. Honestidad de UI

Navegador, sin pulsar «Usar ahora» ni cambiar la cuenta Activa:

- Chip operativo: `SEMI` (cuenta demo EUR).
- Ficha de PAPER-VENTANA → Configuración: AUTO presionado, copy «La ejecución exige PAPER_D_EXECUTE y worker AUTO», badge `AUTO armado · ejecución off`.
- En esa ficha no aparece «AUTO · ejecutando en virtual».
- Hoy (`/mesa`) habla de Cuenta demo EUR y no muestra ejecución AUTO.
- Espacio AUTO (`/auto`) muestra «AUTO: Inactivo» y `DINERO VIRTUAL`.

`resolvePaperAutoPosture` exige `paperDExecuteEnv`, `workerEnabled` y kill off para marcar `executeEligible`. El panel de modo y Hoy usan ese resolver. Evidencia: `artifacts/ui-honesty.json` y `artifacts/paper-ventana-auto-armado-ejecucion-off.png`.

Residuales de copy, documentados y no corregidos en esta pasada:

1. `buildMesaOperationalHeader` / `mesa-next-action.ts` llama a `buildPaperAutoPosture` con el eco crudo de `PAPER_D_EXECUTE`. Si el env estuviera on y el worker off, el header podría declarar ejecución. Hoy el env está off y la cuenta activa es SEMI.
2. `daily-desk-auto-projection.ts` tiene un fallback que asume AUTO armado y usa `autoDesk.paperDExecute`. Hoy pasa el override `paperAuto` de `resolvePaperAutoPosture`.
3. `auto-reality.ts` etiqueta `Activo`/`Inactivo` según armado. No imprime «ejecutando en virtual». Puede decir `Activo` con worker off si la cuenta activa estuviera en AUTO armado.

Estas reservas no equivalen a activación.

## 5. Perfiles y tests

Sondas HTTP de perfil, sin persistir catálogo:

- `maxAcceptableLossPct=101` → 422 (`le=100`)
- Riesgo bajo + Swing agresivo sin ACK → 422 `risk_mismatch_ack_required`
- Perfiles en BD: 4 antes y 4 después; 0 perfiles AUDIT filtrados

Tests reejecutados (base efímera para Python; conteos vivos intactos):

| Batería | Resultado | Log |
| --- | --- | --- |
| Gate AUTO, HTTP gate, perfiles, ACK, fallback Moderado, schema | 39 passed, 2 warnings | `logs/test-py-focused.log` |
| Postura web, panel de modo, copy AUTO | 13 passed | `logs/vitest-web-focused.log` |
| `buildPaperAutoPosture` | 9 passed | `logs/vitest-shared-posture.log` |

El fallback Moderado queda cubierto por `test_missing_profile_falls_back_to_moderate_and_records_it` (`profileMissing=true`, `policyFallback=moderate`). El rango 0–100 queda cubierto por `test_investor_profile_guards.py` y el schema HTTP.

Estos tests no sustituyen `pnpm test:py` completo ni certifican P0.

## 6. Reservas que se conservan

1. El armado de PAPER-VENTANA no autoriza ejecución futura. Execute sigue detrás de cuenta Activa, libro AUTO armado, `PAPER_D_EXECUTE`, worker AUTO y kill off.
2. El runtime vivo de PAPER-VENTANA devuelve `not_active`, porque no es la predeterminada. `legacy_env_off` es la razón hipotética si esa cuenta pasara a ser la Activa con env off.
3. Paper D y Estudio omiten el kill en el primer gate; el Router lo vuelve a mirar.
4. Las notas de Paper D con execute bloqueado también dicen «Modo dry-run».
5. Hay residuales de copy que aún leen el eco crudo de `PAPER_D_EXECUTE` o etiquetan AUTO armado como `Activo`.
6. Quedan 47 eventos de ensayo del 28/12 en `execution_events` de cuentas ya borradas.
7. Los tests del recorte no certifican P0, no cierran Ola 1, no desbloquean Gate 0 y no autorizan Ruta B ni Ola 2.

Si alguna de estas reservas se quiere cerrar, corresponde un recorte posterior. Esta auditoría no modifica código.

## 7. Gobernanza sin cambios

| Elemento | Estado |
| --- | --- |
| Recorte AUTO virtual | **PASS con reservas** |
| `activationAllowed` | `false` |
| Worker AUTO | OFF |
| `PAPER_D_EXECUTE` | OFF |
| Kill switch | OFF |
| P0 certificado | `false` |
| Gate 0 PIT | `BLOCKED` |
| Ola 1 | Cierre parcial 3/7 |
| Ruta B / Ola 2 | NO AUTORIZADAS |
| Código de aplicación | Sin cambios en esta pasada |
| Commit / push | No realizados |

## 8. Dictamen final

El recorte de gobernanza AUTO virtual queda en **PASS con reservas**. PAPER-VENTANA puede estar configurada y armada en AUTO mientras la ejecución permanece apagada. La cuenta Activa sigue siendo la demo SEMI. No hubo fills el 30/12. El dictamen no autoriza AUTO, PAPER, workers ni execute HTTP.
