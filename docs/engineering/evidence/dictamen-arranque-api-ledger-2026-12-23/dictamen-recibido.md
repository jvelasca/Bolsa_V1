# Dictamen recibido — arranque API y ledger — 2026-12-23

Texto recibido para contraste. Se conserva sin reescribir.

El ciclo autorizado queda cerrado con alimentación efectiva del ledger, pero todavía no demuestra aprendizaje ni mejora de la estrategia.
Dictamen técnico
Persistencia y alimentación: PASS según evidencia comunicada
Los resultados acreditan:
- Ledger: pasa de 0 a 10 filas.
- Integridad: las 10 publicaciones conservan identidad y pub_md5.
- Seguimiento: las GET controladas actualizaron las 6 fichas in_progress sin cerrarlas artificialmente.
- Idempotencia: la segunda pasada no duplicó filas ni alteró publicaciones.
- Ausencia de cierres: closedOperable=0, coherente con la falta de una vela diaria posterior cerrada.
- Seguridad: activationAllowed=false; AUTO/PAPER/LIVE siguen apagados y XTB permanece parado.
- Alcance: no se publicaron fichas nuevas ni existen propuestas de aprendizaje.
Incidencia operativa de Vite
El ciclo presenta una incidencia que conviene conservar en el expediente: Vite se detuvo y reapareció durante la ventana de ejecución; el relanzamiento encontró el puerto ocupado.

No invalida por sí sola las diez filas ni la idempotencia observada, pero impide considerar completamente limpio el ciclo de supervisión de procesos. Conviene distinguir:
1. Integridad de datos: sin alteraciones detectadas.
2. Resultado funcional: diez filas y seis fichas seguidas.
3. Estabilidad del entorno: incidencia de relanzamiento pendiente de explicación.
Qué queda demostrado y qué no
Hito	Dictamen
ADR-058: medición	Cerrada, con los huecos residuales ya identificados
ADR-059.1: alimentación y diagnóstico	Funcionalidad verificada y primer ledger alimentado
Alimentación longitudinal	Iniciada; todavía insuficiente para evaluar aprendizaje
Mejora de la estrategia	No demostrada
ADR-059.2	Sigue cerrado
Promoción o activación	No autorizada
Mi conclusión: es un avance real respecto al estado anterior. Ya no estamos ante un ledger vacío ni ante una funcionalidad que solo se ha probado mediante replay: hay diez registros vivos, con identidad preservada e idempotencia observada. Pero diez filas no son diez observaciones independientes ni demuestran generalización.

El siguiente criterio de avance debe ser acumular desenlaces reales y temporalmente válidos, sin forzar cierres ni confundir seguimiento con aprendizaje. Mantendría ADR-059.2 cerrado hasta disponer de esa evidencia y aclarar la incidencia de Vite.

Este dictamen valora los datos que has comunicado; no equivale a una inspección independiente del expediente ni a una comprobación directa de la base de datos.
