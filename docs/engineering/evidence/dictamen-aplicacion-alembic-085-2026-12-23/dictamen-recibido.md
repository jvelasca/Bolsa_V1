# Dictamen recibido — aplicación de Alembic 085 — 2026-12-23

La migración 085_analysis_outcome_feed queda aplicada y materializada en bolsa_v1, según las evidencias de cierre que comunicas.

Hay un aspecto importante: la primera ventana no fue válida como aplicación controlada. Sin embargo, la recuperación desde la copia post-freeze y la posterior ejecución explícita de Alembic permiten distinguir el incidente de la operación final.
Dictamen de aplicación
Migración aplicada
Control	Resultado
Destino	localhost:5432 / bolsa_v1
Revisión anterior	084
Revisión final	085_analysis_outcome_feed
Ledger	Existe, 0 filas
Clave primaria	Presente
Restricción unique	Presente
Índice por instrumento/TF/as-of	Presente
Claves foráneas	2 presentes
Instrumentos	197
Fichas ADR-058	10
Identidad y publicación	Conservadas
Outcome, news y timestamps	Conservados
API, launcher, workers y runner	Detenidos
Incidente de la primera ventana
La secuencia debe quedar documentada como incidente operativo, no como una aplicación limpia:
1. Otra sesión de Cursor relanzó la API.
2. database_bootstrap aplicó 085 fuera de la secuencia autorizada.
3. Cinco fichas modificaron updated_at.
4. Se detuvo la API.
5. Se restauró la copia post-freeze.
6. Se ejecutó explícitamente alembic upgrade 085_analysis_outcome_feed.
7. Se comprobaron las postcondiciones.
La restauración es especialmente relevante: evita dar por buena una base que pudiera contener efectos residuales de la primera aplicación.
Estado de gobernanza
- ADR-058: congelado; las 10 publicaciones conservan su identidad y contenido.
- ADR-059.1: funcionalmente verificado y con infraestructura de persistencia preparada.
- Alembic 085: aplicada en la base de trabajo.
- Ledger: vacío; todavía no hay desenlaces materializados.
- ADR-059.2: sin abrir.
- Bucle B: único camino de promoción.
- AUTO/PAPER/LIVE: apagados.
Siguiente control: autorización de arranque
Reinicio no autorizado
No debe arrancarse la API, el launcher, los workers ni el runner forward por iniciativa propia. El reinicio de la API requiere la autorización expresa que has indicado.

Antes de solicitarla, conservaría como evidencia:
- El SHA-256 de la copia post-freeze.
- La revisión Alembic final.
- La comprobación de las 10 fichas antes y después de la restauración y migración.
- El inventario de procesos detenidos.
- El resultado de las comprobaciones estructurales del ledger.
Conclusión: el hito de persistencia de 085 está completado. El incidente de secuencia queda separado y documentado; la base termina en 085, con el ledger vacío y las fichas ADR-058 preservadas. El siguiente paso es una decisión explícita de autorización de arranque, no una continuación automática del despliegue.
