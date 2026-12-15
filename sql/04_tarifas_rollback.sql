-- ROLLBACK de 04_tarifas.sql: elimina las tablas propias del tarifador (tarifas_*) definidas en el DDL generado.
-- NOTA: 19_tarifas_aurora.sql crea una copia de varias de estas tablas; revertir primero las migraciones posteriores (19..., 20+, 45, 46, ...) y luego esta.
BEGIN;

DROP TABLE IF EXISTS tarifas_proforma_items;
DROP TABLE IF EXISTS tarifas_proforma_phases;
DROP TABLE IF EXISTS tarifas_proforma_claims;
DROP TABLE IF EXISTS tarifas_proformas;
DROP TABLE IF EXISTS tarifas_proforma_flow_phases;
DROP TABLE IF EXISTS tarifas_proforma_email_config;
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
DROP TABLE IF EXISTS tarifas_trip_order_marks;
DROP TABLE IF EXISTS tarifas_trip_tender_awards;
DROP TABLE IF EXISTS tarifas_audit_log;
DROP TABLE IF EXISTS tarifas_settlement_parties;

COMMIT;
