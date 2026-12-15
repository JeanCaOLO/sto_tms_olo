-- ROLLBACK de 42_tracking_revisiones.sql: elimina tracking_reviews y su registro de auditoria.
-- Reutiliza el ROLLBACK de TMS-Backend/sql/013_tracking_revisiones.sql.
-- IRREVERSIBLE: se pierden las revisiones de viajes (quien/cuando/nota); restaurar desde backup/snapshot de Aurora
BEGIN;

DROP TRIGGER IF EXISTS audit_row_change ON public.tracking_reviews;
DELETE FROM audit.tracked_tables WHERE table_name = 'tracking_reviews';
DROP TABLE IF EXISTS tracking_reviews;

COMMIT;
