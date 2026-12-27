-- ADR-059.2-DB — rol PostgreSQL de solo lectura para el proceso de investigación.
-- Tokens reemplazados por el aprovisionador tras validar identificadores:
--   __ROLE_NAME__  rol de solo lectura
--   __DB_NAME__    base de datos donde viven las tablas de investigación

CREATE ROLE __ROLE_NAME__ LOGIN;
ALTER ROLE __ROLE_NAME__
    NOSUPERUSER
    NOCREATEDB
    NOCREATEROLE
    NOINHERIT
    NOREPLICATION
    NOBYPASSRLS;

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
