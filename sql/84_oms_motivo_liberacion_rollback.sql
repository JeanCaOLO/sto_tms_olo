-- Deshace sql/84_oms_motivo_liberacion.sql (borra el motivo de liberación de los pedidos).

begin;

alter table tbl_orders drop constraint if exists ck_order_oms_release_reason;
alter table tbl_orders drop column if exists oms_release_reason;

commit;
