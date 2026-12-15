-- ROLLBACK de 07_wms_expediciones_staging.sql: elimina la tabla de staging wms_expediciones (y sus indices).
-- IRREVERSIBLE: las expediciones WMS ingeridas se pierden; son re-ingestables desde el WMS, o restaurar desde backup/snapshot de Aurora
BEGIN;

DROP TABLE IF EXISTS wms_expediciones;

COMMIT;
