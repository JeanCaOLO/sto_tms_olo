-- ROLLBACK de 10_licencias_costa_rica.sql: quita las categorias CR sembradas (A1,A3,B1-B4,C1,C2), restaura A2 y reinserta B/A4/A5 segun sql/05.
-- NOTA: los DELETE fallan por FK si algun conductor/licencia ya referencia esas categorias (reasignarlos antes).
-- IRREVERSIBLE (parcial): los tipos B/A4/A5 que la migracion borro se reinsertan con los valores de sql/05 (nuevos ids); si habian sido referenciados no se borraron y ON CONFLICT los conserva.
BEGIN;

DELETE FROM driver_license_types t
USING countries c
WHERE c.id = t.country_id AND c.code = 'CR'
  AND t.code IN ('A1', 'A3', 'B1', 'B2', 'B3', 'B4', 'C1', 'C2');

-- A2 vuelve a su definicion original (sql/05).
UPDATE driver_license_types t
SET name = 'A2 — Pesado (carga)', description = NULL, orden = 2, vehicle_restrictions = NULL, updated_at = now()
FROM countries c
WHERE c.id = t.country_id AND c.code = 'CR' AND t.code = 'A2';

INSERT INTO driver_license_types (country_id, code, name, orden)
SELECT c.id, v.code, v.name, v.orden
FROM countries c
CROSS JOIN (VALUES
  ('B',  'B — Liviano (particular)', 1),
  ('A4', 'A4 — Pesado articulado',   3),
  ('A5', 'A5 — Articulados',         4)
) AS v(code, name, orden)
WHERE c.code = 'CR'
ON CONFLICT (country_id, code) DO NOTHING;

COMMIT;
