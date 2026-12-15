-- ROLLBACK de 29_tarifas_settlement_date_text.sql: devuelve tarifas_settlements.settlement_date a `date` (estado que dejaba sql/28).
-- ADVERTENCIA: el backend desplegado envia la columna con ::text y falla con `date` (motivo de la migracion 29); revertir solo junto con el backend/manifiesto correspondiente.
-- Solo convierte si todos los valores son AAAA-MM-DD; si no, se detiene sin cambios. El indice solo-fecha tarifas_settlements_settlement_date_idx no se recrea (lo borraba sql/28).
BEGIN;

DO $$
BEGIN
  IF EXISTS (
    SELECT 1 FROM information_schema.columns
    WHERE table_schema = 'public' AND table_name = 'tarifas_settlements'
      AND column_name = 'settlement_date' AND data_type = 'text'
  ) THEN
    IF EXISTS (SELECT 1 FROM tarifas_settlements WHERE settlement_date !~ '^\d{4}-\d{2}-\d{2}$') THEN
      RAISE EXCEPTION 'tarifas_settlements.settlement_date tiene valores que no son AAAA-MM-DD: no se puede convertir a date';
    END IF;
    ALTER TABLE tarifas_settlements
      ALTER COLUMN settlement_date TYPE date USING settlement_date::date;
  END IF;
END $$;

COMMIT;
