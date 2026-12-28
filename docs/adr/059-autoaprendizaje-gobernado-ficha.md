# ADR-059 — Autoaprendizaje gobernado de la ficha de análisis

- **Estado:** Accepted — gobernanza (2026-12-23). El recorte 059.1 (alimentación y diagnóstico) queda funcionalmente verificado. La persistencia local de Alembic `085` está aplicada en `bolsa_v1`; el cierre de aplicación queda consolidado. Persistencia aceptada. Autorización expresa concedida para arrancar solo la API en `:8000`, con XTB parado. El [arranque de API y alimentación del ledger](../engineering/evidence/arranque-api-ledger-2026-12-23/README.md) alimentó el ledger vivo con 10 filas, conservó las 10 publicaciones ADR-058 y dejó la API y Vite en marcha. El [contraste independiente de ese arranque](../engineering/evidence/dictamen-arranque-api-ledger-2026-12-23/README.md) revalidó las 10 filas en `bolsa_v1`, conservó identidad y `pub_md5`, y dejó ADR-059.2 cerrado. La [consolidación de ese contraste](../engineering/evidence/dictamen-consolidado-arranque-api-ledger-2026-12-23/README.md) cierra el ciclo documental: persistencia y alimentación en PASS; supervisión de procesos no aislada; aprendizaje y mejora no demostrados. El [cierre final de ese dictamen](../engineering/evidence/dictamen-final-arranque-api-ledger-2026-12-23/README.md) toma esa consolidación como referencia de cierre, conserva intactos el original y el contraste de las 20:43, y deja persistencia y alimentación acreditadas frente a aprendizaje y mejora todavía no demostrados. La [revalidación adicional de ese cierre](../engineering/evidence/dictamen-revalidacion-arranque-api-ledger-2026-12-23/README.md) confirma el mismo corte vivo, las 140 huellas de las 22:48 y ADR-059.2 cerrado. La incidencia de Vite queda explicada: otra sesión relanzó el puerto antes de las GET controladas; la supervisión de procesos no quedó aislada. Después de las 22:48 el proceso Vite cambió y volvió a quedar en marcha en `:5173`. API y Vite siguen en marcha. Este cierre no autoriza detenerlos ni reiniciarlos. Launcher, workers y runner forward siguen fuera de esa autorización. El [inventario de premisas restantes](../engineering/evidence/inventario-premisas-restantes-post-085-2026-12-23/README.md) confirma que la medición ADR-058 está cerrada y que el autoaprendizaje original sigue incompleto. El [contraste del dictamen de ese inventario](../engineering/evidence/dictamen-inventario-premisas-restantes-2026-12-23/README.md) separa medición, aprendizaje y operación viva; reconcilia la cobertura de goldens; y deja el arranque sin permiso. El [contraste del dictamen actualizado](../engineering/evidence/dictamen-inventario-premisas-actualizado-2026-12-23/README.md) incorpora dos correcciones: UMBRAL CONSERVADO se distingue de UMBRAL PERFORADO e INVALIDADO; el canal de noticias de ADR-058 §17 se separa del analizador fundamental de 059.7. ADR-059.2 no está abierto. No enciende AUTO, PAPER ni LIVE.
- **Fecha:** 2026-12-23
- **No sustituye:** [ADR-058](./058-ficha-analisis-tecnico.md) (contrato de medición de la ficha) · Dictamen diario · plan operativo · Finalistas Lab · DÍA-D
- **Depende de:** [ADR-058](./058-ficha-analisis-tecnico.md) · [ADR-022](./022-estudio-daily-opinion-motor.md) · [ADR-031](./031-operational-model-tesis-plan-permiso.md) · [ADR-049](./049-adaptacion-gobernada-por-ia.md) (la IA propone; los gates y el humano deciden) · [RFC-007](../rfc/007-ai-governance.md) · [PROJECT_PREMISES §6.4 y §7](../PROJECT_PREMISES.md)
- **Evidencia de partida:** [contraste del dictamen de aprendizaje](../engineering/evidence/dictamen-aprendizaje-ficha-adr058-2026-12-23/README.md) · [revisión de premisas](../engineering/evidence/revision-premisas-ficha-adr058-2026-12-23/README.md)
- **Evidencia 059.1:** [alimentación y diagnóstico](../engineering/evidence/adr059-1-alimentacion-diagnostico-2026-12-23/README.md) · [verificación de cierre](../engineering/evidence/adr059-1-verificacion-cierre-2026-12-23/README.md) · [contraste del dictamen de cierre](../engineering/evidence/dictamen-cierre-adr059-1-2026-12-23/README.md) · [preparación de Alembic 085](../engineering/evidence/alembic-085-preparacion-2026-12-23/README.md) · [aplicación de Alembic 085](../engineering/evidence/alembic-085-aplicacion-2026-12-23/README.md) · [dictamen de aplicación de Alembic 085](../engineering/evidence/dictamen-aplicacion-alembic-085-2026-12-23/README.md) · [cierre del dictamen de aplicación de Alembic 085](../engineering/evidence/dictamen-cierre-aplicacion-alembic-085-2026-12-23/README.md) · [consolidación del cierre de Alembic 085](../engineering/evidence/dictamen-consolidacion-cierre-alembic-085-2026-12-23/README.md) · [inventario de premisas restantes](../engineering/evidence/inventario-premisas-restantes-post-085-2026-12-23/README.md) · [contraste del dictamen de inventario](../engineering/evidence/dictamen-inventario-premisas-restantes-2026-12-23/README.md) · [contraste del dictamen actualizado](../engineering/evidence/dictamen-inventario-premisas-actualizado-2026-12-23/README.md) · [arranque de API y alimentación del ledger](../engineering/evidence/arranque-api-ledger-2026-12-23/README.md) · [contraste del dictamen de arranque](../engineering/evidence/dictamen-arranque-api-ledger-2026-12-23/README.md) · [consolidación del contraste de arranque](../engineering/evidence/dictamen-consolidado-arranque-api-ledger-2026-12-23/README.md) · [cierre final del dictamen de arranque](../engineering/evidence/dictamen-final-arranque-api-ledger-2026-12-23/README.md) · [revalidación adicional del cierre de arranque](../engineering/evidence/dictamen-revalidacion-arranque-api-ledger-2026-12-23/README.md)

## Contexto

ADR-058 separó tres motores que el requerimiento original agrupaba:

1. Generar el análisis.
2. Medir si el análisis se cumple.
3. Aprender de los resultados para mejorar análisis futuros.

Los dos primeros están desarrollados en `analysis_engine_v2`. El tercero sigue incompleto: 059.1 diagnostica desenlaces; todavía no propone ni generaliza mejoras. El bucle B vigente prueba tres pares de umbral, exige puertas y ACK humano. No selecciona indicadores, no pondera familias y no versiona el pack.

El texto original pedía autooptimización permanente e integración automática. ADR-058 lo sustituyó, a propósito, por simulación, validación y ACK. Esa sustitución sigue vigente para la promoción. Lo que este ADR abre es el programa de aprendizaje: diagnosticar, proponer y demostrar generalización, sin cambiar el motor vigente en silencio.

La tasa de OBJETIVO ALCANZADO mide veracidad técnica. No es rentabilidad. El aprendizaje no persigue esa tasa aislada.

## Decisión

### Requisito rector

La APP aprende de cada análisis, identifica dónde falla, propone mejoras, las prueba contra la versión vigente y demuestra que generalizan a datos no usados en el aprendizaje. Solo entonces pide ACK humano para integrarlas.

### Reglas

1. **Silencioso en ejecución.** El diagnóstico y la simulación corren en segundo plano. No exigen intervención continua del usuario.
2. **Nunca silencioso en promoción.** Ninguna mejora cambia el motor vigente sin ACK humano. El veto restaura la versión anterior. La integración automática del texto original queda fuera.
3. **Aprende de todos los desenlaces.** Aciertos, errores, invalidaciones, umbral conservado, umbral perforado, neutros, sin objetivo, sin umbral e inconclusos alimentan el diagnóstico. Los no concluyentes no inflan la tasa de acierto.
4. **Dos lecturas independientes.** Veracidad técnica (dirección, T1, umbral, invalidación, fiabilidad por activo y régimen) y resultado económico (expectancy de referencia; más adelante costes, deslizamiento, drawdown y duración). Una tasa alta de acierto no autoriza a promocionar.
5. **Puertas conjuntas.** Ninguna propuesta se promociona por superar una sola métrica. Se conservan las puertas de ADR-058 §18: muestra mínima, veracidad fuera de muestra, expectancy de referencia, walk-forward y robustez en más de un valor. Un instrumento no promociona el perfil global.
6. **Sin optimizar sobre la evaluación.** El aprendizaje no usa los mismos datos con los que se evalúa. Toda mejora de pack, ponderación o umbral se demuestra en un tramo temporal reservado.
7. **Propuestas justificadas.** Los candidatos salen de evidencia de error, no de un barrido arbitrario. El LLM, si interviene, propone o narra. No fija umbral, objetivo, estado ni promoción.
8. **Identidad inmutable.** Cada versión integrada del motor tiene identidad, trazabilidad, comparación con la anterior y rollback. Implementado en código: `analysis_engine_profile_versions` (migración `086_analysis_profile_versions`), con `parent_version_id`, `parameter_hash`, ACK que crea versión hija y rollback multinivel que conserva el historial ([`technical_analysis_service.py`](../../packages/py/application/src/bolsa_application/technical_analysis_service.py)). La redacción histórica que declaraba el perfil sin `profileVersion` y con un solo nivel `previous` se conserva en el anexo de reauditoría de 2026-12-25.
9. **Análisis, no órdenes.** Versionar el motor de análisis no envía órdenes. `activationAllowed` permanece false. AUTO, PAPER y LIVE siguen apagados hasta un plan propio e independiente.
10. **Medición intacta.** Este ADR no cambia umbrales 60/40, T1, pack, fórmulas ni el contrato de estados de ADR-058.

