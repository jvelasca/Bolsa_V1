# Revisión diagnóstica de las ocho refutaciones — ADR-059.2 (2026-12-28)

**Tipo:** informe de solo lectura derivado de los artefactos congelados de la
campaña empírica. No ejecuta una evaluación nueva, no abre el hold-out, no
consulta la red, no escribe en base de datos y no modifica el protocolo sellado,
los corpus, el motor analítico, el perfil de referencia ni los resultados de la
campaña.

**Objeto:** responder a la recomendación del dictamen de campaña recibido sobre
`3cab643b`, archivado en
[`dictamen-3cab643b-adr059-2-2026-12-28`](../dictamen-3cab643b-adr059-2-2026-12-28/README.md),
analizando por qué las ocho hipótesis fueron refutadas y si existe una causa
estructural compartida antes de plantear cualquier nueva campaña.

**Veredicto de la campaña que se diagnostica:** `0 / 8` hipótesis confirmadas
(0 CONFIRMADA · 8 REFUTADA · 0 INCONCLUSA); **MEJORA EMPÍRICA NO DEMOSTRADA**;
`improvementDemonstrated=false`; `activationAllowed=false`; 0 perfiles
promovidos; 0 ACK emitidos; hold-out no abierto en ningún ciclo.

## 1. Fuentes y método

- [`dictamen-campana.json`](../adr059-2-demo-empirica-2026-12-28/dictamen-campana.json)
  y [`dictamen-campana.md`](../adr059-2-demo-empirica-2026-12-28/dictamen-campana.md).
- Artefactos congelados por ciclo:
  [`ciclo-1/resultado.json`](../adr059-2-demo-empirica-2026-12-28/ciclos/ciclo-1/resultado.json),
  [`ciclo-2/resultado.json`](../adr059-2-demo-empirica-2026-12-28/ciclos/ciclo-2/resultado.json),
  [`ciclo-3/resultado.json`](../adr059-2-demo-empirica-2026-12-28/ciclos/ciclo-3/resultado.json),
  junto con sus `preregistro.json` y `dictamen-ciclo-N.md`.
- Para contrastar si los candidatos llegan a cambiar la decisión analítica se
  compilaron fichas de desarrollo en memoria con
  `build_experimental_card(window, config)` sobre las ventanas de los CSV
  congelados, replicando la lógica de `_replay_records` de
  `experiment_v1.py`. Solo se recorrieron fechas de desarrollo
  (`startDate`–`endDate` de cada ciclo); no se tocó el hold-out, no se consultó
  la red y no se escribió en el repositorio ni en la base de datos.
- Se conservó el veredicto REFUTADA del protocolo. Las categorías de este
  informe son diagnósticas y no recalifican ningún experimento.

## 2. Resumen ejecutivo

Las ocho refutaciones no responden a una única causa. Se separan en tres
grupos:

| Grupo | Experimentos | Número | Hallazgo |
| --- | --- | --- | --- |
| A. Hipótesis no discriminantes | `rsi=21` (ciclos 1 y 2), `analysis_pack_v3` (ciclo 3) | 3 / 8 | El candidato compila la misma dirección y el mismo estado que la línea base en 963/963 fichas de desarrollo por ciclo; las métricas son idénticas y `p=0.5`. |
| B. Degradación de cobertura y expectancy | `momentum=0.75` (ciclos 1 y 2), `thresholds 65/35` (ciclo 1) | 3 / 8 | La cobertura operable cae 7,06–28,77 pp; los no concluyentes suben 6,75–27,93 pp; la expectancy empeora. |
| C. Mejora de veracidad insuficiente y no significativa | `ma_smooth=1.25` (ciclos 2 y 3) | 2 / 8 | La veracidad sube +1,54 y +2,42 pp y mejora en los tres activos de cada ciclo, pero la cobertura cae 8,10 pp, la expectancy no mejora, falla la robustez y no supera Bonferroni (`p=0,2006` y `p=0,1073`). |

