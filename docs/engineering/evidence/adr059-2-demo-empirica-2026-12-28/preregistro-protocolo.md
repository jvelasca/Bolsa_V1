# Protocolo preregistrado — demostración empírica de veracidad ADR-059.2

**Versión:** `adr059_2_demo_empirical_protocol_v1`

**Estado:** **ABIERTO — autorización expresa 2026-12-28**

**Rama:** `feat/adr-059-2-demo-empirica` (base `b755a97a`)

**Naturaleza:** proyecto independiente de demostración empírica. No amplía el
mecanismo ADR-059.2, no modifica la superficie congelada del motor analítico,
no promociona perfiles y no activa AUTO/PAPER/LIVE.

Este documento se sella por SHA-256 antes de descargar los corpus y antes de
cualquier evaluación. Las hipótesis de cada ciclo se sellan en su
`preregistro.json` y se confirman en git antes de llamar a la evaluación de
desarrollo o a cualquier acceso al hold-out.

## 1. Objetivo y regla de dictamen

Demostrar, con evidencia reproducible y fuera de muestra, si la aplicación
gobernada del catálogo experimental vigente produce una mejora progresiva y
generalizable de la veracidad analítica frente al perfil de referencia.

La veracidad técnica (`hitRate`) se mide por separado de la expectancy de
referencia (`referenceExpectancyR`). No se persigue una tasa aislada ni se
rebaja ninguna puerta.

Un experimento recibe uno de estos estados congelados:

- **CONFIRMADA:** supera las puertas conjuntas de desarrollo, walk-forward y
  la evaluación única de su hold-out sellado (`validated_awaiting_ack`).
- **REFUTADA:** incumple una o más puertas o no sostiene la mejora declarada.
- **INCONCLUSA:** la muestra o las condiciones no permiten un dictamen
  concluyente.

Regla de campaña preregistrada:

1. Una configuración candidata (`candidateConfigHash`) solo se declara
   **mejora empírica generalizable (`DEMOSTRADA_GENERALIZABLE`)** si obtiene
   `CONFIRMADA` en al menos **dos ciclos independientes** y no es `REFUTADA`
   en ningún ciclo donde se preregistró y evaluó.
2. Una confirmación en un solo ciclo se declara
   `PARCIAL_EN_UN_CICLO_NO_GENERALIZABLE`.
3. Cualquier configuración refutada en un ciclo evaluado se declara
   `NO_DEMOSTRADA`.
4. Si ninguna configuración cumple la regla, el veredicto de campaña es
   `MEJORA_EMPIRICA_NO_DEMOSTRADA`.
5. Todo intento, incluido el rechazado, se conserva con su hash y motivos.
   Ningún resultado se oculta ni se reformula. No se promociona ningún perfil
   ni se emite ACK en esta campaña; `activationAllowed=false`.

El cierre funcional previo (7 PASS · 0 PARTIAL · 0 FAIL sobre `b755a97a`) no
se recalifica aquí: esta campaña solo dictamina sobre la mejora empírica.

## 2. Diseño de ciclos y corpus congelados

Se usan tres ciclos cronológicos independientes con activos y ventanas no
solapadas, fijados antes de descargar datos:

| Ciclo | Corte | Activos | Sesiones por activo |
| --- | --- | --- | --- |
| 1 | `2022-09-30` | `KO`, `CAT`, `IWM` | 500 sesiones cerradas comunes |
| 2 | `2024-09-30` | `JPM`, `XOM`, `GOOGL` | 500 sesiones cerradas comunes |
| 3 | `2026-12-24` | `NVDA`, `AMZN`, `META` | 500 sesiones cerradas comunes |

Procedimiento de captura (`tools/adr059_2_demo_empirical/fetch_bars.py`):

- Fuente pública: Yahoo Finance chart API (`range=10y`, `interval=1d`), OHLCV
  diario.
- Para cada ciclo se toma la intersección de calendarios de sus activos, con
  fechas menores o iguales al corte, y se seleccionan las últimas 500 sesiones
  comunes. Cada activo tiene exactamente las mismas 500 velas cerradas.
- Cada CSV se congela con SHA-256 por activo y un manifiesto fechado con
  procedencia, URL, fecha de descarga, corte, rango común y hash de calendario.
  `.gitattributes` preserva los bytes exactos de los CSV.
- Si la red falla, la captura se detiene; no se sustituyen datos en silencio.
- El corpus es `corpusKind=replay`, aislado del ledger vivo, sin claves
  foráneas ni escrituras hacia tablas vivas. No se mezcla con el corpus del
  cierre funcional anterior ni con el ledger vivo.

## 3. Motor congelado y constantes

Se reutiliza sin modificar `packages/py/analytics` (`experimental_v1.py`,
`experiment_v1.py`, `learning_feed_v1.py`, `card_v1.py`, `outcome_v1.py`) y
`packages/py/application/src/bolsa_application/discovery_market_regime.py`.

Constantes de referencia vigentes:

- `MIN_CLOSED_OPERABLE=20`, `MIN_ASSETS_FOR_GLOBAL=2`, `ALPHA=0.05` con
  corrección de Bonferroni sobre candidatos declarados de la familia.
- Tolerancias de cobertura operable y de no concluyentes: `0.05`.
- Embargo y ventana de medición: `20` velas. `WALK_FORWARD_FOLDS=3`.
- `HOLDOUT_FRACTION=0.2`; hold-out sellado con acceso único auditado por
  familia de hipótesis.
