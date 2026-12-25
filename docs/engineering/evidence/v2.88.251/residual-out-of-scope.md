# Residual — OUT OF SCOPE for `v2.88.251-beta`

**Fecha:** 2026-12-22  
**Padre histórico:** [`v2.88.250-beta`](../v2.88.250/README.md) — **NO CERTIFICABLE**, tag inmóvil  
**Este sello no cierra** rentabilidad, Gate 0 histórico, fusión a `main` ni operativa real.

## Qué no forma parte del sello

| # | Residual | Estado honesto | Siguiente dueño |
| --- | --- | --- | --- |
| 1 | Tag `v2.88.250-beta` | Permanece en `444760fa`. No se reetiqueta aunque `.251` cierre los gates. | Histórico |
| 2 | Tags GitHub `v2.88.248-beta` y `v2.88.249-beta` | Nunca existieron. No se reconstruyen. | Declarado desde `.250` |
| 3 | GitHub Release de `v2.88.247-beta` | El tag existe; la Release no. | Publicación histórica opcional |
| 4 | Fusión de PR [#133](https://github.com/jvelasca/Bolsa_V1/pull/133) a `main` | OPEN a propósito | Decisión del propietario tras el dictamen externo |
| 5 | 45 valores no-BME del ESTUDIO | Bloqueados fail-closed: falta fuente PIT oficial | Incorporar fuentes por mercado |
| 6 | Reproducción independiente del backtest | GitHub verifica integridad, no la BD local | Entorno del auditor con OHLCV/PIT |
| 7 | Rentabilidad vs Buy & Hold | ACS, BBVA, SAN e ITX **REFUTED** | No promocionar |
| 8 | Umbral interno BBVA Modo B concentrado +15 % | Superado (+22,54 %) y **no autoriza promoción** | Permanece experimento virtual |
| 9 | Gate 0 / cobertura histórica sector PIT | Sigue fuera | Plan de cobertura histórica |
| 10 | Recapturas PNG `06`–`11` del 2026-12-19 y PNG de Mercado 2026-12-21 | Diferencia local; no entra en el tag | Conservar bytes ya publicados |
| 11 | Borrador [`bbva-comentario-auditoria-externa-2026-12-21.md`](../dia-d-estudio-2026-12-19/bbva-comentario-auditoria-externa-2026-12-21.md) | Autodeclarado no publicado | No forma parte del objeto |
| 12 | `apps/launcher/.venv`, `.env`, acceso directo del escritorio | Máquina local | No versionar |
| 13 | Limpieza BBVA `--apply` contra la BD real | El código es atómico; el apply **no** se ejecutó | Acto separado y explícito |
| 14 | AUTO / PAPER / LIVE | OFF. PAPER sigue no certificado como operativa real | Ops / product |
| 15 | Worker DÍA-D ON en el `.env` de una máquina | Configuración local; el default de producto sigue OFF | No versionar el `.env` |
| 16 | `MARKET_CALENDAR_ALLOW_LEGACY` | Opt-in local; producción fail-closed | No activar en el sello |
| 17 | Firma de tag e inmutabilidad de Release | Recomendación del auditor; no bloquea este corrector | Si se pide expresamente |

## Honestidad de dictamen

Cerrar un CI rojo **no** certifica rentabilidad ni autoriza operativa real.
`REFUTED` sigue siendo el resultado económico del experimento publicado en `.250`.
