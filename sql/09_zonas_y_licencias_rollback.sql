-- ROLLBACK de 09_zonas_y_licencias.sql: devuelve zones a route_types (sin country_id/code), elimina la vista de compatibilidad y restaura la unicidad global de driver_license_types.code.
-- Revertir antes 10_licencias_costa_rica.sql (si no, el UNIQUE(code) global puede fallar por codigos repetidos entre paises).
-- IRREVERSIBLE (parcial): se pierden zones.country_id y zones.code (derivados del nombre "NN · ..." y del pais CR); restaurar desde backup/snapshot de Aurora si se editaron a mano
BEGIN;

-- 3. Licencias
DROP INDEX IF EXISTS driver_license_types_country_code_key;
ALTER TABLE driver_license_types ALTER COLUMN country_id DROP NOT NULL;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'license_types_code_key') THEN
    ALTER TABLE driver_license_types ADD CONSTRAINT license_types_code_key UNIQUE (code);
  END IF;
END $$;

-- 2. Compatibilidad
DROP VIEW IF EXISTS route_types;

-- 1. Zonas
DROP INDEX IF EXISTS zones_country_id_idx;
DROP INDEX IF EXISTS zones_country_code_key;
ALTER TABLE zones DROP COLUMN IF EXISTS code;
ALTER TABLE zones DROP COLUMN IF EXISTS country_id;

ALTER TABLE zones RENAME CONSTRAINT zones_organization_id_fkey TO route_types_organization_id_fkey;
ALTER TABLE zones RENAME CONSTRAINT zones_status_check TO route_types_status_check;
ALTER TABLE zones RENAME CONSTRAINT zones_pkey TO route_types_pkey;
ALTER TABLE zones RENAME TO route_types;

COMMIT;
