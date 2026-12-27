# Puerta separada ADR-059.2 — hipótesis y optimización — 2026-12-24

**Estado:** **ABIERTA CONDICIONADA — autorización de implementación 2026-12-26**.
Este documento fija los criterios verificables de entrada y de promoción del
cierre funcional de ADR-059.2. No modifica el contrato de medición ADR-058,
`analysis_engine_v2`, `analysis_pack_v2`, `analysis_pack_v3`, los umbrales
60/40, T1/T2, ni los modos de ejecución. `activationAllowed` permanece
`false`; AUTO, PAPER y LIVE siguen apagados.

## Decisión de muestra (autorización expresa 2026-12-26)

La investigación y la evaluación de ADR-059.2 admiten dos fuentes de muestra
**separadas y no mezclables**:

1. **Ledger vivo** (`corpusKind=live`): fichas reales publicadas y su
   diagnóstico 059.1. Es la única fuente de verdad de producción.
2. **Corpus de replay histórico versionado** (`corpusKind=replay`): barras
   cerradas, calendario de sesiones y contratos congelados, almacenados en
   tablas propias de investigación, con commit, hash de barras, hash de
   calendario, parámetros de construcción y hash del artefacto.

El corpus replay se admite como muestra de investigación, simulación y
evaluación porque el corte vivo puede tener `closedOperable=0` durante meses.
No autoriza promoción por sí mismo: toda promoción exige además ACK humano
sobre un experimento validado. Los recuentos `live` y `replay` se publican
siempre por separado y no se suman en un mismo indicador. Ninguna fila de
replay se escribe en `instrument_technical_analyses` ni en
`analysis_outcome_feed`.

## Condiciones necesarias (todas verificables)

1. **Medición congelada.** Goldens v2, `card_v1`, `outcome_v1`, ventana de 20
   velas, calendario, umbrales base 60/40 y los nueve estados conservan su
   salida. Cualquier cambio exige plan y autorización propios.
2. **Alimentación completa.** Toda ficha publicada, en cualquier estado, tiene
   fila en `analysis_outcome_feed`; toda transición de seguimiento actualiza el
   ledger; el reconciliador deja `missingFeedRows=0`.
3. **Muestra suficiente y trazable.** El experimento declara su corpus
   (`live` o `replay`), rango temporal, activos, N bruto, episodios no
   solapados, cobertura por estado y mínimo de 20 fichas cerradas operables por
   tramo evaluable, con al menos 2 activos con muestra suficiente.
4. **Diagnóstico reproducible.** `diagnose_feed` con `diagnosisAsOf` explícito,
   sin información posterior al corte ni filtrado por `updated_at`/`fedAt`.
5. **Pre-registro.** Hipótesis, parámetros candidatos, métricas primarias y
   criterio de falsación se sellan (hash) antes de mirar el tramo de evaluación.
   Todos los intentos, incluidos los rechazados, se conservan.
6. **Separación temporal.** El hold-out se sella antes de investigar; solo se
   abre una vez por experimento pre-registrado y la API de acceso registra cada
   apertura. Un segundo acceso a la misma familia de hipótesis exige
   autorización expresa nueva. Walk-forward con purga y embargo de una ventana
   completa (20 velas).
7. **Puertas conjuntas de desarrollo y hold-out.** Se exigen muestras mínimas,
   mejora en veracidad técnica y en expectancy de referencia, ausencia de
   degradación material de cobertura/no concluyentes, robustez entre activos y
   pliegues, y control de comparaciones múltiples sobre el número de candidatos
   de la familia. Mejorar una sola métrica no promociona.
8. **Autorización humana.** Solo un experimento en estado validado puede
   recibir ACK. El ACK crea una versión inmutable con motor, pack, parámetros
   completos, hash, hipótesis, experimento y snapshot de evaluación. El veto y
   el rollback multinivel conservan el historial.

## Prohibido

- Cambiar umbrales 60/40, T1/T2, pesos o pack v2 vigentes sin experimento y
  ACK.
- Promocionar un perfil sin ACK humano o encender AUTO/PAPER/LIVE.
- Mezclar recuentos `live` y `replay`, o reescribir publicaciones o expedientes
  históricos.
- Interpretar tests verdes de medición o replay como autorización de operación.
- Rehabilitar estudios `REFUTED` sin nueva evidencia.

## Estado actual — cierre funcional 2026-12-26

- Implementación del cierre funcional 059.2 completada en rama de trabajo
  `feat/adr-059-2-cierre-funcional`, partiendo de `v2.88.255-beta`
  (`8b64d15545b49f8921bf4e0b39a3b17c918d884e`).
- Se implementaron y probaron: ingesta continua idempotente con reconciliador;
  corpus replay aislado del ledger vivo; hold-out sellado con acceso único
  auditado; motor determinista de hipótesis y registro versionado de
  parámetros; compilador experimental con equivalencia exacta a goldens v2;
  walk-forward con purga y embargo; puertas de muestra, veracidad, expectancy,
  no abstención, robustez y comparaciones múltiples; ACK endurecido ligado a
  experimento validado con snapshot y versión inmutable; rollback y veto;
  endpoints de aprendizaje; panel de aprendizaje y horizonte de 20 velas en la
  ficha; `fundamental_pit_v1` separado con guard, procedencia y huecos.
- El ledger vivo conserva su muestra histórica (`closedOperable=0` en el último
  corte registrado). El ciclo de investigación usa el corpus replay separado.
- **Primer ciclo real sobre replay** (evidencia:
  [README](evidence/adr059-2-cierre-funcional-2026-12-26/README.md) y
  [dictamen](evidence/adr059-2-cierre-funcional-2026-12-26/dictamen-adr059-2-2026-12-26.md)):
  - Corpus `replay:5967321fb96dc137` con 3 activos y 300 sesiones cerradas
    congeladas, corte `2026-12-24`; `corpusArtifactHash`
    `4736d86c8e0a2e2cb3b9a6acf1c3a06c9c8eb5c16990e919ed5491c012e02a50`.
  - Diagnóstico 059.1 replay: N bruto 483, cerradas operables 284, 24
    episodios no solapados; hash
    `0fda01e9a7c500275d5e6b7404fb20e53ffaab73323891991e93a2eb21571beb`.
  - 2 hipótesis pre-registradas de la familia `thresholds`; ambas **REFUTADA**
    en desarrollo por abstención artificial, falta de mejora conjunta,
    no robustez y comparaciones múltiples. El hold-out no se abrió (ninguna
    puerta de desarrollo superada), por lo que no hay acceso repetido.
  - Dictamen global `CIERRE_FUNCIONAL_SIN_MEJORA_EMPIRICA_DEMOSTRADA`,
    `artifactHash` reproducible
    `759a1461e0569c7919ed303c11ae12b0a704dfd5b101ff1568770e7274255915`.
- **Cierre funcional del mecanismo:** PASS (código, pruebas y ciclo
  reproducible). **Mejora empírica demostrada:** NO DEMOSTRADA en este ciclo;
  no se rebaja la puerta ni se promociona ningún perfil.
- Certificación ejecutada: analytics completo 1682 pruebas en verde;
  certificación específica ADR-059.2 (analytics, aplicación, API y Alembic)
  111 pruebas en verde; frontend `technical-analysis-card.test.tsx` 7 pruebas
  en verde y `typecheck` sin errores.
- `activationAllowed=false`; AUTO/PAPER/LIVE apagados; `main` sin tocar;
  publicaciones y expedientes históricos intactos.
