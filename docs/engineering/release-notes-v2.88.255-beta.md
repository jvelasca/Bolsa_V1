## Objeto

Package `2.11.255-beta`. Tag anotado `v2.88.255-beta` sobre
`fix/fundamental-pit-consumption-guard-v2` (PR
[#134](https://github.com/jvelasca/Bolsa_V1/pull/134) OPEN).

Sello de auditoría externa posterior a `v2.88.254-beta` (tag inmóvil
`6da6897e7238004afa5985f889b4b7127640093b`, certificado por su Release tag CI
verde). No fusiona PR [#133](https://github.com/jvelasca/Bolsa_V1/pull/133) ni
PR #134 y no mueve `main` (`04796120`, tag `v2.88.247-beta`).

Tags históricos inmóviles:

- `v2.88.254-beta` → `6da6897e7238004afa5985f889b4b7127640093b` (último tag con
  Release tag CI verde).
- `v2.88.253-beta` → `95d531bc4e12a2c406722a811f8850314cf841c0` → `5febe911` (**NO
  CERTIFICADO**).
- `v2.88.252-beta` → `c85ff9a13b570d5500d2d59abe22d01a142d47f4`.
- `v2.88.251-beta` → `a824b15e` (**NO CERTIFICABLE**).
- `v2.88.250-beta` → `444760fa` (**NO CERTIFICABLE**).

**DINERO VIRTUAL.** `activationAllowed=false`. AUTO/PAPER **OFF**. Worker DÍA-D
**OFF** por defecto de producto. Alembic head `086_analysis_profile_versions`;
sin migraciones aplicadas sobre `bolsa_v1` en este ciclo.

Este sello **no** es una certificación independiente. El commit no está firmado.

## Checkout

```bash
git clone https://github.com/jvelasca/Bolsa_V1.git
cd Bolsa_V1
git fetch --tags
git checkout v2.88.255-beta
```

Un clon por defecto entrega `main`, que sigue en `.247`. El objeto de auditoría
es el **tag** `v2.88.255-beta`.

Punto de entrada:
[`docs/engineering/entrega-auditoria-externa-v2.88.255-beta-2026-12-26.md`](https://github.com/jvelasca/Bolsa_V1/blob/v2.88.255-beta/docs/engineering/entrega-auditoria-externa-v2.88.255-beta-2026-12-26.md)

Diff de referencia: `v2.88.254-beta` → `v2.88.255-beta`.

## Qué incluye respecto a `.254`

1. **Pack v3 aislado (cierre BK-PACK-01/02/03).** Nuevo contrato versionado
   `analysis_pack_v3` en `packages/py/analytics/src/bolsa_analytics/analysis/pack_v3.py`
   (RSI en serie plana neutro `50.0`, ZigZag con confirmación y `availableAt`)
   y `levels_v3.py` (pivots con OHLC de referencia, `session`,
   `referenceTimestamp` y `availableAt`), con referencia independiente, golden
   y 11 pruebas v3 nuevas. `analysis_pack_v2`, `analysis_engine_v2`, sus 32
   goldens, umbrales 60/40 y T1/T2 quedan intactos. El pack v3 **no** está
   cableado a la ficha ni a `technical_analysis_service`.
2. **Contrato fundamental PIT `fundamental_pit_v1`.** Nuevo
   `packages/py/application/src/bolsa_application/fundamental_pit_contract_v1.py`
   separado de `NewsChannelV1` y del motor técnico, con `schemaVersion 1.1.0`
   (aditivo sobre `1.0.0`), `contractHash` SHA-256 determinista, `completeness`
   y guard de consumo `evaluate_fundamental_pit_consumption` (`guard_v2`:
   contrato, `schemaVersion` admitida, integridad de hash, campos esenciales,
   cobertura/confianza, procedencia dentro del corte UTC, fuentes reconocidas y
   coherencia de `statementAvailableAt`). Especificación en el anexo de ADR-059
   y validación viva de solo lectura en BBVA y ACS (**14/14 checks**).
3. **Reauditoría de premisas ADR-058/059.** Expediente
   [`evidence/reauditoria-premisas-2026-12-25/`](./evidence/reauditoria-premisas-2026-12-25/README.md)
   con muestra viva de solo lectura (`2026-12-25T19:24:24Z`, Alembic `086`,
   197 instrumentos, 10 fichas, `closedOperable=0`), **puerta ADR-059.2
   CERRADA** y dictamen de generalización **`NO DEMOSTRADA`**
   ([`evidence/generalizacion-2026-12-25/`](./evidence/generalizacion-2026-12-25/README.md)).
   Anexos fechados en 7 expedientes históricos sin editar sus README ni
   invalidar sus huellas (`verify_historicos_hashes.py`: 7 MATCH,
   `differences=0`).
4. **Archivo del cierre `.254`.** Dictamen recibido y certificación del Release
   tag CI verde de `v2.88.254-beta` en el commit docs-only `a1dcf787`.
5. **Bump y pin.** Package `2.11.254-beta` → `2.11.255-beta` y literales
   `meta.bump`/`_BUMP` de los scripts DÍA-D alineados (guard
   `test_dia_d_bump_guard.py`); pin PAPER re-anclado al árbol del sello.

## Validación local

- Python: `ruff` **All checks passed**; `lint-imports` **4/4 KEPT** (793
  ficheros, 4699 dependencias); `mypy` **680 ficheros** sin errores; `pytest`
  aplicación + guardia de bump + pack v3 + ficha/scorecard analytics:
  **4146 passed, 2 skipped, 3 errors** (3 errores de setup en
  `test_instrument_lifecycle_db.py` por `psycopg` sin `pq` local, ajenos al
  sello); batería focalizada del sello **107 passed in 12.17s**.
- Web: `typecheck` exit 0; `lint` exit 0; suite completa
  **428 archivos / 3244 tests passed** (47.92s); `contract:check` **OK**;
  `build` OK.
- Evidencia y manifiesto:
  [`evidence/v2.88.255/README.md`](./evidence/v2.88.255/README.md),
  [`validacion-sello.md`](./evidence/v2.88.255/validacion-sello.md) y
  [`02-cierre-hashes.sha256.txt`](./evidence/v2.88.255/02-cierre-hashes.sha256.txt).

## Release tag CI

El certificador remoto es el **Release tag CI de `v2.88.255-beta` sobre su SHA
exacto**. Hasta que ese workflow termine en verde, este sello **no se declara
certificado por CI de tag**. `v2.88.254-beta` es el último tag previo
certificado; `v2.88.253-beta` permanece **NO CERTIFICADO** por su Release tag
CI rojo
([`evidence/v2.88.253/release-tag-ci-rojo.md`](./evidence/v2.88.253/release-tag-ci-rojo.md)).

## Límites declarados

- No cambia cálculos del motor técnico ni ADR-058/059; `Δ motor = 0` y
  `Δ decisión = 0`.
- `analysis_pack_v3` y `fundamental_pit_v1` no están cableados a la ficha, a
  publicaciones ni al canal de noticias; su uso exige autorización expresa.
- No demuestra aprendizaje generalizable, mejora progresiva de la tasa ni
  optimización acreditada por activo/régimen.
- ACS, BBVA, SAN e ITX siguen **REFUTED**.
- No sustituye una auditoría independiente del SHA, ficheros y ejecuciones.
- No reproduce la BD local ni aplica migraciones sobre `bolsa_v1`.
- No autoriza operativa real, AUTO, PAPER o LIVE.

## Excluido del sello

Recapturas PNG ajenas al sello, borradores locales, `.env`,
`apps/launcher/.venv` y logs/cachés locales.
