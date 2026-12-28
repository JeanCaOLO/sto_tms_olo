-- Deshace sql/89_rol_coordinador.sql: borra el rol Coordinador y el permiso oms.liberar.
-- Sus filas de tbl_role_permissions y tbl_role_countries se van en cascada.
--
-- Antes hay que pasar a otro rol a los usuarios que tengan Coordinador (la FK de
-- tbl_app_users.role_id y la de tbl_user_scopes no borran en cascada). Si queda alguno,
-- el rollback se detiene y no borra nada.
--
-- Ojo: sin oms.liberar el backend del OMS deja de reconocer el permiso; si el backend
-- desplegado ya pide ("oms.liberar", "edit"), solo los administradores podrán liberar.

begin;

do $$
declare
  v_usuarios integer;
begin
  select count(*) into v_usuarios
  from tbl_app_users u join tbl_roles r on r.id = u.role_id
  where r.name = 'Coordinador';
  if v_usuarios > 0 then
    raise exception '89 rollback: % usuario(s) tienen el rol Coordinador; reasígnalos antes', v_usuarios;
  end if;
  if exists (select 1 from tbl_user_scopes s join tbl_roles r on r.id = s.role_id
             where r.name = 'Coordinador') then
    raise exception '89 rollback: hay alcances (tbl_user_scopes) con el rol Coordinador; quítalos antes';
  end if;
end;
$$;

delete from tbl_roles where name = 'Coordinador';
delete from tbl_app_modules where key = 'oms.liberar';

commit;