La conclusión diagnóstica es que **la campaña no falla solo por falta de
potencia estadística**: tres hipótesis no podían distinguirse de la línea base
con el compilador experimental vigente, tres degradan de forma direccional
métricas sujetas a puertas y dos muestran una señal positiva de veracidad que
no supera el conjunto de puertas ni el control de comparaciones múltiples.

## 3. Resultados de desarrollo por experimento

La campaña declaró 8 experimentos y una sola configuración candidata por
experimento. El α ajustado es 0,05 en los ciclos 1 y 3; en el ciclo 2 es 0,025
para los experimentos con 2 candidatos declarados en su familia.

| Ciclo | Experimento | Familia | Cambio candidato | `hitRate` base → candidato (Δ pp) | Expectancy R base → candidato | Cobertura operable base → candidato (Δ pp) | No concluyentes base → candidato | Episodios no solapados | p hitRate / p expectancy (α ajustado) | Puertas falladas |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `exp-6e5d0c3549734bec` | `family_weights` | `momentum=0.75` | 0,8616 → 0,8598 (−0,18) | 0,0170 → 0,0077 | 0,6511 → 0,5805 (−7,06) | 0,3614 → 0,4289 (+6,75) | 48 → 46 | 0,536 / 0,594 (0,05) | 10 / 12 |
| 1 | `exp-709d7dcde21314f6` | `indicator_periods` | `rsi=21` | 0,8616 → 0,8616 (0,00) | 0,0170 → 0,0170 | 0,6511 → 0,6511 (0,00) | 0,3614 → 0,3614 (0,00) | 48 → 48 | 0,500 / 0,500 (0,05) | 5 / 12 |
| 1 | `exp-506ae9287ab53d75` | `thresholds` | `65/35` | 0,8616 → 0,8647 (+0,31) | 0,0170 → −0,0459 | 0,6511 → 0,3634 (−28,77) | 0,3614 → 0,6407 (+27,93) | 48 → 44 | 0,447 / 0,967 (0,05) | 9 / 12 |
| 2 | `exp-06470f3c1dcdd655` | `family_weights` | `ma_smooth=1.25` | 0,8840 → 0,8994 (+1,54) | 0,0372 → 0,0020 | 0,6501 → 0,5691 (−8,10) | 0,3583 → 0,4361 (+7,78) | 47 → 45 | 0,201 / 0,894 (0,025) | 8 / 12 |
| 2 | `exp-91bcce108fdce7f1` | `family_weights` | `momentum=0.75` | 0,8840 → 0,8846 (+0,06) | 0,0372 → 0,0337 | 0,6501 → 0,5794 (−7,07) | 0,3583 → 0,4268 (+6,85) | 47 → 45 | 0,487 / 0,542 (0,025) | 9 / 12 |
| 2 | `exp-f011aa6bf8db9136` | `indicator_periods` | `rsi=21` | 0,8840 → 0,8840 (0,00) | 0,0372 → 0,0372 | 0,6501 → 0,6501 (0,00) | 0,3583 → 0,3583 (0,00) | 47 → 47 | 0,500 / 0,500 (0,05) | 5 / 12 |
| 3 | `exp-cb39c441ed0b63dc` | `family_weights` | `ma_smooth=1.25` | 0,8705 → 0,8947 (+2,42) | −0,0007 → −0,0044 | 0,6293 → 0,5483 (−8,10) | 0,3780 → 0,4559 (+7,79) | 48 → 46 | 0,107 / 0,560 (0,05) | 9 / 12 |
| 3 | `exp-c1da7e2a1e8853bd` | `pack_v3` | `analysis_pack_v3` | 0,8705 → 0,8705 (0,00) | −0,0007 → −0,0007 | 0,6293 → 0,6293 (0,00) | 0,3780 → 0,3780 (0,00) | 48 → 48 | 0,500 / 0,500 (0,05) | 5 / 12 |

Ningún candidato abre hold-out: los ocho tienen
`status=rejected_by_development_gate` y `holdoutAccessed=false`.

