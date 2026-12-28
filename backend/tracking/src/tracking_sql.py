"""SQL del tracking en vivo (monitoreo). Placeholders `%s` (pg8000)."""

ORG_SQL = "SELECT organization_id FROM tbl_app_users WHERE id = %s"

# Entrega (delivered/failed) según delivery_status y, de respaldo, status (datos de scripts viejos).
_GUIDE_STATE = "lower(coalesce(g.delivery_status, g.status, ''))"
DELIVERED_SQL = "('delivered', 'entregado', 'completada')"
FAILED_SQL = "('failed', 'fallido')"

# Evidencias que el módulo acepta (factura firmada, firma y foto del producto de una recolecta). Las filas antiguas de otros tipos no se leen.
EVIDENCE_KINDS_SQL = "('photo_invoice', 'signature', 'photo_product')"

# El viaje lo TERMINA Planificación (completar / cancelar en plan_trips). Tracking no escribe en Planificación:
# solo LEE ese estado y muestra el viaje cerrado aunque `routes` siga "En tránsito" (la hora de cierre es la
# del cambio en Planificación). Rutas sin plan (legado) usan solo routes.status.
PLAN_TRIP_JOIN = "LEFT JOIN tbl_plan_trips pt ON pt.id = r.plan_trip_id"
STATUS_EXPR = "CASE pt.status WHEN 'completed' THEN 'Completada' WHEN 'cancelled' THEN 'Anulada' ELSE r.status END"
END_EXPR = "COALESCE(r.actual_end_time, CASE WHEN pt.status IN ('completed', 'cancelled') THEN pt.updated_at END)"
OPEN_IN_PLAN = "(pt.status IS NULL OR pt.status NOT IN ('completed', 'cancelled'))"

VIAJE_COLUMNS = f"""
  r.id, r.route_number, r.route_date, {STATUS_EXPR} AS status, r.actual_start_time, {END_EXPR} AS actual_end_time,
  r.planned_end_time, r.created_at, r.departed_at,
  COALESCE(rp.plan_date, r.route_date) AS due_date, COALESCE(pt.created_at, r.created_at) AS assigned_at,
  s.country_id, s.name AS origin_name, s.latitude AS origin_lat, s.longitude AS origin_lng,
  co.code AS country, co.timezone AS timezone, cu.code AS customer_code,
  d.full_name AS driver_name, v.plate, z.name AS zone_name,
  lp.latitude AS last_lat, lp.longitude AS last_lng, lp.speed_mps,
  lp.recorded_at AS last_position_at,
  dp.status AS presence_status, dp.last_seen_at AS presence_seen_at,
  COALESCE(r.actual_start_time, r.created_at) AS sort_at
"""

VIAJE_JOINS = f"""
FROM tbl_routes r
JOIN tbl_stores s ON s.id = r.store_id
JOIN tbl_countries co ON co.id = s.country_id
LEFT JOIN tbl_drivers d ON d.id = r.driver_id
LEFT JOIN tbl_vehicles v ON v.id = r.vehicle_id
LEFT JOIN tbl_zones z ON z.id = r.route_type_id
LEFT JOIN tbl_tracking_last_positions lp ON lp.route_id = r.id
LEFT JOIN tbl_driver_presence dp ON dp.driver_id = r.driver_id
{PLAN_TRIP_JOIN}
LEFT JOIN tbl_route_plans rp ON rp.id = pt.plan_id
LEFT JOIN tbl_customers cu ON cu.id = rp.customer_id
"""

# Progreso por ruta, calculado de las guías (no del contador denormalizado completed_stops).
PROGRESS_SQL = f"""
SELECT g.route_id,
       count(*) AS total,
       count(*) FILTER (WHERE {_GUIDE_STATE} IN {DELIVERED_SQL}) AS delivered,
       count(*) FILTER (WHERE {_GUIDE_STATE} IN {FAILED_SQL}) AS failed
FROM tbl_dispatch_guides g
WHERE g.route_id = ANY(%s::uuid[])
GROUP BY g.route_id
"""

