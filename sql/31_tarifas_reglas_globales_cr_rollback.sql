-- ROLLBACK de 31_tarifas_reglas_globales_cr.sql: elimina las 4 reglas BASE globales de Costa Rica sembradas.
-- IRREVERSIBLE: la migracion desactivo TODAS las reglas existentes (UPDATE active=false) sin guardar cuales estaban activas; no se pueden reactivar automaticamente. Reactivar manualmente desde Reglas Tarifa o restaurar desde backup/snapshot de Aurora
BEGIN;

DELETE FROM tarifas_pricing_rules
 WHERE id IN ('RULE_CR_GLOBAL_BASE_KM', 'RULE_CR_GLOBAL_BASE_UNIDAD',
              'RULE_CR_GLOBAL_BASE_VOLUMEN', 'RULE_CR_GLOBAL_BASE_FIJA');

COMMIT;
