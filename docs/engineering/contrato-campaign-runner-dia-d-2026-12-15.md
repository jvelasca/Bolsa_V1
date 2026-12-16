# Contrato del Campaign Runner y de evidencias DÍA-D

- **Fecha:** 2026-12-15
- **Naturaleza:** contrato de aceptación y planificación. **Solo documentación: no implementa el runner, no crea scripts, no modifica código, datos, configuración, workers, política activa, PR ni plan.**
- **Base local de referencia:** `2c12e364`, árbol dirty. No autoriza commit, push, merge ni activación de workers AUTO/PAPER.
- **Estado de prerrequisito:** Gate 0 **NO SUPERADO**; PIT **BLOCKED** por ausencia de los 81 registros sectoriales históricos verificables.
- **Alcance:** definir el contrato del ejecutor automático de campañas de validación DÍA-D, sus estados, códigos de salida, aislamiento, evidencias reproducibles y criterios de aceptación.

## 1. Propósito y principios

El Campaign Runner debe permitir lanzar una campaña completa de validación sin comandos manuales dispersos y producir:

1. un dictamen de campaña reproducible;
2. un informe por prueba;
3. un conjunto de evidencias inmutable, trazable y exportable a la UI de estudios.

Principios no negociables:

- **Fail-closed:** una prueba omitida, no medida, incompleta o ejecutada con datos sintéticos no puede convertirse en `PASS`.
- **Sin autorización implícita:** un `PASS` técnico no autoriza merge, activación de AUTO/PAPER, ni dinero real.
- **Separación de áreas:** este contrato no modifica la lógica de negocio; orquesta pruebas y auditorías existentes o futuras aprobadas.
- **Aislamiento:** toda campaña usa una base de datos de validación dedicada y un entorno declarado; nunca escribe órdenes reales, posiciones reales, política activa ni journal real.
- **Inmutabilidad de evidencias:** una campaña no se sobrescribe. Una reejecución de fallidos crea una campaña hija explícitamente enlazada.
- **Determinismo:** mismas entradas, configuración y código deben producir el mismo resultado y los mismos hashes normalizados; las diferencias de reloj o entorno se excluyen del hash y se declaran.

## 2. Arquitectura de etapas

| Orden | Etapa | Responsabilidad | Pruebas/auditorías esperadas | Salida mínima |
| --- | --- | --- | --- | --- |
| 1 | Campaign Runner | Resolver versión, configuración, universo, fechas, parámetros y perfil | Validación de manifiesto y aislamiento | `campaign-manifest.json`, `campaign-run.json` |
| 2 | PIT Integrity | Datos de mercado, sector PIT, ADV20, divisa, huecos y procedencia | `sim_walk_pit_integrity_audit.py`, preflight, importador en lectura/dry-run | `checks/pit-*.json` |
| 3 | Identity | Identidad canónica y correspondencia entre capas | `sim_walk_identity_audit.py` | `checks/identity-*.json` |
| 4 | Causality | Ausencia de información futura e invariancia ante mutación futura | `sim_walk_causality_audit.py` | `checks/causality-*.json` |
| 5 | Execution | Decisiones, órdenes virtuales, fills, parciales, diferimientos y gaps | Tests de worker/motor y simulación determinista | `checks/execution-*.json`, artefactos |
| 6 | Accounting | Cartera, caja, costes, P&L realizado/no realizado y conciliación independiente | Tests contables y reconciliador independiente | `checks/accounting-*.json`, `reconciliation.json` |
| 7 | Lifecycle | Workers, leases, concurrencia, cancelación, reinicio, recuperación e idempotencia | Tests de repositorio/worker y auditor de ciclo de vida | `checks/lifecycle-*.json` |
| 8 | Strategy | Walk-forward, competencia Mode B, costes y robustez | Protocolo de comparación, auditor de competencia | `checks/strategy-*.json`, `strategy-report.json` |
| 9 | UI / E2E | Interpretación correcta de datos, estados y exportación | Vitest, Playwright mock y E2E real cuando proceda | `checks/ui-*.json`, capturas |
| 10 | Evidence Collector | Reunir JSON, logs, hashes, métricas, capturas y trazabilidad | Verificación de completitud e integridad | `evidence-manifest.json`, `hashes.sha256` |
| 11 | Acceptance Evaluator | Agregar estados y emitir dictamen | Reglas de agregación de la sección 3 | `report.json`, `dictamen.md` |

