-- ============================================================================
-- 80 ROLLBACK — Recrea las tablas de simulación de eFlow que quitó la 80 (estructura, sin datos).
--   * tbl_wms_expediciones / tbl_wms_expediciones_detalle: DDL de sql/07 y sql/11 con los nombres
--     de la 59 (tbl_, pk_/fk_, idx_/uidx_, trg_) y su registro de auditoría (sql/16). Las vistas de
--     compatibilidad de la 59 no se recrean: la 61 ya las había retirado.
--   * sim_expedicionescabecera: DDL de sql/38.
-- Los permisos de rw_tms (sql/79) llegan solos por los default privileges del dueño; por si el
-- rollback lo corre otro rol, se otorgan explícitamente si rw_tms existe.
-- Aplicar con el dueño: node --env-file=.env.local scripts/run-migration.mjs sql/80_quitar_simulacion_eflow_rollback.sql [--execute]
-- Idempotente.
-- ============================================================================

begin;

-- --- sql/07 (+ columnas de sql/11) con los nombres de la 59 -------------------
create table if not exists public.tbl_wms_expediciones (
  id uuid not null default gen_random_uuid(),
  organization_id uuid not null,
  warehouse_id uuid not null,
  id_compania text not null,
  id_sucursal text not null default '0001',
  expedicion text not null,
  tipo_expedicion text not null,
  estado text not null,
  situacion text not null,
  avance_pct numeric not null default 0,
  ruta text,
  cliente_code text not null,
  nombre_cliente text not null,
  final_customer_id uuid,
  cant_lineas integer not null default 0,
  muelle_asignado text,
  fecha_expedicion date,
  fecha_planificada date,
  prioridad integer,
  numero_viaje_wmh text,
  observaciones text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  viaje_asignado_at timestamptz,
  viaje_asignado_por text,
  constraint pk_wms_expediciones primary key (id),
  constraint fk_wms_expediciones_organization_id foreign key (organization_id) references public.tbl_organizations(id),
  constraint fk_wms_expediciones_warehouse_id foreign key (warehouse_id) references public.tbl_warehouses(id),
  constraint fk_wms_expediciones_final_customer_id foreign key (final_customer_id) references public.tbl_final_customers(id)
);

create index if not exists idx_wms_expediciones_warehouse_id on public.tbl_wms_expediciones (warehouse_id);
create index if not exists idx_wms_expediciones_id_compania on public.tbl_wms_expediciones (id_compania);
create index if not exists idx_wms_expediciones_situacion on public.tbl_wms_expediciones (situacion);
create unique index if not exists uidx_wms_expediciones_natural
  on public.tbl_wms_expediciones (warehouse_id, id_compania, id_sucursal, expedicion);

comment on column public.tbl_wms_expediciones.numero_viaje_wmh is
  'Número de viaje. A futuro lo ESCRIBE el TMS/Planificación (no el WMH). En la simulación se actualiza por UPDATE desde la API eflow-sim.';

-- --- sql/11 con los nombres de la 59 -------------------------------------------
create table if not exists public.tbl_wms_expediciones_detalle (
  id uuid not null default gen_random_uuid(),
  expedicion_id uuid not null,
  id_linea integer not null,
  id_articulo text,
  descripcion text,
  cantidad numeric,
  peso numeric,
  volumen numeric,
  guia_fiscal text,
  prioridad integer,
  estado text,
  situacion text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  constraint pk_wms_expediciones_detalle primary key (id),
  constraint fk_wms_expediciones_detalle_expedicion_id foreign key (expedicion_id)
    references public.tbl_wms_expediciones(id) on delete cascade
);

create index if not exists idx_wms_expediciones_detalle_wms_exp_detalle_expedicion
  on public.tbl_wms_expediciones_detalle (expedicion_id);
create index if not exists idx_wms_expediciones_detalle_wms_exp_detalle_articulo
  on public.tbl_wms_expediciones_detalle (id_articulo);
create index if not exists idx_wms_expediciones_detalle_wms_exp_detalle_prioridad
  on public.tbl_wms_expediciones_detalle (prioridad);
create unique index if not exists uidx_wms_expediciones_detalle_wms_exp_detalle_natural
  on public.tbl_wms_expediciones_detalle (expedicion_id, id_linea);

