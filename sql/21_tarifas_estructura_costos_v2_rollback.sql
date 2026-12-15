-- ROLLBACK de 21_tarifas_estructura_costos_v2.sql: quita columnas de estructura v2, restaura party_id NOT NULL y recrea tarifas_own_cost_params (vacia, como estaba al migrar).
-- Se detiene si existen estructuras por defecto del pais (party_id NULL): no se borran datos; eliminarlas o asignarles party_id antes.
-- IRREVERSIBLE: se pierden params y las columnas de componentes repetitivos (cost_group, frequency, frequency_qty, unit_qty, cost_per_km, truck_type) de las filas de costos; restaurar desde backup/snapshot de Aurora
BEGIN;

DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM tarifas_cost_structures WHERE party_id IS NULL) THEN
    RAISE EXCEPTION 'Hay tarifas_cost_structures con party_id NULL (estructura por defecto del pais): eliminarlas o asignarles party antes de revertir';
  END IF;
END $$;

CREATE TABLE IF NOT EXISTS tarifas_own_cost_params (
  id text PRIMARY KEY,
  country_id uuid NOT NULL,
  cost_per_km numeric NOT NULL,
  depreciation_per_km numeric NOT NULL,
  driver_daily numeric NOT NULL,
  CONSTRAINT tarifas_own_cost_params_country_id_fkey FOREIGN KEY (country_id) REFERENCES countries (id) ON DELETE RESTRICT
);
CREATE INDEX IF NOT EXISTS tarifas_own_cost_params_country_id_idx ON tarifas_own_cost_params (country_id);

ALTER TABLE tarifas_cost_structure_rows
  DROP COLUMN IF EXISTS truck_type,
  DROP COLUMN IF EXISTS cost_per_km,
  DROP COLUMN IF EXISTS unit_qty,
  DROP COLUMN IF EXISTS frequency_qty,
  DROP COLUMN IF EXISTS frequency,
  DROP COLUMN IF EXISTS cost_group;

ALTER TABLE tarifas_cost_structures DROP COLUMN IF EXISTS params;
ALTER TABLE tarifas_cost_structures ALTER COLUMN party_id SET NOT NULL;

-- Permisos y registro de auditoria de la tabla recreada (como en sql/19 secciones 3 y 4).
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'tms_app') THEN
    GRANT SELECT, INSERT, UPDATE, DELETE ON public.tarifas_own_cost_params TO tms_app;
  END IF;
  IF to_regclass('audit.tracked_tables') IS NOT NULL THEN
    INSERT INTO audit.tracked_tables (table_name, module_key, id_column, masked_columns)
    VALUES ('tarifas_own_cost_params', 'tarifas', 'id', '{}')
    ON CONFLICT (table_name) DO NOTHING;
    DROP TRIGGER IF EXISTS audit_row_change ON public.tarifas_own_cost_params;
    CREATE TRIGGER audit_row_change AFTER INSERT OR UPDATE OR DELETE ON public.tarifas_own_cost_params
      FOR EACH ROW EXECUTE FUNCTION audit.capture_row_change();
  END IF;
END $$;

COMMIT;
