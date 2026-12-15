-- ROLLBACK de 22_tarifas_config_modulo_permisos.sql: elimina el modulo 'tarifas.config' de app_modules.
-- Los permisos de role_permissions para ese modulo se borran por ON DELETE CASCADE (eran asignaciones manuales; se pierden).
BEGIN;

DELETE FROM app_modules WHERE key = 'tarifas.config';

COMMIT;
