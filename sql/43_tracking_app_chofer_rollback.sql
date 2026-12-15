-- ROLLBACK de 43_tracking_app_chofer.sql: elimina tracking_consents, los permisos create/edit de tracking del rol Chofer y tracking_events.distance_m.
-- Basado en TMS-Backend/sql/014_tracking_app_chofer.sql; se borran solo create/edit porque el permiso view de Chofer lo siembra sql/15 (no esta migracion).
-- IRREVERSIBLE: se pierden los consentimientos de ubicacion de los choferes (registro legal) y tracking_events.distance_m; restaurar desde backup/snapshot de Aurora
BEGIN;

DROP TABLE IF EXISTS tracking_consents;

DELETE FROM role_permissions
 WHERE module_key = 'tracking' AND action IN ('create', 'edit')
   AND role_id IN (SELECT id FROM roles WHERE name = 'Chofer');

ALTER TABLE tracking_events DROP COLUMN IF EXISTS distance_m;

COMMIT;