# Paradas con coordenadas para el ETA de la PRÓXIMA parada pendiente (lote: todas las rutas de la página).
STOPS_BATCH_SQL = """
SELECT g.route_id, g.id, g.sequence_number, g.delivery_status, g.status, g.planned_arrival_time,
       COALESCE((ro.snapshot->>'latitude')::numeric,o.delivery_latitude,ps.latitude) AS latitude,
       COALESCE((ro.snapshot->>'longitude')::numeric,o.delivery_longitude,ps.longitude) AS longitude
FROM tbl_dispatch_guides g
JOIN tbl_routes r ON r.id = g.route_id
LEFT JOIN tbl_orders o ON o.id = g.order_id
LEFT JOIN tbl_return_collection_allocations ca ON ca.dispatch_guide_id=g.id
LEFT JOIN tbl_return_request_origins ro ON ro.request_id=ca.request_id
LEFT JOIN tbl_plan_stops ps ON (ca.id IS NOT NULL AND ps.id=ca.plan_stop_id)
 OR (ca.id IS NULL AND ps.trip_id=r.plan_trip_id AND ps.order_id=g.order_id AND ps.stop_type=g.stop_type)
WHERE g.route_id = ANY(%s::uuid[])
"""

# Desde cuándo está detenido cada camión, calculado EN LA BD (una fila por ruta, no miles de posiciones):
# `far.t` = último punto de la ventana a más de {radius} m de la última posición; el camión lleva quieto desde
# la primera posición posterior a `far.t` (o desde el inicio de la ventana si nunca se alejó). Misma regla que
# logic.stopped_minutes. Ventana con `now()` de la BD: así el único parámetro son los ids y va en 1 round-trip.
STOPPED_SINCE_SQL = """
WITH w AS (
  SELECT p.route_id, p.recorded_at,
         6371000 * 2 * asin(sqrt(
           power(sin(radians(p.latitude - lp.latitude) / 2), 2)
           + cos(radians(lp.latitude)) * cos(radians(p.latitude)) * power(sin(radians(p.longitude - lp.longitude) / 2), 2)
         )) AS dist_m
  FROM tbl_tracking_positions p
  JOIN tbl_tracking_last_positions lp ON lp.route_id = p.route_id
  WHERE p.route_id = ANY(%s::uuid[]) AND p.recorded_at >= now() - interval '{window} minutes'
    AND NOT p.is_mock AND (p.accuracy_m IS NULL OR p.accuracy_m <= 200)
), far AS (
  SELECT route_id, max(recorded_at) AS t FROM w WHERE dist_m > {radius} GROUP BY route_id
)
SELECT w.route_id, min(w.recorded_at) AS since
FROM w LEFT JOIN far ON far.route_id = w.route_id
WHERE far.t IS NULL OR w.recorded_at > far.t
GROUP BY w.route_id
"""

# Viajes completados hoy (día local del país). `where` lo arma app.py con el alcance (org, país, día).
COMPLETED_TODAY_SQL = f"""
SELECT count(*) AS n
FROM tbl_routes r
JOIN tbl_stores s ON s.id = r.store_id
JOIN tbl_countries co ON co.id = s.country_id
{PLAN_TRIP_JOIN}
WHERE {{where}}
"""


# Choferes con presencia reciente (app abierta, con o sin viaje). `{country}`: filtro de país del rol; el país del
# chofer es el de su transportista. `route_id` = su viaje en tránsito (NULL = en línea sin viaje).
DRIVERS_PRESENCE_SQL = f"""
SELECT d.id, d.full_name, dp.status, dp.last_seen_at, dp.battery_pct, co.code AS country,
       (SELECT r.id FROM tbl_routes r {PLAN_TRIP_JOIN}
        WHERE r.driver_id = d.id AND lower(r.status) = ANY(%s) AND {OPEN_IN_PLAN} {{route_scope}}
        ORDER BY COALESCE(r.actual_start_time, r.created_at) DESC LIMIT 1) AS route_id
FROM tbl_driver_presence dp
JOIN tbl_drivers d ON d.id = dp.driver_id
LEFT JOIN tbl_carriers ca ON ca.id = d.carrier_id
LEFT JOIN tbl_countries co ON co.id = ca.country_id
WHERE dp.organization_id = %s AND dp.last_seen_at >= now() - interval '30 minutes' {{country}}
ORDER BY dp.last_seen_at DESC
LIMIT 200
"""

SET_DEPARTED_SQL = "UPDATE tbl_routes SET departed_at = %s WHERE id = %s AND departed_at IS NULL"