### Relación con el bucle B vigente

El bucle B de ADR-058 sigue siendo el único camino de promoción mientras no exista una versión posterior acreditada. ADR-059 no lo apaga y no lo presenta como el motor de aprendizaje completo.

Hoy el bucle:

- se dispara al cerrar una ficha que nació en curso, no tras cada análisis;
- no consume NEUTRO, SIN OBJETIVO ni SIN UMBRAL como diagnóstico;
- solo propone umbrales `(65, 35)`, `(70, 30)` y `(55, 45)`.

Esas limitaciones del bucle B se declaran. El recorte 059.1 alimenta ya NEUTRO, SIN OBJETIVO y SIN UMBRAL en el ledger de diagnóstico. El bucle B no cambia.

## Programa posterior

Fuera de este ciclo de gobernanza. Cada recorte exige plan propio, batería y evidencia nueva. Orden:

1. **Alimentación y diagnóstico.** Todos los desenlaces, por activo, horizonte, dirección y familia de indicadores. Cierre funcional verificado en 059.1: ledger idempotente, reconstrucción temporal por `diagnosisAsOf`, correcciones con traza, cobertura de estados, N bruto separado de episodios no solapados y diagnóstico reproducible. No modifica ADR-058. La persistencia local de `085` quedó aplicada en `bolsa_v1` con ledger vacío. El [dictamen de aplicación](../engineering/evidence/dictamen-aplicacion-alembic-085-2026-12-23/README.md) acepta esa persistencia y deja el incidente de la primera ventana separado de la restauración y del upgrade explícito. El [cierre de ese dictamen](../engineering/evidence/dictamen-cierre-aplicacion-alembic-085-2026-12-23/README.md) deja persistencia aceptada y arranque no autorizado. La [consolidación del cierre](../engineering/evidence/dictamen-consolidacion-cierre-alembic-085-2026-12-23/README.md) confirma ese estado y deja el arranque sin permiso. El [inventario de premisas restantes](../engineering/evidence/inventario-premisas-restantes-post-085-2026-12-23/README.md) deja por escrito qué queda del requerimiento original. El [contraste del dictamen de ese inventario](../engineering/evidence/dictamen-inventario-premisas-restantes-2026-12-23/README.md) acepta la separación entre medición, aprendizaje y operación viva, y reconcilia los goldens del pack. El [contraste del dictamen actualizado](../engineering/evidence/dictamen-inventario-premisas-actualizado-2026-12-23/README.md) incorpora las dos correcciones de estados y de noticias, y deja el inventario delimitado. La autorización expresa posterior permitió arrancar solo la API. El [arranque de API y alimentación del ledger](../engineering/evidence/arranque-api-ledger-2026-12-23/README.md) dejó 10 filas en el ledger vivo y conservó las 10 publicaciones ADR-058. El [contraste independiente de ese dictamen](../engineering/evidence/dictamen-arranque-api-ledger-2026-12-23/README.md) revalidó el corte vivo y separó integridad de datos, resultado funcional y supervisión de procesos. La [consolidación de ese contraste](../engineering/evidence/dictamen-consolidado-arranque-api-ledger-2026-12-23/README.md) deja el ciclo cerrado: persistencia y alimentación en PASS; supervisión no aislada; aprendizaje y mejora no demostrados. El [cierre final de ese dictamen](../engineering/evidence/dictamen-final-arranque-api-ledger-2026-12-23/README.md) confirma esa referencia y deja intactos el original y el contraste de las 20:43. La [revalidación adicional de ese cierre](../engineering/evidence/dictamen-revalidacion-arranque-api-ledger-2026-12-23/README.md) reconfirma el corte vivo y deja intactos los expedientes anteriores.
2. **Generación de hipótesis.** A partir exclusivamente del diagnóstico 059.1. Hipótesis explícitas, identificables y reproducibles; comparaciones por activo, horizonte, dirección, régimen y familia; separación temporal entre generación y evaluación; N bruto y episodios visibles; resultado CONFIRMADA, REFUTADA o INCONCLUSA. No modifica parámetros ni ADR-058. El criterio rector es hallar patrones que generalicen fuera de la muestra que los hizo parecer buenos. Este recorte permanece sin abrir.
3. **Selección y optimización** de familias y combinaciones, con hold-out temporal. Averiguar qué combinaciones funcionan por activo y régimen, controlando la redundancia ya reducida por el voto de familia. Entra después de las hipótesis, no en su lugar.
4. **P2-A.** Otros valores y un tramo no usado para diseñar 60/40. Entra en cuanto haya candidatos de pack.
5. **Identidad inmutable de versión, ACK y rollback** de más de un nivel. Implementado en código con la migración `086_analysis_profile_versions`; verificado en solo lectura el 2026-12-25 sobre `bolsa_v1`: revisión `086_analysis_profile_versions`, una versión base sembrada (`version=1`, `activation_reason=base_seed`) y perfil activo apuntando a ella.
6. **Contrato temporal de ZigZag y pivots**, si aún no está cerrado cuando el aprendizaje los use como evidencia.
7. **Contrato propio de noticias y fundamentales.** Fuentes, fechas de publicación y disponibilidad, interpretación y validación histórica. El canal de titulares de ADR-058 §17 existe como `NewsChannelV1`; no es ese contrato. El contrato fundamental PIT `fundamental_pit_v1` queda definido en el [anexo de contrato fundamental PIT de 2026-12-25](./059-anexo-contrato-fundamental-pit-2026-12-25.md), separado tanto del canal de noticias como de `analysis_engine_v2`.

El recorte 1 queda funcionalmente verificado con batería y replay temporal. La persistencia local de `085` está aplicada en `bolsa_v1` y el cierre de aplicación queda consolidado. Persistencia aceptada. Autorización expresa de arranque de API concedida. El [arranque de API y alimentación del ledger](../engineering/evidence/arranque-api-ledger-2026-12-23/README.md) dejó 10 filas en el ledger vivo. El [contraste independiente de ese arranque](../engineering/evidence/dictamen-arranque-api-ledger-2026-12-23/README.md) revalidó esas 10 filas en la base viva. La [consolidación de ese contraste](../engineering/evidence/dictamen-consolidado-arranque-api-ledger-2026-12-23/README.md) cierra el ciclo documental y deja la salvedad de supervisión no aislada. El [cierre final de ese dictamen](../engineering/evidence/dictamen-final-arranque-api-ledger-2026-12-23/README.md) toma esa consolidación como referencia de cierre. La [revalidación adicional de ese cierre](../engineering/evidence/dictamen-revalidacion-arranque-api-ledger-2026-12-23/README.md) reconfirma ese corte. La API y Vite permanecen en marcha. XTB, launcher, workers y runner forward siguen parados. El [inventario de premisas restantes](../engineering/evidence/inventario-premisas-restantes-post-085-2026-12-23/README.md), el [contraste de su dictamen](../engineering/evidence/dictamen-inventario-premisas-restantes-2026-12-23/README.md), el [contraste del dictamen actualizado](../engineering/evidence/dictamen-inventario-premisas-actualizado-2026-12-23/README.md), ese arranque, su contraste, esta consolidación, el cierre final y la revalidación adicional no abren el recorte 2. Las 6 fichas `in_progress` siguen abiertas. El siguiente recorte técnico, cuando se abra, será el 2: formular hipótesis, no modificar parámetros. Este ciclo no lo abre. Diagnosticar fallos precede a seleccionar un pack nuevo. El ledger vivo ya está alimentado; aún no hay desenlaces operables cerrados suficientes para hipótesis. Diez filas no son diez observaciones independientes. El seguimiento de fichas abiertas no es aprendizaje.

