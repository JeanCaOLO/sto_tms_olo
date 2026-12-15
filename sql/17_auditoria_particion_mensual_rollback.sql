-- ROLLBACK de 17_auditoria_particion_mensual.sql: convierte audit.events de nuevo en una tabla simple (identity + PK id, definicion de sql/16), copiando todas las filas, y elimina ensure_partitions/event_ids/particiones.
-- Mantiene los mismos ids de evento; la bitacora no se pierde. Revertir antes 18 si se va a retirar tms_app.
BEGIN;

CREATE TABLE audit.events_flat (
  id           bigint generated always as identity primary key,
  occurred_at  timestamptz not null default clock_timestamp(),
  actor_type   text not null check (actor_type in ('user', 'system', 'anonymous')),
  auth_user_id uuid,
  app_user_id  uuid,
  actor_email  text,
  role_name    text,
  source       text not null,
  action       text not null,
  module_key   text,
  entity_table text,
  entity_id    text,
  changes      jsonb,
  before       jsonb,
  after        jsonb,
  request_id   text,
  ip           text,
  user_agent   text,
  metadata     jsonb
);

INSERT INTO audit.events_flat (id, occurred_at, actor_type, auth_user_id, app_user_id, actor_email, role_name,
                               source, action, module_key, entity_table, entity_id, changes, before, after,
                               request_id, ip, user_agent, metadata)
OVERRIDING SYSTEM VALUE
SELECT id, occurred_at, actor_type, auth_user_id, app_user_id, actor_email, role_name, source, action,
       module_key, entity_table, entity_id, changes, before, after, request_id, ip, user_agent, metadata
  FROM audit.events;

SELECT setval(pg_get_serial_sequence('audit.events_flat', 'id'),
              (SELECT COALESCE(max(id), 0) + 1 FROM audit.events_flat), false);

-- Elimina la tabla particionada (con sus particiones, indices y triggers) y su secuencia.
DROP TABLE audit.events;
DROP SEQUENCE IF EXISTS audit.event_ids;
DROP FUNCTION IF EXISTS audit.ensure_partitions(int, date);

ALTER TABLE audit.events_flat RENAME TO events;
ALTER INDEX audit.events_flat_pkey RENAME TO events_pkey;

CREATE INDEX IF NOT EXISTS events_occurred_at_idx ON audit.events (occurred_at DESC);
CREATE INDEX IF NOT EXISTS events_entity_idx ON audit.events (entity_table, entity_id);
CREATE INDEX IF NOT EXISTS events_app_user_idx ON audit.events (app_user_id, occurred_at DESC);
CREATE INDEX IF NOT EXISTS events_module_idx ON audit.events (module_key, occurred_at DESC);
CREATE INDEX IF NOT EXISTS events_action_idx ON audit.events (action, occurred_at DESC);

DROP TRIGGER IF EXISTS events_append_only ON audit.events;
CREATE TRIGGER events_append_only BEFORE UPDATE OR DELETE ON audit.events
  FOR EACH ROW EXECUTE FUNCTION audit.forbid_change();
DROP TRIGGER IF EXISTS events_no_truncate ON audit.events;
CREATE TRIGGER events_no_truncate BEFORE TRUNCATE ON audit.events
  FOR EACH STATEMENT EXECUTE FUNCTION audit.forbid_change();

COMMIT;
