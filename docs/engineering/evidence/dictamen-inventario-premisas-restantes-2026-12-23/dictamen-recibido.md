# Dictamen recibido — valoración del inventario de premisas restantes — 2026-12-23

Texto recibido para contraste. Se conserva sin reescribir.

Mi valoración es que las premisas originales están parcialmente satisfechas, pero todavía no se puede afirmar que la APP haya completado el objetivo funcional de aprendizaje adaptativo.

Hay que separar tres cosas que en el inventario aparecen relacionadas, pero que tienen criterios de aceptación distintos:
1. Que ADR-058 mida correctamente los resultados de sus análisis.
2. Que ADR-059 aprenda de esos resultados y demuestre que sus mejoras generalizan.
3. Que la operación viva permita alimentar ese aprendizaje de forma continua y controlada.
La primera está cerrada. La segunda está en desarrollo. La tercera todavía no está habilitada.
1. Matriz de cumplimiento de las premisas originales
Medición ADR-058 cerrada
 Aprendizaje y operación pendientes

Premisa original	Estado	Valoración
Estados de análisis definidos	Cumplida, con huecos residuales	El contrato principal está definido.
Dirección única, umbral y objetivos	Cumplida	La ficha prioriza una dirección y niveles verificables.
IA separada del trading automático	Cumplida	La ficha no envía órdenes.
Autoaprendizaje permanente	Parcial	Hay alimentación y diagnóstico, pero no aprendizaje adaptativo completo.
Optimización después de cada análisis	No cumplida literalmente	El diseño actual no optimiza automáticamente después de cada análisis.
Simulación de propuestas de mejora	Parcial	Existe el camino gobernado, pero falta completar selección y optimización.
Validación de mejoras	Parcial	Hay ACK y bucle B, pero falta demostrar generalización.
Adaptación a cada activo	Parcial	Hay diagnóstico por activo; no hay selección y optimización demostradas por activo.
Supervisión del usuario	Cumplida en el modelo de gobernanza	El ACK humano sigue siendo obligatorio.
Mejorar la tasa de acierto con el tiempo	No demostrado	Hay medición, pero no evidencia longitudinal de mejora.
Pack de indicadores técnicos	Parcialmente cumplida	El motor calcula el pack; quedan cuestiones de cobertura y validación documental.
Medias móviles y valoraciones agregadas	Cumplida según la evidencia comunicada	Se calculan las familias y sus porcentajes.
Cuatro metodologías de pivots	Cumplida en cálculo, parcial en contrato temporal	Faltan aspectos de disponibilidad y trazabilidad.
Analizador fundamental con IA	No cumplida	Existe un canal de titulares, no un analizador fundamental completo.
La conclusión es importante: no estamos ante una APP que ya aprende y mejora por sí misma; estamos ante una APP que ya mide, registra y diagnostica, y que está construyendo el mecanismo gobernado para aprender.
2. Estados de análisis: contraste con las definiciones originales
Esta es mi valoración de cada estado.
Estado	Definición funcional que debe prevalecer	Resultado
EN CURSO	La ventana de evaluación posterior a la publicación sigue abierta. No es un desenlace negativo.	Cumplido
OBJETIVO ALCANZADO	Se alcanza T1 dentro de las 20 velas posteriores. Cierra la ficha.	Cumplido
UMBRAL CONSERVADO	Se completan 20 cierres válidos del lado correcto del umbral de invalidación.	Cumplido
NEUTRO	No existe una dirección suficientemente consistente para publicar una conclusión direccional.	Cumplido
SIN OBJETIVO	No se puede determinar un objetivo contractual válido.	Cumplido
SIN UMBRAL DE INVALIDACIÓN	No se puede determinar un nivel válido de invalidación.	Cumplido
INVALIDADO	Dos cierres consecutivos en el sentido adverso, atravesando el umbral contractual, dentro de la ventana.	Cumplido
UMBRAL PERFORADO	Perforación aislada que no alcanza la condición contractual de invalidación.	Cumplido
INCONCLUSIVE	La secuencia de precios no permite establecer qué condición ocurrió primero.	Cumplido
Hay una distinción que no conviene perder: UMBRAL PERFORADO no es equivalente a INVALIDADO, y INCONCLUSIVE no es un resultado favorable ni desfavorable.

