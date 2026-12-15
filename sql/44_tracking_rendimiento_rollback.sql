-- ROLLBACK de 44_tracking_rendimiento.sql: elimina los indices de rendimiento de tracking y routes.departed_at.
-- Reutiliza el ROLLBACK de TMS-Backend/sql/015_tracking_rendimiento.sql (pg_trgm se deja instalada: puede usarla otro modulo).
-- IRREVERSIBLE: se pierde routes.departed_at (primera salida de la sede ya detectada; los viajes anteriores seguian con deteccion por posicion); restaurar desde backup/snapshot de Aurora
BEGIN;

DROP INDEX IF EXISTS ix_tracking_events_route_time;
DROP INDEX IF EXISTS idx_tracking_events_route_time;
DROP INDEX IF EXISTS ix_drivers_full_name_trgm;
DROP INDEX IF EXISTS idx_drivers_full_name_trgm;
DROP INDEX IF EXISTS ix_vehicles_plate_trgm;
DROP INDEX IF EXISTS idx_vehicles_plate_trgm;
DROP INDEX IF EXISTS ix_routes_route_number_trgm;
DROP INDEX IF EXISTS idx_routes_route_number_trgm;
DROP INDEX IF EXISTS ix_routes_org_sort;
DROP INDEX IF EXISTS idx_routes_org_sort;
DROP INDEX IF EXISTS ix_routes_status_lower;
DROP INDEX IF EXISTS idx_routes_status_lower;
ALTER TABLE routes DROP COLUMN IF EXISTS departed_at;

COMMIT;
