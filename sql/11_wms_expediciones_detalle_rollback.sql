-- ROLLBACK de 11_wms_expediciones_detalle.sql: elimina wms_expediciones_detalle y las columnas viaje_asignado_at/viaje_asignado_por de wms_expediciones.
-- IRREVERSIBLE: se pierden las lineas de detalle y el sello de asignacion de viaje; restaurar desde backup/snapshot de Aurora
BEGIN;

COMMENT ON COLUMN wms_expediciones.numero_viaje_wmh IS NULL;
ALTER TABLE wms_expediciones DROP COLUMN IF EXISTS viaje_asignado_por;
ALTER TABLE wms_expediciones DROP COLUMN IF EXISTS viaje_asignado_at;
DROP TABLE IF EXISTS wms_expediciones_detalle;

COMMIT;
