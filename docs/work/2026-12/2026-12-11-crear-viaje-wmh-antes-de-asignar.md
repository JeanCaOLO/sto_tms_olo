# 2026-12-11 — Planificación crea el viaje en WMH antes de asignarlo

## Qué
- `plan_builder._enviar_viajes_a_eflow` agrupa los pedidos por viaje del TMS. Por cada viaje:
  - Llama `CrearViajeWmh`, con descripción `TMS <nº de viaje>`.
  - Asigna a sus pedidos el `journeyId` que devuelve WMH, con `AsignarNumeroViajeWMH`.
  - Si no entra ningún pedido, anula el viaje recién creado.
- Cliente nuevo en el Layer: `tms_common/eflow_wmh.py` (`crear_viaje`, `anular_viaje`). El usuario de WMH se toma
  de `EFLOW_WMH_USUARIO`; si no está, usa `admin`.

## Por qué
- `AsignarNumeroViajeWMH` solo acepta viajes que ya existen en WMH. El número del TMS (`202612110001`) da
  `ERROR_PROCESAMIENTO`. La v3.5.1.1 del API de ePRAC agrega `CrearViajeWmh`.

## Verificación
- `backend/tests`: 999 pasan. Hay 3 pruebas nuevas en `test_eflow_api.py`.
- QA real con el pedido 2200013263 (EPA): se creó el viaje 8217 y se le asignó al pedido. WMH anuló solo el viaje
  anterior (8216) cuando quedó sin pedidos, así que un replan no deja viajes vacíos.

## Pendiente
- Pedirle a ePRAC un usuario de WMH propio del TMS. En QA solo funcionó `admin`.

## Estimación
| Actividad | HH est. |
|---|---|
| Crear el viaje antes de asignar (código y pruebas) | 1.5 |
| Prueba real del flujo en QA | 0.5 |
| **Total** | **2** |

# Líneas y totales del pedido desde el API (mismo día)

## Qué
- Vuelve `planning/src/ingest_items.py`, que se había borrado el 2026-11-23 porque el API no traía líneas.
  Ahora se alimenta de los `detalles` de `ObtenerExpediciones` v3.5.1.1, sin llamadas extra, y guarda en
  `tbl_order_items`. Guías y Devoluciones vuelven a tener artículos en los pedidos nuevos.
- La cola del API llena peso, volumen, monto, cantidad de líneas y dirección.
- La `ruta` de eFlow ("04", "44" en QA) no se usa como zona: no coincide con las zonas del TMS.
- El API no trae el nombre del artículo, así que `product_name` queda vacío.
- La pantalla de Planificación no cambia: sigue sin mostrar artículos.

## Verificación
- `backend/tests`: 1001 pasan. Hay 2 pruebas nuevas en `test_ingest_lineas_api.py`.

## Estimación
| Actividad | HH est. |
|---|---|
| Líneas y totales desde el API (ingest_items y cola) | 1 |
| **Total** | **1** |
