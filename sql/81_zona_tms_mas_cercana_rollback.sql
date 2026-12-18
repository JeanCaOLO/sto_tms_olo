-- ============================================================================
-- 81_zona_tms_mas_cercana_rollback.sql — vuelve fn_zona_tms a la de la sql/64 (solo la geocerca
-- que contiene el punto) y recalcula: los pedidos fuera de toda geocerca vuelven a quedar sin zona.
-- ============================================================================

create or replace function public.fn_zona_tms(p_lat numeric, p_lng numeric, p_warehouse_id uuid)
returns uuid language sql stable as $$
  select z.id
  from public.tbl_zones z
  join public.tbl_warehouses w on w.country_id = z.country_id
  where w.id = p_warehouse_id
    and z.geofence is not null
    and p_lat is not null and p_lng is not null
    and ST_Covers(ST_GeomFromGeoJSON(z.geofence::text),
                  ST_SetSRID(ST_MakePoint(p_lng::float8, p_lat::float8), 4326))
  order by ST_Area(ST_GeomFromGeoJSON(z.geofence::text)), z.code
  limit 1
$$;

update public.tbl_orders
set tms_zone_id = public.fn_zona_tms(delivery_latitude, delivery_longitude, warehouse_id)
where tms_zone_id is distinct from public.fn_zona_tms(delivery_latitude, delivery_longitude, warehouse_id);
