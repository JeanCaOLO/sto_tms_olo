-- ROLLBACK de 06_fase1_multicountry_foundation.sql: elimina warehouses/addresses/final_customers/delivery_points/contacts/driver_licenses/user_scopes, revierte el renombre driver_license_types->license_types y quita las columnas multi-pais agregadas.
-- IRREVERSIBLE (parcial): el backfill de countries.timezone/locale/unit_system/date_format y customers/stores.warehouse_id se pierde al quitar las columnas (eran datos derivados); si algun valor de countries fue editado a mano, restaurar desde backup/snapshot de Aurora
-- IRREVERSIBLE (parcial): stores.is_origin tenia datos puestos por el backfill (true para todos); al borrar la columna se pierde cualquier ajuste posterior; restaurar desde backup/snapshot de Aurora
BEGIN;

DROP TABLE IF EXISTS user_scopes;
DROP TABLE IF EXISTS driver_licenses;

ALTER TABLE driver_license_types DROP COLUMN IF EXISTS validity_rules;
ALTER TABLE driver_license_types DROP COLUMN IF EXISTS vehicle_restrictions;
ALTER TABLE driver_license_types DROP COLUMN IF EXISTS country_id;
-- Solo renombra de vuelta si aun existe el nombre nuevo (guard por idempotencia).
DO $$
BEGIN
  IF to_regclass('public.driver_license_types') IS NOT NULL AND to_regclass('public.license_types') IS NULL THEN
    ALTER TABLE driver_license_types RENAME TO license_types;
  END IF;
END $$;

DROP TABLE IF EXISTS contacts;
DROP TABLE IF EXISTS delivery_points;
DROP TABLE IF EXISTS final_customers;
DROP TABLE IF EXISTS addresses;

ALTER TABLE stores DROP COLUMN IF EXISTS is_origin;
ALTER TABLE stores DROP COLUMN IF EXISTS warehouse_id;
DROP INDEX IF EXISTS customers_warehouse_id_code_key;
ALTER TABLE customers DROP COLUMN IF EXISTS warehouse_id;

DROP TABLE IF EXISTS warehouses;

ALTER TABLE countries DROP COLUMN IF EXISTS date_format;
ALTER TABLE countries DROP COLUMN IF EXISTS unit_system;
ALTER TABLE countries DROP COLUMN IF EXISTS locale;
ALTER TABLE countries DROP COLUMN IF EXISTS timezone;

COMMIT;
