-- ROLLBACK de 34_zonas_geocerca.sql: restaura los nombres "NN · ..." de las zonas de CR, elimina triggers/funciones de asignacion por mapa y las columnas geofence/color (zones) y zone_source (delivery_points).
-- La extension postgis NO se elimina (puede ser usada por otros objetos; la migracion hacia CREATE EXTENSION IF NOT EXISTS).
-- IRREVERSIBLE: se pierden las geocercas dibujadas (zones.geofence/color) y el origen de zona (zone_source = manual/wms/map); delivery_points.zone_id recalculado por los triggers tampoco se restaura al valor previo; restaurar desde backup/snapshot de Aurora
-- NOTA: el rename asume el formato original "NN · Nombre" (sep. ' · ') con NN = zones.code, tal como lo documentaba la migracion.
BEGIN;

-- Nombre de zona: "Z1 · Casco Central" -> "01 · Casco Central" (el codigo no cambio).
UPDATE zones z
SET name = z.code || ' · ' || substring(z.name FROM '^Z\d+ · (.*)$'),
    updated_at = now()
FROM countries c
WHERE c.id = z.country_id AND c.code = 'CR' AND z.code ~ '^\d+$'
  AND z.name ~ '^Z\d+ · ';

DROP TRIGGER IF EXISTS addresses_reassign_point_trg ON addresses;
DROP TRIGGER IF EXISTS zones_reassign_points_trg ON zones;
DROP TRIGGER IF EXISTS delivery_points_zone_source_trg ON delivery_points;

DROP FUNCTION IF EXISTS addresses_reassign_point();
DROP FUNCTION IF EXISTS zones_reassign_points();
DROP FUNCTION IF EXISTS delivery_points_zone_source();
DROP FUNCTION IF EXISTS assign_zones_by_map(uuid, uuid);
DROP FUNCTION IF EXISTS zone_for_point(uuid, numeric, numeric);

ALTER TABLE delivery_points DROP CONSTRAINT IF EXISTS delivery_points_zone_source_check;
ALTER TABLE delivery_points DROP COLUMN IF EXISTS zone_source;

ALTER TABLE zones DROP CONSTRAINT IF EXISTS zones_geofence_geojson_check;
ALTER TABLE zones DROP COLUMN IF EXISTS color;
ALTER TABLE zones DROP COLUMN IF EXISTS geofence;

COMMIT;
