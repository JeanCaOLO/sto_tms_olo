# 04 — Integración con el API REST de eFlow QA

**Estado:** implementada; **verificada contra QA el 2026-11-23** (ciclo completo con `VAS001031-M`, ver
`docs/wms-eflow/pruebas-api-eprac-qa.md`). QA está en la **v3.5.1.1** desde, al menos, el 2026-12-11
(`GET /TestConexion`). Quedan pendientes el número de viaje, la bajada, el Cross Docking y verificar en QA
la protección contra liberar dos veces.

## Qué hay
- **El API de ePRAC es la única vía a eFlow** (`main` desde el 2026-12-15, `26ebd7a8`/`be5b2650`; integrado en `oms` el
  2026-12-18): ya no existen el flag `EFLOW_API_MODE`, el modo mock ni el simulador `sim_expedicionescabecera`.
  `EFLOW_API_WRITE=off` = solo lectura (las escrituras se registran en el log y no se envían). Con `OMS_SOURCE` distinto
  de `live` el escritor no envía nada.
- Cliente: `backend/common-services/layers/tms_common/tms_common/eflow_api.py` (JWT con caché, paginación, lotes de 100).
- Lectura: `ingest_orders._eflow_api_disp_disp` (ObtenerExpediciones DISP/DISP, ventana `EFLOW_API_DIAS_ATRAS/ADELANTE`).
- OMS: `handoff_pedidos.EflowApiWriter` — `actualizar_prioridad` → CambiarPrioridadExpedicion;
  `marcar_generada` → CambiarPrioridadExpedicion + GenerarAcciones.
- Planificación: `plan_builder._enviar_viajes_a_eflow` → AsignarNumeroViajeWMH tras confirmar el plan (best-effort).
- Tests: `backend/tests/test_eflow_api.py` (servidor falso con el contrato del PDF).
- Credenciales: `EFLOW_QA_HOST/_USER/_PASSWORD` en local; en AWS, la clave `api` del secreto `EFLOW_SECRET_NAME` (la Lambda del
  OMS ya lo recibe en `template.yaml`). **Falta red** desde la VPC del sandbox hacia el API (no hay VPN/TGW/peering), así
  que en AWS el barrido fallaría al escribir. Además el barrido programado está **apagado en dev**
  (`CorridasProgramadas=false`, `7c8f8e15`): hoy se corre en local (`backend/oms/run_local.py`) con la VPN del cliente.

## Qué falta / dudas
1. ~~Verificar contra QA real~~ **Hecho 2026-11-23**: todos los endpoints probados (`docs/wms-eflow/pruebas-api-eprac-qa.md`).
2. ~~GenerarAcciones deja `SOAC`~~ **Resuelto**: el monitor de eFlow lo pasa solo a `GENE` en ~2 min. La v3.5.1.1 ya
   no menciona `SOAC` en la documentación.
3. ~~El API no trae peso, volumen, líneas, coordenadas ni ruta~~ **No hacen falta** (Jean, 2026-11-23): el motor usa
   el tope de 16 paradas por camión (`motor_ruteo.MAX_PARADAS`). **Coordenadas y dirección** se toman en la ingesta
   del punto de entrega del cliente en Aurora (`ingest_orders._puntos_entrega`). **Novedad v3.5.1.1:**
   `ObtenerExpediciones` ahora trae la cabecera completa (`tpexpe`, `pesoPedidoTotal`, `cubicajePedidoTotal`,
   `costoTotal`, `ruta`, `direccionPedido`, `bajada`, `fechaPlanificadaDespacho`, `fechaCierre`…) y las líneas
   (`detalles[]`). `_eflow_api_disp_disp` todavía no los mapea; decidir si se aprovechan.
4. **Número de viaje:** `AsignarNumeroViajeWMH` solo acepta viajes que ya existen en WMH (corte en 8213 en QA).
   **Novedad v3.5.1.1:** hay `POST /api/Wmh/CrearViajeWmh` (devuelve `journeyId`) y `POST /api/Wmh/AnularViajeWmh`
   (solo si el viaje no tiene órdenes). **Implementado por Planificación el 2026-12-11** (Jesús, `e7de238` en
   `planificacion-2`; ya está en `main`): crea el viaje WMH por cada viaje del TMS y asigna su `journeyId`.
   Probado en QA con el pedido EPA 2200013263 (viaje 8217). Sigue abierto: el usuario de `createdBy` (en QA solo
   funcionó `admin`; hay que pedirle a ePRAC uno propio del TMS, `EFLOW_WMH_USUARIO`), si hay que mandarlo a futuro
   (Jean: "WMH desaparece") y cómo se le quita el viaje a un pedido. Es de Planificación.
5. **Bajada:** el endpoint funciona en QA, pero `eflow_api.asignar_bajada` no la llama nadie. Ojo: en
   `requirements.md` la bajada (FR6.4) está **fuera de alcance** del OMS; cablearla requiere decidir el alcance primero.
6. **Liberar dos veces — implementado 2026-12-11, pendiente por verificar en QA.** `GenerarAcciones` sobre un pedido
   ya `GENE` responde OK y lo vuelve a `SOAC` (la v3.5.1.1 no lo valida). Ahora `reconciliar_pendientes` pregunta
   antes a eFlow (`EflowApiWriter.ya_generadas` → `eflow_api.llaves_en_situacion`, situaciones `SOAC/GENE/PREP/EXPA`,
   60 días por fecha de creación): a los que ya salieron de `DISP` solo les reenvía la prioridad y los marca
   `completado`; si la consulta falla, no reintenta nada en ese barrido. Tests en `test_eflow_api.py`.
   **No cubre** la primera liberación de un pedido que alguien liberó por fuera del TMS (caso `C33-00000100-O`,
   2026-12-03): ahí `liberar_pedido` llama `GenerarAcciones` sin preguntar. Cubrirlo cuesta consultas al API en cada
   barrido; decidir si vale la pena.
7. **Sin refresco de "salientes" en `qa`**: no hay lectura por llave (pedida a ePRAC, A2; la v3.5.1.1 no la trae).
8. **Cross Docking (`EXPCRO`):** `GenerarAcciones` los rechaza con `TIPO_EXPEDICION_NO_PERMITIDO` (ahora documentado en
   la v3.5.1.1) y hoy quedan en `disparo_pendiente` reintentándose. **No se aplica filtro por ahora** (2026-12-11): está
   pendiente de validar con negocio si se aplica. Si se aplica, tiene que ser **por el `tpexpe` de cada pedido, no por
   compañía**: EPA (`0029`) tiene pedidos `EXPCRO` (11 rechazados en QA el 23-nov) y también `EXPERP` (vistos en QA y en
   la captura del WMS de `scripts/seed-wms-expediciones.mjs`). Para eso la ingesta tendría que guardar `tpexpe` en
   `orders.order_type` (existe desde `sql/43`, hoy nadie la llena).
