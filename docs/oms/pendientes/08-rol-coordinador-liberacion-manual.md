# 08 — Rol Coordinador y permiso de liberación manual (`oms.liberar`)

**Estado:** pendiente por implementar (desplegar OMS y frontend, asignar el rol, probar en QA)

## Qué se hizo (2026-12-23: sql/89 aplicada en QA; código en el repo, sin desplegar)

Pedido: la liberación manual a eFlow la hacen solo el Coordinador y los administradores; el
Coordinador puede todo lo demás salvo lo exclusivo de administradores.

1. **`sql/89_rol_coordinador.sql`** (+ `_rollback.sql`). Probada en QA en seco (dry-run de
   `run-migration.mjs` y una corrida doble + rollback dentro de una transacción revertida): sin errores,
   no duplica al correrla dos veces y el rollback la deshace.
   - Módulo nuevo `oms.liberar` (grupo `oms`, `path` `/oms/cola`, orden 86). Es un permiso, no una pantalla.
   - Rol `Coordinador`, todos los países, con **todos los módulos × todas las acciones** del catálogo
     salvo `oms.simulador` (140 permisos: 28 módulos × 5). `oms.simulador` ya no se usa; solo abre la
     vista "developer" de la Auditoría del OMS (borrado de logs por fechas).
   - Liberan el Coordinador y los **administradores** (Admin, Administrador, SuperAdministrador,
     SuperUsuario): estos no llevan filas en `tbl_role_permissions`, tienen todo el catálogo por código
     (`tms_common.permissions.for_user` → `_admin_modules`), así que reciben `oms.liberar` en cuanto existe.
     Ningún otro rol lo recibe.
2. **Backend OMS** (`backend/oms/src/app.py`): `PERMISO_PROCESAR = ("oms.liberar", "edit")`. Lo piden
   `liberar_pedidos` (`POST /api/v1/oms/pedidos/liberar`) y `procesar_viaje`
   (`POST /api/v1/oms/viajes/{numero_viaje}/procesar`). Antes pedía `("oms", "edit")`, un módulo que no
   existe, así que solo los administradores podían liberar. Pruebas en `backend/tests/test_oms.py`
   (`test_*_requiere_permiso`, `test_los_administradores_tienen_oms_liberar_sin_filas`,
   `test_liberar_pedidos_lo_puede_hacer_un_rol_no_admin_con_oms_liberar`).
3. **Frontend**: el botón "Liberar pedido" del detalle de la Cola solo aparece con
   `can('oms.liberar', 'edit')` (`src/pages/oms/cola/page.tsx`, `OrderDetailModal.tsx`). Los
   administradores lo ven siempre.

## Qué queda cerrado para el Coordinador (no depende de la matriz)

Se decide por el nombre del rol (`tms_common.permissions.ADMIN_ROLES`), así que el Coordinador no lo tiene
aunque tenga todos los módulos:

- Usuarios, roles y matriz de permisos: `/api/v1/admin` (`backend/admin/src/admin_access.py`,
  `require_admin`). En **Configuración** el Coordinador ve las pestañas, pero el backend le responde 403.
- Cambiar la fecha de un pedido en la Bandeja (`backend/planning/src/app.py`, `is_admin`).
- Quitar fases de una proforma (`backend/tarifas/src/proformas_flow.py`, `_skip`).
- La vista "Detalle (developer)" de la Auditoría del OMS: se señaliza con `oms.simulador`, que el
  Coordinador no recibe. (Operaciones sí lo tiene hoy en QA; no se tocó.)

## Qué falta

1. ~~Aplicar sql/89 en QA~~ — hecho 2026-12-23
   (`node --env-file=.env scripts/run-migration.mjs sql/89_rol_coordinador.sql --execute`; las variables
   `TMS_DB_ADMIN_*` están en `.env`). Verificado: `oms.liberar` en el catálogo, rol Coordinador con 140
   permisos, sin `oms.simulador`, y nadie más con filas de `oms.liberar`.
2. **Desplegar** el stack `dev-tms-oms` y el frontend. Hasta que se despliegue el backend, el Coordinador
   todavía no puede liberar (el backend viejo pide `oms`) y el botón lo sigue viendo todo el mundo (el
   frontend viejo no mira el permiso); liberar solo funciona para los administradores, igual que antes.
3. **Asignar el rol** a los coordinadores en Configuración → Usuarios. No confundir con
   `tbl_planif_coordinadores` (sql/82): es la lista de Planificación con el código de 4 dígitos para asignar
   camiones, no un rol.
4. **Probar en QA**: con un usuario Coordinador y con uno administrador, "Liberar pedido" aparece y libera;
   con un usuario de Operaciones el botón no aparece y el `POST` directo responde 403.
5. Un módulo nuevo que se agregue al catálogo después **no le llega solo** al Coordinador: darlo en la
   migración que lo cree o marcarlo en Configuración → Roles.