ROUTE_ONE_SQL = f"SELECT {VIAJE_COLUMNS} {VIAJE_JOINS} WHERE r.id = %s"

GUIDES_SQL = """
SELECT g.id, g.guide_number, g.sequence_number, g.status, g.delivery_status,
       g.actual_arrival_time, g.planned_arrival_time, g.recipient_name,
       o.id AS order_id, o.order_number, o.invoice_number, o.total_items, o.total_weight,
       COALESCE(ro.snapshot->>'address',o.delivery_address) AS delivery_address, COALESCE(ro.snapshot->>'city',o.delivery_city) AS delivery_city,
       COALESCE((ro.snapshot->>'latitude')::numeric,o.delivery_latitude,ps.latitude) AS latitude,
       COALESCE((ro.snapshot->>'longitude')::numeric,o.delivery_longitude,ps.longitude) AS longitude,
       COALESCE(ro.snapshot->>'final_customer_name',dp.name,fc.name) AS customer_name, cu.name AS company_name,
       COALESCE(dp.contact_phone, fc.phone, cu.phone) AS customer_phone,
       g.stop_type,
       (SELECT jsonb_agg(jsonb_build_object('request_id',i.request_id,'request_item_id',i.id,
          'assignment_id',a.id,'attempt_id',a.attempt_id,'assigned_quantity',a.quantity,
          'collected_quantity',cr.quantity,'delivered',cr.delivered_event_id IS NOT NULL))
        FROM vw_return_collection_assignments a JOIN tbl_return_request_items i ON i.id=a.request_item_id
        LEFT JOIN tbl_return_collection_results cr ON cr.attempt_id=a.attempt_id
        WHERE a.dispatch_guide_id=g.id) AS collection,
       v.arrived_at AS site_arrived_at, v.departed_at AS site_departed_at, v.dwell_seconds
FROM tbl_dispatch_guides g
JOIN tbl_routes r ON r.id = g.route_id
LEFT JOIN tbl_orders o ON o.id = g.order_id
LEFT JOIN tbl_customers cu ON cu.id = o.customer_id
LEFT JOIN tbl_final_customers fc ON fc.id = o.final_customer_id
LEFT JOIN tbl_delivery_points dp ON dp.id = o.delivery_point_id
LEFT JOIN tbl_return_collection_allocations ca ON ca.dispatch_guide_id=g.id
LEFT JOIN tbl_return_request_origins ro ON ro.request_id=ca.request_id
LEFT JOIN tbl_plan_stops ps ON (ca.id IS NOT NULL AND ps.id=ca.plan_stop_id)
 OR (ca.id IS NULL AND ps.trip_id=r.plan_trip_id AND ps.order_id=g.order_id AND ps.stop_type=g.stop_type)
LEFT JOIN tracking_stop_visits v ON v.guide_id = g.id
WHERE g.route_id = %s
ORDER BY g.sequence_number
"""

EVIDENCES_SQL = f"""
SELECT id, dispatch_guide_id, kind, storage_key, mime_type, captured_at, order_number, storage_bucket
FROM tbl_tracking_evidences WHERE route_id = %s AND kind IN {EVIDENCE_KINDS_SQL} ORDER BY created_at
"""

PLANNED_SQL = """
SELECT pt.id AS plan_trip_id, rp.plan_date, pt.delivery_zone, v.plate, d.full_name AS driver_name,
       (SELECT count(*) FROM tbl_plan_stops ps WHERE ps.trip_id = pt.id) AS stops
FROM tbl_plan_trips pt
JOIN tbl_route_plans rp ON rp.id = pt.plan_id
LEFT JOIN tbl_vehicles v ON v.id = pt.vehicle_id
LEFT JOIN tbl_drivers d ON d.id = pt.driver_id
WHERE rp.organization_id = %s AND rp.status = 'confirmed' AND pt.status = 'pending'
  AND NOT EXISTS (SELECT 1 FROM tbl_routes r WHERE r.plan_trip_id = pt.id)
  {country}
ORDER BY rp.plan_date DESC, pt.sequence_order
LIMIT 100
"""