Huecos residuales de medición:
- Resolución intravela mediante el camino de 1h cuando el orden de los acontecimientos es relevante.
- Tratamiento de festivos BME.
- Publicación de todos los estados en OpenAPI.
- Explicaciones comprensibles de los estados en la interfaz.
- Tratamiento separado del resultado económico de −1R de los casos INCONCLUSIVE.
Estos huecos no invalidan el cierre de ADR-058, pero sí impiden afirmar que todos los aspectos de presentación y medición estén terminados.
3. Autoaprendizaje: la premisa más importante que falta
La premisa original era ambiciosa:
Después de cada análisis, todos los resultados alimentan un motor de simulación, que propone mejoras, las valida y las integra bajo supervisión del usuario.

La arquitectura actual ha avanzado, pero no ha completado ese ciclo.
Situación actual del ciclo de aprendizaje
1. Captura de resultados
   
   ADR-059.1: ledger idempotente, identidad de ficha, activo y versión del análisis.
   Funcionalmente verificado
2. Diagnóstico
   
   diagnosis_v1: resultados por activo, horizonte, dirección, régimen y familia; N bruto y episodios independientes.
   Funcionalmente verificado
3. Formulación de hipótesis
   
   ADR-059.2: todavía sin abrir.
   Pendiente
4. Selección y optimización
   
   Selección de indicadores, periodos, pesos y combinaciones.
   Pendiente
5. Validación fuera de muestra
   
   Demostrar mejora generalizable y no sobreajuste histórico.
   Pendiente
6. Promoción
   
   Bucle B, ACK humano e identidad inmutable de la configuración aprobada.
   Parcial

Hay dos problemas especialmente importantes:

A. El ledger está vacío.

La migración 085 ya está aplicada, pero todavía no hay desenlaces persistidos. ADR-059.1 está funcionalmente verificado, pero no hay todavía una población viva de resultados alimentando el diagnóstico.

B. No se ha demostrado mejora longitudinal.

Para afirmar que la tasa de éxito mejora con el tiempo necesitamos comparar versiones de análisis y configuraciones, sobre periodos posteriores y muestras no utilizadas para formular las mejoras.

No basta con que una nueva configuración tenga un hit rate mayor en el histórico.
4. Indicadores técnicos y fundamentales
Aquí conviene evitar una conclusión demasiado optimista.
Indicadores técnicos
El pack definido contiene 18 analizadores técnicos principales:
- RSI, MACD, Directional Movement, Aroon.
- DEMA, TEMA, PSAR, Elder Ray.
- SuperTrend, ZigZag, Vortex, Stochastic.
- Williams %R, CMO, Repulse, ROCnROLL.
- TRIX y Coppock.
Además:
- 8 medias móviles: SMA y EMA de 7, 20, 50 y 100.
- 8 ratios de precio respecto a esas medias.
- Dos agregados: indicadores técnicos y medias móviles.
- Cuatro metodologías de pivots.
La implementación comunicada calcula estos elementos y los agrupa por familias. Sin embargo, hay que distinguir:
Elemento	Función
Indicadores	Aportan votos técnicos
Medias móviles	Constituyen una familia de valoración
Ratios precio/media	Información de posición relativa, no votos adicionales
ZigZag	Confirmación estructural
Pivots	Niveles para objetivos
Agregados	Resumen porcentual por familia
Esto es importante para evitar doble contabilización y respetar el límite de 20 indicadores activos.

Una discrepancia que debemos resolver: el inventario habla de goldens numéricos todavía ausentes para varios indicadores, mientras que la evidencia anterior comunicaba un pack independiente con 32 tests y coincidencia del motor con la referencia.

No daría por cerrada esa cuestión hasta comprobar que los 32 tests cubren realmente cada fórmula, sus convenciones de inicialización, valores de referencia y casos límite. Que existan 32 tests no demuestra por sí solo cobertura completa de los 18 analizadores.
Analizador fundamental
Pendiente de desarrollo y validación
El canal de noticias existente no satisface la premisa original.

