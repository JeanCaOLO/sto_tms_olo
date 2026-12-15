-- ROLLBACK de 41_tracking_chofer_usuario.sql: elimina drivers.app_user_id y su indice unico.
-- Reutiliza el ROLLBACK de TMS-Backend/sql/012_tracking_chofer_usuario.sql.
-- IRREVERSIBLE: se pierde el vinculo conductor-usuario de la app movil; restaurar desde backup/snapshot de Aurora
BEGIN;

DROP INDEX IF EXISTS ux_drivers_app_user;
DROP INDEX IF EXISTS idx_drivers_app_user;
ALTER TABLE drivers DROP COLUMN IF EXISTS app_user_id;

COMMIT;
