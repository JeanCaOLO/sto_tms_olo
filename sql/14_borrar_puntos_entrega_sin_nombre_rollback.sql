-- ROLLBACK de 14_borrar_puntos_entrega_sin_nombre.sql: no hay nada que revertir en estructura (la migracion solo hizo DELETE de datos).
-- IRREVERSIBLE: se borraron puntos de entrega sin nombre (caso conocido CO0190 de Cofersa), sus contactos y direcciones; restaurar desde backup/snapshot de Aurora.
-- Alternativa: CO0190 puede reingestarse desde el WMS, pero la ingesta ignora filas sin nombre (hay que corregir el nombre en origen).
BEGIN;
COMMIT;
