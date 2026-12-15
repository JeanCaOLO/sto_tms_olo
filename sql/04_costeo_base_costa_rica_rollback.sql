-- ROLLBACK de 04_costeo_base_costa_rica.sql: elimina tablas/tipos/vistas/funcion del estudio de costeo CR (tipos_camion, costos_fijos, costos_variables, depreciacion, rutas_costeo, sku_cotizaciones, parametros_globales).
-- IRREVERSIBLE: la migracion empezaba con DROP ... CASCADE de objetos homonimos preexistentes; sus datos previos no se pueden reconstruir; restaurar desde backup/snapshot de Aurora
-- IRREVERSIBLE: las filas guardadas por usuarios en rutas_costeo y sku_cotizaciones y los ajustes a catalogos se pierden con el DROP; restaurar desde backup/snapshot de Aurora
BEGIN;

DROP VIEW IF EXISTS v_costo_variable_por_km;
DROP VIEW IF EXISTS v_costo_fijo_mensual;

-- Triggers y politicas RLS se eliminan junto con sus tablas.
DROP TABLE IF EXISTS sku_cotizaciones;
DROP TABLE IF EXISTS rutas_costeo;
DROP TABLE IF EXISTS costos_variables;
DROP TABLE IF EXISTS costos_fijos;
DROP TABLE IF EXISTS depreciacion;
DROP TABLE IF EXISTS parametros_globales;
DROP TABLE IF EXISTS tipos_camion;

DROP FUNCTION IF EXISTS set_updated_at();

DROP TYPE IF EXISTS frecuencia_tipo;
DROP TYPE IF EXISTS costo_fijo_categoria;

COMMIT;
