-- Deshace sql/82_planif_codigo_coordinador.sql (borra los códigos de coordinador).

begin;

drop table if exists tbl_planif_coordinadores;

commit;
