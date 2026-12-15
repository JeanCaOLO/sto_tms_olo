-- ROLLBACK de 18_rol_aplicacion_tms_app.sql: revoca todos los permisos de tms_app, quita sus default privileges, restaura audit.ensure_partitions como SECURITY INVOKER y elimina el rol.
-- NOTA: la API debe volver a conectarse con el usuario dueno (olo_db) antes de correr esto, y no debe haber conexiones activas de tms_app.
BEGIN;

DO $$
BEGIN
  IF to_regprocedure('audit.ensure_partitions(int, date)') IS NOT NULL THEN
    ALTER FUNCTION audit.ensure_partitions(int, date) SECURITY INVOKER RESET search_path;
    GRANT EXECUTE ON FUNCTION audit.ensure_partitions(int, date) TO PUBLIC;
  END IF;

  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'tms_app') THEN
    EXECUTE format('ALTER DEFAULT PRIVILEGES FOR ROLE %I IN SCHEMA public '
                   'REVOKE SELECT, INSERT, UPDATE, DELETE ON TABLES FROM tms_app', current_user);
    EXECUTE format('ALTER DEFAULT PRIVILEGES FOR ROLE %I IN SCHEMA public '
                   'REVOKE USAGE, SELECT, UPDATE ON SEQUENCES FROM tms_app', current_user);
    -- Revoca cualquier privilegio restante (tablas, secuencias, esquemas, base de datos, funciones, vistas tarifas_v_*).
    DROP OWNED BY tms_app;
  END IF;
END $$;

DROP ROLE IF EXISTS tms_app;

COMMIT;
