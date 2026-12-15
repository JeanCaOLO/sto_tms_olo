-- ROLLBACK de 40_tracking_vivo.sql: elimina tracking_evidences/tracking_last_positions/tracking_positions, su registro de auditoria y routes.plan_trip_id.
-- Reutiliza el ROLLBACK de TMS-Backend/sql/011_tracking_vivo.sql (mismos objetos; aqui con nombres ix_/ux_ previos al estandar idx_ de sql/59).
-- IRREVERSIBLE: se pierden las posiciones GPS, ultimas posiciones, evidencias de entrega (las llaves S3 quedan huerfanas) y el vinculo routes.plan_trip_id; restaurar desde backup/snapshot de Aurora
BEGIN;

DROP TRIGGER IF EXISTS audit_row_change ON public.tracking_evidences;
DELETE FROM audit.tracked_tables WHERE table_name = 'tracking_evidences';
DROP TABLE IF EXISTS tracking_evidences;
DROP TABLE IF EXISTS tracking_last_positions;
DROP TABLE IF EXISTS tracking_positions;
DROP INDEX IF EXISTS ux_routes_plan_trip;
DROP INDEX IF EXISTS idx_routes_plan_trip;
ALTER TABLE routes DROP COLUMN IF EXISTS plan_trip_id;

COMMIT;
