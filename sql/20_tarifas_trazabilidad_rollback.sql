-- ROLLBACK de 20_tarifas_trazabilidad.sql: elimina tarifas_settlements.rules_used.
-- IRREVERSIBLE: se pierde el snapshot de reglas usadas por cada liquidacion; restaurar desde backup/snapshot de Aurora
BEGIN;

ALTER TABLE tarifas_settlements DROP COLUMN IF EXISTS rules_used;

COMMIT;
