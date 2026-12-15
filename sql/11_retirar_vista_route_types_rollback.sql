-- ROLLBACK de 11_retirar_vista_route_types.sql: recrea la vista de compatibilidad route_types sobre zones (definicion de sql/09).
BEGIN;

CREATE OR REPLACE VIEW route_types AS
  SELECT id, name, status, organization_id, created_at, updated_at, country_id, code
  FROM zones;

COMMENT ON VIEW route_types IS
  'Compatibilidad: route_types fue renombrada a zones (sql/09). Usar zones.';

COMMIT;
