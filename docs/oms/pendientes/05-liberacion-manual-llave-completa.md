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

## Idea (no implementada): la Cola de la pantalla y la del backend no son iguales

- La pantalla (`src/pages/oms/cola/useColaController.ts`, `esCola` + `dentroVentanaCola`) solo
  muestra pedidos con prioridad y entrega a 3 días o menos.
- El backend (`cola_candidatos`) considera cola todo pedido planificado y sin liberar, sin mirar
  la fecha.
- No rompe nada hoy (desde la pantalla solo se libera lo que se ve), pero si se agrega otra vía de
  liberación conviene que las dos reglas salgan del mismo lugar.
