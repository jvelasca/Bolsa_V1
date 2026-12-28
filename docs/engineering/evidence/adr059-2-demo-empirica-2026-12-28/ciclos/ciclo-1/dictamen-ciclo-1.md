# ADR-059.2 — Dictamen reproducible del ciclo 1

- Fecha de ejecución: 2026-12-28T08:38:39.440929+00:00
- Corte del ciclo: 2022-09-30
- Commit del protocolo: `f25f4c36724b8c1a65a61b04611b88369d119ac6`
- Hash del protocolo: `cc15e72ea2d4d46d4072ca62f8f2c2ad7bd3e6a661c49a2d098e16334cb799b5`
- Hash del prerregistro: `93b45a78e03f97b4f053446edf01007a5cb8acde64cd523630c4ab569e9a6ed3`
- Hash del artefacto del ciclo: `3e6940ffdd5e28bc443acd82e09d7445df1bebc8aaf9f0da5ed8647c01a58459`
- Activos: CAT, IWM, KO

## Corpus replay aislado

- `corpusId`: `replay:a998e66d02a45992`
- `artifactHash`: `441e4c09ced712e897722d946d453f859aaacf4c0dfa677635a07188c7025a94`
- `barsHash`: `13d94ee300fd7361e4973959342a1d1d7f7837a28c7ce9c727f28c6db6dffb29`
- `calendarHash`: `833dd07fe851370f8fee9d59294ab0ac2ff845da74aab287283bbbc771d7891d`
- Desarrollo: 2020-10-07 → 2022-04-08
- Hold-out sellado: 2022-05-10 → 2022-09-30 · embargo 20 velas · ventana 20 velas
- Sello del hold-out: `197565d7ec9c19b940f85a866b2b189665ea4c73c1bb656907e591235af1af1f`
- Familias que abrieron hold-out: ninguna

## Diagnóstico 059.1 (solo desarrollo)

- N bruto: 963
- Fichas cerradas operables: 607
- Tasa de acierto: 0.8616
- Episodios no solapados: 48
- `artifactHash` del diagnóstico: `12fc8160296508cd3b585c674eacf9d19243ec7cbf2230ad9ccce8f3eb6ac3ae`

## Hipótesis y experimentos

| Experimento | Hipótesis | Familia | Desarrollo | Hold-out | Dictamen | Hash |
| --- | --- | --- | --- | --- | --- | --- |
| `exp-6e5d0c3549734bec` | `hyp-6d0d1e76eff5e624` | family_weights | rejected_by_development_gate | no abierto | **REFUTADA** (`rejected_by_development_gate`) | `6e5d0c3549734bec8fefca7789ef0e603c91a3f4fc0f77196d143b3809d7f1ad` |
| `exp-709d7dcde21314f6` | `hyp-0f05095ba4034ce1` | indicator_periods | rejected_by_development_gate | no abierto | **REFUTADA** (`rejected_by_development_gate`) | `709d7dcde21314f644041a069e6245da45432c67942d1d96c2b624f8854bd922` |
| `exp-506ae9287ab53d75` | `hyp-3de57ee33759330e` | thresholds | rejected_by_development_gate | no abierto | **REFUTADA** (`rejected_by_development_gate`) | `506ae9287ab53d75f302e5adfd47d2ba30087e3788c8a85863cacadde6f52a1a` |

## Motivos de rechazo o bloqueo

### `exp-6e5d0c3549734bec`

- La veracidad empeora o no se puede medir.
- La expectancy de referencia empeora o no se puede medir.
- La cobertura operable empeora materialmente (abstención artificial).
- La tasa de no concluyentes empeora materialmente.
- El activo CAT no sostiene la mejora: La veracidad empeora o no se puede medir. La expectancy de referencia empeora o no se puede medir. La cobertura operable empeora materialmente (abstención artificial). La tasa de no concluyentes empeora materialmente.
- El activo IWM no sostiene la mejora: La veracidad empeora o no se puede medir. La cobertura operable empeora materialmente (abstención artificial). La tasa de no concluyentes empeora materialmente. La mejora depende de un episodio extremo.
- El activo KO no sostiene la mejora: La expectancy de referencia empeora o no se puede medir. La cobertura operable empeora materialmente (abstención artificial). La tasa de no concluyentes empeora materialmente.
- Sobreajuste por régimen=trend_down: la veracidad empeora.
- Sobreajuste por régimen=trend_down: la expectancy empeora.
- Sobreajuste por régimen=trend_up: la expectancy empeora.
- Sobreajuste por dirección=bearish: la veracidad empeora.
- Sobreajuste por dirección=bearish: la expectancy empeora.
- Sobreajuste por dirección=bullish: la expectancy empeora.
- El pliegue walk-forward 1 empeora frente a la línea base.
- El pliegue walk-forward 2 empeora frente a la línea base.
- El pliegue walk-forward 3 empeora frente a la línea base.
- La mejora no se sostiene con mejora estricta en al menos dos pliegues.
- Mejora no significativa tras control de comparaciones múltiples (alpha ajustado=0.05).

### `exp-709d7dcde21314f6`

- El candidato no mejora veracidad ni expectancy de referencia.
- El activo CAT no sostiene la mejora: El candidato no mejora veracidad ni expectancy de referencia.
- El activo IWM no sostiene la mejora: El candidato no mejora veracidad ni expectancy de referencia.
- El activo KO no sostiene la mejora: El candidato no mejora veracidad ni expectancy de referencia.
- Ningún activo con muestra muestra mejora verificable.
- La mejora no se sostiene con mejora estricta en al menos dos pliegues.
- Mejora no significativa tras control de comparaciones múltiples (alpha ajustado=0.05).

### `exp-506ae9287ab53d75`

- La expectancy de referencia empeora o no se puede medir.
- La cobertura operable empeora materialmente (abstención artificial).
- La tasa de no concluyentes empeora materialmente.
- El activo CAT no sostiene la mejora: La veracidad empeora o no se puede medir. La expectancy de referencia empeora o no se puede medir. La cobertura operable empeora materialmente (abstención artificial). La tasa de no concluyentes empeora materialmente.
- El activo IWM no sostiene la mejora: La expectancy de referencia empeora o no se puede medir. La cobertura operable empeora materialmente (abstención artificial). La tasa de no concluyentes empeora materialmente.
- El activo KO no sostiene la mejora: La expectancy de referencia empeora o no se puede medir. La cobertura operable empeora materialmente (abstención artificial). La tasa de no concluyentes empeora materialmente.
- Sobreajuste por régimen=range: la veracidad empeora.
- Sobreajuste por régimen=range: la expectancy empeora.
- Sobreajuste por régimen=trend_down: la expectancy empeora.
- Sobreajuste por régimen=trend_up: la expectancy empeora.
- Sobreajuste por dirección=bearish: la veracidad empeora.
- Sobreajuste por dirección=bearish: la expectancy empeora.
- Sobreajuste por dirección=bullish: la expectancy empeora.
- El pliegue walk-forward 1 empeora frente a la línea base.
- El pliegue walk-forward 2 empeora frente a la línea base.
- El pliegue walk-forward 3 empeora frente a la línea base.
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
.\.venv\Scripts\python.exe tools\adr059_2_demo_empirical\campaign.py evaluate --cycle 1
```