Flujo:

```text
Campaign Runner
  -> PIT Integrity -> Identity -> Causality
  -> Execution -> Accounting -> Lifecycle -> Strategy
  -> UI / E2E -> Evidence Collector -> Acceptance Evaluator
  -> report.json + dictamen.md + export/ui-study.json
```

Cada etapa es obligatoria para la campaña de aceptación real. Una etapa que no pueda ejecutarse por falta de prerrequisito queda como `BLOCKED` (a nivel de gate) o `NOT_RUN` (a nivel de check), nunca `PASS`.

## 3. Estados y reglas de agregación

### 3.1 Estados de un check o auditoría

Se reutilizan los cuatro estados del contrato común de auditoría en `packages/py/application/src/bolsa_application/dia_d_sim_audit.py`:

- `PASS`: se ejecutó en las condiciones exigidas, la evidencia está completa y cumple el resultado esperado.
- `FAIL`: se ejecutó y violó una condición exigida.
- `INCONCLUSIVE`: se ejecutó, pero la evidencia, cobertura o entorno son insuficientes (mocks, datos fabricados, procedencia incompleta, resultado parcial).
- `NOT_RUN`: no se ejecutó o su prerrequisito no se cumplió.

Agregación de checks, en orden de prioridad:

1. Si existe un `FAIL`, el agregado es `FAIL`.
2. Si no hay `FAIL` pero existe un `INCONCLUSIVE`, el agregado es `INCONCLUSIVE`.
3. Si no hay `FAIL` ni `INCONCLUSIVE` pero existe un `NOT_RUN`, el agregado es `NOT_RUN`.
4. Solo es `PASS` si todos los checks obligatorios son `PASS`.
5. Si la lista de checks está vacía, el agregado es `NOT_RUN`.
6. Si `notMeasured` no está vacío y el agregado era `PASS`, se degrada a `INCONCLUSIVE`.

### 3.2 Estado de gate y de campaña

A nivel de gate o campaña se añade `BLOCKED`:

- Un gate obligatorio es `BLOCKED` cuando un prerrequisito duro no está satisfecho (por ejemplo, Gate 0 por la ausencia de los 81 registros sectoriales PIT verificables).
- Un gate `BLOCKED` no es un fallo de código ni un `PASS`; impide emitir un dictamen global `PASS`.
- Si cualquier gate obligatorio es `FAIL`, la campaña es `FAIL`.
- Si no hay `FAIL`, pero algún gate es `BLOCKED`, la campaña es `BLOCKED`.
- Si no hay `FAIL` ni `BLOCKED`, pero algún gate es `INCONCLUSIVE`, la campaña es `INCONCLUSIVE`.
- Si no hay `FAIL`, `BLOCKED` ni `INCONCLUSIVE`, pero algún gate es `NOT_RUN`, la campaña es `NOT_RUN`.
- La campaña es `PASS` solo si todos los gates obligatorios son `PASS`.
- El estado global nunca puede ser `PASS` si existe un check `INCONCLUSIVE`, `NOT_RUN` o un campo en `notMeasured`.

### 3.3 Códigos de salida del Campaign Runner

| Código | Significado |
| --- | --- |
| `0` | Campaña `PASS` completa; solo entonces puede considerarse superada la campaña. |
| `1` | Error de uso, manifiesto inválido o configuración incorrecta. |
| `2` | Campaña `BLOCKED` (prerrequisito duro no cumplido). |
| `3` | Campaña `NOT_RUN`. |
| `4` | Campaña `INCONCLUSIVE`. |
| `5` | Campaña `FAIL`. |

