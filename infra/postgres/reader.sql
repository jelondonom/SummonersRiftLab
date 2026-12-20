-- Usuario de solo lectura de la API (ADR 0004). Idempotente: corre en cada `just up`,
-- así también sirve con un volumen de Postgres ya creado.
-- Lo ejecuta el escritor. Variables de psql: reader, reader_password, db.
\set ON_ERROR_STOP on

-- Freno: si el lector fuera el propio escritor, lo dejaría sin permisos.
SELECT (current_user || ' no puede ser el usuario lector')::int WHERE :'reader' = current_user \gexec

SELECT format('CREATE ROLE %I', :'reader')
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = :'reader') \gexec

ALTER ROLE :"reader"
    WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION PASSWORD :'reader_password';
ALTER ROLE :"reader" SET default_transaction_read_only = on;

-- PUBLIC trae CONNECT y TEMPORARY por defecto: se quitan y se concede solo lo necesario.
REVOKE ALL ON DATABASE :"db" FROM PUBLIC;
GRANT CONNECT ON DATABASE :"db" TO :"reader";
GRANT USAGE ON SCHEMA public TO :"reader";
GRANT SELECT ON ALL TABLES IN SCHEMA public TO :"reader";
-- Tablas que creen las próximas migraciones.
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO :"reader";
