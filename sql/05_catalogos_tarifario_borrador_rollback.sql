-- ROLLBACK de 05_catalogos_tarifario_borrador.sql: elimina catalogos license_types/tariff_types, sus FK, columnas de carriers/rates y clientes COFERSA/EPA sembrados.
BEGIN;

COMMENT ON TABLE customers IS NULL;

-- ponytail: se borran por codigo; si COFERSA/EPA ya existian antes de la migracion (la migracion no los insertaba en ese caso), excluirlos manualmente.
DELETE FROM customers c
USING organizations o, countries co
WHERE c.organization_id = o.id AND c.country_id = co.id
  AND o.name = 'Transportes OLO' AND co.code = 'CR'
  AND c.code IN ('COFERSA', 'EPA');

ALTER TABLE rates DROP COLUMN IF EXISTS occupancy_pct;
ALTER TABLE rates DROP COLUMN IF EXISTS tariff_type_id;
DROP TABLE IF EXISTS tariff_types;

-- IRREVERSIBLE (parcial): el UPDATE de drivers.license_type_id se pierde al borrar la columna, pero se puede reconstruir desde drivers.license_type (texto libre conservado).
ALTER TABLE drivers DROP COLUMN IF EXISTS license_type_id;
DROP TABLE IF EXISTS license_types;

ALTER TABLE carriers DROP COLUMN IF EXISTS softland_code;
ALTER TABLE carriers DROP COLUMN IF EXISTS payment_account;
-- IRREVERSIBLE: los valores guardados en carriers.payment_account/softland_code se pierden; restaurar desde backup/snapshot de Aurora

COMMIT;
