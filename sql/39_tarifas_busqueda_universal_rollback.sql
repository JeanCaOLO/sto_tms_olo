-- ROLLBACK de 39_tarifas_busqueda_universal.sql: elimina los indices trigram de busqueda universal.
-- La extension pg_trgm NO se elimina (puede ser usada por otros objetos).
BEGIN;

DROP INDEX IF EXISTS customers_name_trgm;
DROP INDEX IF EXISTS orders_order_number_trgm;
DROP INDEX IF EXISTS dispatch_guides_guide_number_trgm;

COMMIT;
