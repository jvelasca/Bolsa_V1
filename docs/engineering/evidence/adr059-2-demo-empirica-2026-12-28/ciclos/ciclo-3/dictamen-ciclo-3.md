# ADR-059.2 — Dictamen reproducible del ciclo 3

- Fecha de ejecución: 2026-12-28T08:40:05.008948+00:00
- Corte del ciclo: 2026-12-24
- Commit del protocolo: `f25f4c36724b8c1a65a61b04611b88369d119ac6`
- Hash del protocolo: `cc15e72ea2d4d46d4072ca62f8f2c2ad7bd3e6a661c49a2d098e16334cb799b5`
- Hash del prerregistro: `141c1059884abb679e290714bc61b95ff2c7ab94995be657c10c8897ec9594c8`
- Hash del artefacto del ciclo: `bbea01db15b1889c8a6378f96874dec6a0ce4d56b1c710a973315be7a5d460c0`
- Activos: AMZN, META, NVDA

## Corpus replay aislado

- `corpusId`: `replay:5f6c87b8c3268ffa`
- `artifactHash`: `5246d8376e31c00ff16aad82b877406243b77e0922ec5df2bce480b1c202b45e`
- `barsHash`: `0875d14f2ce0f9f32a35416c5e1392e835b71e310b156e7a9e261bc3a3f5e690`
- `calendarHash`: `c8cad78c9dc81157116dc176cb52dfbdf41574172edaec73ecff81c1d2eb0e4b`
- Desarrollo: 2024-12-27 → 2026-07-07
- Hold-out sellado: 2026-08-05 → 2026-12-24 · embargo 20 velas · ventana 20 velas
- Sello del hold-out: `5ba23fd80406308e3ed68a931fd55797eeeb2586645b786c922c7dc3d13b1667`
- Familias que abrieron hold-out: ninguna

## Diagnóstico 059.1 (solo desarrollo)

- N bruto: 963
- Fichas cerradas operables: 587
- Tasa de acierto: 0.8705
- Episodios no solapados: 48
- `artifactHash` del diagnóstico: `d8e49aaa7738d2538207e91827bcda58dec83e9919babbd7724fe63229e0ab5e`

## Hipótesis y experimentos

| Experimento | Hipótesis | Familia | Desarrollo | Hold-out | Dictamen | Hash |
| --- | --- | --- | --- | --- | --- | --- |
| `exp-cb39c441ed0b63dc` | `hyp-b8929c00de591fb6` | family_weights | rejected_by_development_gate | no abierto | **REFUTADA** (`rejected_by_development_gate`) | `cb39c441ed0b63dc3fd6b698f0a8489e4038f3ca5e9eb929ffa939627642441d` |
| `exp-c1da7e2a1e8853bd` | `hyp-8f55fe84495a0273` | pack_v3 | rejected_by_development_gate | no abierto | **REFUTADA** (`rejected_by_development_gate`) | `c1da7e2a1e8853bd267df143e5d2010612ba2d027604762a234fced360d8aa83` |

## Motivos de rechazo o bloqueo

### `exp-cb39c441ed0b63dc`

- La expectancy de referencia empeora o no se puede medir.
- La cobertura operable empeora materialmente (abstención artificial).
- La tasa de no concluyentes empeora materialmente.
- El activo AMZN no sostiene la mejora: La expectancy de referencia empeora o no se puede medir. La cobertura operable empeora materialmente (abstención artificial). La tasa de no concluyentes empeora materialmente.
- El activo META no sostiene la mejora: La cobertura operable empeora materialmente (abstención artificial). La tasa de no concluyentes empeora materialmente.
- El activo NVDA no sostiene la mejora: La expectancy de referencia empeora o no se puede medir. La cobertura operable empeora materialmente (abstención artificial). La tasa de no concluyentes empeora materialmente.
- Sobreajuste por régimen=range: la veracidad empeora.
- Sobreajuste por régimen=range: la expectancy empeora.
- Sobreajuste por régimen=trend_down: la expectancy empeora.
- Sobreajuste por dirección=bearish: la expectancy empeora.
- El pliegue walk-forward 1 empeora frente a la línea base.
- El pliegue walk-forward 3 empeora frente a la línea base.
- Mejora no significativa tras control de comparaciones múltiples (alpha ajustado=0.05).

### `exp-c1da7e2a1e8853bd`

- El candidato no mejora veracidad ni expectancy de referencia.
- El activo AMZN no sostiene la mejora: El candidato no mejora veracidad ni expectancy de referencia.
- El activo META no sostiene la mejora: El candidato no mejora veracidad ni expectancy de referencia.
- El activo NVDA no sostiene la mejora: El candidato no mejora veracidad ni expectancy de referencia.
- Ningún activo con muestra muestra mejora verificable.
- La mejora no se sostiene con mejora estricta en al menos dos pliegues.
- Mejora no significativa tras control de comparaciones múltiples (alpha ajustado=0.05).

## Dictamen del ciclo

- Decisiones: {'CONFIRMADA': 0, 'REFUTADA': 2, 'INCONCLUSA': 0}
- Experimentos validados pendientes de ACK humano: 0
- Perfiles promovidos: 0
- Dictamen global: `CICLO_SIN_MEJORA_EMPIRICA_DEMOSTRADA`
- `activationAllowed=false`: no se activa AUTO/PAPER/LIVE ni se envía ninguna orden.
- Ninguna puerta se rebajó: todos los intentos quedan archivados.

## Reproducción

```powershell
.\.venv\Scripts\python.exe tools\adr059_2_demo_empirical\campaign.py evaluate --cycle 3
```