PLAN_TRIP_SQL = """
SELECT pt.id, pt.status, pt.delivery_zone, pt.vehicle_id, pt.driver_id, pt.total_weight, pt.total_volume,
       pt.vehicle_capacity_weight,
       rp.organization_id, rp.country_id, rp.plan_date, rp.status AS plan_status,
       COALESCE(d.carrier_id, v.carrier_id) AS carrier_id, co.code AS country, cu.code AS customer_code
FROM tbl_plan_trips pt
JOIN tbl_route_plans rp ON rp.id = pt.plan_id
LEFT JOIN tbl_countries co ON co.id = rp.country_id
LEFT JOIN tbl_customers cu ON cu.id = rp.customer_id
LEFT JOIN tbl_drivers d ON d.id = pt.driver_id
LEFT JOIN tbl_vehicles v ON v.id = pt.vehicle_id
WHERE pt.id = %s
"""

ROUTE_BY_PLAN_TRIP_SQL = "SELECT id FROM tbl_routes WHERE plan_trip_id = %s"
ORIGIN_STORE_SQL = """
SELECT id, latitude, longitude FROM tbl_stores WHERE organization_id = %s AND country_id = %s AND is_origin = true
ORDER BY code LIMIT 1
"""
ZONE_SQL = """
WITH matches AS (
  SELECT id, CASE WHEN code = %s THEN 0 ELSE 1 END AS priority
  FROM tbl_zones
  WHERE organization_id = %s AND country_id = %s AND status = 'active'
    AND (code = %s OR name = %s)
)
SELECT id FROM matches
WHERE priority = (SELECT min(priority) FROM matches)
ORDER BY id
LIMIT 2
"""
PLAN_STOPS_SQL = """
SELECT ps.order_id, ps.stop_type, ps.return_id, ps.id AS plan_stop_id, CASE WHEN ps.stop_type='collection' THEN ps.latitude ELSE COALESCE(o.delivery_latitude, ps.latitude) END AS lat, CASE WHEN ps.stop_type='collection' THEN ps.longitude ELSE COALESCE(o.delivery_longitude, ps.longitude) END AS lng
FROM tbl_plan_stops ps LEFT JOIN tbl_orders o ON o.id = ps.order_id
WHERE ps.trip_id = %s ORDER BY ps.stop_order
"""

INSERT_ROUTE_SQL = """
INSERT INTO tbl_routes (organization_id, store_id, driver_id, vehicle_id, carrier_id, route_number, route_date,
                    actual_start_time, total_stops, completed_stops, total_weight, total_volume, status,
                    notes, route_type_id, plan_trip_id, planned_start_time, planned_end_time, total_distance,
                    capacity_percentage)
VALUES (%s, %s, %s, %s, %s, %s, %s, now(), %s, 0, %s, %s, 'En tránsito', %s, %s, %s, now(), %s, %s, %s)
RETURNING id
"""

INSERT_GUIDE_SQL = """
INSERT INTO tbl_dispatch_guides (organization_id, route_id, order_id, guide_number, sequence_number, status,
                             delivery_status, notes, planned_arrival_time, stop_type)
VALUES (%s, %s, %s, %s, %s, 'Pendiente', 'pending', %s, %s, %s)
RETURNING id
"""
# Una recolecta (stop_type collection, sql/60) queda amarrada a la guía que la ejecuta.
LINK_RETURN_SQL = "UPDATE tbl_returns SET dispatch_guide_id = %s, updated_at = now() WHERE id = %s"
COLLECTION_LINK_SQL = "SELECT id FROM vw_return_collection_assignments WHERE dispatch_guide_id=%s LIMIT 1"
COLLECTION_GUIDE_LOCK_SQL = "SELECT id FROM tbl_dispatch_guides WHERE id=%s FOR UPDATE"

INSERT_EVENT_SQL = """
INSERT INTO tbl_tracking_events (organization_id, route_id, dispatch_guide_id, event_type, event_status,
                             event_time, latitude, longitude, notes, created_by, distance_m)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
"""

ROUTE_ROW_SQL = """
SELECT r.id, r.organization_id, r.status, r.vehicle_id, r.driver_id, s.country_id, r.carrier_id
FROM tbl_routes r JOIN tbl_stores s ON s.id = r.store_id WHERE r.id = %s
"""