## 4. Matriz de puertas

Puertas de desarrollo: muestra, veracidad (`technicalHitRate`), expectancy de
referencia, cobertura operable, no concluyentes, fichas comunes, ausencia de
episodio extremo, robustez por activo, por pliegue walk-forward, por régimen,
por dirección y comparaciones múltiples.

| Experimento | Muestra | Veracidad | Expectancy | Cobertura | No concl. | Fichas comunes | No extremo | Activos | Pliegues | Régimen | Dirección | Múltiples |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `exp-6e5d0c3549734bec` | OK | FALLA | FALLA | FALLA | FALLA | OK | FALLA | FALLA | FALLA | FALLA | FALLA | FALLA |
| `exp-709d7dcde21314f6` | OK | FALLA | FALLA | OK | OK | OK | OK | FALLA | FALLA | OK | OK | FALLA |
| `exp-506ae9287ab53d75` | OK | FALLA | FALLA | FALLA | FALLA | OK | OK | FALLA | FALLA | FALLA | FALLA | FALLA |
| `exp-06470f3c1dcdd655` | OK | OK | FALLA | FALLA | FALLA | OK | OK | FALLA | FALLA | FALLA | FALLA | FALLA |
| `exp-91bcce108fdce7f1` | OK | FALLA | FALLA | FALLA | FALLA | OK | OK | FALLA | FALLA | FALLA | FALLA | FALLA |
| `exp-f011aa6bf8db9136` | OK | FALLA | FALLA | OK | OK | OK | OK | FALLA | FALLA | OK | OK | FALLA |
| `exp-cb39c441ed0b63dc` | OK | FALLA | FALLA | FALLA | FALLA | OK | OK | FALLA | FALLA | FALLA | FALLA | FALLA |
| `exp-c1da7e2a1e8853bd` | OK | FALLA | FALLA | OK | OK | OK | OK | FALLA | FALLA | OK | OK | FALLA |

Conteo de fallos por puerta sobre 8 experimentos:

| Dimensión | Fallos |
| --- | --- |
| Muestra | 0 / 8 |
| Veracidad (`technicalHitRate`) | 7 / 8 |
| Expectancy de referencia | 8 / 8 |
| Cobertura operable | 5 / 8 |
| Tasa de no concluyentes | 5 / 8 |
| Fichas comunes | 0 / 8 |
| Ausencia de episodio extremo | 1 / 8 |
| Robustez por activo | 8 / 8 |
| Robustez por pliegue | 8 / 8 |
| Robustez por régimen | 5 / 8 |
| Robustez por dirección | 5 / 8 |
| Comparaciones múltiples | 8 / 8 |

Lecturas importantes de la matriz:

- **Fallos universales (8/8):** expectancy de referencia, robustez por activo,
  robustez por pliegue y comparaciones múltiples. Cualquier candidato que no
  mejore la expectancy, o que la empeore en un activo o un pliegue, activa
  simultáneamente varias de estas puertas.
- **La puerta de veracidad es compuesta.** En `experiment_v1.py` se marca
  `technicalHitRate=false` si cualquier motivo contiene «veracidad», incluidos
  los motivos de régimen, dirección o activo. Por eso `exp-cb39c441ed0b63dc`
  falla veracidad aunque su `hitRate` global suba +2,42 pp: empeora la
  veracidad del régimen `range` (0,8980 → 0,8913).
- **Robustez por activo y por pliegue heredan cobertura y expectancy.** El
  activo `GOOGL` de `ma_smooth=1.25` (ciclo 2) mejora su `hitRate` pero
  empeora expectancy y cobertura; por eso `assetsRobust` falla aunque los tres
  activos mejoren la tasa de acierto. En el ciclo 3 el pliegue 1 empeora a
  pesar de que 2 de 3 pliegues tienen mejora estricta de `hitRate`, porque la
  regla de pliegue exige que no empeore la expectancy.
