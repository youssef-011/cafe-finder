-- Run once as infrastructure administrator in a dedicated, empty database.
-- Provision login credentials out of band. Neither role inherits admin privileges.
BEGIN;
CREATE ROLE cafe_migrator LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
CREATE ROLE cafe_runtime LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
SELECT format('REVOKE ALL ON DATABASE %I FROM PUBLIC', current_database()) \gexec
SELECT format('GRANT CONNECT ON DATABASE %I TO cafe_migrator, cafe_runtime', current_database()) \gexec
REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT USAGE, CREATE ON SCHEMA public TO cafe_migrator;
GRANT USAGE ON SCHEMA public TO cafe_runtime;
CREATE EXTENSION IF NOT EXISTS postgis;
COMMIT;
