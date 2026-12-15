-- ROLLBACK de 46_proformas.sql: elimina las tablas tarifas_proforma* (con sus triggers/grants/auditoria), el registro en audit.tracked_tables y el modulo 'tarifas.proformas'.
-- Basado en el ROLLBACK de TMS-Backend/sql/017_tarifas_proformas.sql, ampliado con el registro de auditoria que esta migracion si hace.
-- Revertir antes las migraciones que dependen de estas tablas (p. ej. tarifas_proforma_claims, sql/51).
-- IRREVERSIBLE: se pierden proformas, sus liquidaciones agrupadas, fases/decisiones, flujo y configuracion de correo; restaurar desde backup/snapshot de Aurora
BEGIN;

DELETE FROM audit.tracked_tables WHERE table_name LIKE 'tarifas\_proforma%';

DROP TABLE IF EXISTS tarifas_proforma_email_config;
DROP TABLE IF EXISTS tarifas_proforma_flow_phases;
DROP TABLE IF EXISTS tarifas_proforma_phases;
DROP TABLE IF EXISTS tarifas_proforma_items;
DROP TABLE IF EXISTS tarifas_proformas;

-- role_permissions del modulo se borran por ON DELETE CASCADE.
DELETE FROM app_modules WHERE key = 'tarifas.proformas';

COMMIT;
