\set ON_ERROR_STOP on
-- Run once as the cluster administrator on the new, dedicated mathstart DB.
BEGIN;
DO $$
BEGIN
 IF current_database() <> 'mathstart' OR EXISTS (
   SELECT FROM pg_class WHERE relnamespace = 'public'::regnamespace
 ) THEN
   RAISE EXCEPTION 'A new empty mathstart database is required';
 END IF;
END $$;
-- Existing role names are a collision, never adopt them or rotate their passwords.
CREATE ROLE ms_schema LOGIN;
CREATE ROLE ms_runtime LOGIN;
CREATE ROLE ms_publisher LOGIN;
CREATE ROLE ms_importer LOGIN;
REVOKE ALL ON DATABASE mathstart FROM PUBLIC;
REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT CONNECT ON DATABASE mathstart TO ms_schema, ms_runtime, ms_publisher, ms_importer;
GRANT USAGE ON SCHEMA public TO ms_schema, ms_runtime, ms_publisher, ms_importer;
GRANT CREATE ON SCHEMA public TO ms_schema;
COMMIT;
-- Set the four passwords with interactive psql \password before use.
