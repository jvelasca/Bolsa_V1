## Objeto

Package `2.11.256-beta`. Tag anotado `v2.88.256-beta` sobre
`feat/adr-059-2-demo-empirica`.

Sello de auditoría externa posterior a `v2.88.255-beta` (tag inmóvil
`8b64d155`, certificado por su Release tag CI verde). Publica para contraste
independiente externo desde GitHub el delta acumulado en la rama desde `.255`:
cierre funcional y gobernanza empírica de ADR-059.2, persistencia aislada de
investigación y rollback gobernado, campaña y diagnóstico, sensibilidad del
compilador, validación de las 44 palancas, diseño y revisión v1, **potencia
real por pliegue** y **decisión humana Opción C (no prerregistrar ahora)**.

No fusiona PR abiertas y no mueve `main` (`04796120`, tag `v2.88.247-beta`).

Tags históricos inmóviles:

- `v2.88.255-beta` → `8b64d155` (último tag previo certificado por CI).
- `v2.88.254-beta` → `6da6897e` (inmóvil).
- `v2.88.253-beta` → `95d531bc` → `5febe911` (**NO CERTIFICADO**).
- `v2.88.252-beta` → `c85ff9a1` (inmóvil).
- `v2.88.251-beta` → `a824b15e` y `v2.88.250-beta` → `444760fa` (inmóviles,
  **NO CERTIFICABLE**).

**DINERO VIRTUAL.** `activationAllowed=false`. AUTO/PAPER **OFF**. Worker DÍA-D
**OFF** por defecto de producto. Alembic head
`088_analysis_profile_rollbacks`; sin migraciones aplicadas sobre `bolsa_v1` en
este ciclo.

Este sello **no** es una certificación independiente. El commit no está firmado.

## Checkout

```bash
git clone https://github.com/jvelasca/Bolsa_V1.git
cd Bolsa_V1
git fetch --tags
git checkout v2.88.256-beta
```

Un clon por defecto entrega `main`, que sigue en `.247`. El objeto de auditoría
es el **tag** `v2.88.256-beta`.

Punto de entrada:
[`docs/engineering/entrega-auditoria-externa-v2.88.256-beta-2026-12-28.md`](https://github.com/jvelasca/Bolsa_V1/blob/v2.88.256-beta/docs/engineering/entrega-auditoria-externa-v2.88.256-beta-2026-12-28.md)

Diff de referencia: `v2.88.255-beta` → `v2.88.256-beta`.

## Qué incluye respecto a `.255`

1. **Cierre funcional ADR-059.2 y persistencia aislada.** Autoaprendizaje
   gobernado con tablas de investigación aisladas del ledger vivo (migración
   `087_analysis_learning_experiments`), rollback gobernado con ancestro,
   integridad, actor/motivo y evento append-only (migración
   `088_analysis_profile_rollbacks`), separación de ACK/promoción y rollback,
   y panel/API fail-closed. Sin promoción de perfiles ni activación.
2. **Campaña experimental y diagnóstico.** Hipótesis pre-registradas y
   evaluadas en desarrollo con hold-out sellado; campaña sin mejora demostrada
   y diagnóstico de refutaciones archivado. Sin apertura del hold-out.
3. **Sensibilidad, validación, diseño y revisión.** Sensibilidad del compilador
   v1/v2, validación de las 44 palancas efectivas, diseño experimental v1
   (borradores sin sellar) y revisión de diseño v1 con dictámenes asociados.
4. **Potencia real por pliegue.** Archivo
   `docs/engineering/evidence/adr059-2-lever-design-governance-2026-12-28/lever-design-power.json`
   (`artifactHash`
   `3f44e64474d3885be628c939bc0b2c1bc4eccac7157885ba194f94b3f2bb1b1d`), código
   y pruebas read-only de potencia por pliegue. Los cuatro finalistas quedan:
   0 evaluables, 3 en riesgo y 1 no evaluable; `MIN_FOLD_CLOSED=10` no se
   relaja.
5. **Decisión humana Opción C.** Registrada en
   `docs/engineering/evidence/adr059-2-lever-design-governance-2026-12-28/decision-record.md`:
   **no prerregistrar ahora**. 0 hipótesis selladas o autorizadas, hold-out
   **CERRADO**, `improvementDemonstrated=false`, `activationAllowed=false`.
6. **Verificador y calidad.** `tools/adr059_2_reaudit.py` conserva sus siete
   checks y los supera (**7 PASS / 0 PARTIAL / 0 FAIL**); se autoriza en la
   superficie congelada el módulo de potencia read-only y el saneamiento Ruff
   sin cambio de comportamiento de `experiment_v1.py` y su test. Ruff completo
   limpio y contrato OpenAPI regenerado.
7. **Bump y pin.** Package `2.11.255-beta` → `2.11.256-beta`, literales
   `meta.bump`/`_BUMP` de scripts DÍA-D alineados y pin PAPER re-anclado al
   árbol del sello.

## Validación local

- Python: Ruff completo **All checks passed!**; `lint-imports` **4/4 KEPT**;
  pytest focalizado ADR-059.2 + guardia de bump **31 passed** y batería
  ampliada de módulos afectados **74 passed**; verificador read-only **7 PASS /
  0 PARTIAL / 0 FAIL**. Mypy local no ejecutable por Application Control de
  Windows; lo ejecuta el CI de tag.
- Web: `typecheck`, `lint`, `contract:check` y `build` OK; suite completa
  **428 archivos / 3247 tests passed**; `pnpm window:test` **86 pass / 0 fail**.
- Evidencia y manifiesto:
  [`evidence/v2.88.256/README.md`](./evidence/v2.88.256/README.md),
  [`validacion-sello.md`](./evidence/v2.88.256/validacion-sello.md) y
  [`02-cierre-hashes.sha256.txt`](./evidence/v2.88.256/02-cierre-hashes.sha256.txt)
  (**0 discrepancias**).

## Release tag CI

El certificador remoto es el **Release tag CI de `v2.88.256-beta` sobre su SHA
exacto**. Hasta que ese workflow termine en verde, este sello **no se declara
certificado por CI de tag**. `v2.88.255-beta` es el último tag previo
certificado; `v2.88.253-beta` permanece **NO CERTIFICADO** por su Release tag CI
rojo. Si el CI de `.256` termina en verde, su certificación se archivará en un
commit posterior solo de documentación, sin mover el tag ni el manifiesto.

## Límites declarados

- No se modifica la decisión científica: prerregistro **NO AUTORIZADO**,
  0 hipótesis selladas o autorizadas, hold-out **CERRADO**,
  `improvementDemonstrated=false`, `activationAllowed=false`.
- La potencia por pliegue es un diagnóstico de diseño; no reejecuta hipótesis
  ni autoriza evaluación en hold-out.
- El hito de potencia no modifica compilador, perfil operativo, ledger ni base
  de datos.
- No sustituye una auditoría independiente del SHA, ficheros y ejecuciones.
- No reproduce la BD local ni aplica migraciones sobre `bolsa_v1`.
- No autoriza operativa real, AUTO, PAPER o LIVE.

## Excluido del sello

Ficheros locales no versionados, `.env`, entornos virtuales locales, capturas y
borradores ajenos al sello.
