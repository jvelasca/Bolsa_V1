# Ciclo rentabilidad DÍA-D — 2026-12-22

Expediente del ciclo de certificación económica sobre ACS, BBVA, SAN e ITX.
Tag de partida: `v2.88.252-beta` → `c85ff9a13b570d5500d2d59abe22d01a142d47f4`.
El árbol local (lanzador P1, copy de cola) no se atribuye al tag.

Dinero virtual. `activationAllowed=false`. AUTO/PAPER OFF.
`CONFIRMED` solo si el servidor emite `beats_buy_and_hold`.

El rediseño de operativa se decide **después** de haber visto los REFUTED
previos. El walk-forward del modelo nuevo no borra ese sesgo de diseño.

## Fase 0 — anclaje

- HEAD = peeled tag = `c85ff9a1`.
- `packages/py` y `apps/api-python/src` sin diff frente a HEAD al abrir el ciclo.
- Runtime: `/api/health/ready` `ready`; schema `083_dd_study_fb_uniq`.
- Redis y Arq `degraded` (`Redis unreachable`, sin heartbeat Arq).
- Worker DÍA-D: `canProcess=true`, `workerEnabled=true`, `activationAllowed=false`.
  El consumidor DÍA-D reclama en PostgreSQL; no depende de Arq. Aun así, Redis/Arq
  degraded significa que la cadena global no está sana.
- Preflight PIT `t0=2021-12-22`, fallback off: ACS, BBVA, SAN e ITX `ok=true`.

## Runs de referencia (GET, no relanzados en Fase 0)

| Valor | Run | Política | Fallback | Neto | B&H | Exposición | Dictamen |
| --- | --- | --- | --- | --- | --- | --- | --- |
| ACS | `d70befca33c34fd9993edd731` | 5.000 € / 20 % / riesgo 1 % | off | 0,392792 % | 299,067533 % | 0,001233 | REFUTED / lags_buy_and_hold |
| BBVA | `952f4c76be0343c086f1bb67c` | concentrado 100.000 € / 95 % / riesgo 10 % | off | 22,535769 % | 320,584769 % | 0,05318 | REFUTED / lags_buy_and_hold |
| SAN acta | `20e7643b5785456fa786ce2c8` | 5.000 € / 20 % / riesgo 1 % | on | -0,035984 % | 269,192458 % | 0,001393 | REFUTED / negative_net_return |
| SAN local | `b60745ff943343cfb0e1f5751` | estudio_20 20.000 € / 20 % / riesgo 2 % | on | 1,383242 % | 276,487302 % | 0,004426 | REFUTED / lags_buy_and_hold |
| ITX | `063c149a12c6416eae1ea8b6b` | 5.000 € / 20 % / riesgo 1 % | off | -0,643170 % | 113,941793 % | 0,003001 | REFUTED / negative_net_return |

La reproducción de Fase 1 clona esas políticas con `allowSectorAsOfFallback=false`.

## Fase 1 — reproducción independiente (código del tag, fallback off)

Ventana ~5 años, Modo B, `studyExperiment=walk_forward`, 1279/1279 sesiones,
quality gate pasado, `declaredGaps=[]`. Dictamen del servidor en los cuatro:
**REFUTED**. No hay PASS silencioso de bit-identidad frente a los artefactos
históricos.

| Valor | Run nuevo | Neto | B&H | Exposición | Días invertidos | Dictamen |
| --- | --- | --- | --- | --- | --- | --- |
| ACS | `94eef97d236c4971a0a69ca2b` | 0,415631 % | 299,067533 % | 0,002243 | 65 / 1279 (5,08 %) | REFUTED / lags_buy_and_hold |
| BBVA | `9d2507e7981643be87e357db5` | 9,562430 % | 320,584769 % | 0,039743 | 58 / 1279 (4,53 %) | REFUTED / lags_buy_and_hold |
| SAN | `45f72c2a44bf4d8a9a37c784b` | -1,448122 % | 276,487302 % | 0,004697 | 43 / 1279 (3,36 %) | REFUTED / negative_net_return |
| ITX | `b159376c2c6a4f50b9bbf3799` | 0,044198 % | 111,785839 % | 0,002921 | 77 / 1279 (6,02 %) | REFUTED / lags_buy_and_hold |

Diferencias explicadas (no se ocultan):

- **ACS** 0,392792 → 0,415631. Mismo B&H. El run histórico tenía 79 ventas
  geométricas y 681 días con polvo residual; el código actual cierra T1/T2
  una vez (4 parciales / 14 ventas). El libro sigue casi siempre en caja.
