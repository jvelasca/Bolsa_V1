# ADR-059.2 — Dictamen reproducible del ciclo 2

- Fecha de ejecución: 2026-12-28T08:39:23.750219+00:00
- Corte del ciclo: 2024-09-30
- Commit del protocolo: `f25f4c36724b8c1a65a61b04611b88369d119ac6`
- Hash del protocolo: `cc15e72ea2d4d46d4072ca62f8f2c2ad7bd3e6a661c49a2d098e16334cb799b5`
- Hash del prerregistro: `07faad26fd2725d4e94ce03617dfa55b62c8dd6afdf79aa5e831024e8f08cb1c`
- Hash del artefacto del ciclo: `2846ede9fca940fda9f2bfa69fa6756b1be808c162517f81950c392ff15dbf6a`
- Activos: GOOGL, JPM, XOM

## Corpus replay aislado

- `corpusId`: `replay:89b6cb64c6b46c35`
- `artifactHash`: `74abe1d25c8e6779588fb4025fd44b8f8df288a64c8249354d6a5d74a8d475e8`
- `barsHash`: `6b42a55c539c583111d25d30782b821895c77756546d29e4ed69ab119869790e`
- `calendarHash`: `68d9173daf999446dd60cb6573ff832c40b3da6750be617722007ddac011958d`
- Desarrollo: 2022-10-04 → 2024-04-09
- Hold-out sellado: 2024-05-08 → 2024-09-30 · embargo 20 velas · ventana 20 velas
- Sello del hold-out: `9f7338765947fffb3d37add710d54ed0c7ea525e0897d3762210792edece268f`
- Familias que abrieron hold-out: ninguna

## Diagnóstico 059.1 (solo desarrollo)

- N bruto: 963
- Fichas cerradas operables: 612
- Tasa de acierto: 0.884
- Episodios no solapados: 47
- `artifactHash` del diagnóstico: `3c71d73cc6e7bc3e357be614acd90699604646dfb5b732aa1b6024fea427a8d1`

## Hipótesis y experimentos

| Experimento | Hipótesis | Familia | Desarrollo | Hold-out | Dictamen | Hash |
| --- | --- | --- | --- | --- | --- | --- |
| `exp-06470f3c1dcdd655` | `hyp-346fd69a0a771077` | family_weights | rejected_by_development_gate | no abierto | **REFUTADA** (`rejected_by_development_gate`) | `06470f3c1dcdd655cda00bd658896c2131e07d6d5c0e6ba2d53a053ed12da70f` |
| `exp-91bcce108fdce7f1` | `hyp-0d5190e1c3d07e5c` | family_weights | rejected_by_development_gate | no abierto | **REFUTADA** (`rejected_by_development_gate`) | `91bcce108fdce7f1654aca431217850586a4e406306ae649b9cb3b4b9558d714` |
| `exp-f011aa6bf8db9136` | `hyp-c11c5e81bd8ffaa1` | indicator_periods | rejected_by_development_gate | no abierto | **REFUTADA** (`rejected_by_development_gate`) | `f011aa6bf8db9136d3295b04b96d3dec49fb91f2ea16ea81c23707c071d7672d` |

## Motivos de rechazo o bloqueo

### `exp-06470f3c1dcdd655`

- La expectancy de referencia empeora o no se puede medir.
- La cobertura operable empeora materialmente (abstención artificial).
- La tasa de no concluyentes empeora materialmente.
- El activo GOOGL no sostiene la mejora: La expectancy de referencia empeora o no se puede medir. La cobertura operable empeora materialmente (abstención artificial). La tasa de no concluyentes empeora materialmente.
- El activo XOM no sostiene la mejora: La expectancy de referencia empeora o no se puede medir. La cobertura operable empeora materialmente (abstención artificial). La tasa de no concluyentes empeora materialmente.
- Sobreajuste por régimen=trend_down: la expectancy empeora.
- Sobreajuste por régimen=trend_up: la expectancy empeora.
- Sobreajuste por dirección=bearish: la expectancy empeora.
- Sobreajuste por dirección=bullish: la expectancy empeora.
- El pliegue walk-forward 1 empeora frente a la línea base.
- El pliegue walk-forward 2 empeora frente a la línea base.
- El pliegue walk-forward 3 empeora frente a la línea base.
- Mejora no significativa tras control de comparaciones múltiples (alpha ajustado=0.025).

### `exp-91bcce108fdce7f1`

- La expectancy de referencia empeora o no se puede medir.
- La cobertura operable empeora materialmente (abstención artificial).
- La tasa de no concluyentes empeora materialmente.
- El activo GOOGL no sostiene la mejora: La cobertura operable empeora materialmente (abstención artificial). La tasa de no concluyentes empeora materialmente.
- El activo JPM no sostiene la mejora: La veracidad empeora o no se puede medir. La expectancy de referencia empeora o no se puede medir. La cobertura operable empeora materialmente (abstención artificial). La tasa de no concluyentes empeora materialmente.
- El activo XOM no sostiene la mejora: La cobertura operable empeora materialmente (abstención artificial). La tasa de no concluyentes empeora materialmente.
- Sobreajuste por régimen=trend_down: la veracidad empeora.
- Sobreajuste por régimen=trend_down: la expectancy empeora.
- Sobreajuste por régimen=trend_up: la veracidad empeora.
- Sobreajuste por régimen=trend_up: la expectancy empeora.
- Sobreajuste por dirección=bearish: la veracidad empeora.
- Sobreajuste por dirección=bearish: la expectancy empeora.
- Sobreajuste por dirección=bullish: la expectancy empeora.
- El pliegue walk-forward 1 empeora frente a la línea base.
- El pliegue walk-forward 3 empeora frente a la línea base.
- Mejora no significativa tras control de comparaciones múltiples (alpha ajustado=0.025).

### `exp-f011aa6bf8db9136`

- El candidato no mejora veracidad ni expectancy de referencia.
- El activo GOOGL no sostiene la mejora: El candidato no mejora veracidad ni expectancy de referencia.
- El activo JPM no sostiene la mejora: El candidato no mejora veracidad ni expectancy de referencia.
- El activo XOM no sostiene la mejora: El candidato no mejora veracidad ni expectancy de referencia.
- Ningún activo con muestra muestra mejora verificable.
- La mejora no se sostiene con mejora estricta en al menos dos pliegues.
- Mejora no significativa tras control de comparaciones múltiples (alpha ajustado=0.05).

## Dictamen del ciclo

- Decisiones: {'CONFIRMADA': 0, 'REFUTADA': 3, 'INCONCLUSA': 0}
- Experimentos validados pendientes de ACK humano: 0
- Perfiles promovidos: 0
- Dictamen global: `CICLO_SIN_MEJORA_EMPIRICA_DEMOSTRADA`
- `activationAllowed=false`: no se activa AUTO/PAPER/LIVE ni se envía ninguna orden.
- Ninguna puerta se rebajó: todos los intentos quedan archivados.

## Reproducción

```powershell
.\.venv\Scripts\python.exe tools\adr059_2_demo_empirical\campaign.py evaluate --cycle 2
```