# Insumos de la ingesta: estado, cierre (para la gracia de 2 h), sede (para detectar la salida) y salida previa.
ROUTES_FOR_POSITIONS_SQL = """
SELECT r.id, r.status, r.vehicle_id, r.driver_id, r.departed_at, r.actual_end_time,
       s.latitude AS origin_lat, s.longitude AS origin_lng, co.code AS country, cu.code AS customer_code
FROM tbl_routes r JOIN tbl_stores s ON s.id = r.store_id
JOIN tbl_countries co ON co.id = s.country_id
LEFT JOIN tbl_plan_trips pt ON pt.id = r.plan_trip_id
LEFT JOIN tbl_route_plans rp ON rp.id = pt.plan_id
LEFT JOIN tbl_customers cu ON cu.id = rp.customer_id
WHERE r.organization_id = %s AND r.id = ANY(%s::uuid[])
"""

GUIDE_ROW_SQL = """
SELECT g.id, g.route_id, g.organization_id, g.order_id, g.delivery_status, g.notes, r.status AS route_status,
       r.driver_id, s.country_id,
       COALESCE(o.delivery_latitude, ps.latitude) AS stop_lat, COALESCE(o.delivery_longitude, ps.longitude) AS stop_lng
FROM tbl_dispatch_guides g
JOIN tbl_routes r ON r.id = g.route_id
JOIN tbl_stores s ON s.id = r.store_id
LEFT JOIN tbl_orders o ON o.id = g.order_id
LEFT JOIN tbl_return_collection_allocations ca ON ca.dispatch_guide_id=g.id
LEFT JOIN tbl_return_request_origins ro ON ro.request_id=ca.request_id
LEFT JOIN tbl_plan_stops ps ON (ca.id IS NOT NULL AND ps.id=ca.plan_stop_id)
 OR (ca.id IS NULL AND ps.trip_id=r.plan_trip_id AND ps.order_id=g.order_id AND ps.stop_type=g.stop_type)
WHERE g.id = %s
"""

# App del chofer: el conductor enlazado al usuario, sus viajes en tránsito y sus viajes por iniciar.
DRIVER_BY_USER_SQL = "SELECT id FROM tbl_drivers WHERE app_user_id = %s"

MY_ROUTES_SQL = f"""
SELECT {VIAJE_COLUMNS} {VIAJE_JOINS}
WHERE r.organization_id = %s AND r.driver_id = %s AND lower(r.status) = ANY(%s) AND {OPEN_IN_PLAN}
ORDER BY sort_at DESC LIMIT 10
"""

MY_PLANNED_SQL = """
SELECT pt.id AS plan_trip_id, rp.plan_date, pt.delivery_zone, v.plate, d.full_name AS driver_name,
       pt.total_weight, pt.sequence_order
FROM tbl_plan_trips pt
JOIN tbl_route_plans rp ON rp.id = pt.plan_id
LEFT JOIN tbl_vehicles v ON v.id = pt.vehicle_id
LEFT JOIN tbl_drivers d ON d.id = pt.driver_id
WHERE rp.organization_id = %s AND pt.driver_id = %s AND rp.status = 'confirmed' AND pt.status = 'pending'
  AND rp.plan_date >= %s
  AND NOT EXISTS (SELECT 1 FROM tbl_routes r WHERE r.plan_trip_id = pt.id)
ORDER BY rp.plan_date, pt.sequence_order
LIMIT 10
"""

MY_PLANNED_STOPS_SQL = """
SELECT ps.trip_id, ps.stop_order, o.id AS order_id, o.order_number, o.invoice_number, o.total_items, CASE WHEN ps.stop_type='collection' THEN ps.weight ELSE o.total_weight END AS total_weight,
       COALESCE(ro.snapshot->>'address',o.delivery_address) AS delivery_address, COALESCE(ro.snapshot->>'city',o.delivery_city) AS delivery_city,
       COALESCE((ro.snapshot->>'latitude')::numeric,o.delivery_latitude,ps.latitude) AS latitude, COALESCE((ro.snapshot->>'longitude')::numeric,o.delivery_longitude,ps.longitude) AS longitude,
       COALESCE(ro.snapshot->>'final_customer_name',dp.name,fc.name) AS customer_name, cu.name AS company_name,
       COALESCE(dp.contact_phone, fc.phone, cu.phone) AS customer_phone
FROM tbl_plan_stops ps
JOIN tbl_orders o ON o.id = ps.order_id
LEFT JOIN tbl_return_collection_allocations ca ON ca.plan_stop_id=ps.id
LEFT JOIN tbl_return_request_origins ro ON ro.request_id=ca.request_id
LEFT JOIN tbl_customers cu ON cu.id = o.customer_id
LEFT JOIN tbl_final_customers fc ON fc.id = o.final_customer_id
LEFT JOIN tbl_delivery_points dp ON dp.id = o.delivery_point_id
WHERE ps.trip_id = ANY(%s::uuid[])
ORDER BY ps.trip_id, ps.stop_order
"""