- **Muestra y fichas comunes no son el cuello de botella.** Las dos únicas
  puertas que pasan los 8 experimentos son `sample` y `commonCards`; todas las
  refutaciones vienen por métricas, cobertura, robustez o significancia.

## 5. Diagnóstico por causa

### 5.1. Grupo A — Hipótesis sin palanca causal en el compilador vigente (3/8)

#### `rsi=21` en los ciclos 1 y 2 (`exp-709d7dcde21314f6`, `exp-f011aa6bf8db9136`)

- Métricas de desarrollo idénticas a la línea base: mismo `hitRate`
  (0,8616 y 0,8840), misma expectancy, misma cobertura, mismos episodios y
  misma distribución de estados. `pValueHitRate=0,5` y
  `pValueExpectancy=0,5`.
- La compilación directa de las 963 fichas de desarrollo de cada ciclo muestra
  que el voto RSI cambia de clave, etiqueta y valor en 963/963 fichas, y su
  lado cambia en 11/963 (ciclo 1) y 10/963 (ciclo 2). Sin embargo el
  porcentaje de indicadores técnicos solo cambia en 2/963 fichas del ciclo 1 y
  0/963 del ciclo 2, y **la dirección y el estado final no cambian en ninguna
  de las 963 fichas de ninguno de los dos ciclos**.
- Causa mecanística: `_experimental_votes` sustituye únicamente el voto RSI;
  `weighted_family_percent` agrupa los votos de la familia `momentum` y decide
  el lado de la familia por mayoría (`bullish > bearish`). Cambiar un solo voto
  dentro de una familia de varios indicadores rara vez altera el lado de la
  familia, y el porcentaje de indicadores solo se mueve cuando hay desempate.
  La dirección final exige a la vez `ma_pct` e `indicator_pct` fuera del tramo
  60/40, por lo que el cambio no llega a la decisión ejecutable.
- Dictamen diagnóstico: REFUTADA por el protocolo como «no mejora», pero
  funcionalmente es una **hipótesis no discriminante** con este compilador y
  estos datos. No demuestra que RSI 21 sea peor, sino que este cambio no
  produce señal ejecutable.

#### `analysis_pack_v3` en el ciclo 3 (`exp-c1da7e2a1e8853bd`)

- Métricas de desarrollo idénticas a la línea base: `hitRate` 0,8705,
  expectancy −0,0007, cobertura 0,6293, episodios 48; `p=0,5`.
- En las 963 fichas de desarrollo del ciclo 3 no hay ninguna diferencia de
  voto, lado, porcentaje de indicadores, dirección ni estado. Lo único que
  cambia es la identidad declarada (`engineVersion` e `indicatorPack`).
- Causa mecanística: en `experimental_v1.py`, `packVersion=analysis_pack_v3`
  solo altera el cálculo del RSI (`compute_rsi_v3` frente a `compute_rsi`). La
  diferencia documentada de `pack_v3` es la convención de RSI en serie
  completamente plana (`50` en vez de `100`); las otras piezas del pack v3
  (confirmación de ZigZag y trazabilidad temporal de pivots) no las consume
  este compilador experimental, que sigue usando ZigZag v2 y las mismas reglas
  de dirección y objetivos. En las ventanas de desarrollo analizadas no hubo
  ventanas de RSI completamente planas que activaran la diferencia.
- Dictamen diagnóstico: REFUTADA como «no mejora», pero el experimento es
  **no discriminante** para evaluar `analysis_pack_v3`: mide un compilador que
  no ejecuta las novedades del pack.

### 5.2. Grupo B — Degradación real de cobertura y expectancy (3/8)

