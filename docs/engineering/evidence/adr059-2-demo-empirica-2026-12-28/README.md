# ADR-059.2 — Campaña empírica de veracidad (proyecto independiente)

**Apertura:** 2026-12-28, con autorización expresa del usuario y alcance
`campana_completa` / `registro_actual_corpus_nuevos`.

**Rama:** `feat/adr-059-2-demo-empirica`, creada desde `b755a97a` (cierre
funcional ADR-059.2).

**Estado:** campaña ejecutada y dictaminada. No se promocionó ningún perfil ni
se activó AUTO/PAPER/LIVE.

Este expediente es nuevo y no modifica la evidencia histórica del cierre
funcional ni el documento
`docs/engineering/proyecto-demostracion-empirica-veracidad-adr059-2-2026-12-27.md`.
La apertura se autorizó de forma expresa; el documento histórico permanece
intacto con su estado «NO ABIERTO».

## 1. Protocolo y sellado previo

El protocolo está en [`preregistro-protocolo.md`](preregistro-protocolo.md).
Su SHA-256 y su commit están en [`protocolo-seal.json`](protocolo-seal.json):

- `protocolSha256`: `cc15e72ea2d4d46d4072ca62f8f2c2ad7bd3e6a661c49a2d098e16334cb799b5`
- `protocolCommit`: `f25f4c36724b8c1a65a61b04611b88369d119ac6`

El protocolo se selló antes de descargar las barras y antes de evaluar. La capa
de propuestas y el orquestador viven fuera de la superficie congelada, en
`tools/adr059_2_demo_empirical/`. El motor congelado de
`packages/py/analytics`, el clasificador de régimen de
`discovery_market_regime.py` y el expediente histórico del cierre funcional no
se modificaron.

## 2. Corpus congelados

Barras OHLCV diarias públicas de Yahoo Finance (`range=10y`, `interval=1d`),
recortadas a las últimas 500 sesiones cerradas comunes con fecha menor o igual
al corte de cada ciclo. Cada ciclo tiene su manifiesto con SHA-256 por activo y
hash de calendario; `.gitattributes` conserva los bytes exactos de los CSV.

| Ciclo | Corte | Activos | Ventana común | Corpus `corpusId` | `corpus.artifactHash` |
| --- | --- | --- | --- | --- | --- |
| 1 | `2022-09-30` | `KO`, `CAT`, `IWM` | `2020-10-07` → `2022-09-30` | `replay:a998e66d02a45992` | `441e4c09ced712e897722d946d453f859aaacf4c0dfa677635a07188c7025a94` |
| 2 | `2024-09-30` | `JPM`, `XOM`, `GOOGL` | `2022-10-04` → `2024-09-30` | `replay:89b6cb64c6b46c35` | `74abe1d25c8e6779588fb4025fd44b8f8df288a64c8249354d6a5d74a8d475e8` |
| 3 | `2026-12-24` | `NVDA`, `AMZN`, `META` | `2024-12-27` → `2026-12-24` | `replay:5f6c87b8c3268ffa` | `5246d8376e31c00ff16aad82b877406243b77e0922ec5df2bce480b1c202b45e` |

Las tres ventanas no se solapan. Los manifiestos están en
`corpus/ciclo-{1,2,3}/manifest.json`.

## 3. Secuencia y evidencia por ciclo

Cada prerregistro se commiteó antes de evaluar el ciclo correspondiente:

| Ciclo | Prerregistro (commit) | `preregistrationHash` | Resultado (commit) |
| --- | --- | --- | --- |
| 1 | `ddc1392e` | `93b45a78e03f97b4f053446edf01007a5cb8acde64cd523630c4ab569e9a6ed3` | `3c523136` · `3e6940ffdd5e28bc443acd82e09d7445df1bebc8aaf9f0da5ed8647c01a58459` |
| 2 | `1e1631e0` | `07faad26fd2725d4e94ce03617dfa55b62c8dd6afdf79aa5e831024e8f08cb1c` | `b1622276` · `2846ede9fca940fda9f2bfa69fa6756b1be808c162517f81950c392ff15dbf6a` |
| 3 | `5195734e` | `141c1059884abb679e290714bc61b95ff2c7ab94995be657c10c8897ec9594c8` | `3e5d4ef7` · `bbea01db15b1889c8a6378f96874dec6a0ce4d56b1c710a973315be7a5d460c0` |

Artefactos por ciclo:

- `ciclos/ciclo-N/preregistro.json`: diagnóstico 059.1 solo de desarrollo,
  hipótesis, sellos del corpus y del hold-out, hashes de protocolo y
  prerregistro.
- `ciclos/ciclo-N/resultado.json`: evaluación congelada, experimentos completos,
  hashes de artefacto y dictamen del ciclo.
- `ciclos/ciclo-N/dictamen-ciclo-N.md`: resumen legible del ciclo.

## 4. Resultado empírico

Se pre-registraron **8 experimentos** en total (3 + 3 + 2). Todos fueron
evaluados contra las puertas congeladas de desarrollo/walk-forward:

