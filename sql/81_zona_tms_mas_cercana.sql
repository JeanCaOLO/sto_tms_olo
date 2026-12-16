-- ============================================================================
-- 81 — Zona TMS: si el punto no cae en ninguna geocerca, la zona más cercana.
--
-- Las geocercas de Costa Rica dejan huecos (zona sur, Guanacaste, Limón, zona norte): del
-- 2026-12-16 en adelante, 19 pedidos con coordenadas no caían en ninguna, quedaban sin zona y
-- la planificación los agrupaba como S/R. Decisión del dueño (2026-12-16): asignarles la zona
-- cuya geocerca está más cerca del punto (en todos los casos medidos es la zona lógica, de 0.1 a
-- 120 km). Si el punto cae en una o más geocercas sigue ganando la más chica (sql/64).
-- Solo cambia fn_zona_tms; el trigger de la 64 la sigue usando. Sin coordenadas sigue en null.
-- Aplicar con el dueño: node --env-file=.env.local scripts/run-migration.mjs sql/81_zona_tms_mas_cercana.sql [--execute]
-- Deshacer con: sql/81_zona_tms_mas_cercana_rollback.sql. Idempotente.
-- ============================================================================

-- ponytail: distancia geográfica a cada una de las ~15 geocercas por fila. Si el catálogo crece a
-- cientos de zonas, pasar geofence a una columna geometry con índice GiST (como dice la 64).
create or replace function public.fn_zona_tms(p_lat numeric, p_lng numeric, p_warehouse_id uuid)
returns uuid language sql stable as $$
  select z.id
  from public.tbl_zones z
  join public.tbl_warehouses w on w.country_id = z.country_id
  cross join lateral (select ST_GeomFromGeoJSON(z.geofence::text) as g,
                             ST_SetSRID(ST_MakePoint(p_lng::float8, p_lat::float8), 4326) as p) x
  where w.id = p_warehouse_id
    and z.geofence is not null
    and p_lat is not null and p_lng is not null
  order by not ST_Covers(x.g, x.p),
           case when ST_Covers(x.g, x.p) then ST_Area(x.g) else ST_Distance(x.g::geography, x.p::geography) end,
           z.code
  limit 1
$$;

-- Relleno: solo cambian los pedidos que no tenían zona (los que caen en una geocerca dan lo mismo).
update public.tbl_orders
set tms_zone_id = public.fn_zona_tms(delivery_latitude, delivery_longitude, warehouse_id)
where tms_zone_id is distinct from public.fn_zona_tms(delivery_latitude, delivery_longitude, warehouse_id);

-- Validación: pedidos con coordenadas y sin zona TMS (esperado 0 en países con geocercas).
-- select count(*) from public.tbl_orders o join public.tbl_warehouses w on w.id = o.warehouse_id
-- where o.delivery_latitude is not null and o.tms_zone_id is null
--   and exists (select 1 from public.tbl_zones z where z.country_id = w.country_id and z.geofence is not null);