| Experimento | Cambio | Neutral base → candidato | Cobertura operable Δ | No concluyentes Δ | Expectancy base → candidato | `hitRate` Δ | Activos con mejor `hitRate` |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `exp-6e5d0c3549734bec` | `momentum=0.75` | 220 → 296 (+76) | −7,06 pp | +6,75 pp | 0,0170 → 0,0077 | −0,18 pp | 1 / 3 (`IWM`) |
| `exp-506ae9287ab53d75` | `thresholds 65/35` | 220 → 533 (+313) | −28,77 pp | +27,93 pp | 0,0170 → −0,0459 | +0,31 pp | 2 / 3 (`IWM`, `KO`) |
| `exp-91bcce108fdce7f1` | `momentum=0.75` | 212 → 285 (+73) | −7,07 pp | +6,85 pp | 0,0372 → 0,0337 | +0,06 pp | 2 / 3 (`GOOGL`, `XOM`) |

- La causa común es el **desplazamiento de fichas hacia `neutral`**: ponderar
  menos `momentum` o exigir umbrales 65/35 para dar dirección hace que un
  número grande de fichas deje de ser operables. La tolerancia de cobertura y
  de no concluyentes del protocolo es `0,05` (5 pp); los tres candidatos la
  superan con holgura.
- En `thresholds 65/35` el efecto es extremo: la cobertura pasa de 65,11 % a
  36,34 % y la expectancy de referencia pasa de +0,0170 R a −0,0459 R, con
  intervalo de confianza al 95 % del candidato completamente negativo
  (`[-0,0876, -0,0042]`). La subida de `hitRate` de +0,31 pp es marginal y se
  obtiene a costa de abstenerse de casi la mitad de las fichas.
- En `momentum=0.75` no hay siquiera mejora de veracidad: la tasa se mueve
  entre −0,18 pp y +0,06 pp según el ciclo, mientras expectancy, cobertura,
  no concluyentes, regímenes, direcciones y pliegues empeoran o no mejoran.
- Dictamen diagnóstico: **refutación por degradación real**, no por falta de
  potencia estadística. Aunque se relajara el criterio de significancia, estos
  candidatos incumplen las puertas de no abstención y de expectancy.

### 5.3. Grupo C — Señal de veracidad insuficiente y no significativa (2/8)

`ma_smooth=1.25` es el único cambio candidato que mejora la veracidad global
en desarrollo y lo hace en los dos ciclos en que se preregistró
(`exp-06470f3c1dcdd655` en el ciclo 2 y `exp-cb39c441ed0b63dc` en el ciclo 3).

| Métrica | Ciclo 2 | Ciclo 3 |
| --- | --- | --- |
| `hitRate` base → candidato | 0,8840 → 0,8994 (+1,54 pp) | 0,8705 → 0,8947 (+2,42 pp) |
| IC 95 % `hitRate` candidato | 0,8711–0,9221 | 0,8652–0,9184 |
| Activos con mejor `hitRate` | 3 / 3 (`GOOGL` +0,72 pp; `JPM` +2,09 pp; `XOM` +1,34 pp) | 3 / 3 (`AMZN` +2,23 pp; `META` +3,40 pp; `NVDA` +1,57 pp) |
| Cobertura operable base → candidato | 0,6501 → 0,5691 (−8,10 pp) | 0,6293 → 0,5483 (−8,10 pp) |
| Neutral base → candidato | 212 → 290 (+78) | 218 → 298 (+80) |
| No concluyentes base → candidato | 0,3583 → 0,4361 (+7,78 pp) | 0,3780 → 0,4559 (+7,79 pp) |
| Expectancy R base → candidato | 0,0372 → 0,0020 | −0,0007 → −0,0044 |
| Expectancy sin mejor operación | 0,0247 → −0,0028 | −0,0049 → −0,0087 |
| Pliegues con mejora estricta de `hitRate` | 3 / 3 | 2 / 3 |
| `pValueHitRate` (α ajustado) | 0,2006 (0,025) | 0,1073 (0,05) |
| `pValueExpectancy` (α ajustado) | 0,8939 (0,025) | 0,5599 (0,05) |
| Puertas falladas | 8 / 12 | 9 / 12 |

