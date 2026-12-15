-- ROLLBACK de 23_tarifas_mercancia_y_reparto.sql: elimina la vista tarifas_v_viaje_cargas, las columnas cargo_value/allocation y recrea tarifas_outsourced_cost_rates (vacia, como estaba al migrar).
-- IRREVERSIBLE: se pierden cargo_value y allocation de las liquidaciones ya emitidas; restaurar desde backup/snapshot de Aurora
-- NOTA: la entrada de audit.tracked_tables de tarifas_own_cost_params que la migracion borro la repone el rollback de sql/21 (que recrea esa tabla).
BEGIN;

DROP VIEW IF EXISTS tarifas_v_viaje_cargas;

ALTER TABLE tarifas_settlements DROP COLUMN IF EXISTS allocation;
ALTER TABLE tarifas_settlements DROP COLUMN IF EXISTS cargo_value;

CREATE TABLE IF NOT EXISTS tarifas_outsourced_cost_rates (
  id text PRIMARY KEY,
  country_id uuid NOT NULL,
  carrier_id text NOT NULL,
  truck_type_id text NOT NULL,
  flat_rate numeric NOT NULL,
  CONSTRAINT tarifas_outsourced_cost_rates_country_id_fkey FOREIGN KEY (country_id) REFERENCES countries (id) ON DELETE RESTRICT,
  CONSTRAINT tarifas_outsourced_cost_rates_carrier_id_fkey FOREIGN KEY (carrier_id) REFERENCES tarifas_settlement_parties (id) ON DELETE RESTRICT
);
CREATE INDEX IF NOT EXISTS tarifas_outsourced_cost_rates_country_id_idx ON tarifas_outsourced_cost_rates (country_id);
CREATE INDEX IF NOT EXISTS tarifas_outsourced_cost_rates_carrier_id_idx ON tarifas_outsourced_cost_rates (carrier_id);

DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'tms_app') THEN
    GRANT SELECT, INSERT, UPDATE, DELETE ON public.tarifas_outsourced_cost_rates TO tms_app;
  END IF;
  IF to_regclass('audit.tracked_tables') IS NOT NULL THEN
    INSERT INTO audit.tracked_tables (table_name, module_key, id_column, masked_columns)
    VALUES ('tarifas_outsourced_cost_rates', 'tarifas', 'id', '{}')
    ON CONFLICT (table_name) DO NOTHING;
    DROP TRIGGER IF EXISTS audit_row_change ON public.tarifas_outsourced_cost_rates;
    CREATE TRIGGER audit_row_change AFTER INSERT OR UPDATE OR DELETE ON public.tarifas_outsourced_cost_rates
      FOR EACH ROW EXECUTE FUNCTION audit.capture_row_change();
  END IF;
END $$;

COMMIT;
