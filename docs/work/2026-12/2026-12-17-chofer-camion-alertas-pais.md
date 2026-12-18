# 2026-12-17 — Chofer automático, camión a mano, alertas sin camión, filtro de país y nombre de cliente

## Qué
- **Chofer en la planificación de fondo:** cada viaje con camión lleva un chofer libre ese día, del transportista
  del camión o, si el camión es propio, de flota propia del país. Primero los que tienen la app enlazada. El replan
  programado completa también los viajes ya liberados (`plan_builder.completar_choferes`).
- **Asignar camión a mano:** botón en la tarjeta del viaje sin camión. Lista los camiones del país con sus viajes
  de ese día (libres primero) y pide el código de 4 dígitos del coordinador (`sql/82`, hash pbkdf2, bloqueo de
  15 min tras 5 fallos). Rutas `GET /viajes/{id}/camiones` y `POST /viajes/{id}/camion`.
- **Alertas:** `GET /planificacion/alertas/sin-camion` (salida en ≤ 2 días). Amarillo antes del día, rojo el día de
  salida. Salen en la campana y en un aviso emergente que solo se cierra con clic.
- **Filtro de país:** el frontend manda `x-country-id`; planes y bandeja filtran por país aunque no haya almacén.
- **Nombre del cliente:** las paradas leen el nombre vigente de `tbl_final_customers`.

## Por qué
- Reunión 2026-12-17: tracking no muestra viajes sin chofer; la asignación de camión es de Planificación, con
  aprobación de un coordinador; alerta amarilla antes y roja el día; Venezuela mostraba rutas de Costa Rica; el
  nombre debe salir del maestro de clientes.

## Verificación
- `backend/tests`: 1108 pasan. Vitest de planificación, componentes y hooks: 186 pasan. `tsc` sin errores.
- Aurora: `sql/82` aplicada. Choferes asignados a 7 viajes del 17 al 19. Con Venezuela, 0 planes y 0 pedidos.

## Pendiente
- Cargar choferes reales: la flota propia de Costa Rica tiene 1 chofer para 13 camiones.
- Definir quiénes son coordinadores y ponerles el código (`backend/local/codigo_coordinador.py`).
- Desplegar en dev (common-services por el CORS, planning y frontend).

## Estimación
| Actividad | HH est. |
|---|---|
| Chofer automático y completado en el replan | 2 |
| Asignar camión a mano con código de coordinador | 3 |
| Alertas en campana y aviso emergente | 2 |
| Filtro de país | 1 |
| Nombre de cliente desde el catálogo | 0.5 |
| **Total** | **8.5** |
