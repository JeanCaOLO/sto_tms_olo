"""Pedidos en Bandeja: lo que Planificación tiene para armar viajes.

- delivery = pedidos DISP/DISP de eFlow ya guardados en `orders`, con entrega después de la
  ventana de planificación (3 días de trabajo desde mañana, ver dias_trabajo): lo más
  cercano ya está en planificación (decisiones 2026-12-16 y 2026-12-21).
- pickup   = devoluciones abiertas (`returns` pending/approved, creadas en el TMS o
  en la app del chofer): hay que pasar a recogerlas. Usan los datos del pedido
  original (cliente, zona, dirección) y se etiquetan como devolución en la vista.

Cada fila trae el nº de pedido y el viaje que le dio la planificación (null si todavía no
tiene), para que la vista muestre si ya está planificado (reunión 2026-12-15).
"""

import dias_trabajo
import replan
from tms_common import pg

_DELIVERY = f"""
SELECT o.id, 'delivery' AS kind, NULL AS return_number, NULL AS return_reason, NULL AS return_status,
       o.eflow_id_expedicion, o.eflow_id_almacen, o.eflow_id_compania, o.eflow_id_sucursal,
       fc.name AS final_customer_name,
       COALESCE(NULLIF(o.delivery_zone, ''), tz.code) AS delivery_zone, o.total_amount, o.total_weight, o.total_volume, o.total_items,
       o.observaciones, o.delivery_date, o.order_date, o.wms_status, o.wms_situation,
       o.delivery_date_eflow, o.delivery_date_change_count, o.oms_processed_at IS NOT NULL AS liberado,
       o.order_number, o.numero_viaje
FROM tbl_orders o
LEFT JOIN tbl_final_customers fc ON fc.id = o.final_customer_id
LEFT JOIN tbl_zones tz ON tz.id = o.tms_zone_id  -- sin ruta de eFlow: la zona TMS por geocerca, como la planificación
WHERE o.organization_id = %s
  AND o.wms_status = 'DISP' AND o.wms_situation = 'DISP'
  AND o.eflow_id_expedicion IS NOT NULL
  AND o.delivery_date > {dias_trabajo.fin_ventana_sql('o.warehouse_id', replan.HORIZONTE_DIAS)}  -- después de la ventana (2026-12-21)
{{scope}}"""

_PICKUP = """
SELECT r.id, 'pickup' AS kind, r.return_number, r.reason AS return_reason, r.status AS return_status,
       o.eflow_id_expedicion, o.eflow_id_almacen, o.eflow_id_compania, o.eflow_id_sucursal,
       fc.name AS final_customer_name,
       COALESCE(NULLIF(o.delivery_zone, ''), tz.code) AS delivery_zone, NULL::numeric AS total_amount, NULL::numeric AS total_weight, NULL::numeric AS total_volume,
       r.quantity AS total_items, r.notes AS observaciones,
       COALESCE(r.pickup_date, r.created_at::date) AS delivery_date,  -- agendada por el planificador (sql/60)
       r.created_at::date AS order_date, o.wms_status, o.wms_situation,
       NULL::date AS delivery_date_eflow, 0 AS delivery_date_change_count, false AS liberado,
       o.order_number, NULL::text AS numero_viaje
FROM tbl_returns r
JOIN tbl_orders o ON o.id = r.order_id
LEFT JOIN tbl_final_customers fc ON fc.id = o.final_customer_id
LEFT JOIN tbl_zones tz ON tz.id = o.tms_zone_id  -- sin ruta de eFlow: la zona TMS por geocerca, como la planificación
WHERE r.organization_id = %s AND COALESCE(r.status, 'pending') IN ('pending', 'approved')
  AND NOT EXISTS (SELECT 1 FROM tbl_return_collection_results cr WHERE cr.return_id = r.id){scope}"""


def listar(org: str, warehouse: str | None, customer: str | None, country: str | None = None) -> list[dict]:
    scope, extra = "", []
    if country:  # país del headbar (con "todos los almacenes" también filtra)
        scope += " AND o.warehouse_id IN (SELECT w.id FROM tbl_warehouses w WHERE w.country_id = %s)"
        extra.append(country)
    if warehouse:
        scope += " AND o.warehouse_id = %s"
        extra.append(warehouse)
    if customer:
        scope += " AND o.customer_id = %s"
        extra.append(customer)
    sql = f"{_DELIVERY.format(scope=scope)}\nUNION ALL\n{_PICKUP.format(scope=scope)}\nORDER BY delivery_date, eflow_id_expedicion"
    return pg.query(sql, [org, *extra, org, *extra])