## Consecuencias

- El siguiente objetivo deja de ser acumular validaciones del cálculo del pack.
- ADR-058 permanece el contrato de medición. ADR-059 gobierna el aprendizaje.
- Una mejora validada en laboratorio no entra en publicaciones nuevas hasta el ACK.
- No hay plan de trading automático en este ADR.
- P0/P1 de la ficha permanece cerrado.

## Anexo de reauditoría — 2026-12-25

Actualización documental tras contrastar el código sellado por
`v2.88.254-beta` (`6da6897e`) y su único commit posterior, docs-only
(`a1dcf787`). No cambia el contrato de medición ADR-058 ni abre ADR-059.2.

- **Regla 8 actualizada.** El versionado inmutable del perfil ya existe en
  código: migración `086_analysis_profile_versions`, `parent_version_id`,
  `parameter_hash`, `source_proposal_id`, ACK que crea una versión hija y
  rollback a cualquier versión anterior sin borrar historial. Pruebas:
  [`test_technical_analysis_profile_versions.py`](../../packages/py/application/tests/test_technical_analysis_profile_versions.py).
  Redacción histórica superada (se conserva como antecedente): «El perfil
  actual, sin `profileVersion` y con un solo nivel `previous`, no cumple todavía
  este requisito».
- **Programa, punto 5 actualizado.** La identidad inmutable de versión, ACK y
  rollback de más de un nivel está implementada en código. La sonda de solo
  lectura del 2026-12-25 confirma la migración `086` aplicada en `bolsa_v1` y
  una versión base sembrada (versión 1, `base_seed`) como perfil activo.
- **Lo que no cambia.** ADR-059.2 sigue sin abrir; la selección y optimización
  de familias e indicadores y la demostración de generalización siguen
  pendientes; el bucle B mantiene `(65,35)`, `(70,30)` y `(55,45)` con puertas y
  ACK humano; `activationAllowed=false`; AUTO/PAPER/LIVE siguen apagados.
- **Evidencia canónica:**
  [`reauditoria-premisas-2026-12-25`](../engineering/evidence/reauditoria-premisas-2026-12-25/README.md).

## Anexo de contrato de análisis fundamental PIT — 2026-12-25

Desarrolla el punto 7 del programa sin modificar ADR-058, `analysis_engine_v2`
ni `NewsChannelV1`. Define `fundamental_pit_v1` en
[`059-anexo-contrato-fundamental-pit-2026-12-25.md`](./059-anexo-contrato-fundamental-pit-2026-12-25.md),
implementado en aislamiento en
[`fundamental_pit_contract_v1.py`](../../packages/py/application/src/bolsa_application/fundamental_pit_contract_v1.py)
y validado con pruebas (**59 passed**) y datos reales de publicación en
[`fundamental-pit-2026-12-25`](../engineering/evidence/fundamental-pit-2026-12-25/README.md).
El bloque es independiente de porcentajes técnicos y noticias; no se cablea a
publicaciones ni decisiones operativas en este ciclo. ADR-059.2 sigue cerrada;
`activationAllowed=false`; AUTO/PAPER/LIVE siguen fuera.

## Contrato de cierre funcional ADR-059.2 — 2026-12-26

Autorización de implementación en rama de trabajo partiendo de
`v2.88.255-beta` (`8b64d15545b49f8921bf4e0b39a3b17c918d884e`). No se toca
`main`, los tags, los PR #133/#134 ni los estudios `REFUTED`.

### Flujo gobernado

1. **Alimentación continua:** cada ficha y cada transición de estado
   (`in_progress`, `neutral`, `no_target`, `no_invalidation`, `unmeasured`,
   `target_hit`, `threshold_held`, `threshold_pierced`, `invalidated`,
   `inconclusive`) alimenta `analysis_outcome_feed` de forma idempotente. Un
   reconciliador detecta y reconstruye fichas sin fila o con snapshot obsoleto.
2. **Diagnóstico:** `diagnose_feed` sigue siendo la única fuente de patrones,
   con `diagnosisAsOf` explícito, N bruto y episodios no solapados separados.
3. **Corpus replay separado:** barras y calendario congelados generan un corpus
   `corpusKind=replay` versionado con hashes, en tablas de investigación sin
   claves foráneas ni escrituras hacia las tablas vivas. Es muestra admitida
   para investigar y evaluar; no se suma al ledger vivo.
4. **Hipótesis pre-registrada:** el motor determinista lee solo el diagnóstico
   y los metadatos del corpus de desarrollo. Cada hipótesis declara patrón,
   alcance, N, episodios, cambio propuesto, efecto esperado, criterio de
   falsación y hash de protocolo. Todos los candidatos e intentos se registran.
5. **Catálogo experimental:** umbrales de dirección, ponderaciones de familias,
   periodos de indicadores y selección de pack v3/combinaciones se declaran en
   un registro versionado. La configuración base v2 compila exactamente a la
   salida congelada de `card_v1`. T1/T2, la ventana de 20 velas y el contrato de
   medición no entran en el espacio de búsqueda.
6. **Simulación y hold-out:** walk-forward con purga y embargo, hold-out sellado
   de apertura única registrada, métricas separadas de veracidad técnica y
   expectancy de referencia con intervalos, cobertura y no concluyentes como
   puertas de no abstención, robustez entre activos/pliegues y control de
   comparaciones múltiples.
7. **Promoción supervisada:** solo un experimento validado recibe ACK. La
   versión inmutable guarda motor, pack, parámetros, hash, hipótesis,
   experimento y snapshot de evaluación; el perfil activo consume esa
   configuración en fichas nuevas sin reescribir publicaciones históricas. El
   veto y el rollback multinivel siguen disponibles.
8. **Fundamental PIT separado:** `fundamental_pit_v1` se muestra en la ficha con
   guard, procedencia, `completeness` y huecos, alineado al `asOf` técnico. No
   se fusiona con `NewsChannelV1` ni altera el payload técnico, el perfil o la
   tasa de acierto.

### Puertas de cierre

- Ingesta sin fichas ausentes (`missingFeedRows=0`) y reconciliación probada.
- Corpus replay reproducible y aislado; hold-out sellado con acceso único
  auditado.
- Al menos una hipótesis real generada desde diagnóstico, con simulación
  reproducible y dictamen explícito `CONFIRMADA`, `REFUTADA` o `INCONCLUSA`.
- Pruebas de bloqueo de fuga temporal, sobreajuste por activo/régimen,
  abstención artificial, reutilización de hold-out, comparaciones múltiples sin
  corregir y ACK sin experimento válido.
- Si hay candidato válido: versión inmutable creada tras ACK humano y rollback
  verificado. Si no lo hay: dictamen negativo documentado sin promoción.
- Certificación técnica verde y dictamen que separe cierre funcional del
  mecanismo de mejora empírica demostrada. `activationAllowed=false`.

### Límites permanentes

- `analysis_engine_v2`, `analysis_pack_v2`, goldens v2, umbrales base 60/40,
  T1/T2, ventana de 20 velas, calendario y los nueve estados no se modifican.
- `activationAllowed=false`; AUTO/PAPER/LIVE apagados; sin órdenes ni dinero
  real; `main` en `04796120`; PR #133/#134 sin fusionar; tags históricos
  inmóviles.

## Cierre funcional verificado ADR-059.2 — 2026-12-26

Implementación completada sobre la rama `feat/adr-059-2-cierre-funcional`
partiendo de `v2.88.255-beta`
(`8b64d15545b49f8921bf4e0b39a3b17c918d884e`). La evidencia reproducible está
archivada en
[evidence/adr059-2-cierre-funcional-2026-12-26](../engineering/evidence/adr059-2-cierre-funcional-2026-12-26/README.md)
y en su
[dictamen](../engineering/evidence/adr059-2-cierre-funcional-2026-12-26/dictamen-adr059-2-2026-12-26.md).

### Mecanismo construido y verificado

- Ingesta continua idempotente en `analysis_outcome_feed` de todos los estados
  de la ficha, con separación de N bruto y episodios no solapados,
  `missingFeedRows` expuesto y reconciliador por lotes con `diagnosisAsOf`.
- Migración `087_analysis_learning_experiments` con corpus replay,
  hipótesis, experimentos, resultados por tramo/activo/régimen, accesos al
  hold-out y enlaces de evaluación en versiones de perfil.
- Corpus replay versionado y aislado (`corpusKind=replay`, sin claves foráneas
  ni escrituras a tablas vivas), hold-out sellado con pre-registro, purga,
  embargo de 20 velas y acceso único auditado por familia.
- Motor determinista de hipótesis, registro versionado de parámetros y
  compilador experimental con equivalencia exacta a los goldens v2 congelados.
