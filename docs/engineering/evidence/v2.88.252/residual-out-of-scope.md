# Residual — OUT OF SCOPE for `v2.88.252-beta`

**Fecha:** 2026-12-22  
**Padres históricos:** [`v2.88.251-beta`](../v2.88.251/README.md) y [`v2.88.250-beta`](../v2.88.250/README.md) — **NO CERTIFICABLE**, tags inmóviles  
**Este sello no cierra** rentabilidad, Gate 0 histórico, fusión a `main` ni operativa real.

## Qué no forma parte del sello

| # | Residual | Estado honesto | Siguiente dueño |
| --- | --- | --- | --- |
| 1 | Tag `v2.88.251-beta` | Permanece en `a824b15e`. No se reetiqueta aunque `.252` cierre Golden Day. | Histórico |
| 2 | Tag `v2.88.250-beta` | Permanece en `444760fa`. No se reetiqueta. | Histórico |
| 3 | Tags GitHub `v2.88.248-beta` y `v2.88.249-beta` | Nunca existieron. No se reconstruyen. | Declarado desde `.250` |
| 4 | GitHub Release de `v2.88.247-beta` | El tag existe; la Release no. | Publicación histórica opcional |
| 5 | Fusión de PR [#133](https://github.com/jvelasca/Bolsa_V1/pull/133) a `main` | OPEN a propósito | Decisión del propietario tras el dictamen externo |
| 6 | 45 valores no-BME del ESTUDIO | Bloqueados fail-closed: falta fuente PIT oficial | Incorporar fuentes por mercado |
| 7 | Reproducción independiente del backtest | GitHub verifica integridad, no la BD local | Entorno del auditor con OHLCV/PIT |
| 8 | Rentabilidad vs Buy & Hold | ACS, BBVA, SAN e ITX **REFUTED** | No promocionar |
| 9 | Recapturas PNG `06`–`11` del 2026-12-19 y PNG de Mercado 2026-12-21 | Diferencia local; no entra en el tag | Conservar bytes ya publicados |
| 10 | Borrador [`bbva-comentario-auditoria-externa-2026-12-21.md`](../dia-d-estudio-2026-12-19/bbva-comentario-auditoria-externa-2026-12-21.md) | Autodeclarado no publicado | No forma parte del objeto |
| 11 | `apps/launcher/.venv`, `.env`, acceso directo del escritorio | Máquina local | No versionar |
| 12 | Limpieza BBVA `--apply` contra la BD real | El código es atómico; el apply **no** se ejecutó | Acto separado y explícito |
| 13 | AUTO / PAPER / LIVE | OFF. PAPER sigue no certificado como operativa real | Ops / product |
| 14 | Worker DÍA-D ON en el `.env` de una máquina | Configuración local; el default de producto sigue OFF | No versionar el `.env` |
| 15 | Firma de tag e inmutabilidad de Release | Recomendación del auditor; no bloquea este corrector | Si se pide expresamente |

## Honestidad de dictamen

Cerrar Golden Day **no** certifica rentabilidad ni autoriza operativa real.
`REFUTED` sigue siendo el resultado económico del experimento publicado en `.250`.
La medición local de este sello **no** sustituye el Release tag CI de `.252`.
