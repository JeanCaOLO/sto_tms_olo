-- ROLLBACK de 37_tarifas_reglas_base_por_tercero.sql: elimina las reglas BASE por tercero (RULE_PARTY_{KM|UNIDAD|VOLUMEN|FIJA}_<carrier>) y los perfiles creados por la migracion que no tengan otros datos asociados.
-- IRREVERSIBLE: el paso 3 de la migracion ACTIVO reglas BASE de tercero que estaban desactivadas (UPDATE active=true) sin guardar cuales; no se pueden volver a desactivar automaticamente; restaurar desde backup/snapshot de Aurora
-- NOTA: las reglas se borran por id aunque se hayan editado despues; los perfiles solo si conservan la nota de creacion y no tienen reglas restantes, estructuras de costo, tarifarios, variables ni liquidaciones (evita el cascade).
BEGIN;

DELETE FROM tarifas_pricing_rules
 WHERE id ~ '^RULE_PARTY_(KM|UNIDAD|VOLUMEN|FIJA)_'
   AND scope = 'PARTY' AND stage = 'BASE';

DELETE FROM tarifas_settlement_parties p
 WHERE p.notes = 'Perfil creado por sql/37 (reglas BASE por tercero)'
   AND NOT EXISTS (SELECT 1 FROM tarifas_pricing_rules x WHERE x.party_id = p.id)
   AND NOT EXISTS (SELECT 1 FROM tarifas_cost_structures x WHERE x.party_id = p.id)
   AND NOT EXISTS (SELECT 1 FROM tarifas_rate_tables x WHERE x.party_id = p.id)
   AND NOT EXISTS (SELECT 1 FROM tarifas_party_variables x WHERE x.party_id = p.id)
   AND NOT EXISTS (SELECT 1 FROM tarifas_settlements x WHERE x.party_id = p.id);

COMMIT;
