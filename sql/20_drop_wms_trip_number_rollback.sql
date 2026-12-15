-- ROLLBACK de 20_drop_wms_trip_number.sql: vuelve a agregar orders.wms_trip_number (varchar nullable) con su comentario.
-- IRREVERSIBLE: los valores que tenia la columna al borrarse no se recuperan (la columna queda en NULL); restaurar desde backup/snapshot de Aurora o recargar desde EFLOW
BEGIN;

ALTER TABLE orders ADD COLUMN IF NOT EXISTS wms_trip_number varchar;
COMMENT ON COLUMN orders.wms_trip_number IS
  'Número de viaje del WMH (WMS EFLOW: EXPEDICIONESCABECERA.NUMEROVIAJEWMH = journey_orders.journey_id). Puede ser NULL.';

COMMIT;