- Evaluación walk-forward con purga y embargo, línea base y candidato sobre las
  mismas fechas/activos, métricas separadas de veracidad y expectancy de
  referencia, puertas de no abstención, anti-cherry-picking, robustez por
  activo/régimen/pliegue y control de comparaciones múltiples.
- ACK endurecido: solo acepta un experimento validado con snapshot; crea una
  versión inmutable con motor, pack, parámetros, hashes e identidad de
  hipótesis/experimento/corpus; veto y rollback multinivel conservan historial.
  La promoción de análisis no modifica `activationAllowed`.
- API de lectura de diagnóstico, corpus, hipótesis, experimentos, puertas,
  accesos a hold-out y acciones gobernadas de ACK/veto/rollback.
- Ficha web con horizonte explícito de 20 velas, panel de aprendizaje
  (cobertura, propuestas, puertas, versión de perfil y controles de ACK/rollback
  solo cuando procede) y bloque `fundamental_pit_v1` separado con guard,
  procedencia, `completeness` y huecos; el payload técnico y su hash no
  cambian con o sin bloque fundamental.

### Primer ciclo real sobre corpus replay

- Corpus `replay:5967321fb96dc137` con 3 activos y 300 sesiones cerradas
  congeladas con corte `2026-12-24`
  (`artifactHash` `4736d86c8e0a2e2cb3b9a6acf1c3a06c9c8eb5c16990e919ed5491c012e02a50`).
- Diagnóstico 059.1 replay: N bruto 483, cerradas operables 284 y 24
  episodios no solapados. El hold-out quedó sellado del `2026-10-01` al
  `2026-12-24` con embargo de 20 velas.
- 2 hipótesis reales pre-registradas de la familia `thresholds`; ambas
  `REFUTADA` en desarrollo (abstención artificial, empeoramiento de no
  concluyentes, falta de mejora conjunta, no robustez por activo/régimen/pliegue
  y control de comparaciones múltiples con alpha ajustado 0,025). Al no superar
  desarrollo, el hold-out no se abrió y no hubo promoción.
- Artefacto reproducible:
  `artifactHash` `759a1461e0569c7919ed303c11ae12b0a704dfd5b101ff1568770e7274255915`
  (excluye solo `generatedAt`; dos ejecuciones produjeron el mismo hash).

### Dictamen separado

- **Cierre funcional del autoaprendizaje gobernado:** PASS.
- **Mejora empírica demostrada:** NO DEMOSTRADA en el primer ciclo. No se
  rebajó ninguna puerta y no se creó ninguna versión promovida; el resultado
  negativo queda documentado y todos los intentos se conservan.
- Certificación ejecutada: `pytest packages/py/analytics/tests -q` 1682 pruebas
  en verde; certificación específica ADR-059.2 (analytics, aplicación, API y
  Alembic) 111 pruebas en verde; frontend `technical-analysis-card.test.tsx`
  7 pruebas en verde y `typecheck` sin errores. La suite completa de
  `application`/`infrastructure` no pudo completarse porque la base local no
  estaba levantada; los conjuntos afectados por 059.2 sí se ejecutaron completos.
- Límites intactos: `activationAllowed=false`; AUTO/PAPER/LIVE apagados; sin
  órdenes; `analysis_engine_v2`, `analysis_pack_v2`, goldens v2, umbrales
  60/40, T1/T2, ventana de 20 velas, calendario y los nueve estados congelados;
  `main`, tags y PR #133/#134 sin tocar; expedientes históricos sin reescribir.

## Correctivos RB y DB posteriores a la reauditoría — 2026-12-27

Cierra los dos puntos PARTIAL de la reauditoría del cierre funcional
(5 PASS · 2 PARTIAL · 0 FAIL). El dictamen recibido y la evidencia están en
[`dictamen-reauditoria-adr059-2-2026-12-27`](../engineering/evidence/dictamen-reauditoria-adr059-2-2026-12-27/dictamen-recibido.md)
y [`adr059-2-correctivos-2026-12-27`](../engineering/evidence/adr059-2-correctivos-2026-12-27/README.md).

### Nota de referencias de artefacto

El cierre funcional conserva dos referencias sin mezclarlas: la primera
ejecución produjo `artifactHash`
`759a1461e0569c7919ed303c11ae12b0a704dfd5b101ff1568770e7274255915`; la
re-ejecución sobre árbol limpio `S`
(`2d412366982a63e72fe852fa9ac5cb49bf243474` / commit `534a7e2f`) produjo
`artifactHash`
`fda384d7e68651c28419e82e531bbd915a94f24968fef65d24fc21f9854d0fcd`, porque
`.gitattributes` preserva los bytes exactos (CRLF incluido). Cada referencia
pertenece a su propio artefacto.

### Contrato de rollback (ADR-059.2-RB)

**Promoción y rollback son operaciones distintas.** La promoción exige un
experimento validado y ACK humano, y crea una versión hija nueva. El rollback
**no** exige ni crea un candidato elegible: recupera una versión previamente
promovida que conserva validez y no reescribe el historial. El único camino es
`rollback_profile_version` (repositorio) y su contrato exige cuatro garantías:

1. **Identificación de la versión revertida:** `fromVersionId` debe coincidir
   con la versión activa real bajo lock del perfil.
2. **Destino promovido anterior:** `targetVersionId` debe ser un antepasado de
   la activa siguiendo `parent_version_id`; se rechazan la propia activa, las
   versiones superiores y los candidatos/ramas no promovidos en el linaje.
3. **Integridad:** se recalcula `profile_parameter_hash` del destino y se aborta
   si no coincide con su `parameter_hash` almacenado.
4. **Auditoría inmutable:** migración `088_profile_rollbacks` crea
   `analysis_profile_rollbacks` append-only con versión origen/destino, números,
   relación `ancestor_restore`, hash del destino, actor, motivo y fecha. El
   actor se obtiene del principal autenticado en la API, no del cliente. El veto
   que restaura el padre usa el mismo camino gobernado.

Un rollback no crea versiones, no modifica propuestas/experimentos, no altera
`ackEligible` y no permite saltarse las puertas de promoción. Pruebas unitarias,
API, web y PostgreSQL real (migración 088) cubren el camino válido y los rechazos
de ancestro, integridad, origen desactualizado y metadatos vacíos.

### Aislamiento del ledger por permisos (ADR-059.2-DB)

El aislamiento estructural (sin FK ni escrituras del ciclo de investigación
hacia el ledger vivo) se complementa con un rol PostgreSQL versionado de solo
lectura (`adr059_2_research_role.sql` + aprovisionador), con `SELECT` únicamente
sobre las cinco tablas de investigación y sin privilegios sobre las tablas vivas.
La certificación contra PostgreSQL 16 real en contenedor desechable comprueba
permisos efectivos con `has_*_privilege`, conexión LOGIN real, 34 intentos
negativos de escritura/DDL/`GRANT` rechazados con `InsufficientPrivilege` y un
snapshot completo antes/después idéntico. El job `lifecycle-pg` ejecuta las
pruebas con guard fail-if-skipped.

Gobernanza intacta: `activationAllowed=false`; AUTO/PAPER/LIVE apagados; `main`,
tags, PR #133/#134, corpus congelado y ledger vivo sin tocar.

## Dictamen de cierre funcional ADR-059.2 — 2026-12-27 (7 PASS / 0 PARTIAL / 0 FAIL)

El dictamen recibido sobre los correctivos RB y DB otorga **7 PASS · 0 PARTIAL
· 0 FAIL** y declara el cierre funcional completo del mecanismo ADR-059.2. Se
archiva en
[`dictamen-cierre-funcional-adr059-2-2026-12-27`](../engineering/evidence/dictamen-cierre-funcional-adr059-2-2026-12-27/README.md)
(con su salida `verificador-readonly.txt`).

- **Correctivos certificados:** `47736d64` (rollback gobernado), `7368f9c1`
  (aislamiento PostgreSQL) y `63c83431` (documentación y verificador).
- **Dimensiones en PASS:** corpus y reproducibilidad; diagnóstico de desenlaces;
  prerregistro; puertas fail-closed; ACK, promoción y rollback; separación
  fundamental PIT; aislamiento del ledger vivo.
- **Rollback gobernado:** rollback no es promoción; recupera una versión
  previamente promovida e íntegra sin abrir vía a candidatos no elegibles.
- **PostgreSQL:** aislamiento acreditado con rol real de solo lectura, 34/34
  intentos negativos rechazados con `InsufficientPrivilege` y snapshot
  inmutable. La garantía queda referida al entorno probado y debe reverificarse
  cuando cambie el aprovisionamiento o el esquema.
- **Resultado de aprendizaje:** mecanismo funcional verificado; mejora empírica
  **NO DEMOSTRADA**; 0 hipótesis confirmadas en el primer ciclo; promoción de
  perfil no realizada. No se eleva el estado a «autoaprendizaje con mejora
  demostrada».