Los scripts de auditoría individuales existentes conservan su contrato propio (`exit_code_for`: `0` solo `PASS`; `2` en el resto). El runner es responsable de mapear sus resultados al código de campaña; nunca debe convertir un `2` ajeno en `0` ni inferir `PASS` por ausencia de salida de error.

## 4. Manifiesto de campaña

Toda campaña se define con un manifiesto versionado. Ejemplo ilustrativo:

```json
{
  "schemaVersion": "dia-d-campaign-v1",
  "campaignId": "dia-d-acceptance-2026-12-15-synthetic-001",
  "profile": "synthetic",
  "createdAt": "2026-12-15T18:30:00Z",
  "parentCampaignId": null,
  "code": {
    "baseSha": "2c12e364",
    "packageVersion": "2.11.247-beta",
    "dirty": true,
    "dirtyDiffHash": "sha256:..."
  },
  "environment": {
    "os": "win32",
    "node": "...",
    "python": "...",
    "database": "validation-dedicated",
    "databaseUrlRef": "ENV:DIA_D_VALIDATION_DATABASE_URL",
    "migrationHead": "078",
    "workersAutoPaper": "OFF",
    "venue": "virtual"
  },
  "inputs": {
    "accountId": "validation-account",
    "universe": ["OR"],
    "t0": "2026-01-02",
    "t1": "2026-12-15",
    "benchmark": "buy_and_hold",
    "barsManifestHash": "sha256:...",
    "sectorPitExportHash": null
  },
  "frozen": {
    "mode": "B",
    "strategyIdentity": {},
    "policyIdentity": {},
    "bindingContextDigest": null,
    "referenceDate": "2026-12-15",
    "timezone": "Europe/Madrid",
    "calendar": "market-calendar"
  },
  "execution": {
    "maxDurationSeconds": 7200,
    "perTestTimeoutSeconds": 600,
    "cancelOnFirstFail": false,
    "keepDatabaseOnFailure": true,
    "outputRoot": "validation_campaigns"
  },
  "suites": [
    "pit",
    "identity",
    "causality",
    "execution",
    "accounting",
    "lifecycle",
    "strategy",
    "ui-e2e"
  ]
}
```

Reglas del manifiesto:

- `profile` solo admite `synthetic` o `real`.
- `profile: "real"` exige `sectorPitExportHash` no nulo, Gate 0 `PASS` y preflight del universo exacto `PASS`; si falta, el runner termina `BLOCKED` con código `2` antes de ejecutar el resto.
- `profile: "synthetic"` no puede declarar Gate 0 superado ni emitir un dictamen de rentabilidad o robustez histórica.
- `accountId` debe ser una cuenta de validación aislada; el manifiesto no puede apuntar a cuentas reales.
- `workersAutoPaper` debe ser `OFF`; cualquier otro valor invalida la campaña.
- Los secretos se referencian por variable de entorno (`ENV:...`) y nunca se escriben en manifiestos, logs o informes.

## 5. Estructura de evidencias

Propuesta de raíz configurable (no creada en esta fase): `validation_campaigns/<campaignId>/`.

```text
validation_campaigns/<campaignId>/
  campaign-manifest.json
  campaign-run.json
  report.json
  dictamen.md
  evidence-manifest.json
  hashes.sha256
  checks/
    <check-id>.json
  logs/
    <check-id>.stdout.log
    <check-id>.stderr.log
  artifacts/
    <etapa>/<artefacto>
  ui/
    captures/
    export/ui-study.json
```

Reglas de escritura:

- El directorio de campaña es inmutable: si ya existe, el runner rehúsa escribir y devuelve error de uso (`1`).
- Una reejecución de pruebas fallidas crea un nuevo `campaignId` con `parentCampaignId` apuntando a la campaña original; no modifica los archivos originales.
- Las escrituras usan archivo temporal y renombrado atómico; un fallo a mitad no deja un `report.json` como válido.
- Los logs y artefactos se registran con hash SHA-256 en `hashes.sha256`.
- Los hashes se calculan sobre datos normalizados y sin secretos; las diferencias de reloj, hostname, ruta absoluta o entorno se registran fuera del hash de reproducibilidad.
- No se almacenan credenciales, tokens, cadenas de conexión con contraseña ni datos personales.

