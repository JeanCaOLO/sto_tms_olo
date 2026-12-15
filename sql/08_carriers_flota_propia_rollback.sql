-- ROLLBACK de 08_carriers_flota_propia.sql: quita carriers.is_flota_propia.
-- IRREVERSIBLE: se pierde la marca de flota propia ya asignada a cada transportista; restaurar desde backup/snapshot de Aurora
BEGIN;

COMMENT ON COLUMN carriers.is_flota_propia IS NULL;
ALTER TABLE carriers DROP COLUMN IF EXISTS is_flota_propia;

COMMIT;