- Walker-forward con purga y embargo, comparación línea base/candidato sobre
  las mismas fechas y activos, robustez por activo, régimen, dirección y
  pliegue, control de episodio extremo y de comparaciones múltiples.
- `analysis_engine_v2`, `analysis_pack_v2`, goldens v2, umbrales base 60/40,
  T1/T2, ventana de 20 velas, calendario y los nueve estados permanecen
  congelados.

## 4. Política de propuestas pre-registrada

La política externa `diagnosis_policy_v1`
(`tools/adr059_2_demo_empirical/proposal_policy.py`) lee exclusivamente el
diagnóstico 059.1 del tramo de desarrollo con `diagnosisAsOf` explícito. No
consulta el hold-out ni resultados de evaluación. Usa solo parámetros ya
admitidos por el registro experimental vigente (`experimental_v1.py`:
`thresholds`, `familyWeights`, `indicatorPeriods`, `packVersion`).

Reglas deterministas, con máximo de **3 candidatos por ciclo**:

1. **Replicaciones:** primero se arrastran las configuraciones confirmadas en
   ciclos previos que no hayan sido refutadas después, como candidatos de
   replicación pre-registrados.
2. **Familias con muestra suficiente:** se consideran familias con
   `closedOperable >= 30`, `nonOverlappingEpisodes >= 5` y `hitRate` medido en
   alineación con la dirección.
3. **Familia fuerte:** si la mejor familia supera la tasa global en al menos
   `0.03`, se propone `familyWeights={familia: 1.25}`.
4. **Familia débil:** si la peor familia queda al menos `0.03` por debajo de la
   tasa global, se propone `familyWeights={familia: 0.75}`.
5. **Momentum y periodo:** si `momentum` está al menos `0.03` por debajo de la
   tasa global, se propone `indicatorPeriods={rsi: 21}`; si está al menos
   `0.03` por encima, se propone `indicatorPeriods={rsi: 7}`.
6. **Régimen débil:** si existe un régimen con `closedOperable >= 20` y
   `hitRate` al menos `0.03` por debajo de la global, se propone
   `thresholds=[65.0, 35.0]`.
7. **Respaldo predeclarado:** si aún queda hueco y no está ya declarado, se
   propone `packVersion=analysis_pack_v3`.
8. Cada hipótesis declara patrón observado, alcance, muestra, cambio
   propuesto, efecto esperado, criterio de falsación, protocolo con hash del
   corpus y del hold-out sellado, y `declaredCandidates` de su familia para
   Bonferroni. Todos los candidatos e intentos se registran.

## 5. Sellado y secuencia por ciclo

Cada ciclo sigue esta secuencia, con commits separados:

1. **Prerregistro:** construir corpus y diagnóstico solo de desarrollo,
   generar hipótesis con la política y escribir `ciclos/ciclo-N/preregistro.json`
   con `preregistrationHash`, hashes del corpus/diagnóstico y sellos. Hacer
   commit antes de evaluar.
2. **Evaluación:** verificar integridad del prerregistro, reconstruir corpus y
   diagnóstico con el mismo `protocolCommit`, evaluar desarrollo/walk-forward
   y, solo si un candidato supera desarrollo, abrir el hold-out sellado una
   única vez por familia. Escribir `ciclos/ciclo-N/resultado.json` y
   `dictamen-ciclo-N.md`.
3. **Replicación:** los ciclos se ejecutan en orden cronológico. Una
   configuración confirmada se arrastra como candidata de replicación al
   ciclo siguiente salvo que haya sido refutada.

El `artifactHash` de los artefactos excluye solo `generatedAt`; el
`preregistrationHash` excluye `generatedAt` y el propio hash. Dos ejecuciones
de prerregistro o dictamen con las mismas entradas producen el mismo hash.

## 6. Evidencia esperada

- `preregistro-protocolo.md` y `protocolo-seal.json` (hash SHA-256 del
  protocolo y commit del protocolo).
- `corpus/ciclo-{1,2,3}/`: CSV congelados y `manifest.json`.
- `ciclos/ciclo-{1,2,3}/`: `preregistro.json`, `resultado.json` y
  `dictamen-ciclo-N.md`.
- `dictamen-campana.json` y `dictamen-campana.md`.
- `verificador-readonly.txt` con la salida del verificador de solo lectura
  `tools/adr059_2_reaudit.py` (7 PASS · 0 PARTIAL · 0 FAIL).
- `README.md` del expediente y anexo append-only en la ficha ADR-059.

## 7. Límites y gobernanza

- No modificar `analysis_engine_v2`, `analysis_pack_v2`, `card_v1`,
  `outcome_v1`, goldens v2, umbrales base 60/40, T1/T2, ventana de 20 velas
  ni calendario.
- No escribir en el ledger vivo ni en la base de datos desde la campaña.
- No tocar `main`, tags, PR históricos, corpus congelado histórico ni perfiles
  activos. No modificar el expediente del cierre funcional anterior ni el
  documento `proyecto-demostracion-empirica-veracidad-adr059-2-2026-12-27.md`:
  la apertura y el resultado se archivan en este expediente nuevo y en un
  anexo append-only de la ficha ADR-059.
- No promover perfiles ni emitir ACK sin autorización humana expresa.
- `activationAllowed=false`; AUTO/PAPER/LIVE permanecen deshabilitados.
- La procedencia Yahoo Finance no es verificable más allá del manifiesto
  fechado y de las barras congeladas; la campaña no consulta red al evaluar.
- El resultado negativo, si lo hay, se publica tal cual: no se rebaja ninguna
  puerta para obtener un resultado favorable.
