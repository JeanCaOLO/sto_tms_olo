-- ROLLBACK de 35_contratos_dimensiones_contacto_forma_pago.sql: quita columnas/constraints de contrato y forma de pago (carriers), contenedor (vehicles) y contact_phone (delivery_points).
-- IRREVERSIBLE: se pierden contract_expiry, contract_file_key, rate_type, container_* y contact_phone cargados; restaurar desde backup/snapshot de Aurora
BEGIN;

ALTER TABLE delivery_points DROP COLUMN IF EXISTS contact_phone;

ALTER TABLE vehicles DROP CONSTRAINT IF EXISTS vehicles_container_dimensions_check;
ALTER TABLE vehicles DROP CONSTRAINT IF EXISTS vehicles_container_unit_check;
ALTER TABLE vehicles DROP COLUMN IF EXISTS container_unit;
ALTER TABLE vehicles DROP COLUMN IF EXISTS container_length;
ALTER TABLE vehicles DROP COLUMN IF EXISTS container_height;
ALTER TABLE vehicles DROP COLUMN IF EXISTS container_width;

ALTER TABLE carriers DROP CONSTRAINT IF EXISTS carriers_rate_type_check;
ALTER TABLE carriers DROP COLUMN IF EXISTS rate_type;
ALTER TABLE carriers DROP COLUMN IF EXISTS contract_file_key;
ALTER TABLE carriers DROP COLUMN IF EXISTS contract_expiry;

COMMIT;
