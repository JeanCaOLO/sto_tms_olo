-- ROLLBACK de 16_auditoria_sistema.sql: quita los triggers audit_row_change de las tablas auditadas, elimina el esquema audit completo y el modulo 'auditoria' de app_modules.
-- Revertir antes 17 y 18 (el esquema audit se elimina con CASCADE, incluidas las particiones y funciones).
-- IRREVERSIBLE: se pierde toda la bitacora audit.events (solo insercion, no regenerable); restaurar desde backup/snapshot de Aurora
BEGIN;

DELETE FROM app_modules WHERE key = 'auditoria';  -- role_permissions se limpia por ON DELETE CASCADE

DO $$
DECLARE
  t record;
BEGIN
  IF to_regclass('audit.tracked_tables') IS NOT NULL THEN
    FOR t IN SELECT table_name FROM audit.tracked_tables LOOP
      IF to_regclass('public.' || quote_ident(t.table_name)) IS NOT NULL THEN
        EXECUTE format('DROP TRIGGER IF EXISTS audit_row_change ON public.%I', t.table_name);
      END IF;
    END LOOP;
  END IF;
END $$;

-- CASCADE: elimina events (y particiones), tracked_tables, funciones y triggers de audit.
DROP SCHEMA IF EXISTS audit CASCADE;

COMMIT;
