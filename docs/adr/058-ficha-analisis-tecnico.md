# ADR-058 — Ficha de análisis técnico

- **Estado:** Accepted — contrato v2 de medición (2026-12-23). La implementación de este ADR no enciende AUTO, PAPER ni LIVE.
- **Fecha:** 2026-12-23
- **Motor vigente para publicaciones nuevas:** `analysis_engine_v2`
- **Depende de:** [ADR-022](./022-estudio-daily-opinion-motor.md) (Dictamen ≠ Estrategia) · [ADR-031](./031-operational-model-tesis-plan-permiso.md) (tesis ≠ plan ≠ permiso) · [RFC-007](../rfc/007-ai-governance.md) (el LLM no decide ni envía órdenes) · [PROJECT_PREMISES §6.4 y §7](../PROJECT_PREMISES.md)
- **No sustituye:** Dictamen diario, plan operativo, Finalistas Lab ni DÍA-D.
- **Aprendizaje:** el programa de autoaprendizaje gobernado está en [ADR-059](./059-autoaprendizaje-gobernado-ficha.md). Este ADR permanece el contrato de medición.

## Contexto

El análisis diario ya proyecta tendencia, seguimiento Lab y niveles del plan operativo. No publica una ficha técnica con dirección única, umbral de invalidación, objetivos y un estado posterior verificable. La tasa de acierto de esa ficha mide veracidad técnica. La rentabilidad depende del money management y se mide aparte (expectancy, R, DÍA-D).

`analysis_engine_v1` publicó el primer contrato. v2 cierra ambigüedades de la misma vela, exige que el umbral se respete de verdad y separa fichas no concluyentes de la tasa de acierto. Las fichas v1 ya publicadas no se reescriben; su seguimiento conserva las reglas v1. Un reanálisis crea una ficha v2.

## Decisión

1. **Artefacto nuevo.** `InstrumentTechnicalAnalysis` es la ficha de análisis por instrumento y timeframe. El Dictamen sigue diciendo qué hacer con la cartera de esa cuenta. El plan operativo sigue mandando entrada, stop y T1/T2. Una ficha no es una orden. Ranking no es BUY.
2. **Motor determinista.** Dirección, porcentajes, umbral, objetivos y estado salen de barras e indicadores versionados. El LLM, si hay proveedor, solo narra o clasifica noticias. No fija umbral, objetivo ni estado. Ollama no es requisito del cálculo.
3. **Dos lecturas.** `mediasMovilesPct` y `indicadoresTecnicosPct` miden evidencia por familia, no votos independientes inflados. En cada bloque, una familia vota alcista, bajista o neutra por mayoría de sus miembros medidos; el empate es neutro. El porcentaje es familias alcistas / familias medidas. Un indicador sin dato se declara y no vota. No se rellena con cero ni con neutral para inflar el denominador. Los votos de cada indicador siguen visibles.
4. **Dirección.** Alcista si ambos porcentajes son ≥ 60. Bajista si ambos son ≤ 40. En cualquier otro caso medido, **NEUTRO**. Si falta un bloque entero, la ficha declara el hueco y no inventa dirección.
5. **Horizonte.** Publicación por defecto en diario (`1d`). Semanal (`1wk`) se admite bajo demanda. Intradía queda fuera de este contrato, salvo las barras `1h` usadas solo para ordenar toques dentro de una vela diaria ambigua.
6. **Ventana.** `N = 20` velas cerradas posteriores a la vela de publicación. La vela de publicación no cuenta. X, Y y Z del requerimiento son esa misma N hasta que una versión posterior del motor demuestre otro valor. La evaluación termina al cerrar la vela 20.
7. **Precio de referencia.** Cierre de la vela en la que se publica la ficha. Solo velas cerradas. Sin look-ahead.
8. **Invalidación según dirección.** Dos cierres consecutivos más allá del umbral, en contra de la tesis. Alcista: cierres por debajo. Bajista: cierres por encima. Una sola perforación que recupera no invalida. «Por encima» no aplica a ambos sentidos.
9. **Objetivo.** Toque: en alcista el máximo alcanza el objetivo 1; en bajista el mínimo lo alcanza. El objetivo 2, si existe, se registra aparte; el estado lo marca el objetivo 1. Como T1 es el pivot más cercano, T2 no puede tocarse antes. Se publica la relación objetivo/riesgo. Si esa relación es menor que 0,5 R, la ficha declara **objetivo cercano**: el acierto técnico no se presenta como operativa ganadora.
10. **Misma vela.** Si en una vela el rango toca el objetivo 1 y también el umbral, el orden no está en el OHLC diario. Si hay barras `1h` completas de esa sesión, se recorre el orden. Si el objetivo se toca en una hora anterior a la perforación del umbral, cuenta el objetivo. Si la perforación ocurre antes, esa vela cuenta como cierre adverso a efectos de invalidación, sin inventar el toque. Si la misma hora toca ambos, o no hay `1h` suficiente, el estado es **INCONCLUSIVE**. No entra en la tasa de acierto. La expectancy de referencia usa el supuesto adverso (`-1R`) y se informa aparte.
11. **Estados.**
    - **EN CURSO:** hay dirección, umbral y objetivo, y aún no hay desenlace terminal ni 20 velas cerradas. Un hueco de sesión también deja la ficha en curso o declara el hueco; no se cierra como umbral conservado.
    - **OBJETIVO ALCANZADO:** el objetivo 1 se tocó dentro de la ventana antes de la invalidación.
    - **UMBRAL CONSERVADO:** al cerrar la vela 20 no se tocó el objetivo 1, no hubo dos cierres de invalidación y ningún cierre de la ventana quedó más allá del umbral.
    - **UMBRAL PERFORADO:** la ventana cerró sin objetivo 1 y sin dos cierres de invalidación, pero al menos un cierre quedó más allá del umbral. No es tesis intacta.
    - **INVALIDADO:** dos cierres consecutivos más allá del umbral, antes del objetivo 1.
    - **INCONCLUSIVE:** misma vela con objetivo y umbral, sin orden demostrable.
    - **NEUTRO:** al publicar no hay dirección única.
    - **SIN UMBRAL DE INVALIDACIÓN:** hay dirección y no hay un nivel cuya ruptura declare falsa la tesis. Sin umbral no se publica un objetivo operable.
    - **SIN OBJETIVO:** hay dirección y umbral, y no hay un objetivo de precio por un método declarado.
    Prioridad al publicar: Neutro, luego Sin umbral, luego Sin objetivo. Esos tres nacen cerrados.
