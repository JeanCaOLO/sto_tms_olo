-- ============================================================================
-- 82 — Código de coordinador para asignar camión a mano (tbl_planif_coordinadores), 2026-12-17.
--
-- Reunión 2026-12-17: asignar un camión a un viaje que quedó sin camión es una excepción y la
-- hace solo un coordinador, con un código de 4 dígitos que se le da a él. Una fila por usuario
-- coordinador:
--
--   codigo_hash      = pbkdf2-sha256 del código con sal (planning/src/asignar_camion.py).
--   fallos           = intentos fallidos seguidos; al 5.º se bloquea 15 minutos.
--   bloqueado_hasta  = mientras sea futuro, el código no se acepta aunque sea correcto.
--
-- El código se pone con: python backend/local/codigo_coordinador.py <correo> <codigo>
-- tms_app: SELECT, INSERT, UPDATE (el script y la Lambda escriben con ese rol).
--
-- Aplicar con: node --env-file=.env.local scripts/run-migration.mjs sql/82_planif_codigo_coordinador.sql [--execute]
-- Deshacer con: sql/82_planif_codigo_coordinador_rollback.sql
-- Idempotente.
-- ============================================================================

begin;

create table if not exists tbl_planif_coordinadores (
  app_user_id      uuid        not null,
  codigo_hash      text        not null,
  fallos           integer     not null default 0,
  bloqueado_hasta  timestamptz,
  updated_at       timestamptz not null default now(),
  constraint pk_planif_coordinadores primary key (app_user_id),
  constraint fk_planif_coordinadores_app_user_id foreign key (app_user_id) references tbl_app_users (id) on delete cascade
);

comment on table tbl_planif_coordinadores is
  'Coordinadores que pueden asignar camion a mano en Planificacion, con su codigo (hash) y el freno de intentos (reunion 2026-12-17).';

do $$
begin
  if exists (select 1 from pg_roles where rolname = 'tms_app') then
    grant select, insert, update on public.tbl_planif_coordinadores to tms_app;
  else
    raise notice 'tms_app no existe: se omite el GRANT (correr sql/18 primero)';
  end if;
end;
$$;

do $$
begin
  if to_regclass('public.tbl_planif_coordinadores') is null then
    raise exception '82: tbl_planif_coordinadores no quedo creada';
  end if;
end;
$$;

commit;
