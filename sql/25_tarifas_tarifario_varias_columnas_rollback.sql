-- ROLLBACK de 25_tarifas_tarifario_varias_columnas.sql: elimina value_columns y extra_values de los tarifarios.
-- IRREVERSIBLE: se pierden las columnas de valor adicionales de los tarifarios (los valores principales en amount se conservan); restaurar desde backup/snapshot de Aurora
BEGIN;

ALTER TABLE tarifas_rate_table_rows DROP COLUMN IF EXISTS extra_values;
ALTER TABLE tarifas_rate_tables DROP COLUMN IF EXISTS value_columns;

COMMIT;
