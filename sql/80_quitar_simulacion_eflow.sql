-- ============================================================================
-- 80 — Quita las tablas que simulaban eFlow en Aurora.
--
-- Decisión del dueño: eFlow (WMS del cliente) se lee y se escribe SOLO por el API REST de
-- ePRAC (tms_common/eflow_api.py), nunca por SQL, y el simulador de eFlow se retira. Ya
-- ningún código lee ni escribe estas tablas:
--   * sim_expedicionescabecera (sql/38): espejo de EXPEDICIONESCABECERA donde Planificación
--     "escribía" el NUMEROVIAJEWMH y el OMS la situación GENE. Ahora van por el API
--     (AsignarNumeroViajeWMH, CambiarPrioridadExpedicion, GenerarAcciones).
--   * tbl_wms_expediciones (sql/07) y tbl_wms_expediciones_detalle (sql/11), renombradas en
--     sql/59: staging que simulaba las expediciones del WMS. Las reemplazó tbl_orders (sql/43);
--     el endpoint GET /api/v1/planificacion/pedidos que las leía se retiró.
-- Orden: vistas de compatibilidad de la 59 (ya retiradas en la 61; por si quedara alguna),
-- detalle, cabecera, registro de auditoría y espejo. Sin CASCADE: si algo más dependiera de
-- estas tablas, la migración falla en vez de borrarlo.
-- Aplicar con el dueño: node --env-file=.env.local scripts/run-migration.mjs sql/80_quitar_simulacion_eflow.sql [--execute]
-- Deshacer con: sql/80_quitar_simulacion_eflow_rollback.sql (recrea la estructura, sin datos).
-- Idempotente.
-- ============================================================================

begin;

drop view if exists public.wms_expediciones_detalle;
drop view if exists public.wms_expediciones;

drop table if exists public.tbl_wms_expediciones_detalle;
drop table if exists public.tbl_wms_expediciones;

-- La auditoría ya no debe intentar colgar el trigger de una tabla que no existe.
delete from audit.tbl_tracked_tables where table_name = 'tbl_wms_expediciones';

drop table if exists public.sim_expedicionescabecera;

commit;