-- --- Auditoría (sql/16, nombre de la 59) ---------------------------------------
insert into audit.tbl_tracked_tables (table_name, module_key, id_column, masked_columns)
values ('tbl_wms_expediciones', 'planificacion', 'id', '{}')
on conflict (table_name) do nothing;

drop trigger if exists trg_wms_expediciones_audit_row_change on public.tbl_wms_expediciones;
create trigger trg_wms_expediciones_audit_row_change after insert or update or delete on public.tbl_wms_expediciones
  for each row execute function audit.capture_row_change();

-- --- sql/38 ---------------------------------------------------------------------
create table if not exists public.sim_expedicionescabecera (
  "IDALMACEN"                  text not null,
  "IDCOMPANIA"                 text not null,
  "IDSUCURSAL"                 text not null,
  "IDEXPEDICION"               text not null,
  "TPEXPE"                     text,
  "IDCLIENTE"                  text,
  "IDCLIENTEPROPIETARIO"       text,
  "MUELLEEXPEDICION"           text,
  "IDUNIDADTRANSPORTE"         text,
  "CLASIFICACION1"             text,
  "CLASIFICACION2"             text,
  "CLASIFICACION3"             text,
  "CLASIFICACION4"             text,
  "FECHAEXPEDICION"            timestamptz,
  "FECHAEXPEDICIONPLANIFICADA" timestamptz,
  "FECHAGENERACION"            timestamptz,
  "FECHACIERRE"                timestamptz,
  "FECHAPLANIFICADADESPACHO"   timestamptz,
  "MANIFIESTOFISCAL"           text,
  "PRIORIDAD"                  integer,
  "OBSERVACIONESEXPEDICION"    text,
  "OBSERVACIONESINTEGRACION"   text,
  "TPEXES"                     text,
  "TPEXSI"                     text,
  "IDEXPEDICIONFUCION"         text,
  "TPDOCERP"                   text,
  "DOCDEST"                    text,
  "TIPOCARGA"                  text,
  "REF1"                       text,
  "REF2"                       text,
  "REF3"                       text,
  "EMERGENCIA"                 text,
  "KITS"                       text,
  "FECHACREACION"              timestamptz,
  "RUTA"                       text,
  "IDALMACENDESTINO"           text,
  "IDUSUARIOCREADOR"           text,
  "MEDIOTRANSPORTE"            text,
  "METODOENVIO"                text,
  "NOMBREPRIORIDAD"            text,
  "MAX_LINEAS_USUARIO"         integer,
  "COSTO_TOTAL"                double precision,
  "PESOPEDIDO_TOTAL"           double precision,
  "CUBICAJEPEDIDO_TOTAL"       double precision,
  "DIRECCIONPEDIDO"            text,
  "FACTURA"                    text,
  "DUA"                        text,
  "NUMEROVIAJEWMH"             bigint,
  "KITSPROCESADO"              boolean,
  "TPDECO"                     text,
  "KITSVERIFICADOS"            boolean,
  "BAJADA"                     text,
  "ORDEN_PRODUCCION"           text,
  "CODIGOUSUARIOMODIFICACION"  text,
  "FECHAMODIFICACION"          timestamptz,
  "DOCUMENTOERP"               text,
  planning_run_id              uuid,
  escrito_en                   timestamptz not null default now(),
  constraint pk_sim_expedicionescabecera primary key ("IDALMACEN", "IDCOMPANIA", "IDSUCURSAL", "IDEXPEDICION")
);

comment on table public.sim_expedicionescabecera is
  'Copia estructural de EXPEDICIONESCABECERA de eFlow (56 columnas, mismos nombres) para simular el write-back del NUMEROVIAJEWMH mientras eFlow real es read-only. Planificacion la sincroniza y escribe NUMEROVIAJEWMH.';

-- --- Permisos de la aplicación (sql/79) -------------------------------------------
do $$
begin
  if exists (select 1 from pg_roles where rolname = 'rw_tms') then
    execute 'grant select, insert, update, delete on public.tbl_wms_expediciones, '
            'public.tbl_wms_expediciones_detalle, public.sim_expedicionescabecera to rw_tms';
  end if;
end $$;

commit;
