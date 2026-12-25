# Dictamen recibido — ADR-059.1 cierre y preparación de Alembic 085 — 2026-12-23

La actualización deja el estado de ADR-059.1 bien delimitado. Hay una diferencia importante respecto al dictamen anterior: ahora indicas que la revisión inspeccionó el repositorio y contrastó código y replay, no que se limitó a aceptar los resultados comunicados.
Dictamen de cierre — ADR-059.1
Funcionalmente verificado
Dimensión	Estado
Código y replay	Contrastados
Reconstrucción temporal	PASS
Idempotencia y correcciones	PASS
Independencia estadística	PASS
Estados y ventanas	PASS
Tests ADR-059.1	73 passed
Goldens ADR-058	32 passed
Ficha publicada	modifiesPublication=false
Persistencia local	Pendiente, no inspeccionada
ADR-059.2	No abierto
Riesgo operativo que queda pendiente
El detalle de database_bootstrap es especialmente relevante: arrancar tanto la API como los workers puede aplicar automáticamente Alembic 085.

Por tanto, mantendría ambos componentes sin arrancar hasta completar y aprobar el checklist de persistencia. No debe confundirse el cierre funcional de ADR-059.1 con la aplicación de su migración en la base local.
Checklist para la siguiente operación
1. Destino: identificar inequívocamente servidor, puerto, base de datos y entorno.
2. Alembic: consultar current, heads, historial y diferencias entre revisión aplicada y código.
3. Precondiciones: comprobar esquema, objetos existentes, permisos y dependencias de 085.
4. Copia: generar backup verificable y comprobar que puede recuperarse.
5. Rollback: documentar recuperación ante fallo parcial, teniendo en cuenta que una migración PostgreSQL no siempre permite una reversión automática segura.
6. Aplicación: ejecutar exclusivamente la migración prevista, con evidencia de la revisión resultante.
7. Postcondiciones: verificar tablas, restricciones, índices, ledger y ausencia de modificaciones ajenas al alcance.
Mi recomendación
Mantendría el estado de gobernanza exactamente como está:
- ADR-058 congelado.
- ADR-059.1 funcionalmente verificado.
- Alembic 085 pendiente de persistencia local.
- ADR-059.2 sin abrir.
- Bucle B como único camino de promoción.
- AUTO/PAPER/LIVE apagados.
No abriría todavía ADR-059.2. Primero resolvería la persistencia local de forma controlada. Así se evita iniciar la siguiente fase sobre una implementación cuyo ledger todavía no está materializado en la base de datos de trabajo.

El siguiente hito debería ser exclusivamente el expediente de preparación y aplicación controlada de Alembic 085, sin arrancar la API ni los workers antes de superar sus comprobaciones.