- **BBVA concentrado** 22,535769 → 9,562430. Mismo B&H. Sigue desplegando
  ~96 % del capital cuando está invertido; cambian fills/salidas respecto
  al artefacto del 20–21 dic. El dictamen permanece `lags_buy_and_hold`.
- **SAN** 1,383242 → -1,448122. El baseline local tenía fallback **on** y
  el acta usaba otra ventana/política. La reproducción certificable apaga
  el fallback. B&H igual al local. Dictamen pasa a `negative_net_return`.
- **ITX** B&H 113,941793 → 111,785839. El extremo de ventana `close` cambió
  en la serie local; no es un cambio del umbral de dictamen. Neto pasa de
  -0,64 % a +0,04 %; sigue `lags_buy_and_hold`.

## Fase 2 — descomposición (repros actuales)

Causa dominante en los cuatro: **tiempo en caja**. En un mercado de +112 % a
+321 %, 17 pb de fricción no explican la brecha frente a comprar y mantener.

| Valor | Caja | Sizing cuando compra | Salidas | Selección / dato |
| --- | --- | --- | --- | --- |
| ACS | 1214 / 1279 días; exp. media 0,22 % | compras ~5.000 € (tope de política; ~5 % del capital) | T1×5, tesis×7, trail×4, stop×4 | apertura `bollinger_lower_bounce`; `priceBasis=close`; `qualityAdjCloseRatio=1.0` |
| BBVA | 1221 / 1279; exp. media 3,97 % | compras ~96 % del capital (el tope 95 % / 100.000 € **sí** se usa) | T1×6, T2×3, trail×7, tesis×7, stop×4 | concentrado ya medido: subir el tope no basta |
| SAN | 1236 / 1279; exp. media 0,47 % | compras ~16,9 % capital / ~84 % del tope 20.000 € (tope de riesgo 2 % recorta algo) | T1×6, T2×2, trail×7, stop×8, tesis×2 | fallback off; neto negativo |
| ITX | 1202 / 1279; exp. media 0,29 % | compras ~5.000 € (~5 % capital) | tesis×9, T1×5, stop×4, trail×3, T2×1 | B&H de ventana distinto al baseline |

B&H usa `close` en los extremos de la ventana (`buy_and_hold_pct`). El walk
marca el libro a `close`. `adj_close` se exige en el gate de calidad; splits y
dividendos quedan declarados, no reescritos en fills. En ACS el ratio
`adj_close` es 1,0: no hay sesgo material de base de precios en esa serie.

El defecto ACS de ventas parciales geométricas **ya no está** en el código del
tag: el repro actual no reproduce las 79 ventas. El recorte de retorno que
queda es de reglas (caja, T1/T2/tesis, ranking CPCV de sistemas de rebote,
perfil 20 % / 5.000 €), no de ese bug.

SAN local y la UI por defecto `estudio_20` dejan el estudio mono-valor
estructuralmente pequeño. BBVA demuestra que el sizing concentrado, solo,
no cierra la brecha: 58 días invertidos de 1279.

Informes máquina: `decomp-*-*.json` y `decomp-batch.json`.

## Fase 3 — defectos que restaban retorno

- El defecto ACS de ventas parciales geométricas ya no estaba en el código
  medido: el repro no reproduce las 79 ventas.
- `/auto/simular-valor` arranca ahora con `estudio_concentrado` (100.000 € /
  95 % / riesgo 10 % / una posición) y fallback sectorial desmarcado.
  Un run con fallback sigue sin certificar.
- El tope de riesgo del perfil concentrado no impidió desplegar ~95 % del
  capital cuando hubo fill. No se levantó el riesgo en silencio.
- B&H sigue en `close` de extremos de ventana. En ACS el ratio `adj_close`
  es 1,0: no hay sesgo material de base de precios.

## Fase 4 — modelo pre-registrado

Congelado en `MODEL-PREREGISTERED.md` **antes** del piloto ACS
`c6f8733cf6d24b558617e0525` y de la recertificación. El modelo no se
retocó después de ver ACS 0,89 % ni el resto de dictámenes.

1. Sizing de estudio mono-valor concentrado.
2. Permanencia: mientras la tesis siga válida no se recorta T1/T2.
3. Selección: exceso PIT vs B&H, luego tiempo invertido, luego CPCV.
   `catalogHash` = `457031a6ee0981bfa1576058ff33e16ccc34061212dd35c5434fb1d19c64b548`.

Sesgo declarado: el rediseño se decidió después de ver los REFUTED previos.

Piloto ACS: mismo `inputHash` que el run de certificación ACS posterior
(`0477841234065dea95796d0caa41f0f8e0498b693f240aa3ef308ca4e725930e`).
Neto 0,891778 % · B&H 299,067533 % · REFUTED / `lags_buy_and_hold`.

