-- ROLLBACK de 19_wms_guia_viaje_en_pedidos.sql: elimina order_items.guia_fiscal y orders.wms_trip_number.
-- Los GRANT a tms_app de la migracion no se revocan: son subconjunto de los de sql/18 (que ademas da DELETE) y revocarlos romperia el acceso de la aplicacion.
-- IRREVERSIBLE: se pierden los valores de guia_fiscal y wms_trip_number; son re-cargables desde EFLOW (loader) o restaurar desde backup/snapshot de Aurora
BEGIN;

ALTER TABLE orders DROP COLUMN IF EXISTS wms_trip_number;
ALTER TABLE order_items DROP COLUMN IF EXISTS guia_fiscal;

COMMIT;
