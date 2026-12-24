# Dictamen recibido — inventario de premisas actualizado — 2026-12-23

Texto recibido para contraste. Se conserva sin reescribir.

El contraste introduce dos correcciones importantes y deja el inventario de premisas mejor delimitado. Estoy de acuerdo con el criterio rector: primero demostrar alimentación longitudinal; después investigar hipótesis y, mucho más adelante, optimizar.
Dictamen actualizado
Medición ADR-058 cerrada
 Aprendizaje incompleto

Ámbito	Estado consolidado
ADR-058: medición	Cerrada, con los huecos residuales identificados
ADR-059.1: alimentación y diagnóstico	Funcionalmente verificado
Goldens ADR-058	32 tests; referencia independiente para los elementos indicados
ADR-059.2: hipótesis	No abierto
Selección y optimización	Pendientes
Generalización	No demostrada
ACK inmutable	Pendiente
Operación viva	No habilitada
Persistencia Alembic 085	Aceptada
AUTO/PAPER/LIVE	Apagados
Dos correcciones que deben prevalecer
1. UMBRAL CONSERVADO frente a UMBRAL PERFORADO

No se puede exigir simplemente que el precio permanezca siempre al lado correcto del umbral durante veinte cierres:
- Una perforación aislada corresponde a UMBRAL PERFORADO.
- La conservación contractual debe distinguirse de esa perforación.
- Dos cierres consecutivos adversos pueden satisfacer la condición de INVALIDADO.
Esta distinción evita clasificar incorrectamente una ficha por una perforación puntual.

2. Canal de noticias frente a analizador fundamental

La premisa original solicitaba un canal de noticias con evaluación mediante IA. Ese canal existe.

Un analizador fundamental completo es una ampliación posterior del alcance de ADR-059, no un requisito original que deba declararse incumplido retroactivamente. Conviene mantener ambos requisitos separados.
Goldens: situación corregida
La referencia a P2-B como si siguieran faltando las referencias numéricas estaba desfasada.

La situación comunicada ahora es:
- 18 analizadores técnicos.
- 8 medias móviles.
- 8 ratios.
- 4 metodologías de pivots.
- 32 tests superados.
- Referencia numérica independiente.
- Digest del fixture que cubre firstDefinedIndex de todas las series.
La salvedad es correcta: 32 tests no significan 32 pruebas dedicadas, una por fórmula. La cobertura debe interpretarse según lo que realmente verifica cada test.

También queda una cuestión de gobernanza: el límite de 20 indicadores activos no aparece en ADR-058. No lo trataría como una restricción contractual de ese ADR sin formalizar su incorporación.
Estado operativo a las 20:20
Persistencia aceptada
 Arranque sin autorización

- PostgreSQL: 085_analysis_outcome_feed.
- Fichas: 10.
- Ledger: 0 filas.
- Consumidores: 0.
- Puerto 8000: libre.
- Vite: mantiene los reintentos.
- ADR-059.2: sin abrir.
El entorno sigue sin estar completamente aislado. La autorización de arranque debe ser explícita y definir procesos, secuencia, comprobaciones y condiciones de parada.
Secuencia que considero correcta
1. Autorización operativa: sin inferirla del cierre de Alembic.
2. Alimentación longitudinal: poblar el ledger con desenlaces reales y comprobar idempotencia, correcciones y reconstrucción temporal.
3. ADR-059.2: formular hipótesis a partir de diagnósticos con suficiente evidencia.
4. Selección y optimización: comparar configuraciones sin sobreajuste.
5. Generalización: demostrar resultados en periodos y activos no utilizados para formular las hipótesis.
6. Promoción gobernada: ACK inmutable y bucle B.
Conclusión: el inventario de premisas queda contrastado con las dos correcciones incorporadas. La APP ya tiene una infraestructura de medición y diagnóstico verificada, pero todavía no evidencia aprendizaje efectivo ni mejora progresiva. El próximo objetivo, cuando exista autorización, es alimentar el ledger; no cambiar indicadores, ponderaciones ni parámetros.
