# 07 — Zona del TMS en la Cola y datos de zona y monto de los pedidos de prueba

**Estado:** pendiente por implementar (desplegar el frontend, con la zona y la moneda, y revertir `delivery_zone`)

## Qué se hizo

1. **Cola de Priorización, en el repo (sin desplegar).** La zona sale de la zona del TMS
   (`tbl_orders.tms_zone_id` → `tbl_zones`, sql/64), no de `delivery_zone` (la RUTA de eFlow, que la
   ingesta deja vacía). Se muestra "código · nombre", como en la Bandeja.
   - `src/pages/oms/zona.ts` (`etiquetaZonaTms`) y `src/pages/oms/zona.test.ts`.
   - `src/pages/oms/api/omsApi.ts`: `tms_zone:zones(code, name)` en `QUEUE_SELECT` y
     `route: etiquetaZonaTms(row.tms_zone)` en `mapOrderToQueueOrder`.
   - **Moneda en el monto (2026-12-23, en el repo, sin desplegar):** Cola y Bandeja (tabla y detalle) muestran
     `₡27 930,00` en Costa Rica y `Bs. 27.930,00` en Venezuela, según `QueueOrder.country`.
     `src/pages/oms/moneda.ts` (`formatoMonto`, `paisDesdeCodigo`) y `src/pages/oms/moneda.test.ts`.
     - En la **Cola** el país sale del almacén de cada pedido, no del filtro de arriba (con "Todos los
       países" se mezclan): `warehouse:warehouses(..., country:countries(code))` en `QUEUE_SELECT`. En la
       base Venezuela es `VN` (no `VE`) y `countries.currency` dice `USD` en los dos, por eso se decide por
       el código.
     - La **Bandeja** todavía fija `country: 'CR'` en `bandeja-api.ts` (`toBandejaOrder`). Falta que
       `backend/planning/src/bandeja.py` (`listar`) devuelva el código del país del almacén
       (`JOIN tbl_warehouses` → `tbl_countries`) y mapearlo con `paisDesdeCodigo`. Requiere desplegar el
       backend de Planificación; hoy no hay pedidos de Venezuela en QA.
2. **Datos de los pedidos de prueba en Aurora QA (`tms_olo`), 2026-12-22.** Solo `tbl_orders`; en eFlow no
   se tocó nada. Se hizo para una presentación, con el frontend viejo desplegado (lee `delivery_zone`).
   - `delivery_zone` = código de la zona del TMS (`tbl_zones.code`, `01`…`16`) en los 398 pedidos de prueba
     (Cofersa `TMS%`, EPA `99000%`) que lo tenían vacío.
   - `total_amount` de 297 pedidos de prueba de Cofersa = total de su boleta (`si-corregido.xlsx` para
     `TMS0000001-N`…`TMS0000150-N` y la carpeta de boletas del 21-dic para `TMS0000151-N`…`TMS0000315-N`).
     Los 313 totales coinciden con `REF3` de eFlow QA. Antes estaban todos en `NULL`.
   - `TMS0000300-N` queda sin monto y `TMS0000115-N` con un monto parcial (397,98): el artículo `0610012`
     salió con precio 0 en las boletas (ver abajo). EPA queda sin monto: no tiene costo ni en eFlow QA ni en
     producción (revisado 2026-12-22, 1.544 pedidos de 60 días sin `COSTO_TOTAL` ni `COSTOUNITARIO`).

## Qué falta

1. **Desplegar el frontend** con el cambio de la Cola (punto 1).
2. **Después del despliegue, revertir `delivery_zone`** de los pedidos de prueba. Planificación usa
   `COALESCE(NULLIF(delivery_zone, ''), tz.code)` (`backend/planning/src/plan_builder.py`, `bandeja.py`), así
   que si la geocerca recalcula `tms_zone_id` (cambian coordenadas o bodega), el `delivery_zone` copiado
   quedaría viejo y mandaría sobre la zona del TMS:

   ```sql
   UPDATE tbl_orders o SET delivery_zone = NULL
   WHERE o.eflow_id_compania IN ('0109', '0029')
     AND (o.eflow_id_expedicion LIKE 'TMS%' OR o.eflow_id_expedicion LIKE '99000%');
   ```

   `total_amount` puede quedar: la ingesta no lo pisa (`COALESCE(EXCLUDED.total_amount, orders.total_amount)`).
   Si se quiere volver al estado anterior: el mismo `UPDATE` con `total_amount = NULL` y solo `'0109'`.
3. **Mostrar "—" en la Cola y la Bandeja cuando el pedido no trae monto.** Hoy muestra `₡0,00`, que parece
   un pedido de monto cero. EPA nunca trae monto. Requiere que `totalAmount` acepte `null` en
   `QueueOrder` (`src/pages/oms/types.ts`) y en los mapeos (`omsApi.ts`, `bandeja-api.ts`).
4. **Script de boletas** (`scripts/generar_boletas_eflow_qa.py`, `leer_historia`): ignorar los
   `costoUnitario` ≤ 0 del historial. Hoy cuenta los ceros y la mediana de `0610012` dio 0.
5. **Importador de Excel de eFlow** (`SPR_EXPEDICION_IMPORT_EXCEL`): no guarda "Valor Unitario" ni el peso,
   así que los pedidos de prueba cargados por Excel llegan sin costo ni peso. Pedírselo a ePRAC si se quiere
   (el de recepciones ya calcula `COSTO_TOTAL`).

## Por qué

En producción los pedidos de Cofersa entran por la integración con costo, peso y cubicaje; los de prueba se
cargan por Excel y eFlow descarta el precio. La zona de eFlow (`RUTA`) no se usa: manda la del TMS.
