-- ============================================================================
-- m03 — App móvil del chofer: presencia y eventos idempotentes. BD COMPARTIDA con el TMS (aditivo e idempotente).
--
--   driver_presence               una fila por conductor: online/offline explícito (login, logout, heartbeat o
--                                 posición) y la última vez que se supo de él. La web deriva online/stale/offline
--                                 con last_seen_at igual que con tracking_last_positions (300 s / 1800 s), y un
--                                 `offline` explícito (logout) manda sobre la antigüedad.
--   tracking_events.client_id     id generado en el teléfono: reenviar una novedad o transición (cola offline) no
--                                 duplica el evento. NULL para los eventos que no vienen de la app.
--
-- Se aplica con `python scripts/migrate.py sql/m03_driver_presence.sql` (dry-run por defecto; --execute aplica).
-- ============================================================================

begin;

create table if not exists driver_presence (
  driver_id        uuid primary key references drivers(id) on delete cascade,
  organization_id  uuid not null references organizations(id),
  status           text not null check (status in ('online', 'offline')),
  last_event       text not null check (last_event in ('login', 'logout', 'heartbeat', 'position')),
  last_seen_at     timestamptz not null,
  device_id        text,
  battery_pct      smallint check (battery_pct is null or battery_pct between 0 and 100),
  updated_at       timestamptz not null default now()
);
create index if not exists ix_driver_presence_org on driver_presence (organization_id, status);

alter table tracking_events add column if not exists client_id uuid;
create unique index if not exists ux_tracking_events_client on tracking_events (client_id) where client_id is not null;

commit;

-- ROLLBACK (se pierden la presencia del chofer y los client_id de los eventos):
--   drop index if exists ux_tracking_events_client;
--   alter table tracking_events drop column if exists client_id;
--   drop table if exists driver_presence;
