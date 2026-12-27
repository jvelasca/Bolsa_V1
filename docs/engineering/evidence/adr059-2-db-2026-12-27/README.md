# ADR-059.2-DB — Aislamiento del ledger por permisos efectivos PostgreSQL

**Fecha:** 2026-12-27  
**Alcance:** certifica el Punto 7 (PARTIAL en la reauditoría del cierre funcional)
sin tocar la base viva local, `main`, tags ni el ledger vivo de desarrollo.

## Entorno desechable

- Windows + Docker Desktop; contenedor efímero `bolsa-adr059-pg` con imagen
  `postgres:16-alpine`, volumen efímero y puerto alternativo `55432`.
- Comandos ejecutados:

```powershell
docker run --rm -d --name bolsa-adr059-pg `
  -e POSTGRES_USER=bolsa -e POSTGRES_PASSWORD=bolsa_dev `
  -e POSTGRES_DB=bolsa_v1 -p 55432:5432 postgres:16-alpine

$env:DATABASE_URL = 'postgresql://bolsa:bolsa_dev@localhost:55432/bolsa_v1'
$env:ADR059_2_DB_PG_REQUIRED = '1'
.\.venv\Scripts\python.exe -m pytest `
  packages\py\infrastructure\tests\test_adr059_2_db_isolation_pg.py -v --tb=short
```

Cada test crea su propia base scratch y la elimina al terminar.

## Contrato del rol versionado

- SQL: [`packages/py/infrastructure/scripts/adr059_2_research_role.sql`](../../../../packages/py/infrastructure/scripts/adr059_2_research_role.sql)
  (SHA-256 `a36ef1866f7a6201a12a866b2b01d35094913fdf5c9ba4935ef6a7d9ac74878c`,
  verificado en `evidence.json`).
- Aprovisionador reutilizable:
  [`packages/py/infrastructure/scripts/adr059_2_research_role.py`](../../../../packages/py/infrastructure/scripts/adr059_2_research_role.py).

SQL aplicado (tokens sustituidos por identificadores escapados):

```sql
CREATE ROLE __ROLE_NAME__ LOGIN;
ALTER ROLE __ROLE_NAME__
    NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS;
REVOKE ALL ON DATABASE __DB_NAME__ FROM __ROLE_NAME__;
REVOKE CREATE ON DATABASE __DB_NAME__ FROM __ROLE_NAME__;
GRANT CONNECT ON DATABASE __DB_NAME__ TO __ROLE_NAME__;
REVOKE ALL ON SCHEMA public FROM __ROLE_NAME__;
REVOKE CREATE ON SCHEMA public FROM __ROLE_NAME__;
GRANT USAGE ON SCHEMA public TO __ROLE_NAME__;
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM __ROLE_NAME__;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM __ROLE_NAME__;
GRANT SELECT ON TABLE
    analysis_replay_corpora,
    analysis_learning_hypotheses,
    analysis_learning_experiments,
    analysis_learning_segment_results,
    analysis_holdout_accesses
TO __ROLE_NAME__;
```

## Resultado real (evidencia detallada)

Evidencia estructurada recolectada contra PostgreSQL 16 real:
[`evidence.json`](evidence.json) (generada por
[`collect_db_evidence.py`](collect_db_evidence.py)); salida verbosa de pytest:
[`pytest-pg.txt`](pytest-pg.txt).

### Permisos efectivos

Consultados con `has_table_privilege`, `has_schema_privilege`,
`has_database_privilege` y `pg_roles` para el rol provisionado:

- Atributos: `rolsuper=false`, `rolcreatedb=false`, `rolcreaterole=false`,
  `rolinherit=false`, `rolreplication=false`, `rolbypassrls=false`,
  `rolcanlogin=true`.
- Esquema `public`: `USAGE=true`, `CREATE=false`.
- Base de datos: `CONNECT=true`, `CREATE=false` (`TEMPORARY=true` heredado del
  privilegio por defecto de `PUBLIC` en PostgreSQL; no permite DDL ni escritura
  persistente en `public`, como prueban los intentos negativos).
- `SELECT` efectivo únicamente sobre las cinco tablas de investigación.
  `SELECT` y todos los privilegios de escritura/DDL son `false` en el resto de
  tablas, incluidas `analysis_outcome_feed`,
  `instrument_technical_analyses`, `analysis_improvement_proposals`,
  `ledger_entries`, `analysis_engine_profile` y
  `analysis_engine_profile_versions`.
- Conexión real con LOGIN: `SELECT count(*)` funciona en las cinco tablas de
  investigación y falla con `InsufficientPrivilege` en cada tabla viva.

### Intentos negativos reales (34/34 rechazados, SQLSTATE `42501`)

- `INSERT`, `UPDATE`, `DELETE` y `TRUNCATE` sobre cada una de las seis tablas
  vivas inspeccionadas (`analysis_outcome_feed`,
  `instrument_technical_analyses`, `analysis_improvement_proposals`,
  `ledger_entries`, `analysis_engine_profile`,
  `analysis_engine_profile_versions`).
- `INSERT` sobre las cinco tablas de investigación (el rol es de solo lectura).
- `CREATE TABLE public.adr059_rogue (id integer)` →
  `permission denied for schema public`.
- `ALTER TABLE public.analysis_outcome_feed ADD COLUMN rogue text`.
- `DROP TABLE public.analysis_outcome_feed`.
- `GRANT SELECT ON public.analysis_outcome_feed TO PUBLIC`.
- `CREATE SCHEMA adr059_rogue`.
- Todos con `psycopg.errors.InsufficientPrivilege` (SQLSTATE `42501`).

### Snapshot inmutable antes/después

Se sembraron filas representativas en `instruments`,
`investment_accounts`, `instrument_technical_analyses`,
`analysis_outcome_feed`, `analysis_improvement_proposals` y `ledger_entries`.
Antes y después de los 34 intentos se calculó un snapshot completo de:
revisión Alembic (`088_profile_rollbacks`), tablas, columnas, propietarios,
grants del rol, privilegios efectivos y `count(*) + md5(row::text)` de todas las
tablas públicas.

| Snapshot | SHA-256 |
| --- | --- |
| Antes | `c8aa9a9c507c62f588c87b3de960ac378c543618ab9182b3cc6c92191d89ee16` |
| Después | `c8aa9a9c507c62f588c87b3de960ac378c543618ab9182b3cc6c92191d89ee16` |

`snapshotUnchanged=true`; recuentos sembrados antes y después: 1 fila en cada
tabla viva sembrada.

## CI

El job `lifecycle-pg` de `.github/workflows/python-ci.yml` incorpora ambos
tests PostgreSQL (`test_adr059_2_rb_rollback_pg.py` y
`test_adr059_2_db_isolation_pg.py`) con `ADR059_2_RB_PG_REQUIRED=1` y
`ADR059_2_DB_PG_REQUIRED=1`, de modo que un skip es fallo duro.
