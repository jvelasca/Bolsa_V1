# Expediente de sello — `v2.88.256-beta` / package `2.11.256-beta`

**Fecha:** 2026-12-28

**Objeto:** sello de auditoría externa posterior a `v2.88.255-beta` (tag inmóvil
`8b64d155`, certificado por su Release tag CI verde) sobre la rama
`feat/adr-059-2-demo-empirica`. Publica el cierre documental, científico y de
gobernanza de ADR-059.2 acumulado en la rama: cierre funcional, persistencia
aislada de investigación, campaña y diagnóstico experimentales, sensibilidad del
compilador, validación de palancas, diseño y revisión v1, potencia real por
pliegue y decisión humana **Opción C (no prerregistrar ahora)**.

- **No se mueve `main`** (`04796120`, tag `v2.88.247-beta`).
- **No se fusionan PR abiertas.**
- **No se mueve ningún tag histórico**; `.255` es el último tag previo
  certificado por CI.
- La decisión científica **no cambia**: prerregistro **NO AUTORIZADO**,
  **0 hipótesis selladas o autorizadas**, hold-out **CERRADO**,
  `improvementDemonstrated=false`, `activationAllowed=false`.

## Identidad

| Verdad | Valor |
| --- | --- |
| Producto / tag | `v2.88.256-beta` |
| Package | `2.11.256-beta` (`package.json`) |
| Bump | `2.11.255-beta` → `2.11.256-beta` (también `meta.bump`/`_BUMP` de scripts DÍA-D) |
| Rama | `feat/adr-059-2-demo-empirica` |
| Base inmóvil | `v2.88.255-beta` → `8b64d155` (último tag previo certificado por CI) |
| `main` | `04796120` / `v2.88.247-beta` (sin cambios) |
| Alembic head | `088_analysis_profile_rollbacks` |
| Migraciones aplicadas sobre `bolsa_v1` | Ninguna en este ciclo |

## Qué publica

1. **Cierre funcional y gobernanza ADR-059.2.** Incluye el cierre funcional del
   autoaprendizaje gobernado, la persistencia aislada de investigación
   (migraciones `087_analysis_learning_experiments`) y el rollback gobernado
   con ancestro, integridad, actor/motivo y auditoría append-only
   (`088_analysis_profile_rollbacks`), sin tocar el ledger vivo ni activar
   AUTO/PAPER/LIVE.
2. **Historial experimental y de diseño.** Publica la campaña de hipótesis
   pre-registradas, el diagnóstico de refutaciones, la sensibilidad del
   compilador v1/v2, la validación de las 44 palancas efectivas, el diseño
   experimental v1 y la revisión de diseño v1, con sus dictámenes archivados y
   sin promoción de perfiles ni apertura del hold-out.
3. **Potencia real por pliegue y decisión humana.** Archiva
   [`lever-design-power.json`](../adr059-2-lever-design-governance-2026-12-28/lever-design-power.json)
   (`artifactHash`
   `3f44e64474d3885be628c939bc0b2c1bc4eccac7157885ba194f94b3f2bb1b1d`), la
   [`decision-record.md`](../adr059-2-lever-design-governance-2026-12-28/decision-record.md)
   con la **Opción C** registrada y el dictamen recibido en
   [`dictamen-potencia-gobernanza-adr059-2-2026-12-28/`](../dictamen-potencia-gobernanza-adr059-2-2026-12-28/README.md).
   Los cuatro finalistas quedan: 0 evaluables, 3 en riesgo y 1 no evaluable;
   `MIN_FOLD_CLOSED=10` no se relaja y no se sellan hipótesis.
4. **Código y pruebas de potencia de solo lectura.**
   `packages/py/analytics/src/bolsa_analytics/analysis/lever_design_power_v1.py`,
   `tools/adr059_2_demo_empirical/lever_design_power.py` y
   `tools/adr059_2_demo_empirical/tests/test_lever_design_power.py`. El hito de
   potencia no modifica compilador, perfil operativo, ledger ni base de datos.