Un analizador fundamental debería poder trabajar, como mínimo, con:
- Resultados financieros y estados contables.
- Evolución de ingresos, márgenes y beneficios.
- Endeudamiento, liquidez y flujo de caja.
- Ratios de valoración.
- Comparación sectorial.
- Noticias y acontecimientos relevantes.
- Fecha de publicación y disponibilidad histórica de cada dato.
Además, debería emitir una evaluación con evidencia, fuente, fecha de disponibilidad y nivel de confianza.

No debería incorporar datos publicados posteriormente al momento histórico que se está evaluando.

Por tanto, el canal de titulares es un componente útil, pero no debe presentarse como el analizador fundamental que pedía la premisa.
5. Qué falta realmente para poder decir que se cumplen todas las premisas
Ordenaría los pendientes por dependencia, no por facilidad de implementación.
Prioridad	Pendiente	Condición de cierre
P0	Autorización de arranque	Decisión expresa y trazable, con procesos, orden, parada y comprobaciones.
P1	Alimentación viva ADR-059.1	Ledger alimentado con desenlaces reales y diagnóstico reproducible.
P2	ADR-059.2	Hipótesis identificadas, trazables y reproducibles.
P3	Selección y optimización	Comparación de indicadores, periodos, pesos y combinaciones.
P4	Validación de generalización	Mejora demostrada fuera de muestra y en otros periodos/activos.
P5	P2-A y goldens pendientes	Referencias numéricas independientes y cobertura verificable.
P6	ACK inmutable	Identidad, versión, autoría, evidencia y rollback de cada promoción.
P7	Contrato temporal ZigZag/pivots	Fecha de cálculo, confirmación y disponibilidad sin fuga temporal.
P8	Analizador fundamental	Datos PIT, fórmulas, fuentes y evaluación IA verificable.
P9	Huecos residuales ADR-058	1h, festivos, OpenAPI, glosa UI y tratamiento separado de INCONCLUSIVE.
No abriría todos estos trabajos simultáneamente. La dependencia del aprendizaje es especialmente importante: optimizar antes de tener una población suficiente y temporalmente fiable de resultados produciría conclusiones prematuras.
6. Mi conclusión sobre el estado del proyecto
Cumplimiento global de las premisas
Parcialmente cumplidas
La base de medición está cerrada y el primer componente de aprendizaje está verificado. La adaptación demostrable de la APP a cada activo y la mejora de resultados todavía no están acreditadas.

Lo que ya tenemos
- Ficha técnica determinista y versionada.
- Estados contractuales definidos.
- Pack multindicador calculado.
- Goldens independientes comunicados.
- Seguimiento de resultados.
- Ledger y diagnóstico funcionalmente verificados.
- Gobernanza de promoción mediante bucle B y ACK.
Lo que todavía no tenemos
- Aprendizaje adaptativo completo.
- Optimización por activo y régimen demostrada.
- Mejora longitudinal acreditada.
- Analizador fundamental completo.
- Promoción con ACK inmutable.
- Operación viva autorizada y alimentando el ledger.

7. Una recomendación importante antes de seguir
No modificaría ahora ADR-058 ni abriría ADR-059.2 por el simple hecho de que el inventario esté cerrado.

Primero resolvería dos cuestiones:
1. Reconciliaría el inventario de goldens con el expediente de goldens ya comunicado, para saber exactamente qué indicadores tienen referencia numérica independiente y cuáles no.
2. Mantendría pendiente la autorización operativa. Vite continúa reintentando la API y el entorno no está completamente aislado; no debe interpretarse el cierre de Alembic como permiso para arrancar.
Después, cuando exista autorización, el primer objetivo sería conseguir alimentación longitudinal del ledger, no optimizar inmediatamente.

Mi veredicto final: las premisas originales de medición están esencialmente satisfechas, con pequeños huecos residuales. Las premisas de aprendizaje automático gobernado están parcialmente implementadas. Las premisas de adaptación real por activo, mejora progresiva de la tasa de acierto y análisis fundamental completo aún no están demostradas.

La APP ha construido una base sólida para aprender. Todavía tiene que demostrar que aprende y que, como consecuencia, mejora.