- **Gobernanza intacta:** `activationAllowed=false`; AUTO/PAPER/LIVE
  deshabilitados; `main` sin modificaciones; tags existentes inmutables; ledger
  vivo sin escrituras; corpus congelado y artefacto original preservados. La
  existencia de la rama `feat/adr-059-2-cierre-funcional` no implica integración
  en `main` ni autorización de activación.

### Siguiente hito (no implementado en este ciclo)

No se añade más complejidad al mecanismo ADR-059.2. El siguiente objetivo es
demostrar mejora empírica, no ampliar infraestructura. Criterios exigidos:

1. Nuevas hipótesis preregistradas antes de observar los resultados.
2. Varios ciclos independientes con corpus congelados.
3. Evaluación fuera de muestra y control de solapamiento temporal.
4. Comparación contra el perfil de referencia, midiendo la veracidad del análisis
   por separado de la rentabilidad.
5. Ausencia de degradación significativa en otros activos, horizontes y
   condiciones de mercado.
6. Promoción exclusivamente tras superar las puertas y obtener autorización
   humana.

## Constancia documental del dictamen sobre `bc7ed37f` — 2026-12-27

El dictamen recibido sobre el commit `bc7ed37f` es **PASS documental y de
trazabilidad**: consolida el cierre funcional ADR-059.2 sin modificar el
dictamen técnico anterior ni ampliar sus conclusiones científicas. Se archiva en
[`dictamen-bc7ed37f-adr059-2-2026-12-27`](../engineering/evidence/dictamen-bc7ed37f-adr059-2-2026-12-27/README.md).

- Estado consolidado: **7 PASS · 0 PARTIAL · 0 FAIL**.
- El verificador mantiene los siete checks; la ampliación documental se limita a
  `check_5_panel_api`.
- `bc7ed37f` permanece sin push: `main` sigue en `04796120`; no se han movido
  tags; ledger vivo y corpus congelado intactos.
- Mejora empírica: **NO DEMOSTRADA**; promoción: **NO REALIZADA**;
  `activationAllowed=false`; AUTO/PAPER/LIVE deshabilitados.
- El siguiente hito (demostración empírica de mejora progresiva de la veracidad
  analítica) es un proyecto independiente, **NO ABIERTO** y pendiente de
  autorización expresa; su alcance y sus seis criterios se recogen en
  [`proyecto-demostracion-empirica-veracidad-adr059-2-2026-12-27.md`](../engineering/proyecto-demostracion-empirica-veracidad-adr059-2-2026-12-27.md).

## Constancia documental del dictamen sobre `bcc7c7d5` — 2026-12-27

El dictamen recibido sobre el commit `bcc7c7d5` es **PASS documental
comunicado**: consolida una nueva capa de trazabilidad y planificación sin
alterar el resultado técnico de ADR-059.2 ni abrir la siguiente fase de
investigación. Se archiva en
[`dictamen-bcc7c7d5-adr059-2-2026-12-27`](../engineering/evidence/dictamen-bcc7c7d5-adr059-2-2026-12-27/README.md).

- Estado consolidado ADR-059.2: **7 PASS · 0 PARTIAL · 0 FAIL**.
- El verificador mantiene los siete checks; la ampliación documental se limita a
  `check_5_panel_api`.
- `bcc7c7d5` permanece exclusivamente local, sin push: `main` sigue en
  `04796120`; tags inmutables; ledger vivo y corpus congelado sin alteraciones.
- Mejora empírica: **NO DEMOSTRADA**; promoción: **NO REALIZADA**;
  `activationAllowed=false`; AUTO/PAPER/LIVE deshabilitados.
- La demostración empírica sigue siendo un proyecto independiente **NO ABIERTO**
  pendiente de autorización expresa; el siguiente paso es una decisión explícita
  de gobernanza, no un cambio más en esta fase documental.

## Apertura y resultado de la campaña empírica de veracidad — 2026-12-28

Con autorización expresa del usuario del 2026-12-28 se abrió el proyecto
independiente de demostración empírica en la rama
`feat/adr-059-2-demo-empirica` (desde `b755a97a`) y en el expediente nuevo
[`adr059-2-demo-empirica-2026-12-28`](../engineering/evidence/adr059-2-demo-empirica-2026-12-28/README.md).
El documento histórico del proyecto conserva su estado «NO ABIERTO» y no fue
modificado; la superficie congelada del verificador tampoco cambió.

- **Protocolo sellado antes de datos y evaluación:** SHA-256
  `cc15e72ea2d4d46d4072ca62f8f2c2ad7bd3e6a661c49a2d098e16334cb799b5`, commit
  `f25f4c36`; corpus congelados en commit `49d79cc5`.
- **Tres ciclos cronológicos independientes:** cortes `2022-09-30`
  (`KO`, `CAT`, `IWM`), `2024-09-30` (`JPM`, `XOM`, `GOOGL`) y `2026-12-24`
  (`NVDA`, `AMZN`, `META`), con 500 sesiones cerradas comunes por activo y
  ventanas no solapadas. Cada prerregistro se commiteó antes de evaluar su
  ciclo.
- **Resultado empírico:** 8 experimentos preregistrados; **0 CONFIRMADA ·
  8 REFUTADA · 0 INCONCLUSA**. Ningún candidato superó las puertas congeladas
  de desarrollo/walk-forward, por lo que el hold-out sellado no se abrió en
  ningún ciclo. Dictamen de campaña: **`MEJORA_EMPIRICA_NO_DEMOSTRADA`**;
  `improvementDemonstrated=false`.
- **Separación de estados:** el cierre funcional previo mantiene **7 PASS ·
  0 PARTIAL · 0 FAIL** y no se recalificó; la mejora empírica de veracidad no
  queda demostrada; la promoción de perfiles no se realizó (0 perfiles
  promovidos, 0 ACK, `activationAllowed=false`).
- **Gobernanza:** `main` sigue en `04796120`; tags sin mover; ledger vivo y base
  de datos sin escrituras de la campaña; AUTO/PAPER/LIVE deshabilitados. Todos
  los intentos y motivos quedan archivados en el expediente nuevo.

## Dictamen de la campaña empírica ADR-059.2 — 2026-12-28

El dictamen recibido sobre la campaña empírica (`3cab643b`, rama
`feat/adr-059-2-demo-empirica`, punto de partida `b755a97a`, `main` en
`04796120`) se archiva en
[`dictamen-3cab643b-adr059-2-2026-12-28`](../engineering/evidence/dictamen-3cab643b-adr059-2-2026-12-28/README.md).
Veredicto: **MEJORA EMPÍRICA NO DEMOSTRADA** — **0 / 8** hipótesis
confirmadas (0 CONFIRMADA · 8 REFUTADA · 0 INCONCLUSA), con
`improvementDemonstrated=false`.

- **Valoración de campaña:** protocolo sellado, ocho experimentos
  preregistrados, tres ciclos independientes, corpus congelados con SHA-256,
  prerregistro anterior a cada evaluación, puertas de desarrollo y
  walk-forward, hold-out no abierto ante candidatos rechazados, corrección
  Bonferroni, reproducibilidad y ausencia de promoción y ACK.
- **Estado de gobernanza:** 0 perfiles promovidos, 0 ACK emitidos; superficie
  congelada sin cambios; ledger vivo y base de datos sin escrituras;
  AUTO/PAPER/LIVE deshabilitados; `activationAllowed=false`.
- **Separación de estados:** el cierre funcional ADR-059.2 mantiene **7 PASS ·
  0 PARTIAL · 0 FAIL** y no se recalifica; la mejora empírica de veracidad no
  queda demostrada.
- **Siguiente paso:** revisión diagnóstica de las ocho refutaciones en
  [`revision-diagnostica-campana-adr059-2-2026-12-28`](../engineering/evidence/revision-diagnostica-campana-adr059-2-2026-12-28/README.md),
  sin modificar parámetros ni el perfil de referencia y sin abrir otra campaña
  hasta contar con nuevas hipótesis justificadas y protocolo sellado nuevo.

## Dictamen del diagnóstico de refutaciones ADR-059.2 — 2026-12-28

El dictamen recibido sobre `cf23b393` (rama `feat/adr-059-2-demo-empirica`,
push no realizado, `main` en `04796120`) se archiva en
[`dictamen-cf23b393-adr059-2-2026-12-28`](../engineering/evidence/dictamen-cf23b393-adr059-2-2026-12-28/README.md).
Veredicto: **MEJORA EMPÍRICA NO DEMOSTRADA** — **8 / 8** hipótesis incumplen
al menos una condición de aceptación (3 sin efecto discriminante, 3 degradación
real, 2 mejora insuficiente); expectancy, robustez por activo, robustez por
pliegue y comparaciones múltiples fallan en las ocho hipótesis.