## 6. Informes

### 6.1 Informe por prueba o auditoría

Debe conservar la estructura común `dia-d-sim-audit-v1` definida en `dia_d_sim_audit.py`, añadiendo metadatos de campaña:

```json
{
  "schemaVersion": "dia-d-sim-audit-v1",
  "audit": "pit_integrity",
  "runId": null,
  "campaignId": "dia-d-acceptance-2026-12-15-synthetic-001",
  "profile": "synthetic",
  "code": {
    "sha": "2c12e364",
    "packageVersion": "2.11.247-beta",
    "dirty": true
  },
  "inputs": {
    "schemaVersion": "dia-d-sim-walk-v6",
    "inputHash": null,
    "accountId": "validation-account",
    "t0": "2026-01-02",
    "t1": "2026-12-15",
    "universe": ["OR"]
  },
  "frozen": {
    "mode": "B",
    "strategyIdentity": {},
    "policyIdentity": {},
    "bindingContextDigest": null
  },
  "pit": {
    "barsSource": "postgres:ohlcv_bars",
    "sectorSources": [],
    "liquidity": {},
    "currency": null,
    "gaps": []
  },
  "checks": [
    {
      "id": "G0-PIT-01",
      "status": "NOT_RUN",
      "expected": "descripción",
      "observed": "descripción",
      "evidence": {},
      "reason": "gate0_pit_blocked"
    }
  ],
  "issues": [],
  "notMeasured": ["sector_pit_81"],
  "overall": "NOT_RUN"
}
```

Campos obligatorios por check: `id` único, `status` válido, `expected`, `observed`, `evidence` (objeto), `reason` (nullable). Un check sin evidencia sustantiva no puede ser `PASS`.

### 6.2 Informe de campaña

`report.json` contiene como mínimo:

- `schemaVersion`: `dia-d-campaign-report-v1`.
- `campaignId`, `parentCampaignId`, `profile`, `createdAt`, `finishedAt`.
- `code`: SHA/base, versión de paquete, estado dirty y hash del diff local si existe.
- `environment`: SO, versiones, base de datos de validación (sin credenciales), migración head, confinamiento de workers y venue.
- `inputs`: cuenta, universo, `t0`, `t1`, benchmark, hashes de datos.
- `frozen`: modo, identidad de estrategia y política, hashes, fecha de referencia, zona horaria y calendario.
- `gates`: lista ordenada con `id`, `status`, `checksTotal`, `checksPassed`, `checksFailed`, `checksInconclusive`, `checksNotRun`, `blockedReason`.
- `overall`: `PASS | FAIL | INCONCLUSIVE | NOT_RUN | BLOCKED`.
- `exitCode`: código de proceso correspondiente.
- `evidenceManifestHash`: hash de `evidence-manifest.json`.
- `limitations`: lista de límites declarados (por ejemplo, datos sintéticos, PIT bloqueado, competencia no efectiva).
- `notMeasured`: lista explícita de campos o comprobaciones no medidas.

`dictamen.md` es la representación legible del mismo resultado y no puede contradecir `report.json`.

## 7. Reglas de ejecución

