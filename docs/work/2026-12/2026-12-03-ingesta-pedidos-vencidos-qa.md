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

## Prueba del ciclo hasta antes de liberar (y vuelta atrás)
- Planificación del 2026-12-04: 2 viajes (`20261204-0109-001` con 13 pedidos y 2 clientes,
  `20261204-0109-002` con 13 pedidos y 1 cliente).
- `AsignarNumeroViajeWMH`: 26 con `ERROR_PROCESAMIENTO` (conocido); el plan siguió.
- OMS (solo las pasadas de priorizar y sincronizar, con `OMS_SOURCE=live`): 26 priorizados con prioridad 1,
  enviada a eFlow con `CambiarPrioridadExpedicion` y leída de vuelta con el GET. No se liberó nada.
- Hallazgo: `C33-00000100-O` apareció en `GENE` en eFlow sin que el TMS lo liberara (en Aurora sigue sin
  `oms_processed_at`). Lo liberó alguien por fuera del TMS.
- Riesgo: hay un barrido del OMS desplegado que corre sobre esta Aurora y habría liberado los 26 en Aurora.
- Vuelta atrás: se borró el plan del 4-dic con `viajes_liberados.borrar_no_liberado`, se quitó la
  priorización en Aurora (prioridad 5, sin corrida) y se devolvió la prioridad 5 en eFlow (26 ok, verificado
  con el GET). Los 26 quedan en la bandeja con fecha 4-dic, sin plan.

## Se quita `EFLOW_API_DIAS_VENCIDOS`
- Se decidió no dejar la variable en el código: se elimina de `ingest_orders`, `.env.example` y su prueba.
  El filtro vuelve a ser solo de hoy en adelante.
- La carga de los 26 pedidos `C33-*` fue una corrida única desde un script local (no versionado) con la
  fecha movida en Aurora; no depende del código del repo.

## Prueba del ciclo completo con liberación (03-dic, mediodía)
- `C33-00000100-O` se dejó en `GENE` en Aurora, igual que en eFlow (lo liberaron por fuera del TMS), para que
  no se planificara.
- Planificación del 2026-12-04: 2 viajes, `20261204-0109-001` (13 pedidos) y `20261204-0109-002` (12).
  `AsignarNumeroViajeWMH`: 25 con `ERROR_PROCESAMIENTO` (conocido).
- OMS (mismo flujo que la acción "Liberar pedido", corrida `oms-2026-12-03-154929`): 25 priorizados y
  liberados, 0 pendientes. En Aurora quedan con prioridad 0, `GENE`, `handoff_status = completado`.
- eFlow (leído por el API): liberados a las 11:50 (hora CR); a las 11:55 había 8 en `GENE` y 17 en `SOAC`, y a
  las 12:08 los 25 estaban en `GENE` con prioridad 0. eFlow los pasa en tandas de unos 4 cada 3–4 minutos:
  el lote completo tardó unos 18 minutos.