- **Hallazgo principal:** el compilador experimental no traslada algunos
  cambios al comportamiento analítico evaluado (`rsi=21` y `analysis_pack_v3`
  dejan métricas idénticas a la línea base en las 963 fichas examinadas). Es
  una limitación de capacidad experimental, no solo de efectividad.
- **Independencia experimental:** 8 experimentos registrados, 5 configuraciones
  únicas, 3 replicadas en dos ciclos y 0 replicadas en tres ciclos.
- **Gobernanza:** 0 perfiles promovidos, 0 ACK emitidos; verificador 7 PASS /
  0 PARTIAL / 0 FAIL; reproducibilidad PASS comunicado; hold-out no abierto;
  ledger vivo y base de datos sin cambios; `improvementDemonstrated=false` y
  `activationAllowed=false` permanecen intactas.
- **Decisión:** se cierra la primera campaña como resultado negativo válido.
  La prioridad pasa a ser una fase diagnóstica técnica del compilador, separada
  de la investigación empírica; no se abre una segunda campaña de optimización
  ni se modifican el perfil de referencia o las ponderaciones operativas.

## Dictamen documental del diagnóstico de refutaciones ADR-059.2 — 2026-12-28

El dictamen recibido sobre `65a43c5f` (rama `feat/adr-059-2-demo-empirica`,
push no realizado, `main` en `04796120`) se archiva en
[`dictamen-65a43c5f-adr059-2-2026-12-28`](../engineering/evidence/dictamen-65a43c5f-adr059-2-2026-12-28/README.md).
Veredicto: **PASS documental y de trazabilidad**: consolida el dictamen del
diagnóstico de la primera campaña empírica sin nuevo avance funcional del motor
ni cambio de las conclusiones científicas.

- **Estado consolidado ADR-059.2:** **7 PASS · 0 PARTIAL · 0 FAIL**. El
  verificador mantiene exactamente los siete checks; la ampliación documental se
  limita a `check_5_panel_api` y conserva `dictamen-recibido.md` sin
  alteraciones.
- **Resultado empírico:** 8 hipótesis refutadas, 0 confirmadas; mejora empírica
  **NO DEMOSTRADA**; `improvementDemonstrated=false`; `activationAllowed=false`.
- **Gobernanza:** 0 perfiles promovidos, 0 ACK emitidos; compilador y perfil de
  referencia intactos; ledger y base de datos intactos; `main` sin
  modificaciones.
- **Siguiente paso:** la prioridad técnica es investigar la capacidad
  discriminante del compilador experimental, demostrando que los cambios de
  configuración llegan a indicadores, fichas y dictámenes, con pruebas de
  sensibilidad previas y plan autorizado. No se modifica el compilador ni se
  abre otra campaña en este ciclo.

## Dictamen de auditoría del diagnóstico de sensibilidad ADR-059.2 — 2026-12-28

El dictamen recibido sobre `926aa9d5` (rama `feat/adr-059-2-demo-empirica`,
push no realizado, `main` en `04796120`) se archiva en
[`dictamen-926aa9d5-adr059-2-2026-12-28`](../engineering/evidence/dictamen-926aa9d5-adr059-2-2026-12-28/README.md).
Veredicto: **CONSISTENTE — MEJORA EMPÍRICA NO DEMOSTRADA** según la evidencia
comunicada del diagnóstico v1 de sensibilidad del compilador.

- **Evaluación:** 66 valores + 13 combinaciones y 53 configuraciones únicas;
  detecta el rechazo de thresholds: [50, 50]; distingue cambios efectivos, solo
  de voto, de identidad e inertes; JSON idéntico en dos ejecuciones; sin
  hold-out, red, ledger ni escrituras en BD; 44 pruebas PASS y reauditoría 7/7;
  `activationAllowed=false`.
- **Hallazgos:** error de trazabilidad en thresholds: [50, 50] entre registro y
  validador; `analysis_pack_v3` queda `identity_only/inert` y no aporta palanca
  efectiva; los cambios `vote_only` (RSI 7, RSI 21 y `pack_v3_rsi_7`) no se
  tratan como palancas demostradas; las 44 configuraciones elegibles son
  candidatas para investigación, no mejoras confirmadas.
- **Estado consolidado ADR-059.2:** **7 PASS · 0 PARTIAL · 0 FAIL**. El
  verificador mantiene exactamente los siete checks; la ampliación documental se
  limita a `check_5_panel_api` y conserva `dictamen-recibido.md` sin
  alteraciones.
- **Gobernanza:** 0 perfiles promovidos, 0 ACK emitidos; compilador y perfil de
  referencia intactos; ledger y base de datos intactos; protocolo sellado
  intacto; `improvementDemonstrated=false` y `activationAllowed=false`; `main`
  sin modificaciones.
- **Siguiente paso:** conservar la evidencia como diagnóstico v1 y preparar una
  revisión específica del error de trazabilidad, seguida de una validación
  independiente de las 44 palancas que compruebe el cambio declarado, la ausencia
  de efectos colaterales no registrados y la comparabilidad de los cinco
  criterios con la línea base. No se abre otra campaña confirmatoria ni se
  modifica el compilador en este ciclo.

## Dictamen de auditoría de la revisión v2 ADR-059.2 — 2026-12-28

El dictamen recibido sobre `4f253647` (rama `feat/adr-059-2-demo-empirica`,
push no realizado, `main` en `04796120`) se archiva en
[`dictamen-4f253647-adr059-2-2026-12-28`](../engineering/evidence/dictamen-4f253647-adr059-2-2026-12-28/README.md).
Veredicto: **CONSISTENTE** · fase diagnóstica v2 cerrada condicionada a la
evidencia comunicada · **MEJORA EMPÍRICA NO DEMOSTRADA**.

- **Evaluación:** v1 (`926aa9d5`) congelada y reproducida byte a byte; dictamen
  anterior (`56c43af2`) archivado con ampliación documental limitada a
  `check_5_panel_api`; corrección del registro (`4f253647`) con el validador
  estricto como fuente de verdad; registro v2 con 65 valores, 13 combinaciones
  y 52 configuraciones únicas; dos ejecuciones idénticas; los 44 `configHash`
  permanecen idénticos; reauditoría **7 PASS / 0 PARTIAL / 0 FAIL**; sin
  hold-out, ledger ni BD; `activationAllowed=false`.
- **Demostrado según la evidencia comunicada:** el error de trazabilidad de
  `[50, 50]` queda resuelto en el registro versionado; v2 no introduce
  configuraciones inválidas ni errores de trazabilidad; la corrección no altera
  la identidad de las 44 palancas efectivas; v1 permanece inmutable.
- **Todavía no demostrado:** que las 44 palancas produzcan efectos correctos y
  aislados en el compilador; que esos efectos mejoren la veracidad, la
  expectancy o la robustez; que exista aprendizaje progresivo o mejora empírica.
- **Estado consolidado ADR-059.2:** **7 PASS · 0 PARTIAL · 0 FAIL**. El
  verificador mantiene exactamente los siete checks y `dictamen-recibido.md` se
  conserva sin alteraciones.
- **Gobernanza:** 0 perfiles promovidos, 0 ACK emitidos; compilador y perfil de
  referencia intactos; ledger y base de datos sin escrituras; protocolo sellado
  intacto; `improvementDemonstrated=false` y `activationAllowed=false`; `main`
  sin modificaciones.
- **Siguiente paso:** mantener abierta la validación independiente de las 44
  palancas contra su efecto declarado, con línea base, trazabilidad de
  configuración y control de efectos colaterales. Solo después se seleccionarían
  candidatas para un nuevo prerregistro, sin abrir todavía el hold-out ni
  modificar el compilador operativo, los perfiles o el ledger.

## Validación independiente de palancas ADR-059.2 — 2026-12-28

La validación de solo lectura de las 44 palancas efectivas se archiva en
[`adr059-2-lever-validation-v1-2026-12-28`](../engineering/evidence/adr059-2-lever-validation-v1-2026-12-28/README.md)
con el artefacto reproducible [`lever-validation.json`](../engineering/evidence/adr059-2-lever-validation-v1-2026-12-28/lever-validation.json)
(`lever_validation_v1`, `artifactHash`
`d44e4eb39352be4836d732fca31fe6621c9bc48bc44ed36c7b75797af9c6aa79`).

- **Alcance:** contrato de efecto declarado derivado del eje del parámetro
  (`thresholds`, `familyWeights`, `indicatorPeriods` y `packVersion`) contra la
  línea base de la misma ventana, con trazabilidad de configuración y control de
  efectos colaterales. Sin hold-out, sin escrituras en ledger ni BD, sin cambio
  del compilador, los perfiles o la activación.
