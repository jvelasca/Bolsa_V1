# ADR-060 — Contrato por capas: ejecución AUTO y salidas protectoras

- **Estado:** Accepted — contrato (2026-12-30). Documenta la política acordada. **No** certifica el commit `e89283c06dfac9285a3342e2ad88a0abac4ea589`. **No** autoriza AUTO, PAPER execute, workers ni fills. **No** cambia flags operativos.
- **Fecha:** 2026-12-30
- **Depende de:** [ADR-032](./032-operational-core-tradeplan-positionstate-execution.md) · [ADR-043](./043-position-automation.md) · tabla S-2 de salidas protectoras · H2 de kill switch
- **Gobernanza vigente:** `activationAllowed=false` · worker AUTO OFF · `PAPER_D_EXECUTE` OFF · Gate 0 PIT `BLOCKED` · P0 sin certificar · Ola 1 cierre parcial 3/7

## Contexto

El candado AUTO virtual se aplicaba a todo fill `paper_auto`, entradas y salidas, antes de distinguir el tipo de señal. El bypass cognitivo `exit_bypass_opening_gate` llegaba después: si el candado negaba, la salida no alcanzaba ExitPermission.

Bloquear toda ejecución no es, por sí solo, una protección segura cuando la ejecución AUTO esté permitida: una posición ya abierta puede necesitar una salida protectora aunque el libro de la cuenta esté en SEMI/MANUAL o no esté armado.

Armar AUTO (`operatingBook.mode=auto` y `autoArmed=true`) **no** autoriza fill. Execute sigue detrás de la Capa G.

El commit `e89283c` queda fuera de este ADR como objeto de cierre. La campaña `validation_campaigns/auto-gobernanza-auto-virtual-2026-12-30/` tiene sujeto `442c6dab`; sus hashes no certifican `e89283c` ni un sucesor.

## Decisión

Hay dos capas. Mientras la Capa G esté cerrada, la Capa B no abre fills de salida.

### Capa G — ejecución AUTO

Cerrada si ocurre cualquiera de estas condiciones:

- `activationAllowed=false` (constante de producto; no hay flag nuevo)
- `PAPER_D_EXECUTE` OFF
- kill switch ON
- kill switch no verificable

Con Capa G cerrada se deniegan **entradas y salidas** `paper_auto`. El runtime actual permanece fail-closed.

### Capa B — libro y cuenta (solo aperturas y salidas no protectoras)

Solo se evalúa cuando la Capa G está abierta. Deniega si:

- la cuenta no se resuelve o la lectura falla
- el libro no está persistido
- la cuenta no es `simulated` o no está `active`
- no es la cuenta Activa (`is_default`)
- el libro no es AUTO virtual armado (`mode=auto` y `autoArmed=true`)

La ruta legado (`account is None` + env ON, o libro ausente) **deniega**. No hay autorización implícita.

### Salidas protectoras

Cuando la Capa G está abierta, una salida protectora de una posición ya abierta se evalúa aparte de la Capa B:

- cuenta `simulated` presente
- posición abierta
- kill H2: AUTO DENY incluso protector; desriesgo humano SEMI ALLOW
- ExitPermission

Conjunto S-2 (`PROTECTIVE_EXIT_REASONS`):

- `STRUCTURAL_STOP`
- `TRAIL`
- `PORTFOLIO_RISK`
- `RISK_EXIT`
- `REGIME_EXIT`
- `KILL_SWITCH`
- `THESIS_INVALIDATION`
- más `immediate_risk` (stop tocado)

No son protectoras: `TARGET_1`, `TARGET_2`, `TIME_STOP`, `MANUAL`. Esas salidas AUTO siguen el mismo candado que las aperturas (Capa B).

Si el motivo de la salida no se puede clasificar, se trata como no protectora (fail-closed).

### Worker AUTO

Antes de cada tick el worker resuelve la cuenta Activa de forma inequívoca (`resolve_default_account_for_owner`). Un error de retarget **omite el turno**; no continúa con la cuenta anterior.

El tick exige: cuenta resuelta, `simulated`, `active`, libro persistido, `operatingBook.mode`, `autoArmed`, `PAPER_D_EXECUTE`, kill verificable y `activationAllowed`. Cualquier lectura fallida omite el turno.

### Persistencia del libro

Al crear una cuenta `simulated` el backend persiste `operatingBook` SEMI no armado. PATCH del libro exige `type=simulated`. La migración desde `localStorage` global **no** traslada `autoArmed=true` a otra cuenta: el fallback es SEMI no armado y se persiste.

## Consecuencias

- El runtime actual, con Capa G cerrada, sigue sin fills `paper_auto`.
- Los tests pueden abrir la Capa G parcheando `paper_auto_activation_allowed` y `PAPER_D_EXECUTE`; eso no autoriza el runtime.
- Este ADR no certifica P0, no desbloquea Gate 0 y no cierra Ola 1.
- Una auditoría de cierre posterior exige evidencia atada al SHA sucesor y CI en estado terminal. Este documento no sustituye esa auditoría.