- La señal de veracidad es consistente entre ciclos, activos y pliegues, pero
  **no supera las puertas conjuntas**: en ambos ciclos la cobertura operable
  cae 8,10 pp (más de la tolerancia de 5 pp), los no concluyentes suben
  ~7,8 pp y la expectancy empeora.
- El empeoramiento de expectancy en el ciclo 2 es de −0,0352 R y se repite por
  activos: `GOOGL` 0,0395 → −0,0469, `XOM` 0,0239 → −0,0147; solo `JPM`
  mejora (0,0482 → 0,0610). La mejora de `hitRate` se concentra en el
  subconjunto que sigue siendo operable tras abstenerse de ~70 fichas; la
  composición restante no sostiene la expectancy.
- El ciclo 3 también falla `technicalHitRate` por el régimen `range`
  (0,8980 → 0,8913), y los pliegues 1 y 3 empeoran expectativa; la `p` de
  veracidad es 0,1073, por encima de 0,05.
- Dictamen diagnóstico: **refutación por mejora insuficiente y no
  significativa, con degradación de cobertura y expectancy**. No se puede
  concluir que no exista un efecto pequeño de veracidad; pero la refutación no
  depende solo de la potencia: aunque se ignorara la significancia, el
  candidato incumple cobertura, no concluyentes, expectancy y robustez.

## 6. Potencia estadística y diseño

| Ciclo | Activos | Desarrollo | Hold-out sellado | `rawN` diagnóstico | Fichas cerradas operables (base) | Episodios no solapados (base) | `hitRate` base | IC 95 % base |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `CAT`, `IWM`, `KO` | 2020-10-07 → 2022-04-08 | 2022-05-10 → 2022-09-30 | 963 | 607 | 48 | 0,8616 | 0,8319–0,8868 |
| 2 | `GOOGL`, `JPM`, `XOM` | 2022-10-04 → 2024-04-09 | 2024-05-08 → 2024-09-30 | 963 | 612 | 47 | 0,8840 | 0,8562–0,9070 |
| 3 | `AMZN`, `META`, `NVDA` | 2024-12-27 → 2026-07-07 | 2026-08-05 → 2026-12-24 | 963 | 587 | 48 | 0,8705 | 0,8409–0,8953 |

- La anchura del IC 95 % de la tasa base es de ±2,54 a ±2,75 pp en los tres
  ciclos. Las mejoras observadas del grupo C (+1,54 y +2,42 pp) caen dentro de
  esa banda.
- Como referencia orientativa (no es una métrica del protocolo), con
  `n ≈ 600`, `p ≈ 0,87` y dos colas, un contraste de proporciones no
  emparejado tiene un efecto mínimo detectable aproximado de ~3,8 pp con
  `α=0,05` y ~4,3 pp con `α=0,025`; los episodios no solapados son solo
  47–48 por ciclo, por lo que las 963 fichas brutas no equivalen a 963
  observaciones independientes, como ya declara el diagnóstico 059.1.
- El protocolo protege correctamente el hold-out: al rechazarse todos los
  candidatos en desarrollo, no se abrió en ninguno de los tres ciclos. No se
  reutilizó ni se consumió.
- Conclusión de potencia: la insuficiencia estadística es plausible para
  detectar efectos de 1–3 pp en `hitRate`, pero **no es la única causa** de las
  ocho refutaciones: 3/8 son hipótesis sin palanca, 3/8 degradan cobertura y
  expectancy, y 2/8 fallan además puertas sustantivas (cobertura, expectancy,
  robustez) antes de la significancia.

## 7. Causas estructurales compartidas

1. **Acoplamiento entre ponderaciones y abstención.** Cualquier cambio de peso
   o de umbral que hace más selectiva la dirección convierte fichas en
   `neutral`; la cobertura operable cae 7–29 pp y supera la tolerancia de 5 pp.
   Los pesos que mejoran la veracidad (`ma_smooth=1.25`) están en este mismo
   acoplamiento, de modo que el catálogo actual no contiene una palanca de
   ponderación que preserve la cobertura en estos datos.
