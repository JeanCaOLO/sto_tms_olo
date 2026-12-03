# 2026-12-03 — Ingesta: aceptar pedidos vencidos para la prueba de punta a punta en QA

## Contexto
- ePRAC inyectó en QA 26 pedidos DISP/DISP (`C33-00000083-O` a `C33-00000108-O`, compañía 0109)
  para la prueba de punta a punta. Todos traen fecha planificada 2026-12-02.
- `ingest_orders._eflow_api_disp_disp` descarta lo que tenga fecha anterior a hoy, así que la
  bandeja quedaba vacía.

## Cambio
- Nueva variable `EFLOW_API_DIAS_VENCIDOS` (0 por defecto): acepta también los pedidos con fecha
  planificada de hasta N días atrás. Con 0 el comportamiento es el de antes.
- Es una perilla de prueba; qué hacer con los pedidos vencidos en producción lo decide negocio.
- Archivos: `backend/planning/src/ingest_orders.py`, `.env.example`, `backend/tests/test_eflow_api.py`.

## Verificación
- pytest: `tests/test_eflow_api.py` 16 passed; suite completa 1052 passed.

## Estado del API (03-dic)
- Lectura, conexión y `CambiarPrioridadExpedicion` OK.
- `AsignarNumeroViajeWMH` con viaje nuevo sigue en `ERROR_PROCESAMIENTO`; con un viaje que ya
  existe en WMH funciona.

## Pendientes
- Datos de prueba: los 26 pedidos son de 3 clientes y sin observaciones, así que no ejercitan el
  tope de 16 paradas ni "cliente retira", y no hay Cross Docking.
- Portar este cambio a TMS-Backend con el resto del delta.

## Carga de los 26 pedidos en Aurora (misma fecha)
- Se corrió una vez `ingest_cr` en modo `qa`, con `EFLOW_API_WRITE=off` y `EFLOW_API_DIAS_VENCIDOS=2`:
  26 leídos, 26 cargados, 0 saltados.
- Se movió `delivery_date` de 2026-12-02 a **2026-12-04** con `delivery_date_changed_at = now()`, igual que
  el cambio de fecha de la Bandeja, para que la ingesta no la pise. `delivery_date_eflow` sigue en 2026-12-02.
- Los 26 quedaron DISP/DISP y todos tienen coordenadas del maestro: `020101328` (13), `010201149` (7) y
  `010201153` (6).
- En eFlow no se escribió nada.