- **Resultado:** 44 palancas evaluadas sobre 2.889 ventanas de desarrollo por
  palanca (127.116 evaluaciones palanca-ventana): **44 validadas**, 0
  `efecto_no_observado`, 0 `efecto_colateral`, 0 `traceability_error` y cero
  campos colaterales fuera del contrato.
- **Controles:** línea base idéntica contra sí misma en 2.889/2.889 ventanas;
  reproducción exacta de v2 en las 52 configuraciones × 3 ciclos; 8 controles
  negativos no efectivos conservan su clasificación v2; comparabilidad de los
  cinco criterios `DIAGNOSTIC_CRITERIA` con la línea base.
- **Límites:** acredita el efecto causal declarado y aislado sobre el compilador
  experimental en desarrollo; no demuestra mejora de veracidad, expectancy ni
  robustez y no selecciona candidatas para un nuevo prerregistro.
- **Gobernanza:** `readOnly=true`, `usedHoldout=false`, `writesLiveLedger=false`,
  `writesDatabase=false`, `mutatesCompiler=false`,
  `mutatesOperationalProfile=false`; `improvementDemonstrated=false` y
  `activationAllowed=false`; protocolo sellado intacto.
- **Estado consolidado ADR-059.2:** **7 PASS · 0 PARTIAL · 0 FAIL**. El
  verificador mantiene exactamente los siete checks y la ampliación documental se
  limita a `check_5_panel_api`.

## Dictamen de auditoría de la validación de palancas ADR-059.2 — 2026-12-28

El dictamen recibido sobre `c0265ec1` (rama `feat/adr-059-2-demo-empirica`, push
no realizado, `main` en `04796120`) se archiva en
[`dictamen-c0265ec1-adr059-2-2026-12-28`](../engineering/evidence/dictamen-c0265ec1-adr059-2-2026-12-28/README.md).
Veredicto: **VALIDACIÓN DE PALANCAS PASS** según evidencia comunicada ·
`lever_validation_v1` cerrada · **MEJORA EMPÍRICA NO DEMOSTRADA**.

- **Evaluación:** 44/44 palancas evaluadas, 127.116 evaluaciones
  palanca-ventana, 0 efectos no observados, 0 efectos colaterales, 0 errores de
  trazabilidad, línea base 2.889/2.889, criterios comparables 5/5, controles
  negativos conservados 8/8, reproducción determinista PASS y reauditoría
  **7 PASS / 0 PARTIAL / 0 FAIL**.
- **Distinción conservada:** 43 palancas mantienen `effective_lever` en los tres
  ciclos y 44 son efectivas en al menos uno;
  `indicatorPeriods.williamsR=21` (`641e3277`) es `effective_lever` en los
  ciclos 1 y 2 e `indicator_only` en el ciclo 3, pero su voto objetivo cambia en
  todas las ventanas y su veredicto de validación es `validada`. La
  clasificación de la puerta y la observación del efecto son dimensiones
  separadas; `indicator_only` no equivale a «sin efecto».
- **Estado de la investigación:** diagnóstico del compilador CERRADO;
  validación independiente de palancas CERRADO; demostración de mejora empírica
  NO DEMOSTRADA; hold-out y promoción NO ABIERTOS.
- **Gobernanza:** 0 perfiles promovidos, 0 ACK emitidos; compilador y perfil
  operativo intactos; ledger y base de datos sin escrituras; protocolo sellado
  intacto; `improvementDemonstrated=false` y `activationAllowed=false`; `main`
  sin modificaciones.
- **Siguiente paso:** diseño experimental previo a cualquier nueva campaña:
  seleccionar y agrupar palancas, evitar comparaciones redundantes y
  prerregistrar hipótesis con criterios de éxito y rechazo inequívocos.

## Diseño experimental v1 de palancas ADR-059.2 — 2026-12-28

La propuesta de solo lectura de selección, agrupación y borradores de hipótesis
se archiva en
[`adr059-2-lever-design-v1-2026-12-28`](../engineering/evidence/adr059-2-lever-design-v1-2026-12-28/README.md)
con el artefacto reproducible [`lever-design.json`](../engineering/evidence/adr059-2-lever-design-v1-2026-12-28/lever-design.json)
(`lever_design_v1`, `artifactHash`
`162efd095553b51a01039b8ede8783496e96c6b6d3f57520e50be9fe1c2524ec`).

- **Alcance:** recomputa la firma de ventanas con cambio de decisión de las 44
  palancas validadas sobre las 2.889 ventanas de desarrollo (963 por ciclo × 3
  ciclos; 127.116 evaluaciones palanca-ventana), reproduce los `decisionChanged`
  de la validación, agrupa por eje/parámetro estructural y por equivalencia de
  comportamiento, clasifica los 946 pares y selecciona representantes
  deterministas. Sin hold-out, sin red ni escrituras.
- **Resultado:** 13 grupos estructurales, 28 clases de equivalencia (16 palancas
  equivalentes excluidas), 946 pares con 22 `equivalent`, 74 `containment`, 71
  `high_overlap`, 732 `partial_overlap` y 47 `disjoint` (167 pares redundantes,
  55 entre representantes), 6 unidades de contraste (una de 23 representantes y
  5 representantes independientes) y 28 borradores `H-DESIGN-01` a
  `H-DESIGN-28` con `status=draft` y `sealed=false`.
- **Criterios:** éxito `S1`–`S5`, rechazo `R1`–`R2`, inconclusión `I1`–`I2`,
  veracidad técnica separada de expectancy y `adjustedAlpha=0.001786` para 28
  hipótesis declaradas con las constantes vigentes (`MIN_CLOSED_OPERABLE=20`,
  `ALPHA=0.05`, tolerancias `0.05`, embargo y ventana de 20 velas).
- **Límites:** es una propuesta de diseño, no un prerregistro sellado ni una
  nueva campaña; no demuestra mejora de veracidad, expectancy ni robustez; la
  agrupación de 23 representantes en una unidad por contención de `thresholds`
  queda explícita para decisión humana antes de sellar.
- **Gobernanza:** `readOnly=true`, `usedHoldout=false`, `writesLiveLedger=false`,
  `writesDatabase=false`, `mutatesCompiler=false`,
  `mutatesOperationalProfile=false`; `improvementDemonstrated=false`,
  `activationAllowed=false`, `profilesPromoted=0`, `ackEmitted=0`; protocolo
  sellado intacto.
- **Estado consolidado ADR-059.2:** **7 PASS · 0 PARTIAL · 0 FAIL**. El
  verificador mantiene exactamente los siete checks y la ampliación documental se
  limita a `check_5_panel_api`.

## Dictamen de auditoría sobre el diseño experimental de palancas ADR-059.2 — 2026-12-28

El dictamen recibido sobre el commit `dea637aa` se archiva en
[`dictamen-dea637aa-adr059-2-2026-12-28`](../engineering/evidence/dictamen-dea637aa-adr059-2-2026-12-28/README.md)
con veredicto **DISEÑO EXPERIMENTAL PASS** según evidencia comunicada y
**MEJORA EMPÍRICA NO DEMOSTRADA**.

- **Evaluación:** 44 palancas recompiladas, 2.889 ventanas de desarrollo,
  reproducción exacta de `decisionChanged`, 13 grupos estructurales, 28 clases
  de equivalencia, 946 pares analizados, 167 redundantes, 28 borradores, 0
  hipótesis selladas, reproducción determinista PASS y reauditoría **7 PASS / 0
  PARTIAL / 0 FAIL**.
- **Observaciones conservadas:** `unit_01` y contención de `thresholds` (961 de
  2.889 ventanas; 313/328/320 por ciclo), corrección de Bonferroni
  `adjustedAlpha=0.001786` vinculada al conjunto definitivo y separación
  `technical_veracity` / `reference_expectancy`.
- **Estado de gobernanza:** diseño de experimentos CERRADO; prerregistro NO
  SELLADO; hold-out NO ABIERTO; mejora empírica NO DEMOSTRADA; `usedHoldout=false`,
  `holdoutBarsLoaded=0`, 0 escrituras en ledger/BD, sin cambios de compilador ni
  perfil operativo, `activationAllowed=false`, `main` intacto y sin push.
- **Siguiente paso:** revisión de diseño con controles de independencia
  estadística, identificabilidad y potencia/cobertura antes de sellar hipótesis.

## Revisión de diseño v1 de palancas ADR-059.2 — 2026-12-28

La revisión de solo lectura se archiva en
[`adr059-2-lever-design-review-v1-2026-12-28`](../engineering/evidence/adr059-2-lever-design-review-v1-2026-12-28/README.md)
con el artefacto [`lever-design-review.json`](../engineering/evidence/adr059-2-lever-design-review-v1-2026-12-28/lever-design-review.json)
(`lever_design_review_v1`, `artifactHash`
`f0c0c226b36bef95f8b24e12cf6bae2485569581dbce435c241cf3232adad5a0`).