2. **La política de propuestas no verifica palanca causal antes del
   prerregistro.** `rsi=21` y `analysis_pack_v3` se generan como candidatos
   predeclarados por la política `diagnosis_policy_v1`, pero en el compilador
   actual no alteran la dirección/estado en ninguna ficha de desarrollo. 3 de 8
   experimentos se dedicaron a predicciones que el mecanismo no podía poner a
   prueba.
3. **Las puertas son conjuntas y se propagan por subgrupos.** La expectancy
   empeora en 8/8; robustez por activo, pliegue y comparaciones múltiples
   fallan en 8/8. Los motivos de subgrupos (`régimen`, `dirección`, `activo`,
   `pliegue`) alimentan además `technicalHitRate`, `assetsRobust` y
   `foldRobust`, de modo que una mejora global de `hitRate` puede coexistir
   con 8–9 puertas falladas.
4. **Muestra independiente limitada y Bonferroni.** Solo hay ~47–48 episodios
   no solapados por ciclo; el ciclo 2 declara 2 candidatos en la misma familia
   y ajusta α a 0,025. Ningún experimento alcanza el α ajustado; el mínimo
   `pValueHitRate` es 0,1073.

## 8. Independencia de los tres ciclos

- **Datos:** ventanas temporales disjuntas y activos distintos en cada ciclo:
  ciclo 1 `2020-10-07 → 2022-09-30` (`CAT`, `IWM`, `KO`), ciclo 2
  `2022-10-04 → 2024-09-30` (`GOOGL`, `JPM`, `XOM`), ciclo 3
  `2024-12-27 → 2026-12-24` (`AMZN`, `META`, `NVDA`). Los corpus están
  congelados con SHA-256 y separados del ledger vivo. Los hold-outs sellados
  también son disjuntos y no se abrieron.
- **Hipótesis:** los 8 experimentos se reducen a 5 configuraciones candidatas
  únicas: `momentum=0.75` (ciclos 1 y 2), `rsi=21` (ciclos 1 y 2),
  `ma_smooth=1.25` (ciclos 2 y 3), `thresholds 65/35` (ciclo 1) y
  `analysis_pack_v3` (ciclo 3). Tres configuraciones se replicaron en dos
  ciclos; ninguna se probó en los tres. Además, dentro de cada ciclo las
  hipótesis comparten diagnóstico, activos y datos de desarrollo.
- **Valoración:** los tres ciclos aportan evidencia independiente suficiente a
  nivel de corpus para replicar un candidato entre ventanas, como demuestra la
  repetición de los resultados de `ma_smooth=1.25`; no equivalen a ocho
  hipótesis independientes. Para la próxima investigación conviene reducir el
  número de hipótesis por ciclo (menos penalización de comparaciones
  múltiples), exigir que cada candidato tenga palanca demostrada en desarrollo
  y, si es posible, extender la replicación a más ciclos con corpus nuevos.

## 9. Respuestas a los cinco puntos de la recomendación

1. **¿Fallo por falta de mejora o por insuficiencia estadística?**
   Mixto. 3/8 no son discriminantes (el cambio no altera la decisión);
   3/8 degradan cobertura y expectancy de forma direccional; 2/8 muestran una
   mejora positiva de `hitRate` (+1,54 y +2,42 pp) pero no significativa y
   acompañada de pérdida de cobertura y expectancy. La insuficiencia
   estadística es un límite real del diseño para efectos pequeños, pero no
   explica por sí sola las ocho refutaciones.

2. **¿Qué dimensión falló en cada puerta?**
   Ver la matriz de la sección 4: expectancy, robustez por activo, robustez
   por pliegue y comparaciones múltiples fallan 8/8; veracidad 7/8; cobertura
   y no concluyentes 5/8; régimen y dirección 5/8; episodio extremo 1/8;
   muestra y fichas comunes 0/8.