## Fase 5 — recertificación Modo B

Fallback off, política concentrada congelada, 1279/1279, quality gate
pasado, `declaredGaps=[]`, `studyExperiment=walk_forward`. Dictamen =
`valueVerdict` del servidor. Ningún valor llega a `CONFIRMED`.

| Valor | Run | Neto | B&H | Exceso | Exposición | Días invertidos | Dictamen |
| --- | --- | --- | --- | --- | --- | --- | --- |
| ACS | `2ba5d040f0e94948bd7067ee0` | 0,891778 % | 299,067533 % | -298,175755 % | 0,015565 | 21 / 1279 | REFUTED / lags_buy_and_hold |
| BBVA | `0c3d699fd46f4d29a9433de99` | 1,415491 % | 320,584769 % | -319,169278 % | 0,039231 | 56 / 1279 | REFUTED / lags_buy_and_hold |
| SAN | `8a622cf065bb4a83a7d7eeb90` | 0,000000 % | 276,487302 % | -276,487302 % | 0,000000 | 0 / 1279 | INCONCLUSIVE / insufficient_closed_round_trips |
| ITX | `f1e2ea099f084defb10e44302` | 16,345800 % | 111,785839 % | -95,440039 % | 0,186178 | 269 / 1279 | REFUTED / lags_buy_and_hold |

Cuando hubo fill, las compras desplegaron ~95 % del capital y no hubo
ventas parciales. La causa residual dominante sigue siendo **tiempo en
caja**: ACS 1258 días, BBVA 1223, ITX 1010. Las salidas que cierran el
libro son sobre todo `thesis_invalidation` y stops; T1/T2 solo aparecen
mezclados con la tesis, no como scalp aislado.

SAN emitió 2 compras y no llenó ninguna: vetos `concentration_exceeded` ×1
y `regime_invalid` ×1. 0 rondas cerradas → INCONCLUSIVE. No se retocó el
modelo para forzar fills.

BBVA neto 1,42 % queda por debajo del repro 9,56 % y del baseline 22,54 %.
El dictamen permanece `lags_buy_and_hold`. No se eligió el ensayo histórico
mejor ni se ocultó el peor.

Hashes SHA-256:

- `cert-summary.json` `aff1bb0cf3cf22b938f68e446e8011817728b7303aca70d29c9f208f855c3682`
- `cert-ACS-2ba5d040f0e94948bd7067ee0.json` `00ac6838723d91715dd1b7a3ce6de0056f1238e9f169bd318ffde31b61f83c5e`
- `cert-BBVA-0c3d699fd46f4d29a9433de99.json` `d621ee04c62655097c7f717c0b0a4341fbd9fbf8c325f0c10d8f0f53099a043e`
- `cert-SAN-8a622cf065bb4a83a7d7eeb90.json` `6569359a472410a4dcb785e92f76a89081749860406cae12429e5edd878283ce`
- `cert-ITX-f1e2ea099f084defb10e44302.json` `e2109af62a05ee35debee92c8fba22e5d49bb1dff888e6f273f0f73dff43e57e`
- `MODEL-PREREGISTERED.md` `92e18804e4102e540c38dfd9f57bcc37eb385ab94ced6d98d687a6a990b2b194`

`CONFIRMED` no se alcanzó. Un REFUTED no se promociona. `activationAllowed=false`.
AUTO/PAPER OFF. Esto no autoriza dinero real.

## Fase 6 — pruebas y UI

- Pytest del área: walk, runs, embudo y rules grid, 77 passed.
- Vitest: `value-dia-d-simulator.test.tsx` 46 + `value-dia-d-study-policy.test.ts` 7.
- Typecheck web OK. Ruff/mypy de los módulos Python tocados OK.
- Navegador: `/auto/simular-valor?symbol=ACS` arranca concentrado, fallback
  desmarcado, Modo B walk-forward, preflight listo. Lanzamiento UI 5 años
  `5a1552f993664e638751e2aba`: neto +0,89 %, B&H +287,63 % (ventana
  2021-12-22, distinta del cert 2021-12-18), veredicto «No funciona»,
  sin promote. Sistema del cert ACS muestra `netReturnPct 0.8918`,
  `buyHoldReturnPct 299.0675`, `avgExposure 0.0156`, `walk_forward` y
  «no hay promote».

Capturas: `ui-ACS-5y-refuted.png`, `ui-ACS-cert-sistema-metrics.png`.

## Cierre

Reproducción, descomposición, modelo congelado, cuatro runs Modo B nuevos
y un dictamen de servidor por valor. Máxima rentabilidad PIT medida de
este modelo: ITX +16,35 % frente a B&H +111,79 %. Ningún valor certificado.
