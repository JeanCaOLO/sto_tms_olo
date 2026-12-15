-- ============================================================================
-- 79 — Rol de grupo rw_tms (mínimo privilegio, estándar BD Intelix) para el usuario de la aplicación.
--
-- La API se conecta con tms_app (TMS-Frontend sql/18), que ya no es dueño de nada. Esta migración
-- deja sus permisos en un rol de grupo con el nombre del estándar (rw_{app}) y versionados aquí:
--   * rw_tms: solo DML (SELECT/INSERT/UPDATE/DELETE) en public, sin DDL, sin GRANT OPTION, sin login;
--   * en la bitácora solo SELECT e INSERT (no edita ni borra eventos);
--   * tms_app hereda rw_tms. Migraciones y DDL siguen con el dueño (credenciales de despliegue).
-- Aplicar con el dueño: node --env-file=.env.local scripts/run-migration.mjs sql/79_rol_rw_tms.sql [--execute]
-- Deshacer con: sql/79_rol_rw_tms_rollback.sql
-- Idempotente.
-- ============================================================================

begin;

do $$
begin
  if not exists (select 1 from pg_roles where rolname = 'rw_tms') then
    create role rw_tms nologin nosuperuser nocreatedb nocreaterole;
  end if;
end $$;

GRANT USAGE ON SCHEMA public TO rw_tms;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO rw_tms;
GRANT USAGE, SELECT, UPDATE ON ALL SEQUENCES IN SCHEMA public TO rw_tms;
GRANT USAGE ON SCHEMA audit TO rw_tms;
GRANT SELECT, INSERT ON audit.tbl_events TO rw_tms;
GRANT USAGE ON SEQUENCE audit.seq_events_id TO rw_tms;

-- Tablas y secuencias que el dueño cree de aquí en adelante.
do $$
begin
  execute format('alter default privileges for role %I in schema public '
                 'grant select, insert, update, delete on tables to rw_tms', current_user);
  execute format('alter default privileges for role %I in schema public '
                 'grant usage, select, update on sequences to rw_tms', current_user);
end $$;

-- El usuario de la aplicación hereda el rol (si existe en este ambiente).
do $$
begin
  if exists (select 1 from pg_roles where rolname = 'tms_app') then
    execute 'grant rw_tms to tms_app';
  else
    raise notice 'tms_app no existe: se omite grant rw_tms (crear el usuario de aplicación primero)';
  end if;
end $$;

commit;
