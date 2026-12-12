-- Execute as cafe_runtime after migrating and granting on an isolated release database.
-- This check is read-only and raises on a privilege mismatch.
DO $$
DECLARE
    t text;
BEGIN
    IF current_user <> 'cafe_runtime' OR EXISTS (
        SELECT 1 FROM pg_roles WHERE rolname = current_user AND
          (rolsuper OR rolcreaterole OR rolcreatedb OR rolreplication OR rolbypassrls)
    ) OR has_schema_privilege('public', 'CREATE')
      OR has_database_privilege(current_database(), 'TEMP')
      OR has_table_privilege('alembic_version', 'SELECT')
      OR has_table_privilege('users', 'DELETE')
      OR has_table_privilege('cafes', 'UPDATE')
      OR pg_has_role(current_user, 'cafe_migrator', 'MEMBER')
    THEN
        RAISE EXCEPTION 'Unexpected runtime identity or privileges';
    END IF;
    FOREACH t IN ARRAY ARRAY['users','cafes','favorites','reviews','refresh_sessions'] LOOP
        IF NOT has_table_privilege(t, 'SELECT') THEN
            RAISE EXCEPTION 'Missing runtime SELECT privilege on %', t;
        END IF;
    END LOOP;
END $$;