INSERT_CONSENT_SQL = """
INSERT INTO tbl_tracking_consents (organization_id, app_user_id, version, device_id)
VALUES (%s, %s, %s, %s)
ON CONFLICT (app_user_id, version) DO NOTHING
RETURNING consented_at
"""
CONSENT_SQL = "SELECT consented_at FROM tbl_tracking_consents WHERE app_user_id = %s AND version = %s"

UPDATE_GUIDE_SQL = """
UPDATE tbl_dispatch_guides
SET delivery_status = %s, status = %s, actual_arrival_time = %s, recipient_name = COALESCE(%s, recipient_name),
    notes = COALESCE(%s, notes), updated_at = now()
WHERE id = %s
"""

COUNT_DONE_SQL = f"""
SELECT count(*) FILTER (WHERE {_GUIDE_STATE} IN {DELIVERED_SQL} OR {_GUIDE_STATE} IN {FAILED_SQL}) AS done,
       count(*) FILTER (WHERE NOT ({_GUIDE_STATE} IN {DELIVERED_SQL} OR {_GUIDE_STATE} IN {FAILED_SQL})) AS pending
FROM tbl_dispatch_guides g WHERE g.route_id = %s
"""

SET_COMPLETED_STOPS_SQL = "UPDATE tbl_routes SET completed_stops = %s, updated_at = now() WHERE id = %s"

INSERT_EVIDENCE_SQL = """
INSERT INTO tbl_tracking_evidences (organization_id, route_id, dispatch_guide_id, kind, storage_key, mime_type,
                                size_bytes, captured_at, latitude, longitude, client_id, created_by)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
ON CONFLICT (storage_key) DO NOTHING
RETURNING id
"""
SET_GUIDE_PHOTO_SQL = "UPDATE tbl_dispatch_guides SET photo_url = %s, updated_at = now() WHERE id = %s"
SET_GUIDE_SIGNATURE_SQL = "UPDATE tbl_dispatch_guides SET signature_url = %s, updated_at = now() WHERE id = %s"

# Última posición de VARIOS viajes en una sentencia. `values` = una tupla "(...)" por viaje (LAST_POSITION_ROW).
LAST_POSITION_ROW = "(" + ", ".join(["%s"] * 8) + ")"
UPSERT_LAST_POSITIONS_SQL = """
INSERT INTO tbl_tracking_last_positions AS tracking_last_positions (route_id, organization_id, latitude, longitude, speed_mps, heading_deg,
                                     battery_pct, recorded_at)
VALUES {values}
ON CONFLICT (route_id) DO UPDATE
SET latitude = EXCLUDED.latitude, longitude = EXCLUDED.longitude, speed_mps = EXCLUDED.speed_mps,
    heading_deg = EXCLUDED.heading_deg, battery_pct = EXCLUDED.battery_pct,
    recorded_at = EXCLUDED.recorded_at, updated_at = now()
WHERE tracking_last_positions.recorded_at <= EXCLUDED.recorded_at
"""

POSITION_COLUMNS = ("organization_id, route_id, vehicle_id, driver_id, device_id, client_id, latitude, longitude, "
                    "accuracy_m, speed_mps, heading_deg, battery_pct, is_mock, recorded_at")
POSITION_PLACEHOLDERS = "(" + ", ".join(["%s"] * 14) + ")"

# --- vista del cliente (rol Cliente): SOLO las paradas de su punto de entrega -----------------------------------
# El vínculo usuario → punto está en tracking_client_access (m07). Una parada es del cliente si su pedido apunta a
# su punto de entrega o, cuando el vínculo es al cliente destino, a ese cliente destino.
CLIENT_ORDER_MATCH = """
JOIN tracking_client_access a ON a.app_user_id = %s AND a.organization_id = %s
 AND ((a.delivery_point_id IS NOT NULL AND o.delivery_point_id = a.delivery_point_id)
   OR (a.final_customer_id IS NOT NULL AND o.final_customer_id = a.final_customer_id))
"""

