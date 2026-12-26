# Evidence pack — `v2.88.255-beta` / package `2.11.255-beta`

**Fecha:** 2026-12-26

**Ámbito:** sello de auditoría externa posterior a `v2.88.254-beta` (tag
inmóvil `6da6897e`). Publica el delta posterior a `.254`: pack v3 aislado,
contrato fundamental PIT `fundamental_pit_v1` con guard de consumo endurecido,
reauditoría de premisas ADR-058/059 con muestra viva de solo lectura, puerta
ADR-059.2 **CERRADA**, dictamen de generalización **`NO DEMOSTRADA`**, anexos
fechados en expedientes históricos y archivo del dictamen y CI verde de `.254`.

**Rama:** `fix/fundamental-pit-consumption-guard-v2` (PR
[#134](https://github.com/jvelasca/Bolsa_V1/pull/134) OPEN). **`main` no se
mueve** (`04796120` / `v2.88.247-beta`). PR
[#133](https://github.com/jvelasca/Bolsa_V1/pull/133) permanece OPEN.
**Tags históricos inmóviles:** `v2.88.254-beta` (`6da6897e`), `v2.88.253-beta`
(`95d531bc` → `5febe911`, **NO CERTIFICADO**), `v2.88.252-beta` (`c85ff9a1`,
último previo certificado); `.251` y `.250` siguen **NO CERTIFICABLE**.

## Qué sella

1. **Pack v3 aislado.** Contrato versionado nuevo `analysis_pack_v3` en
   `packages/py/analytics/src/bolsa_analytics/analysis/pack_v3.py` y
   `levels_v3.py`, cierra BK-PACK-01/02/03 (RSI en serie plana neutro `50.0`,
   ZigZag con confirmación y `availableAt`, pivots con OHLC de referencia,
   sesión y trazabilidad `as_of`). Referencia independiente y golden nuevos en
   `packages/py/analytics/tests/analysis_pack_v3_reference.py`,
   `tests/fixtures/analysis_pack_v3_golden.json` y
   `test_analysis_pack_v3_contract.py` (11 pruebas v3 + 32 goldens v2
   intactos). **No cableado** a la ficha v2 ni a `technical_analysis_service`;
   `analysis_pack_v2`, `analysis_engine_v2`, umbrales 60/40 y T1/T2 sin
   cambios.
2. **Contrato fundamental PIT v1.** `fundamental_pit_contract_v1.py` en
   `packages/py/application/src/bolsa_application/`, canal separado de
   `NewsChannelV1` y `analysis_engine_v2`, `schemaVersion 1.1.0` (aditivo sobre
   `1.0.0`), `contractHash` SHA-256 determinista, `completeness` y guard
   `evaluate_fundamental_pit_consumption` (`guard_v2`) con integridad de hash,
   `schemaVersion` admitida, fuentes reconocidas, procedencia dentro del corte
   UTC y coherencia de `statementAvailableAt`. Especificación en el anexo de
   ADR-059. Validación viva de solo lectura BBVA/ACS **14/14 checks** (181
   instrumentos con `statementPack`). No cableado a la ficha ni a noticias.
3. **Reauditoría de premisas ADR-058/059.** Expediente
   [`reauditoria-premisas-2026-12-25`](../reauditoria-premisas-2026-12-25/README.md):
   muestra viva de solo lectura `2026-12-25T19:24:24Z` (Alembic `086`,
   197 instrumentos, 10 fichas: 6 `in_progress`, 2 `neutral`, 2 `unmeasured`,
   0 propuestas, `closedOperable=0`), **puerta ADR-059.2 cerrada** y dictamen de
   generalización **`NO DEMOSTRADA`**. Anexos fechados en 7 expedientes
   históricos sin reescribir sus README ni invalidar huellas
   (`verify_historicos_hashes.py`: 7 MATCH, `differences=0`).
4. **Archivo del cierre `.254`.** Commit docs-only `a1dcf787` con el dictamen
   recibido y la certificación del Release tag CI verde de `v2.88.254-beta`
   ([`../v2.88.254/certificacion-ci-verde.md`](../v2.88.254/certificacion-ci-verde.md)).
5. **Bump y expediente.** Package `2.11.254-beta` → `2.11.255-beta`;
   literales `meta.bump`/`_BUMP` de los scripts DÍA-D alineados (guard
   `test_dia_d_bump_guard.py`); pin PAPER re-anclado tras el commit del sello;
   entrega, notas de release y CHANGELOG enlazados abajo.

## Validación local

Ver [`validacion-sello.md`](./validacion-sello.md). Resultados medidos antes
del commit del sello (no sustituyen el Release tag CI):

- Python: `ruff` **All checks passed**; `lint-imports` **4/4 KEPT** (793
  ficheros, 4699 dependencias); `mypy` **680 ficheros** sin errores; `pytest`
  aplicación + guardia de bump + pack v3 + ficha/scorecard analytics:
  **4146 passed, 2 skipped, 3 errors** (los 3 errores son de setup en
  `test_instrument_lifecycle_db.py`: `psycopg` sin `pq` local, DLL bloqueada
  por Application Control de Windows; ajenos a los cambios del sello; en CI
  corre con PostgreSQL). Batería focalizada del sello (guardia de bump, pack v3
  + goldens v2, `fundamental_pit_v1`, ficha y scorecard): **107 passed in
  12.17s**.
- Web: `typecheck`, `lint`, `contract:check` y `build` OK; suite completa
  **428 archivos / 3244 tests passed** (47.92s).
- Ventana/CI: `pnpm window:test` **86 pass / 0 fail**; hashes históricos
  **7 MATCH / differences=0**.
- Manifiesto: [`02-cierre-hashes.sha256.txt`](./02-cierre-hashes.sha256.txt),
  **0 discrepancias** contra el árbol del sello.

## Límites declarados

- No cambia cálculos del motor técnico ni ADR-058/059; `Δ motor = 0` y
  `Δ decisión = 0`; pack v2 y goldens v2 congelados.
- `analysis_pack_v3` y `fundamental_pit_v1` no están cableados a la ficha, a
  publicaciones ni al canal de noticias; su uso exige autorización expresa.
- Aprendizaje generalizable, mejora progresiva de la tasa de éxito y
  optimización acreditada por activo/régimen: **no demostrados**.
- ACS, BBVA, SAN e ITX siguen **REFUTED**.
- Alembic head `086_analysis_profile_versions`; sin migraciones aplicadas
  sobre `bolsa_v1` en este ciclo.
- No sustituye una auditoría independiente del SHA, ficheros y ejecuciones.

## Release tag CI

El certificador remoto es el Release tag CI de `v2.88.255-beta` sobre su SHA
exacto. Hasta que terminen en `success` `frontend`, `playwright (mock E2E)`,
`python`, `spine`, `shared` y el agregado `certify`, el sello **no se declara
certificado** por CI de tag. El resultado se registra por separado cuando el
run finalice.

## Invariantes

- **DINERO VIRTUAL.** `activationAllowed=false`. AUTO/PAPER **OFF**.
- Worker DÍA-D **OFF** por defecto de producto.
- PR #133 y PR #134 no fusionadas. `main` = `04796120` / `v2.88.247-beta`.
- Tags `.254`, `.253`, `.252`, `.251` y `.250` inmóviles.

## Refs

- [Entrega auditoría](../../entrega-auditoria-externa-v2.88.255-beta-2026-12-26.md)
- [Notas de release](../../release-notes-v2.88.255-beta.md)
- [Validación del sello](./validacion-sello.md)
- [Manifiesto SHA-256](./02-cierre-hashes.sha256.txt)
- [Reauditoría premisas 2026-12-25](../reauditoria-premisas-2026-12-25/README.md)
- [Pack v3 2026-12-25](../pack-v3-2026-12-25/README.md)
- [Fundamental PIT 2026-12-25](../fundamental-pit-2026-12-25/README.md)
- [Generalización 2026-12-25](../generalizacion-2026-12-25/README.md)
- [CHANGELOG](../../../../CHANGELOG.md)
