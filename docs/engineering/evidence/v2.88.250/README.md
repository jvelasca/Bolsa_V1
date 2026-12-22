# Evidence pack — `v2.88.250-beta` / package `2.11.250-beta`

**Fecha:** 2026-12-22  
**Ámbito:** primer tag GitHub posterior a [`v2.88.247-beta`](../v2.88.247/README.md). Publica en un objeto auditable el trabajo acumulado en `feat/dia-d-por-valor-simulador`: Ola 1 A-01, DÍA-D por valor, estudios ACS/BBVA/SAN/BME-33 y el corrector Frontend CI del preflight PIT.  
**Rama:** `feat/dia-d-por-valor-simulador`. **`main` no se mueve.** PR [#133](https://github.com/jvelasca/Bolsa_V1/pull/133) permanece OPEN.

## Qué sella

1. **Hueco de tags 248/249.** El package de la rama ya declaraba `2.11.248-beta` y `2.11.249-beta`, pero esos números **nunca recibieron tag GitHub**. Este sello no los reetiqueta. El último tag previo sigue siendo `v2.88.247-beta`.
2. **Ola 1 A-01.** Auditoría de identidad, conexión PG aislada, bindings durables, productor atómico y backfill `081`. Packs previos en `docs/engineering/audit-pack-a01-*` y `audit-pack-remediacion-a51bff10-2026-12-18.md`.
3. **DÍA-D por valor.** Simulación AUTO D→hoy, política de estudio virtual congelada en el run, preflight PIT fail-closed, feedback de estudio aislado. Alembic head **`083_dd_study_fb_uniq`**.
4. **Estudios virtuales.** ACS, BBVA, SAN e ITX cierran **`REFUTED`**. El +22,54 % de BBVA Modo B concentrado supera el umbral interno +15 % y **no autoriza promoción**.
5. **Universo ESTUDIO.** 35 BME listos (33 del lote + ACS + SAN); 45 no-BME bloqueados con «Sin dato todavía».
6. **Corrector CI.** [`estudio-daily-ops-panel.test.tsx`](../../../../apps/web/src/features/auto-monitor/estudio-daily-ops-panel.test.tsx) mockea el preflight PIT y espera `data-ready` antes de lanzar. Cierra el Frontend CI rojo de `63c6cad6` ([run 51021239285](https://github.com/jvelasca/Bolsa_V1/actions/runs/51021239285): 2 failed / 3234 passed).

## Evidencia de estudio publicada en este sello

| Paquete | Manifiesto | Guía | Verificador |
| --- | --- | --- | --- |
| BBVA (ya en la rama) | [`../dia-d-estudio-2026-12-19/bbva-evidence-manifest.json`](../dia-d-estudio-2026-12-19/bbva-evidence-manifest.json) | [`bbva-guia-auditoria-externa-2026-12-21.md`](../dia-d-estudio-2026-12-19/bbva-guia-auditoria-externa-2026-12-21.md) | `dia_d_bbva_evidence_audit.py` |
| SAN | [`san-evidence-manifest.json`](../dia-d-estudio-2026-12-19/san-evidence-manifest.json) | [`san-guia-auditoria-externa-2026-12-22.md`](../dia-d-estudio-2026-12-19/san-guia-auditoria-externa-2026-12-22.md) | `dia_d_estudio_evidence_audit.py --package san` |
| BME-33 | [`bme-33-evidence-manifest.json`](../dia-d-estudio-2026-12-19/bme-33-evidence-manifest.json) | [`bme-33-guia-auditoria-externa-2026-12-22.md`](../dia-d-estudio-2026-12-19/bme-33-guia-auditoria-externa-2026-12-22.md) | `dia_d_estudio_evidence_audit.py --package bme-33` |
| ACS | acta [`acta-cierre-estudio-dia-d-acs-2026-12-21.md`](../dia-d-estudio-2026-12-19/acta-cierre-estudio-dia-d-acs-2026-12-21.md) | [`verificacion.md`](../dia-d-estudio-2026-12-19/verificacion.md) | contraste manual de JSON/acta |

Verificación local del verificador SAN+BME-33 el 2026-12-22: `ok=true`, SAN 196/196 checks, BME-33 1241/1241 checks. Esa cifra es local; el certificador remoto es el CI del tag.

## Fuera de alcance

Ver [`residual-out-of-scope.md`](residual-out-of-scope.md).

## Invariantes

- **DINERO VIRTUAL.** `activationAllowed=false`. Workers AUTO/PAPER **OFF**.
- Worker Sim Walk: el default de producto sigue OFF; el estudio local pudo habilitar el worker de simulación DÍA-D por valor, sin autorizar operativa real.
- Sin órdenes reales. Sin promoción de estrategias.
- PR #133 no fusionada. `main` = `04796120` / `v2.88.247-beta`.

## Refs

- [Entrega auditoría](../../entrega-auditoria-externa-v2.88.250-beta-2026-12-22.md)
- [ADR-056](../../../adr/056-dia-d-sim-walk.md)
- Padre tag [`v2.88.247`](../v2.88.247/README.md)
