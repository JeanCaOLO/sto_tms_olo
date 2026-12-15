-- ROLLBACK de 01_fase1_zonas_reglas.sql: elimina tablas de zonas/tasas/reglas de tarifa, columnas zone_id y columnas de desglose en settlements.
-- NOTA: asume que las tablas/columnas no existian antes de la migracion (usaba IF NOT EXISTS).
BEGIN;

ALTER TABLE settlements DROP COLUMN IF EXISTS dest_zone_id;
ALTER TABLE settlements DROP COLUMN IF EXISTS origin_zone_id;
ALTER TABLE settlements DROP COLUMN IF EXISTS warnings;
ALTER TABLE settlements DROP COLUMN IF EXISTS fx_used;
ALTER TABLE settlements DROP COLUMN IF EXISTS stage_subtotals;
ALTER TABLE settlements DROP COLUMN IF EXISTS discarded;
ALTER TABLE settlements DROP COLUMN IF EXISTS trace;

ALTER TABLE countries DROP COLUMN IF EXISTS ref_currency;
ALTER TABLE countries DROP COLUMN IF EXISTS overnight_threshold_hours;
ALTER TABLE countries DROP COLUMN IF EXISTS rounding_mode;
ALTER TABLE countries DROP COLUMN IF EXISTS rounding_decimals;

-- Las politicas RLS (*_org_isolation) se eliminan junto con sus tablas.
DROP TABLE IF EXISTS pricing_rules;
DROP TABLE IF EXISTS fx_rates;
DROP TABLE IF EXISTS zone_lane_rates;

ALTER TABLE stores DROP COLUMN IF EXISTS zone_id;
-- route_types puede ya no existir como tabla (sql/09 la renombra a zones); en ese caso se omite.
DO $$
BEGIN
  IF to_regclass('public.route_types') IS NOT NULL AND (SELECT relkind FROM pg_class WHERE oid = to_regclass('public.route_types')) = 'r' THEN
    ALTER TABLE route_types DROP COLUMN IF EXISTS zone_id;
  END IF;
END $$;

-- GUARD: sql/09 renombra route_types a `zones` (catalogo vivo, sin zone_group_id). Solo se borra
-- `zones` si tiene la forma de esta migracion (columna zone_group_id); si no, se conserva.
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM information_schema.columns
              WHERE table_schema = 'public' AND table_name = 'zones' AND column_name = 'zone_group_id') THEN
    DROP TABLE zones;
  END IF;
END $$;
DROP TABLE IF EXISTS zone_groups;

COMMIT;
