-- ROLLBACK de 24_tarifas_pedidos_del_viaje.sql: elimina la vista tarifas_v_viaje_pedidos y tarifas_trip_order_marks, restaura tarifas_v_viajes a su definicion de sql/19 (sin delivered_guides) y quita tarifas_settlements.orders.
-- Revertir antes sql/27 (redefine tarifas_v_viajes).
-- IRREVERSIBLE: se pierden las marcas ANULADO/DIFERIDO de pedidos y la foto de pedidos (orders) de las liquidaciones; restaurar desde backup/snapshot de Aurora
BEGIN;

DROP VIEW IF EXISTS tarifas_v_viaje_pedidos;

-- Quitar delivered_guides exige DROP + CREATE (CREATE OR REPLACE no puede eliminar columnas).
DROP VIEW IF EXISTS tarifas_v_viajes;

CREATE VIEW tarifas_v_viajes AS
select r.id,
       s.country_id,
       r.route_number,
       to_char(r.route_date, 'YYYY-MM-DD') as route_date,
       case lower(btrim(coalesce(r.status, '')))
         when 'completada' then 'completed' when 'completado' then 'completed' when 'completed' then 'completed'
         when 'planificada' then 'planned' when 'planificado' then 'planned' when 'planned' then 'planned'
         when 'en_ruta' then 'in_progress' when 'en ruta' then 'in_progress' when 'en tránsito' then 'in_progress'
         when 'in_progress' then 'in_progress' when 'active' then 'in_progress' when 'despachado' then 'in_progress'
         when 'anulado' then 'cancelled' when 'anulada' then 'cancelled' when 'cancelled' then 'cancelled'
         else lower(btrim(coalesce(r.status, '')))
       end as status,
       r.carrier_id,
       c.name as carrier_name,
       c.is_flota_propia,
       r.driver_id,
       d.full_name as driver_name,
       d.document as driver_document,
       r.vehicle_id,
       v.plate as vehicle_plate,
       v.vehicle_type,
       v.capacity_weight,
       v.capacity_volume,
       r.route_type_id as dest_zone_id,
       z.code as dest_zone_code,
       z.name as dest_zone_name,
       r.total_distance,
       r.total_stops,
       r.completed_stops,
       r.total_weight,
       r.total_volume,
       r.actual_start_time,
       r.actual_end_time,
       case when r.actual_start_time is not null and r.actual_end_time > r.actual_start_time
            then round((extract(epoch from (r.actual_end_time - r.actual_start_time)) / 3600)::numeric, 2)
       end as duration_hours,
       (select count(*)::int from dispatch_guides g where g.route_id = r.id) as guide_count,
       (select count(*)::int
          from returns rt join dispatch_guides g on g.id = rt.dispatch_guide_id
         where g.route_id = r.id) as return_count,
       (select st.id from tarifas_settlements st
         where st.trip_id = r.id and st.status <> 'Anulado'
         limit 1) as settlement_id
  from routes r
  join stores s on s.id = r.store_id
  left join carriers c on c.id = r.carrier_id
  left join drivers d on d.id = r.driver_id
  left join vehicles v on v.id = r.vehicle_id
  left join zones z on z.id = r.route_type_id;

COMMENT ON VIEW tarifas_v_viajes IS
  'Viajes de guía de despacho tal como los lee el liquidador (ORM: entidad trip). Solo lectura.';

DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'tms_app') THEN
    REVOKE ALL ON public.tarifas_v_viajes FROM tms_app;
    GRANT SELECT ON public.tarifas_v_viajes TO tms_app;
  END IF;
  IF to_regclass('audit.tracked_tables') IS NOT NULL THEN
    DROP TRIGGER IF EXISTS audit_row_change ON public.tarifas_trip_order_marks;
    DELETE FROM audit.tracked_tables WHERE table_name = 'tarifas_trip_order_marks';
  END IF;
END $$;

DROP TABLE IF EXISTS tarifas_trip_order_marks;

ALTER TABLE tarifas_settlements DROP COLUMN IF EXISTS orders;

COMMIT;
