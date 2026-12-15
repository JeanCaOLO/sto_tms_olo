-- ROLLBACK de 13_tiendas_epa_a_puntos_entrega.sql: borra los puntos de entrega y direcciones creados para las tiendas EPA (external_code = stores.code, direccion con geocoding_provider 'stores').
-- NOTA: borra el punto aunque se haya editado despues; falla por FK si ya tiene contactos u otras referencias (reasignarlas antes). `stores` no se toca.
BEGIN;

CREATE TEMP TABLE epa_points_rb ON COMMIT DROP AS
  SELECT d.id, d.address_id
  FROM delivery_points d
  JOIN final_customers fc ON fc.id = d.final_customer_id
  JOIN customers c ON c.id = fc.customer_id AND c.code = 'EPA'
  JOIN stores s ON s.code = d.external_code AND s.is_origin IS NOT TRUE;

DELETE FROM delivery_points WHERE id IN (SELECT id FROM epa_points_rb);

DELETE FROM addresses a
WHERE a.id IN (SELECT address_id FROM epa_points_rb)
  AND a.geocoding_provider = 'stores'
  AND NOT EXISTS (SELECT 1 FROM delivery_points d WHERE d.address_id = a.id);

COMMIT;
