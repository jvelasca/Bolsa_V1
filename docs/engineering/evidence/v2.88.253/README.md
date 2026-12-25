# Evidence pack — `v2.88.253-beta` / package `2.11.253-beta`

**Fecha:** 2026-12-24  
**Ámbito:** cierre comunicado del plan incremental de medición ficha
ADR-058/059 (fases 1–11) y su inventario pre-sello, para auditoría externa
desde GitHub.  
**Rama:** `feat/dia-d-por-valor-simulador`. **`main` no se mueve.**
PR [#133](https://github.com/jvelasca/Bolsa_V1/pull/133) permanece OPEN.  
**Tags históricos inmóviles:** `v2.88.252-beta` (`c85ff9a1`),
`v2.88.251-beta` (`a824b15e`) y `v2.88.250-beta` (`444760fa`).

## Qué sella

1. **Cierre comunicado fases 1–11.** Calendario/venue/ventanas corregidos;
   `threshold_first` con `1h` probado; scorecard versionado; `-1R` adverso
   separado; perfil inmutable con ACK/rollback (migración `086`); integración
   diagnóstico-simulador; noticias con proxy gobernado y contrato validado;
   backlog versionado del pack (RSI, ZigZag y pivots) documentado y no
   ejecutado; puerta ADR-059.2 **CERRADA**.
2. **Evidencia de cierre.**
   [`../medicion-ficha-correcciones-2026-12-24/02-cierre-plan-incremental.md`](../medicion-ficha-correcciones-2026-12-24/02-cierre-plan-incremental.md)
   y [`02-cierre-pytest.txt`](../medicion-ficha-correcciones-2026-12-24/02-cierre-pytest.txt).
   Sondas en
   [`../../../../scripts/verify/verify_technical_analysis_measurement.py`](../../../../scripts/verify/verify_technical_analysis_measurement.py).
   Revalidación y fixes CI:
   [`validacion-sello.md`](./validacion-sello.md) (115 focalizados, 4071
   aplicación con 5 omitidos, 5/5 sondas, web 4/4 y suite completa 427
   archivos / 3240 tests; Ruff/mypy/contract/Alembic y ratchet de formato
   `format-ratchet.test.ts` 124 <= 130 tras el primer CI rojo). Hashes del árbol
   sellado tras fixes:
   [`02-cierre-hashes.post-ci-fix.sha256.txt`](./02-cierre-hashes.post-ci-fix.sha256.txt)
   (0 discrepancias; el manifiesto original `02-cierre-hashes.sha256.txt` se
   conserva intacto y cuadra con el commit de cierre `53fe1370`).
3. **Inventario pre-sello.**
   [`inventario-pre-sello.md`](./inventario-pre-sello.md) documenta las 380
   entradas de `git status --porcelain=v1 -uall` previas al bump, con estado
   Git, SHA-256 y clasificación. Los 12 PNG recapturados quedan restaurados a
   `.252` y el borrador BBVA fuera del commit.
4. **Bump y expediente.** Package `2.11.252-beta` → `2.11.253-beta`, tags y
   `main` intactos, expediente
   [`../../entrega-auditoria-externa-v2.88.253-beta-2026-12-24.md`](../../entrega-auditoria-externa-v2.88.253-beta-2026-12-24.md)
   y notas
   [`../../release-notes-v2.88.253-beta.md`](../../release-notes-v2.88.253-beta.md).
5. **Estado del CI de tag.** El
   [Release tag CI 51751527722](https://github.com/jvelasca/Bolsa_V1/actions/runs/51751527722)
   terminó en **failure** (`frontend` por timeout de 1 test y `playwright (mock
   E2E)` por la ficha nueva frente al mock genérico `{ data: [] }`; `certify`
   agregado en rojo). El tag `v2.88.253-beta` **no se mueve** (sigue en
   `5febe911`). Este sello **no se declara certificado** por CI de tag;
   `v2.88.252-beta` sigue siendo el último tag con Release tag CI verde. Detalle
   en [`release-tag-ci-rojo.md`](./release-tag-ci-rojo.md) (commit posterior de
   rama; no está dentro del árbol del tag).

## Límites declarados

- Aprendizaje generalizable, mejora progresiva de la tasa y optimización por
  activo/régimen: **no demostrados**.
- ADR-059.2: **CERRADA**; sin muestra cerrada suficiente ni autorización
  expresa en el último corte declarado (`closedOperable=0`).
- RSI, ZigZag y pivots: siguen en backlog versionado; no ejecutados; pack v2,
  goldens v2, umbrales 60/40 y T1/T2 intactos.
- Alembic head `086_analysis_profile_versions`; sin migraciones aplicadas
  sobre `bolsa_v1` en este ciclo.

## Fuera de alcance

Ver [`residual-out-of-scope.md`](./residual-out-of-scope.md).

## Invariantes

- **DINERO VIRTUAL.** `activationAllowed=false`. Workers AUTO/PAPER **OFF**.
- Worker DÍA-D **OFF** por defecto de producto.
- Sin órdenes reales. Sin promoción de estrategias.
- PR #133 no fusionada. `main` = `04796120` / `v2.88.247-beta`.
- Tags `.252`, `.251` y `.250` inmóviles.

## Refs

- [Entrega auditoría](../../entrega-auditoria-externa-v2.88.253-beta-2026-12-24.md)
- [Puerta ADR-059.2](../../puerta-adr059-2-aprendizaje-2026-12-24.md)
- [Backlog versionado del pack](../../backlog-versionado-pack-adr058-2026-12-24.md)
- [ADR-058](../../../adr/058-ficha-analisis-tecnico.md)
- [ADR-059](../../../adr/059-autoaprendizaje-gobernado-ficha.md)
- [CHANGELOG](../../../../CHANGELOG.md)
