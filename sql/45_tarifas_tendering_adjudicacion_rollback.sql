-- ROLLBACK de 45_tarifas_tendering_adjudicacion.sql: elimina la tabla tarifas_trip_tender_awards (y sus indices).
-- IRREVERSIBLE: se pierden las adjudicaciones de tendering por viaje (montos base de los viajes TENDERING); restaurar desde backup/snapshot de Aurora
BEGIN;

DROP TABLE IF EXISTS tarifas_trip_tender_awards;

COMMIT;
