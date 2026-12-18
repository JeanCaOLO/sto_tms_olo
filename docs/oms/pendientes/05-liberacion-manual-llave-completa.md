# 05 — Liberación manual por llave EFLOW completa y sin tope de cola

**Estado:** pendiente por verificar (código hecho el 2026-12-18; falta desplegar y probar en QA).

## Qué se cambió

- `POST /api/v1/oms/pedidos/liberar` ahora pide la llave EFLOW completa:
  `{"pedidos": [{"id_almacen", "id_compania", "id_sucursal", "id_expedicion"}], "motivo": "opcional"}`.
  Antes recibía solo `id_expediciones` y podía liberar dos pedidos de compañías distintas con el
  mismo número de expedición. El formato viejo ahora da 400.
- La búsqueda del pedido ya no se limita a los primeros 100 de la cola: usa
  `cola_candidatos.por_llaves` (sin `LIMIT`). "Procesar a Eflow" por viaje usa `cola_candidatos.por_viaje`
  (también sin `LIMIT`).
- El frontend (`omsApi.liberarPedidos`) manda la llave completa del pedido seleccionado.

## Qué falta

1. **Desplegar backend y frontend juntos.** El contrato cambió: el frontend viejo contra el
   backend nuevo recibe 400 al liberar, y el frontend nuevo contra el backend viejo también.
2. **Probar en QA:** liberar un pedido de Cofersa y uno de EPA desde la Cola; revisar que en la
   Auditoría el detalle muestre `pedidos` con la llave completa.

## Prueba del 2026-12-18 con `TMS0000142-N` (Cofersa)

- Se liberó desde la Cola y respondió la Lambda `dev-tms-oms-oms-api`, **desplegada el 2026-11-30** (capa
  `tms-common` v16). Esa versión tiene `EflowApiWriter` (CambiarPrioridadExpedicion + GenerarAcciones), pero
  solo lo usa con `EFLOW_API_MODE=qa`, que la Lambda no tiene (tampoco `EFLOW_SECRET_NAME`): escribió en la
  tabla de simulación `sim_expedicionescabecera` y marcó el handoff `completado` sin tocar eFlow.
- Se completó a mano desde local con la VPN (`EflowApiWriter.marcar_generada`, prioridad 0): en eFlow QA pasó
  de `DISP/DISP` prioridad 2 a `SOAC` y en ~1 min a `GENE`, prioridad 0. Aurora ya estaba en `GENE`, prioridad 0.
- Mientras no se despliegue la versión actual (sin simulación) y AWS no tenga red hacia eFlow, **liberar desde
  la pantalla no llega a eFlow** y deja el pedido desincronizado (el reintento solo toma `disparo_pendiente`).

## Idea (no implementada): la Cola de la pantalla y la del backend no son iguales

- La pantalla (`src/pages/oms/cola/useColaController.ts`, `esCola` + `dentroVentanaCola`) solo
  muestra pedidos con prioridad y entrega a 3 días o menos.
- El backend (`cola_candidatos`) considera cola todo pedido planificado y sin liberar, sin mirar
  la fecha.
- No rompe nada hoy (desde la pantalla solo se libera lo que se ve), pero si se agrega otra vía de
  liberación conviene que las dos reglas salgan del mismo lugar.