3. **¿Varias hipótesis fallan por una misma causa estructural?**
   Sí. El acoplamiento entre pesos/umbrales y abstención explica el grupo B y
   contribuye al grupo C; la falta de comprobación de palanca causal del
   candidato explica el grupo A; las puertas conjuntas y la propagación por
   subgrupos amplifican cualquier degradación local.

4. **¿Existen nuevas hipótesis justificadas por esos diagnósticos?**
   Sí, pero son propuestas diagnósticas **no preregistradas** y requieren un
   protocolo nuevo sellado, sin reutilizar los hold-outs ni ajustar
   retrospectivamente el protocolo v1:
   - **Comprobación de palanca previa al prerregistro:** exigir que el
     candidato cambie dirección o estado en una fracción mínima verificada de
     fichas de desarrollo frente a la línea base; si no, no es una hipótesis
     contrastable con ese compilador.
   - **Cambios de ponderación que preserven cobertura:** explorar
     redistribuciones de voto dentro de familias sin mover fichas fuera del
     tramo operable, o pares predeclarados de ponderación y umbral que
     compensen la abstención, con la restricción de cobertura declarada antes
     de evaluar.
   - **Reformulación de `ma_smooth`:** investigar si existe una configuración
     que aumente la veracidad manteniendo la cobertura y la expectancy; el
     diagnóstico deja claro que el candidato actual no lo hace y que la señal
     de `hitRate` no basta.
   - **Pack v3 en su dominio real:** si se quiere evaluar `analysis_pack_v3`,
     la hipótesis debe hacerse sobre las piezas que realmente cambian
     (convención RSI en serie plana, confirmación ZigZag, trazabilidad de
     pivots) en un compilador que las consuma, bajo un recorte gobernado
     propio; reevaluar el mismo `pack_v3` con el compilador v2 actual no
     añade información.
   - **RSI 21 con palanca:** solo merece una nueva prueba si se define una
     configuración en la que el voto RSI pueda alterar el lado de la familia o
     el porcentaje de indicadores; en caso contrario debe declararse no
     discriminante antes de prerregistrarla.

5. **¿Los tres ciclos aportan evidencia suficientemente independiente?**
   A nivel de corpus y ventanas, sí: no se solapan, usan activos distintos y
   producen réplicas coherentes (`ma_smooth=1.25` sube `hitRate` en ambos
   ciclos). A nivel de hipótesis, no son ocho experimentos independientes: son
   5 configuraciones únicas, 3 de ellas replicadas en dos ciclos y ninguna en
   los tres. La evidencia es suficiente para descartar los candidatos actuales,
   no para afirmar que el mecanismo de aprendizaje no pueda mejorar.

## 10. Veredicto

Esta revisión confirma el dictamen de campaña: **0 / 8** hipótesis
confirmadas, **8 REFUTADA**, **0 INCONCLUSA**, **MEJORA EMPÍRICA NO
DEMOSTRADA**, `improvementDemonstrated=false`, `activationAllowed=false`,
0 perfiles promovidos, 0 ACK emitidos y hold-out no abierto.

No se modifica el perfil de referencia ni ningún parámetro. No se promociona
ningún candidato. No se emite ACK. AUTO/PAPER/LIVE permanecen deshabilitados.
La siguiente campaña, si se autoriza, deberá partir de hipótesis nuevas con
palanca verificada, protocolo sellado nuevo y sin reutilizar los hold-outs
actuales.

## Referencias

- [Dictamen archivado sobre `3cab643b`](../dictamen-3cab643b-adr059-2-2026-12-28/README.md)
- [Expediente de la campaña empírica](../adr059-2-demo-empirica-2026-12-28/README.md)
- [Dictamen de campaña en JSON](../adr059-2-demo-empirica-2026-12-28/dictamen-campana.json)
- [Protocolo sellado](../adr059-2-demo-empirica-2026-12-28/preregistro-protocolo.md)
- [Ficha ADR-059](../../../adr/059-autoaprendizaje-gobernado-ficha.md)
- [Verificador read-only](../../../../tools/adr059_2_reaudit.py)
