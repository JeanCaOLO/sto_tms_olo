-- ROLLBACK de 15_matriz_permisos_roles.sql: elimina role_countries, role_permissions, roles.all_countries y el catalogo app_modules (con la siembra de modulos y permisos).
-- IRREVERSIBLE: se pierden los permisos por rol y paises por rol editados despues de la siembra, y roles.all_countries; restaurar desde backup/snapshot de Aurora
BEGIN;

DROP TABLE IF EXISTS role_countries;
DROP TABLE IF EXISTS role_permissions;
ALTER TABLE roles DROP COLUMN IF EXISTS all_countries;
DROP TABLE IF EXISTS app_modules;

COMMIT;
