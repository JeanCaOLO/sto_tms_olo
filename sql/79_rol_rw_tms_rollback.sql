-- ============================================================================
-- 79 ROLLBACK — Quita el rol de grupo rw_tms. tms_app conserva sus GRANT directos (TMS-Frontend sql/18).
-- Aplicar con: node --env-file=.env.local scripts/run-migration.mjs sql/79_rol_rw_tms_rollback.sql [--execute]
-- ============================================================================

begin;

do $$
begin
  if exists (select 1 from pg_roles where rolname = 'rw_tms') then
    if exists (select 1 from pg_roles where rolname = 'tms_app') then
      execute 'revoke rw_tms from tms_app';
    end if;
    execute format('alter default privileges for role %I in schema public revoke all on tables from rw_tms', current_user);
    execute format('alter default privileges for role %I in schema public revoke all on sequences from rw_tms', current_user);
    execute 'revoke all on all tables in schema public from rw_tms';
    execute 'revoke all on all sequences in schema public from rw_tms';
    execute 'revoke all on audit.tbl_events from rw_tms';
    execute 'revoke all on sequence audit.seq_events_id from rw_tms';
    execute 'revoke usage on schema public, audit from rw_tms';
    execute 'drop role rw_tms';
  end if;
end $$;

commit;