| Ciclo | Experimento | Familia | Cambio candidato | `hitRate` (base → candidato) | Expectancy R (base → candidato) | Cobertura operable (base → candidato) | Dictamen |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `exp-6e5d0c3549734bec` | `family_weights` | `momentum=0.75` | 0.8616 → 0.8598 | 0.0170 → 0.0077 | 0.6511 → 0.5805 | REFUTADA |
| 1 | `exp-709d7dcde21314f6` | `indicator_periods` | `rsi=21` | 0.8616 → 0.8616 | 0.0170 → 0.0170 | 0.6511 → 0.6511 | REFUTADA |
| 1 | `exp-506ae9287ab53d75` | `thresholds` | `65/35` | 0.8616 → 0.8647 | 0.0170 → -0.0459 | 0.6511 → 0.3634 | REFUTADA |
| 2 | `exp-06470f3c1dcdd655` | `family_weights` | `ma_smooth=1.25` | 0.8840 → 0.8994 | 0.0372 → 0.0020 | 0.6501 → 0.5691 | REFUTADA |
| 2 | `exp-91bcce108fdce7f1` | `family_weights` | `momentum=0.75` | 0.8840 → 0.8846 | 0.0372 → 0.0337 | 0.6501 → 0.5794 | REFUTADA |
| 2 | `exp-f011aa6bf8db9136` | `indicator_periods` | `rsi=21` | 0.8840 → 0.8840 | 0.0372 → 0.0372 | 0.6501 → 0.6501 | REFUTADA |
| 3 | `exp-cb39c441ed0b63dc` | `family_weights` | `ma_smooth=1.25` | 0.8705 → 0.8947 | -0.0007 → -0.0044 | 0.6293 → 0.5483 | REFUTADA |
| 3 | `exp-c1da7e2a1e8853bd` | `pack_v3` | `analysis_pack_v3` | 0.8705 → 0.8705 | -0.0007 → -0.0007 | 0.6293 → 0.6293 | REFUTADA |

Conteo: **0 CONFIRMADA · 8 REFUTADA · 0 INCONCLUSA**.

Motivos dominantes, todos registrados en los artefactos:

- Los cambios de pesos y umbrales degradan cobertura operable y elevan la tasa
  de no concluyentes; también empeoran expectancy, robustez por activo,
  pliegue, régimen o dirección y no superan Bonferroni.
- `rsi=21` y `analysis_pack_v3` no mejoran veracidad ni expectancy frente a la
  línea base con la misma cobertura y no superan las puertas de robustez y
  comparaciones múltiples.
- Ningún candidato superó el desarrollo; por tanto **no se abrió el hold-out en
  ningún ciclo** (`openedFamilies=[]` en los tres). No hubo acceso al hold-out
  ni se rebajó ninguna puerta.

## 5. Dictamen de campaña

- Veredicto: **`MEJORA_EMPIRICA_NO_DEMOSTRADA`**.
- `improvementDemonstrated=false`. Ninguna `candidateConfigHash` obtuvo
  `CONFIRMADA` en dos ciclos independientes.
- Mejora empírica generalizable: **no demostrada**.
- Promoción de perfiles: **no realizada** (0 perfiles promovidos, 0 ACK
  emitidos, `activationAllowed=false`).
- AUTO/PAPER/LIVE: deshabilitados; sin órdenes ni escrituras en ledger vivo.
- Cierre funcional previo: **7 PASS · 0 PARTIAL · 0 FAIL**, no recalificado en
  esta campaña.

Dictamen completo: [`dictamen-campana.md`](dictamen-campana.md) y
[`dictamen-campana.json`](dictamen-campana.json). Hash del artefacto de campaña:
`1877dba77befba785dc2e09120fc80cad934213fc47a474cea11cf7ce9c28c83`.

La separación de estados es explícita: el cierre funcional de ADR-059.2 sigue
siendo válido; la mejora empírica de veracidad **no queda demostrada**; y no se
promociona ningún perfil ni se activa el aprendizaje automático.

## 6. Gobernanza y límites

- `main` permanece en `04796120`; tags sin mover; PR históricos intactos.
- Superficie congelada del verificador sin cambios: `packages/py/analytics`,
  `packages/py/domain`, `discovery_market_regime.py` y
  `docs/engineering/evidence/adr059-2-cierre-funcional-2026-12-26/`.
- Documento histórico del proyecto empírico sin cambios; la apertura y el
  resultado se documentan aquí y en un anexo append-only de la ficha ADR-059.
- Sin escrituras en base de datos ni entitlements de trading. La campaña solo
  escribe artefactos dentro de este expediente.
- La procedencia Yahoo Finance queda fechada en los manifiestos; la evaluación
  no consulta red y solo usa los CSV congelados verificados por SHA-256.
- El resultado negativo se conserva íntegro: no se oculta ningún intento ni se
  reformula como éxito.

## 7. Reproducción y verificación

Ejecutar desde la raíz del repositorio con el entorno virtual del proyecto:

```powershell
.\.venv\Scripts\python.exe -m pytest tools\adr059_2_demo_empirical\tests -q
.\.venv\Scripts\python.exe tools\adr059_2_demo_empirical\campaign.py verify-repro
.\.venv\Scripts\python.exe tools\adr059_2_reaudit.py
```

`verify-repro` recalcula prerregistros, corpus, diagnóstico y evaluación de
desarrollo sin volver a llamar al hold-out (que además no se abrió en esta
campaña), y comprueba el hash del dictamen de campaña. Su salida se archiva en
[`reproducibilidad-verify-repro.txt`](reproducibilidad-verify-repro.txt). La
salida del verificador de solo lectura se archiva en
[`verificador-readonly.txt`](verificador-readonly.txt).

## 8. Mapa de artefactos

- [`preregistro-protocolo.md`](preregistro-protocolo.md) · [`protocolo-seal.json`](protocolo-seal.json)
- `corpus/ciclo-{1,2,3}/manifest.json` y CSV por activo
- `ciclos/ciclo-{1,2,3}/preregistro.json`, `resultado.json`, `dictamen-ciclo-N.md`
- [`dictamen-campana.json`](dictamen-campana.json) · [`dictamen-campana.md`](dictamen-campana.md)
- [`verificador-readonly.txt`](verificador-readonly.txt) · [`reproducibilidad-verify-repro.txt`](reproducibilidad-verify-repro.txt)
- Herramientas: `tools/adr059_2_demo_empirical/`
