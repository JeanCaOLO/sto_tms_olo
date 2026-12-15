"""Líneas del pedido desde el API de ePRAC v3.5.1.1 → Aurora `tbl_order_items`.

`ObtenerExpediciones` trae las líneas en `detalles`: corre dentro de `ingest_orders.ingest_cr` (EFLOW_API_MODE=qa),
después del UPSERT de cabeceras, sin llamadas extra al API. Guarda las líneas de los pedidos NO liberados por el OMS
(liberado = se congelan) y de los que aún no tienen líneas. UPSERT por (order_id, line_number) que solo escribe si
algo cambió y borra las líneas que eFlow ya no trae. El API no trae el nombre del artículo: `product_name` va NULL.
Guías y Devoluciones las leen (`pedido_articulos`).
"""

import json

from tms_common import pg

_DESTINO = """
SELECT o.id::text AS order_id, o.eflow_id_compania AS comp, o.eflow_id_almacen AS alm,
       o.eflow_id_sucursal AS suc, o.eflow_id_expedicion AS exp
FROM tbl_orders o
WHERE o.organization_id = %s AND o.eflow_id_expedicion IS NOT NULL
  AND ((o.eflow_id_expedicion = ANY(%s) AND o.oms_processed_at IS NULL)
       OR NOT EXISTS (SELECT 1 FROM tbl_order_items i WHERE i.order_id = o.id))"""

_COLS = ("order_id uuid, line_number int, product_code text, product_name text, presentation text, lot text,"
         " quantity int, quantity_prepared int, quantity_loaded int, quantity_cancelled int,"
         " weight numeric, volume numeric, guia_fiscal text, expiry_date date, wms_status text, wms_situation text")
_CAMPOS = [c.split()[0] for c in _COLS.split(",")]
_ACTUALIZABLES = [c for c in _CAMPOS if c not in ("order_id", "line_number")]

_UPSERT = f"""
INSERT INTO tbl_order_items AS order_items ({", ".join(_CAMPOS)})
SELECT {", ".join(_CAMPOS)} FROM jsonb_to_recordset(%s::jsonb) AS x({_COLS})
ON CONFLICT (order_id, line_number) DO UPDATE SET {", ".join(f"{c} = EXCLUDED.{c}" for c in _ACTUALIZABLES)}
WHERE ({", ".join(f"order_items.{c}" for c in _ACTUALIZABLES)})
      IS DISTINCT FROM ({", ".join(f"EXCLUDED.{c}" for c in _ACTUALIZABLES)})"""

_BORRAR_SOBRANTES = """
WITH nuevas AS (SELECT * FROM jsonb_to_recordset(%s::jsonb) AS x(order_id uuid, line_number int))
DELETE FROM tbl_order_items oi WHERE oi.order_id IN (SELECT order_id FROM nuevas)
  AND NOT EXISTS (SELECT 1 FROM nuevas n WHERE n.order_id = oi.order_id AND n.line_number = oi.line_number)"""


def _linea(order_id: str, d: dict) -> dict:
    caducidad = d.get("fechaCaducidad")
    return {
        "order_id": order_id, "line_number": d["idExpedicionLinea"], "product_code": str(d["idArticulo"]),
        "product_name": None, "presentation": d.get("idPresentacion"), "lot": d.get("loteExpecifico"),
        "quantity": d.get("unidadesPedidas") or 0, "quantity_prepared": d.get("unidadesPreparadas"),
        "quantity_loaded": d.get("unidadesCargadas"), "quantity_cancelled": d.get("unidadesAnuladas"),
        "weight": d.get("pesoPedido"), "volume": d.get("cubicajePedido"), "guia_fiscal": d.get("guiaFiscal"),
        "expiry_date": str(caducidad)[:10] if caducidad else None,
        "wms_status": d.get("estado"), "wms_situation": d.get("situacion"),
    }


def sincronizar(org: str, cola: list[str], detalles: list[dict]) -> int:
    """Guarda las líneas (`detalles` del API) de los pedidos destino. Devuelve cuántas líneas."""
    destino = {(r["comp"], r["alm"], r["suc"], r["exp"]): r["order_id"] for r in pg.query(_DESTINO, [org, cola])}
    lineas = []
    for d in detalles:
        order_id = destino.get((str(d["idCompania"]), str(d["idAlmacen"]), str(d["idSucursal"]), str(d["idExpedicion"])))
        if order_id:
            lineas.append(_linea(order_id, d))
    if lineas:
        payload = json.dumps(lineas)
        pg.run_in_transaction(lambda run: (run(_UPSERT, [payload]), run(_BORRAR_SOBRANTES, [payload])))
    return len(lineas)
