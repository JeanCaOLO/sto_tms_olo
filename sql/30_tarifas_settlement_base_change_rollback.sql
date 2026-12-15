-- ROLLBACK de 30_tarifas_settlement_base_change.sql: elimina tarifas_settlements.base_change.
-- IRREVERSIBLE: se pierde la auditoria de cambios de base (cual eligio, origen, quien y cuando) de las liquidaciones; restaurar desde backup/snapshot de Aurora
BEGIN;

ALTER TABLE tarifas_settlements DROP COLUMN IF EXISTS base_change;

COMMIT;
