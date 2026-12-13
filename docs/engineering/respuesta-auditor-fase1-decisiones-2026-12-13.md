# Respuesta al auditor — PASS `2.11.211` y decisiones de producto Fase 1

**Fecha:** 2026-12-13  
**Objeto:** veredicto PASS de `ff0492df` / package `2.11.211-beta` / tag `v2.88.211-beta`  
**SoT producto:** [ADR-054 § Decisiones de producto](../adr/054-portfolio-auto-self-feeding.md)

| # | Hallazgo / petición | Veredicto | Dónde |
| --- | --- | --- | --- |
| 1 | Micro-correctivo fill `qty×price` + `load` → `unmeasured` | **Aceptado** (PASS) | tip `2.11.211` · [entrega 211](./entrega-auditoria-externa-v2.88.211-beta-2026-12-12.md) |
| 2 | Obs. baja: si un flujo futuro crea reserva al crear pending, `candidate=None` doble-cuenta | **Aceptado**; anclado en sello `2.11.214` (test: `CreatePendingOrder` no crea reserva) | sello D |
| 3 | S3–S6 (reparto / comisiones / TZ / `reserved_cash`) | **Diferido como contrato** (no cambio de producto): FIFO, bruto, UTC, reserved bruto → sello `2.11.214` | sello D |
| 4 | Seguimiento «pesos por valor, rebalanceo activo, optimizador» | **Parcialmente rechazado el marco**: pesos = multiplicador sizing (cerrado en `2.11.212`); **sin** rebalanceo activo / target-% / optimizador como deliverable Fase 1 | decisión 2 · sello B |
| 5 | «Sigo sin las 4 preguntas» | **Cerradas** (tabla abajo); estaban en ADR-054, no en la entrega 211 | este doc + ADR-054 |

---

## Decisiones de producto (auditoría inicial · cerradas)

| # | Decisión |
| --- | --- |
| 1 | Presupuesto **día + semana** en **EUR fijos**; al techo → **solo no BUY** nuevos (sin freeze/rebalanceo por cupo). |
| 2 | Pesos = **multiplicador de sizing** en BUY nuevos (banda ~0.25–1.5 vía evidencia/DÍA-D); **sin** target-% ni ventas forzadas por composición. |
| 3 | Simulación (Fase 3): sobre **cualquier política guardada** + poder **promoverla a activa**. |
| 4 | Prioridad: **Fase 1 primero** (cupos + sizing), luego Fase 3 (sim + promover). |

## Alcance Fase 1 (corrección al seguimiento)

- **Incluye:** cupos BUY día/semana (`2.11.210`–`211`), `risk_budget_pct` (`2.11.207`), pesos = multiplicador (`2.11.200` + certificación `2.11.212`).
- **No incluye:** rebalanceo activo / target-%, optimizador ON como deliverable Fase 1, workers ON, LIVE.

## Sellos de seguimiento (orden) — cerrados en tip

1. ~~`2.11.212`~~ — pesos certificados; rebalanceo/optimizador fuera de Fase 1  
2. ~~`2.11.213`~~ — esqueleto Fase 3 (saved + promote + sim delgada)  
3. ~~`2.11.214`~~ — S3–S6 contrato + pin `CreatePendingOrder` sin reserva  

Tip paquete: `2.11.214-beta`. Workers siguen **OFF**. DINERO VIRTUAL ·
[PROJECT_PREMISES §7.5](../PROJECT_PREMISES.md).
