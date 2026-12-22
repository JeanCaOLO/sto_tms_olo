-- ============================================================================
-- 84 — Motivo de liberación del pedido en el OMS (tbl_orders.oms_release_reason).
--
-- Reunión de equipo 2026-12 (domingos y feriados de CR): al liberar un pedido a eFlow, el OMS
-- deja dicho por qué se liberó ese día. Lo escribe el OMS en el mismo UPDATE que estampa
-- oms_processed_at; NULL = todavía no liberado (o liberado antes de esta columna).
--
--   ventana           = se liberó en su día normal (N días de trabajo antes de la salida).
--   dia_no_laborable  = se adelantó porque el día normal caía en domingo o feriado (tbl_holidays).
--   sin_fecha_salida  = el pedido no traía fecha de salida de Planificación; se usó la de entrega.
--   manual            = lo liberó un usuario desde la Cola (el motivo escrito queda en tbl_oms_logs).
--   cliente_retira    = pedido de cliente que retira.
--
-- Va como código y no como texto libre, para poder filtrar y contar. El detalle (qué feriados,
-- quién lo liberó) lo arma la pantalla o está en tbl_oms_logs.
--
-- Aplicar con: node --env-file=.env.local scripts/run-migration.mjs sql/84_oms_motivo_liberacion.sql [--execute]
-- Deshacer con: sql/84_oms_motivo_liberacion_rollback.sql
-- Estándar OLTP INTELIX (sql/README.md). Aurora PostgreSQL. Idempotente.
-- ============================================================================

begin;

alter table tbl_orders add column if not exists oms_release_reason text;

alter table tbl_orders drop constraint if exists ck_order_oms_release_reason;
alter table tbl_orders add constraint ck_order_oms_release_reason check (
  oms_release_reason in ('ventana', 'dia_no_laborable', 'sin_fecha_salida', 'manual', 'cliente_retira')
);

comment on column tbl_orders.oms_release_reason is
  'Por que el OMS libero el pedido ese dia: ventana | dia_no_laborable | sin_fecha_salida | manual | cliente_retira. NULL = no liberado. Lo escribe el OMS junto con oms_processed_at.';

-- Validación.
do $$
begin
  if not exists (select 1 from information_schema.columns
                 where table_name = 'tbl_orders' and column_name = 'oms_release_reason') then
    raise exception '84: falta tbl_orders.oms_release_reason';
  end if;
  if not exists (select 1 from pg_constraint where conname = 'ck_order_oms_release_reason') then
    raise exception '84: falta ck_order_oms_release_reason';
  end if;
end;
$$;

commit;
