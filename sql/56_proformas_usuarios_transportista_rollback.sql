-- ROLLBACK de 56_proformas_usuarios_transportista.sql: quita permisos de tarifas.proformas de Transportista/Gerente, esos roles (si ningun usuario los usa) y app_users.carrier_id.
-- Reutiliza el ROLLBACK de TMS-Backend/sql/032_tarifas_proformas_usuarios_transportista.sql. Correr ANTES del rollback de sql/59 (nombres sin tbl_).
-- NOTA: si los roles 'Transportista'/'Gerente' existian antes de la migracion, tambien se borran aqui (la migracion no distingue); revisar antes de ejecutar.
-- IRREVERSIBLE: se pierde app_users.carrier_id (empresa transportista de cada usuario); restaurar desde backup/snapshot de Aurora
BEGIN;

DELETE FROM role_permissions
 WHERE module_key = 'tarifas.proformas'
   AND role_id IN (SELECT id FROM roles WHERE name IN ('Transportista', 'Gerente'));

DELETE FROM roles r
 WHERE r.name IN ('Transportista', 'Gerente')
   AND NOT EXISTS (SELECT 1 FROM app_users u WHERE u.role_id = r.id);

DROP INDEX IF EXISTS idx_app_user_carrier;
ALTER TABLE app_users DROP CONSTRAINT IF EXISTS fk_app_user_carrier;
ALTER TABLE app_users DROP COLUMN IF EXISTS carrier_id;

COMMIT;
