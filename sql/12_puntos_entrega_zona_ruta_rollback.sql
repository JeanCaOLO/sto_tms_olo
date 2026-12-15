-- ROLLBACK de 12_puntos_entrega_zona_ruta.sql: quita zone_id/route_code/wms_zone_code de delivery_points y sus indices.
-- IRREVERSIBLE: se pierde la zona/ruta WMS ya cargada en los puntos de entrega (Cofersa); se puede reingestar desde el WMS (delivery_points_csv.py) o restaurar desde backup/snapshot de Aurora
BEGIN;

DROP INDEX IF EXISTS delivery_points_final_customer_external_code_key;
DROP INDEX IF EXISTS delivery_points_zone_id_idx;
ALTER TABLE delivery_points DROP COLUMN IF EXISTS wms_zone_code;
ALTER TABLE delivery_points DROP COLUMN IF EXISTS route_code;
ALTER TABLE delivery_points DROP COLUMN IF EXISTS zone_id;

COMMIT;
