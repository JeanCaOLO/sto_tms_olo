-- ROLLBACK de 36_monto_tarifa_fija_y_zonas_gam_rural.sql: quita carriers.flat_rate_amount y reactiva las zonas GAM y RURAL de CR.
-- NOTA: la migracion solo desactivo las que no estaban inactivas, asi que se asume que ambas estaban 'active' antes.
-- IRREVERSIBLE: se pierden los montos de tarifa fija por transportista; restaurar desde backup/snapshot de Aurora
BEGIN;

UPDATE zones SET status = 'active', updated_at = now()
WHERE code IN ('GAM', 'RURAL')
  AND country_id = '22222222-2222-2222-2222-222222222221'
  AND status = 'inactive';

ALTER TABLE carriers DROP CONSTRAINT IF EXISTS carriers_flat_rate_amount_check;
ALTER TABLE carriers DROP COLUMN IF EXISTS flat_rate_amount;

COMMIT;