5. **Verificador read-only y saneamiento de calidad.** `tools/adr059_2_reaudit.py`
   conserva exactamente sus siete checks; se autoriza en la superficie
   congelada el módulo de potencia (solo lectura) y el saneamiento Ruff de
   `experiment_v1.py` y su test, sin cambio de comportamiento y verificado de
   nuevo por el check 2. Se sincroniza el contrato OpenAPI generado
   (`apps/web/api/openapi.json`, `apps/web/src/api/schema.d.ts`).
6. **Bump y expediente.** Package y literales DÍA-D alineados; pin PAPER
   re-anclado al árbol del sello mediante `scripts/window-pin.mjs --write`.

## Validación local

El detalle de comandos y resultados medidos está en
[`validacion-sello.md`](./validacion-sello.md). Resumen:

- Ruff completo: **All checks passed!**
- Import-linter: **4 contratos KEPT / 0 broken**.
- Pytest focalizado ADR-059.2 + guardia de bump: **31 passed** (2 avisos de
  limpieza de residuos porque PostgreSQL local no responde).
- Batería ampliada de módulos afectados: **74 passed**.
- Verificador read-only `tools/adr059_2_reaudit.py`: **7 PASS / 0 PARTIAL /
  0 FAIL**.
- Web: `typecheck`, `lint`, `contract:check`, `build` OK; suite completa
  **428 archivos / 3247 tests passed**.
- `pnpm window:test`: **86 pass / 0 fail**.
- Mypy local no ejecutable en esta máquina por Application Control de Windows;
  el Release tag CI lo ejecuta sobre Linux.
- Manifiesto SHA-256 del sello: **0 discrepancias** con
  [`02-cierre-hashes.sha256.txt`](./02-cierre-hashes.sha256.txt).

## Invariantes y límites declarados

- **DINERO VIRTUAL.** `activationAllowed=false`; AUTO/PAPER **OFF**; worker
  DÍA-D **OFF** por defecto de producto.
- **No hay hallazgo científico positivo:** `improvementDemonstrated=false`,
  0 hipótesis confirmadas, 0 hipótesis selladas, 0 hipótesis autorizadas para
  prerregistro, hold-out **CERRADO**.
- La potencia es un diagnóstico de diseño sobre ventanas walk-forward; **no**
  reejecuta hipótesis ni autoriza evaluación en hold-out.
- El sello **no** aplica migraciones sobre `bolsa_v1` ni modifica el ledger
  vivo.
- El sello **no** es una certificación independiente y el commit no está
  firmado. El certificador remoto es el Release tag CI de `v2.88.256-beta`
  sobre su SHA exacto; si termina en verde, su certificación se archivará en un
  commit posterior solo de documentación sin mover el tag ni el manifiesto.
- No autoriza operativa real, AUTO, PAPER o LIVE.

## Documentos del sello

- [`validacion-sello.md`](./validacion-sello.md) — comandos y resultados locales.
- [`02-cierre-hashes.sha256.txt`](./02-cierre-hashes.sha256.txt) — manifiesto
  SHA-256 del sello.
- [`release-notes-v2.88.256-beta.md`](../../release-notes-v2.88.256-beta.md) —
  notas de la pre-release.
- [`entrega-auditoria-externa-v2.88.256-beta-2026-12-28.md`](../../entrega-auditoria-externa-v2.88.256-beta-2026-12-28.md) —
  punto de entrada para reauditoría externa desde GitHub.
- Evidencia de gobernanza ADR-059.2:
  [`adr059-2-lever-design-governance-2026-12-28/`](../adr059-2-lever-design-governance-2026-12-28/README.md)
  y
  [`dictamen-potencia-gobernanza-adr059-2-2026-12-28/`](../dictamen-potencia-gobernanza-adr059-2-2026-12-28/README.md).
