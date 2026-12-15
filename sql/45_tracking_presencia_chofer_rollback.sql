-- ROLLBACK de 45_tracking_presencia_chofer.sql: elimina driver_presence y tracking_events.client_id (con su indice unico).
-- Reutiliza el ROLLBACK de TMS-Backend/sql/016_tracking_presencia_chofer.sql.
-- NOTA: si la app movil ya aplico m03_driver_presence.sql, esta tabla tambien la usa la app; coordinar antes de borrarla.
-- IRREVERSIBLE: se pierde la presencia de choferes y los client_id de eventos (la idempotencia de reenvios desde la cola offline); restaurar desde backup/snapshot de Aurora
BEGIN;

DROP INDEX IF EXISTS ux_tracking_events_client;
DROP INDEX IF EXISTS idx_tracking_events_client;
ALTER TABLE tracking_events DROP COLUMN IF EXISTS client_id;
DROP TABLE IF EXISTS driver_presence;

COMMIT;
