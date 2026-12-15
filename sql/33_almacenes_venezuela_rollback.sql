-- ROLLBACK de 33_almacenes_venezuela.sql: reasigna FEBECA/SILLACA/BEVAL al almacen OLO-VN, lo reactiva y elimina los almacenes SAN-DIEGO y MICHELENA.
-- NOTA: asume que OLO-VN estaba activo antes de la migracion (era el unico almacen de VE, ver sql/32). El DELETE falla por FK si otras tablas ya usan los almacenes nuevos.
BEGIN;

UPDATE warehouses w
SET active = true, updated_at = now()
FROM countries c
WHERE c.id = w.country_id AND c.code = 'VN' AND w.code = 'OLO-VN';

UPDATE customers cu
SET warehouse_id = w.id, updated_at = now()
FROM warehouses w
JOIN countries c ON c.id = w.country_id AND c.code = 'VN'
WHERE w.code = 'OLO-VN'
  AND cu.organization_id = '11111111-1111-1111-1111-111111111111'
  AND cu.code IN ('FEBECA', 'SILLACA', 'BEVAL');

DELETE FROM warehouses w
USING countries c
WHERE c.id = w.country_id AND c.code = 'VN'
  AND w.organization_id = '11111111-1111-1111-1111-111111111111'
  AND w.code IN ('SAN-DIEGO', 'MICHELENA');

COMMIT;
