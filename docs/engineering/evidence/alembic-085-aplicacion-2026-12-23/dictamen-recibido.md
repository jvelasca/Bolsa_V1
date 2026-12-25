# Dictamen recibido — preparación cerrada y aplicación controlada de Alembic 085 — 2026-12-23

La preparación de Alembic 085 queda cerrada según la evidencia comunicada. El siguiente hito ya no es de preparación: es una operación de cambio controlado sobre bolsa_v1.

Hay tres aspectos especialmente positivos:
- La copia de seguridad se restauró en una base scratch y recuperó la revisión 084.
- upgrade y downgrade se ensayaron fuera de la base de trabajo.
- El fallo de scripts/db-dump.mjs no comprometió la copia: se utilizó pg_dump en streaming y se obtuvo un backup verificable.
Dictamen de preparación
Preparación completada
Control	Resultado
Destino identificado	PASS
Revisión aplicada	084_tech_analysis_cards
Head de código	085_analysis_outcome_feed
Cadena de migraciones	Lineal
Precondiciones	PASS
Backup	PASS comunicado
SHA-256	83c9dbc6…acd5b4e5e
Restauración scratch	PASS
Upgrade/downgrade scratch	DRY_RUN_OK
Migración en bolsa_v1	No aplicada
Procesos reiniciados	Ninguno
Mi recomendación para la aplicación controlada
No ejecutaría todavía el cambio sin preparar una secuencia operativa cerrada.
1. Congelar los procesos consumidores: API, workers y runner forward deben permanecer detenidos durante la ventana de mantenimiento. Si están activos, comprobar su estado sin detenerlos automáticamente.
2. Revalidar el destino: conexión efectiva a localhost:5432, base bolsa_v1, usuario bolsa, contenedor bolsa-postgres.
3. Revalidar Alembic: current=084, head=085, cadena lineal y ausencia de cambios inesperados.
4. Verificar el backup: comprobar que el fichero utilizado corresponde exactamente al SHA-256 declarado y que su restauración fue satisfactoria.
5. Aplicar exclusivamente 085: sin ejecutar otras migraciones ni arrancar la API.
6. Comprobar postcondiciones: revisión Alembic 085, estructura de analysis_outcome_feed, índices, restricciones, claves foráneas y estado inicial del ledger.
7. Verificar aislamiento: las 10 fichas existentes y sus publicaciones deben conservar su contenido e identidad.
8. Autorizar expresamente el reinicio: solo después de comprobar todas las postcondiciones.
Condiciones de parada
La operación debe abortarse si:
- El destino no coincide exactamente.
- Alembic no está en 084.
- El backup no supera la verificación.
- Aparecen objetos preexistentes inesperados.
- La migración produce errores o deja un estado parcial.
- Se detectan modificaciones en las fichas publicadas.
No se debe intentar resolver un fallo arrancando la API: database_bootstrap podría volver a ejecutar la migración automáticamente.
Estado de gobernanza
- ADR-058: congelado.
- ADR-059.1: funcionalmente verificado.
- Alembic 085: preparado, pendiente de aplicación.
- ADR-059.2: sin abrir.
- Bucle B: único camino de promoción.
- AUTO/PAPER/LIVE: apagados.
Conclusión: la preparación está suficientemente documentada para pasar a una ventana de aplicación controlada, pero todavía no existe evidencia de persistencia del ledger en bolsa_v1. No considero autorizada la ejecución por el mero hecho de haber identificado el siguiente hito.

La siguiente evidencia de cierre deberá demostrar 084 → 085, las postcondiciones del esquema y la conservación íntegra de las fichas ADR-058.
