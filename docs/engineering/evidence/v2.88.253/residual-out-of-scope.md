# Residual — OUT OF SCOPE for `v2.88.253-beta`

**Fecha:** 2026-12-24  
**Padres históricos:** [`v2.88.252-beta`](../v2.88.252/README.md),
[`v2.88.251-beta`](../v2.88.251/README.md) y
[`v2.88.250-beta`](../v2.88.250/README.md) — tags inmóviles; `.251` y `.250`
siguen **NO CERTIFICABLE**.  
**Este sello no cierra** aprendizaje generalizable, rentabilidad, fusión a
`main`, migraciones sobre `bolsa_v1` ni operativa real.

## Qué no forma parte del sello

| # | Residual | Estado honesto | Siguiente dueño |
| --- | --- | --- | --- |
| 1 | Tags `v2.88.252-beta`, `v2.88.251-beta`, `v2.88.250-beta` | Inmóviles en `c85ff9a1`, `a824b15e` y `444760fa`. No se reetiquetan. | Histórico |
| 2 | Tags GitHub `v2.88.248-beta` y `v2.88.249-beta` | Nunca existieron. No se reconstruyen. | Declarado desde `.250` |
| 3 | Fusión de PR [#133](https://github.com/jvelasca/Bolsa_V1/pull/133) a `main` | OPEN a propósito. `main` sigue en `04796120` / `v2.88.247-beta`. | Decisión del propietario tras el dictamen externo |
| 4 | 45 valores no-BME del ESTUDIO | Bloqueados fail-closed: falta fuente PIT oficial | Incorporar fuentes por mercado |
| 5 | Reproducción independiente del backtest | GitHub verifica integridad, no la BD local | Entorno del auditor con OHLCV/PIT |
| 6 | Rentabilidad vs Buy & Hold | ACS, BBVA, SAN e ITX **REFUTED** | No promocionar |
| 7 | Recapturas PNG `06`–`11` del 2026-12-19 y PNG de Mercado 2026-12-21 | Excluidas del sello y restauradas a los bytes publicados en `.252`. Sus huellas locales previas quedan en el inventario pre-sello. | Conservar bytes ya publicados |
| 8 | Borrador [`bbva-comentario-auditoria-externa-2026-12-21.md`](../dia-d-estudio-2026-12-19/bbva-comentario-auditoria-externa-2026-12-21.md) | Autodeclarado no publicado. Excluido del commit con su huella en el inventario pre-sello. | No formar parte del objeto |
| 9 | `apps/launcher/.venv`, `.env`, acceso directo del escritorio | Máquina local, ignorados; no se publican | No versionar |
| 10 | Limpieza BBVA `--apply` contra la BD real | El código es atómico; el apply **no** se ejecutó | Acto separado y explícito |
| 11 | Migraciones `084`–`086` sobre `bolsa_v1` | Head `086_analysis_profile_versions`; ninguna migración aplicada en este ciclo (la `085` quedó aplicada en ciclo previo según su expediente) | Ciclo de aplicación propio si se autoriza |
| 12 | AUTO / PAPER / LIVE | OFF. PAPER sigue no certificado como operativa real | Ops / product |
| 13 | Worker DÍA-D ON en el `.env` de una máquina | Configuración local; el default de producto sigue OFF | No versionar el `.env` |
| 14 | ADR-059.2 (hipótesis, optimización, ponderaciones) | **CERRADA**. Sin muestra cerrada suficiente (`closedOperable=0` en último corte declarado) ni autorización expresa. | Usuario, tras cumplir la puerta |
| 15 | Aprendizaje generalizable, mejora de tasa y optimización por activo/régimen | **No demostrados**. El cierre del plan es infraestructura y medición, no aprendizaje acreditado. | Programa posterior |
| 16 | RSI en serie plana, confirmación ZigZag y trazabilidad de pivots | Backlog versionado BK-PACK-01/02/03, **no ejecutado**; pack v2 y goldens intactos. | Abrir contrato versionado nuevo |
| 17 | Firma del tag e inmutabilidad de Release | Recomendación del auditor; commit y tag no firmados | Si se pide expresamente |

## Honestidad de dictamen

Cerrar las fases 1–11 **no** demuestra que el sistema aprenda de los desenlaces,
proponga mejoras reproducibles ni generalice a datos no usados. Tampoco
autoriza operativa real ni reabre el dictamen económico `REFUTED`. La medición
local de este sello **no** sustituye el Release tag CI de `v2.88.253-beta` ni
una auditoría independiente.
