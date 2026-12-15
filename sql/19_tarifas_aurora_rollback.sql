-- ROLLBACK de 19_tarifas_aurora.sql: elimina vistas tarifas_v_*, tablas tarifas_*, trigger/funcion append-only y su registro en audit.tracked_tables.
-- Los GRANT a tms_app y los triggers audit_row_change desaparecen junto con las tablas/vistas.
-- IRREVERSIBLE: se pierden las liquidaciones, reglas, estructuras de costo y la bitacora tarifas_audit_log, incluida la siembra CR (CSET_CR, MP_CR); restaurar desde backup/snapshot de Aurora
BEGIN;

DROP VIEW IF EXISTS tarifas_v_devoluciones;
DROP VIEW IF EXISTS tarifas_v_viajes;

DELETE FROM audit.tracked_tables
 WHERE module_key = 'tarifas' AND table_name LIKE 'tarifas\_%';

DROP TRIGGER IF EXISTS tarifas_audit_log_append_only ON tarifas_audit_log;

DROP TABLE IF EXISTS tarifas_outsourced_cost_rates;
DROP TABLE IF EXISTS tarifas_own_cost_params;
DROP TABLE IF EXISTS tarifas_rate_table_rows;
DROP TABLE IF EXISTS tarifas_rate_tables;
DROP TABLE IF EXISTS tarifas_cost_structure_rows;
DROP TABLE IF EXISTS tarifas_cost_structures;
DROP TABLE IF EXISTS tarifas_settlements;
DROP TABLE IF EXISTS tarifas_party_variables;
DROP TABLE IF EXISTS tarifas_pricing_rules;
DROP TABLE IF EXISTS tarifas_pricing_templates;
DROP TABLE IF EXISTS tarifas_zone_groups;
DROP TABLE IF EXISTS tarifas_country_settings;
DROP TABLE IF EXISTS tarifas_margin_policies;
DROP TABLE IF EXISTS tarifas_audit_log;
DROP TABLE IF EXISTS tarifas_settlement_parties;

DROP FUNCTION IF EXISTS tarifas_forbid_change();

COMMIT;