12. **Huecos.** Si faltan sesiones de mercado dentro de la ventana, la ausencia de datos no equivale a conservación del umbral. El seguimiento usa el calendario de mercado (sesión laborable; festivo del manifiesto si está disponible).
13. **Niveles.** Umbral alcista: el más alto entre el mínimo estructural reciente y SuperTrend/PSAR, siempre por debajo del cierre. Umbral bajista: el más bajo entre el máximo estructural y SuperTrend/PSAR, siempre por encima. Objetivo: el nivel de pivot más cercano más allá del cierre, entre Standard, Camarilla, Woodie y Fibonacci, calculados con la vela anterior cerrada. Se declara método y familia. Si el nivel no queda al lado correcto del precio, no se usa. Los pivots no votan dirección.
14. **Inmutabilidad e identidad.** La publicación no se reescribe. El seguimiento solo actualiza estado y evidencia del desenlace, usando el umbral y los objetivos originales. Un reanálisis crea una ficha nueva. Cada publicación guarda `engineVersion`, umbrales, identidad del pack de indicadores y una huella de las barras usadas.
15. **Ejecución.** El producto sigue long-only por defecto. Una ficha bajista es análisis («no comprar / vigilar salida») y su estado se mide igual. No abre cortos.
16. **Métricas.** El porcentaje de éxito usa solo fichas con dirección, umbral y objetivo que cerraron en OBJETIVO ALCANZADO, UMBRAL CONSERVADO o INVALIDADO. Acierto = OBJETIVO ALCANZADO. UMBRAL CONSERVADO se informa aparte. INVALIDADO es fallo. INCONCLUSIVE, UMBRAL PERFORADO, Neutro, sin objetivo y sin umbral no entran en ese porcentaje. Siempre se muestra N. La expectancy de referencia (1R hasta el umbral, salida en objetivo 1, invalidación, supuesto adverso o fin de ventana) se informa aparte y no se presenta como rentabilidad de cartera.
17. **Noticias.** Bloque separado. No modifica los porcentajes técnicos. Se congela en la publicación. Solo entran titulares con fecha de disponibilidad igual o anterior al as-of de la ficha. Una noticia posterior no se asocia a una ficha ya publicada. Si hay proveedor LLM, la clasificación pasa por `AIGovernanceProxy`. Si no, se usa la heurística de titular y se declara el método. Sin canal, el hueco se declara.
18. **Mejora (bucle B).** Cada ficha cerrada puede alimentar una simulación. Se generan candidatos. Una variante solo queda `awaiting_ack` si hay muestra mínima, la veracidad fuera de muestra no empeora, la expectancy de referencia no empeora, el walk-forward en al menos dos tramos no empeora, y la robustez no depende de un único valor. Un solo instrumento no puede promover el perfil global. La integración exige ACK humano. El veto restaura la versión anterior. Nada de esto cambia la política AUTO ni envía órdenes. `activationAllowed` permanece false.
19. **Pack.** Familias del bloque de medias: SMA 7/20/50/100, EMA 7/20/50/100, DEMA 21 y TEMA 21. Familias del bloque de indicadores: momentum (RSI 14, Stochastic 14/3/5, Williams %R 14, CMO 20), tendencia (MACD 12/26/9, TRIX 15/9, Directional Movement, Vortex 21, Aroon 14), tendencia dinámica (SuperTrend 10/3, PSAR 0.02/0.2), volatilidad y estructura (Elder Ray 13, Repulse 5/40/3), ciclos (Coppock, ROCnROLL). ZigZag 10 % confirma estructura y no vota: repinta el tramo abierto. Precio/media se muestra; el voto de la media ya es precio frente a esa media, y no se cuenta dos veces.

## Consecuencias

- La UI puede mostrar Dictamen y ficha aunque discrepen. Cada una cita su fuente.
- Una ficha sin barras suficientes declara el hueco. No fabrica porcentajes.
- El bucle de mejora versiona el motor de análisis. No es autoaprendizaje silencioso.
- El programa de aprendizaje, diagnóstico y promoción gobernada se abre en [ADR-059](./059-autoaprendizaje-gobernado-ficha.md). No cambia este contrato de medición.
- Una tasa alta de OBJETIVO ALCANZADO no autoriza a operar ni demuestra rentabilidad.