CLIENT_GUIDES_SQL = f"""
SELECT DISTINCT g.id, g.route_id, g.sequence_number, g.delivery_status, g.status, g.actual_arrival_time,
       g.planned_arrival_time, o.order_number, COALESCE(ro.snapshot->>'address',o.delivery_address) AS delivery_address, COALESCE(ro.snapshot->>'city',o.delivery_city) AS delivery_city,
       COALESCE(dp.name, fc.name) AS point_name,
       COALESCE((ro.snapshot->>'latitude')::numeric,o.delivery_latitude,ps.latitude) AS latitude,
       COALESCE((ro.snapshot->>'longitude')::numeric,o.delivery_longitude,ps.longitude) AS longitude,
       r.status AS route_status, r.departed_at, r.actual_end_time,
       lp.latitude AS last_lat, lp.longitude AS last_lng, lp.recorded_at AS last_position_at,
       v.arrived_at AS site_arrived_at, v.departed_at AS site_departed_at, v.dwell_seconds
FROM tbl_dispatch_guides g
JOIN tbl_routes r ON r.id = g.route_id
JOIN tbl_orders o ON o.id = g.order_id
{CLIENT_ORDER_MATCH}
LEFT JOIN tbl_final_customers fc ON fc.id = o.final_customer_id
LEFT JOIN tbl_delivery_points dp ON dp.id = o.delivery_point_id
LEFT JOIN tbl_return_collection_allocations ca ON ca.dispatch_guide_id=g.id
LEFT JOIN tbl_return_request_origins ro ON ro.request_id=ca.request_id
LEFT JOIN tbl_plan_stops ps ON (ca.id IS NOT NULL AND ps.id=ca.plan_stop_id)
 OR (ca.id IS NULL AND ps.trip_id=r.plan_trip_id AND ps.order_id=g.order_id AND ps.stop_type=g.stop_type)
LEFT JOIN tbl_tracking_last_positions lp ON lp.route_id = r.id
LEFT JOIN tracking_stop_visits v ON v.guide_id = g.id
WHERE r.organization_id = %s AND (lower(r.status) = ANY(%s) OR r.actual_end_time >= %s)
ORDER BY g.route_id, g.sequence_number
"""

# Entregas ya planificadas y confirmadas para hoy que aún no tienen viaje en ruta: el cliente las ve como "listo".
CLIENT_PLANNED_SQL = f"""
SELECT ps.trip_id, ps.stop_order, o.order_number, COALESCE(ro.snapshot->>'address',o.delivery_address) AS delivery_address, COALESCE(ro.snapshot->>'city',o.delivery_city) AS delivery_city,
       COALESCE(dp.name, fc.name) AS point_name, rp.plan_date
FROM tbl_plan_stops ps
JOIN tbl_orders o ON o.id = ps.order_id
{CLIENT_ORDER_MATCH}
LEFT JOIN tbl_return_collection_allocations ca ON ca.plan_stop_id=ps.id
LEFT JOIN tbl_return_request_origins ro ON ro.request_id=ca.request_id
JOIN tbl_plan_trips pt ON pt.id = ps.trip_id
JOIN tbl_route_plans rp ON rp.id = pt.plan_id
LEFT JOIN tbl_countries co ON co.id = rp.country_id
LEFT JOIN tbl_final_customers fc ON fc.id = o.final_customer_id
LEFT JOIN tbl_delivery_points dp ON dp.id = o.delivery_point_id
WHERE rp.organization_id = %s AND rp.status = 'confirmed' AND pt.status = 'pending'
  AND rp.plan_date = (now() AT TIME ZONE coalesce(co.timezone, 'America/Costa_Rica'))::date
  AND NOT EXISTS (SELECT 1 FROM tbl_routes r WHERE r.plan_trip_id = pt.id)
ORDER BY rp.plan_date, ps.stop_order
"""

LOCK_COLLECTION_PLAN_TRIP_SQL = """
SELECT t.id FROM tbl_plan_trips t JOIN tbl_route_plans p ON p.id=t.plan_id
WHERE t.id=%s AND p.organization_id=%s FOR UPDATE OF t
"""
BIND_COLLECTION_SQL = "SELECT bind_return_collection_v2(%s::uuid,%s::uuid,%s::uuid,%s::uuid,%s::uuid,%s::uuid)"