- **Recompilación:** 28 representantes, 2.889 ventanas, 80.892 evaluaciones
  representante-ventana; las 28 firmas reproducen `lever-design.json`
  (`162efd095553b51a01039b8ede8783496e96c6b6d3f57520e50be9fe1c2524ec`).
- **Independencia estadística:** 378 pares, 55 redundantes; 1 clúster
  correlacionado de 23 representantes y 5 independientes: 6 observaciones
  independientes efectivas.
- **Identificabilidad:** `thresholds` (`49ac785f`, `H-DESIGN-28`) como eje
  propio `unit_thresholds` (961 ventanas, 127 episodios); de los otros 27
  representantes, 3 identificables (`H-DESIGN-24`, `H-DESIGN-25`, `H-DESIGN-27`),
  5 diluidos y 19 no identificables.
- **Potencia y cobertura:** 3 evaluables, 6 en riesgo y 19 no evaluables; `S4`
  exige 10 episodios por pliegue.
- **Multiplicidad:** se conserva `0.001786` para 28 borradores; familia
  definitiva propuesta de 4 contrastes (`unit_thresholds` más los 3
  identificables) → `proposedAdjustedAlpha=0.0125`, que debe recalcularse antes
  del sellado.
- **Límites y gobernanza:** `sealedHypotheses=0`, `hypothesesSealed=0`,
  `sealed=false`, `hypothesesAuthorizedForPreregistration=[]`;
  `recommendedForHumanReview` contiene `H-DESIGN-24`, `H-DESIGN-25` y
  `H-DESIGN-28`; `readOnly=true`, `usedHoldout=false`, `holdoutBarsLoaded=0`,
  `writesLiveLedger=false`, `writesDatabase=false`, `mutatesCompiler=false`,
  `mutatesOperationalProfile=false`, `improvementDemonstrated=false`,
  `activationAllowed=false`; protocolo sellado intacto.
- **Estado consolidado ADR-059.2:** **7 PASS · 0 PARTIAL · 0 FAIL**. El
  verificador mantiene exactamente los siete checks y la ampliación documental se
  limita a `check_5_panel_api`.

## Dictamen de auditoría sobre la revisión de diseño v1 de palancas ADR-059.2 — 2026-12-28

El dictamen recibido sobre el commit `d34bfbe7` se archiva en
[`dictamen-d34bfbe7-adr059-2-2026-12-28`](../engineering/evidence/dictamen-d34bfbe7-adr059-2-2026-12-28/README.md)
con veredicto **REVISIÓN DE DISEÑO: PASS** según evidencia comunicada y
**PRERREGISTRO NO AUTORIZADO**.

- **Evaluación:** reproducción de firmas 28/28, 80.892 evaluaciones
  representante-ventana, 6 observaciones independientes efectivas como limitación
  identificada, 3 identificables, 5 diluidos, 19 no identificables, 3 evaluables
  según potencia/cobertura y reauditoría **7/7 PASS**.
- **Candidatos a revisión humana:** `H-DESIGN-24` (`48945b0b`), `H-DESIGN-25`
  (`ab6588a5`) y `H-DESIGN-28` (`49ac785f`, `unit_thresholds`; eje propio con 961
  de 2.889 ventanas y 127 episodios). La selección no equivale a autorización
  para prerregistrar ni a confirmación de eficacia.
- **Multiplicidad:** se conserva `0.001786` en el artefacto histórico; la
  familia de 4 contrastes definitivos plantea `proposedAdjustedAlpha=0.0125`
  (0,05 / 4), que debe recalcularse antes de sellar y no aplicarse
  retroactivamente a resultados observados.
- **Condiciones antes del prerregistro:** justificación de los cuatro contrastes
  definitivos como identificables y no redundantes; resolución de la limitación
  de potencia (`S4` exige 10 episodios por pliegue); criterios de aceptación y
  rechazo definidos previamente para cada contraste; congelación de
  configuraciones, corpus de desarrollo, código y hashes; autorización humana
  explícita antes del sellado. Seis unidades independientes efectivas no
  equivalen a seis réplicas suficientes: la potencia se justifica con la unidad
  experimental real, no con las 80.892 evaluaciones.
- **Estado de gobernanza:** revisión de diseño v1 CERRADA con PASS; 0 hipótesis
  autorizadas o selladas; hold-out CERRADO; mejora empírica NO DEMOSTRADA;
  `improvementDemonstrated=false`, `activationAllowed=false`; sin cambios en
  compilador, perfil operativo, ledger ni base de datos; `main` intacto y sin
  push.
- **Siguiente paso:** no iniciar todavía una campaña experimental; decisión
  humana documentada sobre los contrastes definitivos y la suficiencia de
  potencia.
- **Estado consolidado ADR-059.2:** **7 PASS · 0 PARTIAL · 0 FAIL**. El
  verificador mantiene exactamente los siete checks y la ampliación documental se
  limita a `check_5_panel_api`.

## Hito de gobernanza del diseño experimental ADR-059.2 — 2026-12-28

La evidencia read-only de potencia real por pliegue y el documento de decisión
humana se archivan en
[`adr059-2-lever-design-governance-2026-12-28`](../engineering/evidence/adr059-2-lever-design-governance-2026-12-28/README.md)
con el artefacto [`lever-design-power.json`](../engineering/evidence/adr059-2-lever-design-governance-2026-12-28/lever-design-power.json)
(`lever_design_power_v1`, `artifactHash`
`3f44e64474d3885be628c939bc0b2c1bc4eccac7157885ba194f94b3f2bb1b1d`) y la
decisión [`decision-record.md`](../engineering/evidence/adr059-2-lever-design-governance-2026-12-28/decision-record.md),
en estado **DECISIÓN HUMANA REGISTRADA — OPCIÓN C (NO PRERREGISTRAR AHORA)**.
El dictamen de auditoría recibido, con veredicto **POTENCIA Y GOBERNANZA: PASS
TÉCNICO · PRERREGISTRO BLOQUEADO**, se archiva en
[`dictamen-potencia-gobernanza-adr059-2-2026-12-28`](../engineering/evidence/dictamen-potencia-gobernanza-adr059-2-2026-12-28/README.md).

- **Potencia real por pliegue:** frente a la estimación `episodios // 3` de la
  revisión v1, el reparto en las 9 celdas ciclo-pliegue congeladas y la purga
  por horizonte de 20 velas dan mínimos reales de 1 episodio por pliegue para
  `H-DESIGN-24` y `H-DESIGN-25`, 0 para `H-DESIGN-27` y 6 para `H-DESIGN-28`
  (`MIN_FOLD_CLOSED=10`). Cobertura real: 0 `evaluable` · 3 `at_risk` · 1
  `not_evaluable`, frente a 3 `evaluable` de la revisión v1. La limitación de
  potencia no queda resuelta.
- **No redundancia:** 6 pares de finalistas comparados, 0 redundantes con
  umbral 0,5; el par `H-DESIGN-24`/`H-DESIGN-25` comparte el eje
  `indicatorPeriods.cmo` con solapamiento residual 0,8125 y Jaccard 0,423913
  (firma completa 0,626374 y 0,301587). La decisión humana debe justificar
  mantener ambos contrastes del eje `cmo` o retirar uno.
- **Multiplicidad propuesta:** familia de 3 (`H-DESIGN-24`, `H-DESIGN-25`,
  `H-DESIGN-28`) → `0.016667`; familia de 4 (con `H-DESIGN-27`) → `0.0125`. Se
  conserva `0.001786` histórico y no se aplica retroactivamente.
- **Decisión humana registrada:** **Opción C — no prerregistrar ahora**
  (responsable `jvelasca`, 2026-12-28). El diseño actual se cierra como
  resultado negativo de diseño sin nueva campaña; las opciones A (familia de 3)
  y B (familia de 4, condicionada a acreditar `S4` para `H-DESIGN-27`) no fueron
  seleccionadas. No se sella familia, no se relaja `MIN_FOLD_CLOSED=10`, no se
  usa el hold-out para corregir retrospectivamente el diseño y no se fija ni
  aplica un alpha nuevo (se conserva `0.001786` histórico). El dictamen completo
  el hito técnico, pero la puerta de autorización experimental no queda
  superada y el prerregistro permanece bloqueado.
- **Gobernanza:** 0 hipótesis autorizadas o selladas; prerregistro NO
  AUTORIZADO y NO SELLADO; hold-out CERRADO; mejora empírica NO DEMOSTRADA;
  `improvementDemonstrated=false`, `activationAllowed=false`; sin cambios en
  compilador, perfil operativo, ledger ni base de datos; `main` intacto en
  `04796120`; sin push.
- **Estado consolidado ADR-059.2:** **7 PASS · 0 PARTIAL · 0 FAIL**. El
  verificador mantiene exactamente los siete checks y `check_5_panel_api` sin
  cambios.
