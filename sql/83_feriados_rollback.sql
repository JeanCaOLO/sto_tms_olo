-- Deshace sql/83_feriados.sql (borra la tabla de días no laborables y su registro de auditoría).
-- Ojo: el OMS y Planificación dejan de saltar feriados (los domingos los sigue manejando el código).

begin;

delete from audit.tbl_tracked_tables where table_name = 'tbl_holidays';
drop table if exists tbl_holidays;  -- se lleva sus triggers, constraints y GRANT

commit;
