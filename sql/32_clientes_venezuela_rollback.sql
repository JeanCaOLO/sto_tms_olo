-- ROLLBACK de 32_clientes_venezuela.sql: elimina los clientes FEBECA, SILLACA y BEVAL sembrados.
-- NOTA: falla por FK si ya tienen final_customers/pedidos asociados (revertir o limpiar esos datos antes).
BEGIN;

DELETE FROM customers
 WHERE organization_id = '11111111-1111-1111-1111-111111111111'
   AND code IN ('FEBECA', 'SILLACA', 'BEVAL');

COMMIT;