1. **Reproducibilidad:** misma entrada, configuración, código y base deben reproducir los mismos artefactos normalizados y hashes. Se registran versiones exactas de paquete, migraciones y entorno.
2. **Aislamiento de base de datos:** la campaña usa una base de validación dedicada; queda prohibido ejecutar migraciones automáticas sobre la base auditada. Cualquier preparación de esquema se hace antes y se declara en el manifiesto.
3. **Límites de tiempo y cancelación:** cada prueba tiene timeout; la campaña tiene duración máxima; la cancelación es cooperativa y deja estado `cancelled` coherente, sin marcar nada como `completed`.
4. **Recogida automática:** stdout, stderr, JSON de auditoría, artefactos, hashes, métricas y capturas UI se recogen sin copia manual de números.
5. **Golden tests:** las comparaciones con resultados esperados se hacen contra artefactos versionados y normalizados; una diferencia de formato no puede ocultar una diferencia semántica.
6. **Reintentos:** una prueba fallida puede reejecutarse en una campaña hija o en un directorio de reintento enlazado; nunca se sobrescribe la evidencia original ni se borra el fallo previo.
7. **Códigos de salida:** el proceso devuelve código distinto de cero ante cualquier `FAIL`, `BLOCKED`, `INCONCLUSIVE` o `NOT_RUN` no opcional. No existe opción que convierta un test omitido en satisfactorio.
8. **Sin efectos laterales:** la campaña no escribe en tablas de operativa real, órdenes, posiciones reales, política activa, journal real ni activa workers AUTO/PAPER. Los E2E reales solo se ejecutan con Gate 0 `PASS` y en entorno aislado.

## 8. Contrato propuesto de CLI (no implementado)

La implementación queda fuera de esta fase documental. El contrato que deberá respetar el ejecutor es:

```text
node scripts/validation/campaign-runner.mjs \
  --manifest <ruta-manifiesto.json> \
  --out-root validation_campaigns \
  [--only-suite <suite>] \
  [--retry-of <campaignId>] \
  [--dry-run]
```

Reglas de CLI:

- `--dry-run` valida manifiesto y prerrequisitos sin ejecutar pruebas ni escribir evidencias definitivas.
- `--retry-of` exige una campaña padre existente y crea un nuevo directorio hijo; no modifica el padre.
- `--only-suite` no convierte la campaña en `PASS` global: el informe declara las suites no ejecutadas como `NOT_RUN`.
- Un código de salida distinto de `0` debe ser interpretable directamente por CI sin leer logs.

## 9. Criterios de aceptación del Plan A

El contrato del Campaign Runner se considera listo para implementación cuando:

1. Los estados y la agregación fail-closed están definidos y son compatibles con `dia_d_sim_audit.py`.
2. El manifiesto cubre versión, configuración, universo, fechas, parámetros, aislamiento y perfil `synthetic`/`real`.
3. La estructura de evidencias es inmutable, con hashes y manifiesto de evidencias.
4. Un check omitido, no medido o sintético nunca produce `PASS` de campaña.
5. La campaña bloqueada por Gate 0 devuelve `BLOCKED` y código `2`.
6. No existe ninguna ruta que escriba en operativa real ni que active AUTO/PAPER.

## 10. Huecos y límites

- El runner no existe todavía; este documento solo fija su contrato.
- Existen los scripts de auditoría de Gate 0 `sim_walk_pit_integrity_audit.py`, `sim_walk_identity_audit.py` y `sim_walk_causality_audit.py`; los scripts de contabilidad, artefactos, ciclo de vida, competencia y efectos laterales siguen pendientes de implementación según la matriz de aceptación.
- La causalidad permanece `NOT_RUN` tanto en DB como con `--pack` en el cierre actual; el contrato no la declara superada.
- La identidad tiene `PASS` limitado a los 81 instrumentos examinados y no sustituye al PIT.
- Gate 0 sigue `NO SUPERADO` hasta disponer de los 81 registros sectoriales PIT verificables y superar el preflight del universo exacto.

## 11. Referencias

- [Matriz de aceptación DÍA-D](matriz-aceptacion-dia-d-2026-12-15.md)
- [Contrato común de auditoría](../../packages/py/application/src/bolsa_application/dia_d_sim_audit.py)
- [Runner de ventana forward](../../scripts/window-forward-runner.mjs)
- [Run de evidencia PAPER](../../apps/api-python/scripts/auto_evidence_run.py)
- [Script de integridad PIT](../../apps/api-python/scripts/sim_walk_pit_integrity_audit.py)
- [Script de identidad](../../apps/api-python/scripts/sim_walk_identity_audit.py)
- [Script de causalidad](../../apps/api-python/scripts/sim_walk_causality_audit.py)
