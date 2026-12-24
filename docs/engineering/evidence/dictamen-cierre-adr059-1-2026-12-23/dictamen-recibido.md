# Dictamen recibido — ADR-059.1 cierre actualizado — 2026-12-23

Con esta evidencia adicional, retiro las cuatro reservas del dictamen anterior. Los puntos que condicionaban el cierre quedan demostrados según la verificación que comunicas.
Dictamen actualizado — ADR-059.1
Candidato a cierre funcional verificado
Control	Dictamen
Reconstrucción temporal	PASS
Idempotencia y correcciones	PASS
Independencia estadística	PASS
Tratamiento de estados y ventanas	PASS
Batería ADR-059.1	73 passed
Goldens ADR-058	32 passed
Integridad de ficha publicada	Sin modificaciones comunicadas
Migración 085 en base local	No aplicada
ADR-059.2	No abierto
Dos distinciones importantes
1. El corte temporal está correctamente planteado.

La combinación de diagnosisAsOf, asOfBarDate y resolvedBarDate, sin depender de updated_at, permite reconstruir el estado histórico. El caso BBVA.MC-64-2025-04-09 es una prueba especialmente útil: INVALIDADO en el presente, pero EN CURSO en el corte histórico.

2. La independencia estadística está correctamente expresada.

Los 248/247 resultados cerrados no deben presentarse como muestras independientes. Los 21 episodios por activo y independentObservations=false cuando existe solapamiento evitan esa interpretación engañosa. Esto es fundamental para que ADR-059.2 no genere hipótesis con una confianza estadística artificial.
La migración 085: riesgo operativo pendiente
Hay una cuestión que merece quedar explícitamente registrada: arrancar la API aplica la migración automáticamente.

Por tanto, el arranque no es una operación inocua mientras la migración siga pendiente. Antes de iniciar la API habrá que comprobar:
- Identidad y destino exacto de la base de datos.
- Estado de Alembic y migraciones anteriores.
- Existencia de tablas, índices o restricciones incompatibles.
- Precondiciones y permisos de ejecución.
- Copia recuperable y procedimiento de rollback o recuperación.
- Confirmación posterior de la revisión aplicada y del estado del ledger.
No arrancaría la API para comprobar simplemente si todo funciona. La validación debe preceder a cualquier operación que pueda modificar la base local.
Estado de gobernanza
Mi recomendación es mantener el alcance actual:
- ADR-058 permanece congelado como contrato de medición.
- ADR-059.1 puede considerarse funcionalmente verificado con la evidencia comunicada.
- La persistencia local de 085 queda como operación independiente y pendiente.
- ADR-059.2 permanece sin abrir.
- El bucle B sigue siendo el único camino de promoción.
- AUTO/PAPER/LIVE permanecen apagados.
Conclusión: ADR-059.1 ha completado el paso necesario para que el aprendizaje posterior parta de diagnósticos trazables, temporalmente reconstruibles y estadísticamente honestos. No hace falta ampliar ahora el alcance ni abrir ADR-059.2 antes de decidir cómo se gestionará la persistencia local.
