-- ============================================================================
-- 89 — Rol Coordinador y permiso de liberación manual del OMS (oms.liberar).
--
-- Pedido 2026-12-23: liberar pedidos a eFlow a mano ("Liberar pedido" en la Cola y
-- "Procesar a Eflow" por viaje) lo hacen SOLO el Coordinador y los administradores.
-- Hasta ahora el backend del OMS pedía ("oms", "edit"), un módulo que no existe en el
-- catálogo: en la práctica solo los administradores podían liberar.
--
-- 1. Módulo nuevo `oms.liberar` en tbl_app_modules. No es una pantalla, es un permiso:
--    lo exige el backend del OMS con la acción `edit` (backend/oms/src/app.py,
--    PERMISO_PROCESAR) y el frontend esconde el botón a quien no lo tiene. `path` apunta
--    a la Cola porque ahí está el botón (la columna es obligatoria).
-- 2. Rol `Coordinador`: tiene todo lo de la matriz (todos los módulos × todas las
--    acciones, incluido oms.liberar) salvo `oms.simulador`, y ve todos los países
--    (all_countries = true). `oms.simulador` ya no se usa (el Simulador está fuera de
--    alcance); solo sirve de señal "developer" en la Auditoría del OMS (consola de logs con
--    borrado por fechas), que no es para el Coordinador.
--    Lo exclusivo de los administradores NO depende de la matriz sino del nombre del rol
--    (tms_common.permissions.ADMIN_ROLES) y sigue cerrado para el Coordinador:
--    usuarios, roles y permisos (/api/v1/admin), cambiar la fecha de un pedido en la
--    Bandeja y quitar fases de una proforma.
-- 3. Quién libera: el Coordinador y los administradores (Admin, Administrador,
--    SuperAdministrador, SuperUsuario). Los administradores no llevan filas en
--    tbl_role_permissions: tienen TODOS los módulos del catálogo por código
--    (permissions.for_user → _admin_modules), así que reciben oms.liberar en cuanto existe.
--    Ningún rol que no sea administrador, aparte del Coordinador, recibe oms.liberar:
--    Operaciones sigue editando la Cola, pero ya no libera.
--
-- Un módulo que se agregue al catálogo DESPUÉS no le llega solo al Coordinador: hay que
-- marcarlo en Configuración → Roles o darlo en la migración que cree el módulo.
--
-- Aplicar con: node --env-file=.env.local scripts/run-migration.mjs sql/89_rol_coordinador.sql [--execute]
-- Deshacer con: sql/89_rol_coordinador_rollback.sql
-- Estándar OLTP INTELIX (sql/README.md). Aurora PostgreSQL. Idempotente.
-- ============================================================================

begin;

insert into tbl_app_modules (key, group_key, path, sort_order)
values ('oms.liberar', 'oms', '/oms/cola', 86)
on conflict (key) do update
  set group_key = excluded.group_key, path = excluded.path, sort_order = excluded.sort_order;

insert into tbl_roles (name, description, all_countries)
values ('Coordinador',
        'Coordinación de operaciones: todo el sistema salvo lo exclusivo de administradores; libera pedidos a eFlow',
        true)
on conflict on constraint uq_roles_name do nothing;

insert into tbl_role_permissions (role_id, module_key, action)
select r.id, m.key, a.action
from tbl_roles r
cross join tbl_app_modules m
cross join (values ('view'), ('create'), ('edit'), ('delete'), ('export')) as a(action)
where r.name = 'Coordinador'
  and m.key <> 'oms.simulador'
on conflict on constraint pk_role_permissions do nothing;

-- Validación.
do $$
declare
  v_faltan integer;
  v_otros  text;
begin
  if not exists (select 1 from tbl_app_modules where key = 'oms.liberar') then
    raise exception '89: falta el módulo oms.liberar';
  end if;
  if not exists (select 1 from tbl_roles where name = 'Coordinador') then
    raise exception '89: falta el rol Coordinador';
  end if;

  select count(*) into v_faltan
  from tbl_app_modules m
  cross join (values ('view'), ('create'), ('edit'), ('delete'), ('export')) as a(action)
  where m.key <> 'oms.simulador'
    and not exists (
    select 1 from tbl_role_permissions p join tbl_roles r on r.id = p.role_id
    where r.name = 'Coordinador' and p.module_key = m.key and p.action = a.action);
  if v_faltan > 0 then
    raise exception '89: al Coordinador le faltan % permisos (módulo × acción)', v_faltan;
  end if;
  if exists (select 1 from tbl_role_permissions p join tbl_roles r on r.id = p.role_id
             where r.name = 'Coordinador' and p.module_key = 'oms.simulador') then
    raise exception '89: el Coordinador no debe tener oms.simulador';
  end if;

  -- Los administradores lo tienen por código (sin filas); ningún otro rol debe tener filas.
  select string_agg(distinct r.name, ', ') into v_otros
  from tbl_role_permissions p join tbl_roles r on r.id = p.role_id
  where p.module_key = 'oms.liberar'
    and r.name not in ('Coordinador', 'Admin', 'Administrador', 'SuperAdministrador', 'SuperUsuario');
  if v_otros is not null then
    raise exception '89: oms.liberar quedó también en: %', v_otros;
  end if;
end;
$$;

commit;
