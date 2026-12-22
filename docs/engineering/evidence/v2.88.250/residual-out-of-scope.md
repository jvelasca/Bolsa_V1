# Residual — OUT OF SCOPE for `v2.88.250-beta`

**Fecha:** 2026-12-22  
**Padre de tag:** [`v2.88.247-beta`](../v2.88.247/README.md)  
**Este sello no cierra** rentabilidad, Gate 0 histórico, fusión a `main` ni operativa real.

## Qué no forma parte del sello

| # | Residual | Estado honesto | Siguiente dueño |
| --- | --- | --- | --- |
| 1 | Tags GitHub `v2.88.248-beta` y `v2.88.249-beta` | Nunca existieron. El package de la rama sí se bumpeó. No se reconstruyen tags retroactivos. | Declarado en este sello `.250` |
| 2 | GitHub Release de `v2.88.247-beta` | El tag existe; la Release no. | Publicación histórica opcional; no bloquea `.250` |
| 3 | Fusión de PR [#133](https://github.com/jvelasca/Bolsa_V1/pull/133) a `main` | OPEN a propósito para la auditoría | Decisión del propietario tras el dictamen externo |
| 4 | 45 valores no-BME del ESTUDIO | Bloqueados fail-closed: falta fuente PIT oficial | Incorporar fuentes por mercado; no rellenar con v1 legacy |
| 5 | Reproducción independiente del backtest | GitHub verifica integridad y consistencia interna, no la BD local | Entorno del auditor con OHLCV/PIT |
| 6 | Rentabilidad vs Buy & Hold | ACS, BBVA, SAN e ITX **REFUTED** | No promocionar |
| 7 | Umbral interno BBVA Modo B concentrado +15 % | Superado (+22,54 %) y **no autoriza promoción** | Permanece experimento virtual |
| 8 | Gate 0 / cobertura histórica sector PIT | Sigue fuera de este sello de producto | Plan de cobertura histórica |
| 9 | Residual Mode B de `.246` (TradingCost «true», cupos S3–S6, worker-ON) | Sigue abierto | [`../v2.88.246/residual-out-of-scope.md`](../v2.88.246/residual-out-of-scope.md) |
| 10 | Lanzador Qt, docker `restart: "no"`, scripts de arranque local | Trabajo local no incluido en el tag | Fuera de la auditoría de producto |
| 11 | Recapturas PNG `06`–`11` del 2026-12-19 | Diferencia local no documentada como recierre; no entra en el tag | Conservar bytes ya publicados |
| 12 | Borrador [`bbva-comentario-auditoria-externa-2026-12-21.md`](../dia-d-estudio-2026-12-19/bbva-comentario-auditoria-externa-2026-12-21.md) | Autodeclarado no publicado y anclado a un HEAD antiguo | No forma parte del objeto certificado |
| 13 | AUTO / PAPER / LIVE | OFF. PAPER sigue no certificado como operativa real | Ops / product |
| 14 | `MARKET_CALENDAR_ALLOW_LEGACY` | Opt-in local; producción fail-closed | No activar en el sello |

## Honestidad de dictamen

`REFUTED` no es un fallo de publicación: es el resultado económico del experimento. Publicar el sello **no** convierte un estudio refutado en estrategia operable.
