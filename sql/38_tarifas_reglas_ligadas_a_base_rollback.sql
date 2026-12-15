-- ROLLBACK de 38_tarifas_reglas_ligadas_a_base.sql: elimina base_method y applies_to_base (y sus constraints/comentarios) de tarifas_pricing_rules.
-- IRREVERSIBLE: se pierden base_method (derivable de la expresion) y applies_to_base (ligas de ajustes a formas de cobro cargadas por usuarios); sin applies_to_base todos los ajustes pasan a ser transversales; restaurar desde backup/snapshot de Aurora
BEGIN;

COMMENT ON COLUMN tarifas_pricing_rules.applies_to_base IS NULL;
COMMENT ON COLUMN tarifas_pricing_rules.base_method IS NULL;

ALTER TABLE tarifas_pricing_rules DROP CONSTRAINT IF EXISTS tarifas_pricing_rules_applies_to_base_check;
ALTER TABLE tarifas_pricing_rules DROP COLUMN IF EXISTS applies_to_base;
ALTER TABLE tarifas_pricing_rules DROP CONSTRAINT IF EXISTS tarifas_pricing_rules_base_method_check;
ALTER TABLE tarifas_pricing_rules DROP COLUMN IF EXISTS base_method;

COMMIT;
