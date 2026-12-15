-- ROLLBACK de 03_fase3_plantillas.sql: elimina la tabla pricing_templates (y su politica RLS).
BEGIN;

DROP TABLE IF EXISTS pricing_templates;

COMMIT;
