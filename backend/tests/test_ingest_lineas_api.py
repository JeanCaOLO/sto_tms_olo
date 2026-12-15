"""Líneas y totales del pedido desde el API de ePRAC v3.5.1.1 (`detalles` en ObtenerExpediciones)."""

import json

from conftest import load_stack_module
from test_eflow_api import LLAVE, _exp, api  # noqa: F401  (fixture del servidor falso)


def _linea(n, linea, **extra):
    return {**LLAVE, "idExpedicion": f"EXP-{n}", "idExpedicionLinea": linea, "idArticulo": "ART-1",
            "idPresentacion": "UNID", "loteExpecifico": None, "unidadesPedidas": 10, "unidadesPreparadas": 0,
            "unidadesCargadas": 0, "unidadesAnuladas": 0, "pesoPedido": 25.0, "cubicajePedido": 1.2,
            "guiaFiscal": None, "fechaCaducidad": "2027-03-01T00:00:00", "estado": "DISP", "situacion": "DISP",
            **extra}


def test_la_cola_del_api_trae_totales_y_lineas(api):
    ingest = load_stack_module("planning", "ingest_orders")
    api.expediciones = [_exp(1, pesoPedidoTotal=25.0, cubicajePedidoTotal=1.2, costoTotal=500.0, ruta="04",
                             direccionPedido="Golfito centro", detalles=[_linea(1, 1), _linea(1, 2)])]
    fila = ingest._eflow_api_disp_disp(500)[0][0]
    totales = (fila["PESOPEDIDO_TOTAL"], fila["CUBICAJEPEDIDO_TOTAL"], fila["COSTO_TOTAL"], fila["CANT_LINEAS"])
    assert totales == (25.0, 1.2, 500.0, 2)
    assert fila["DIRECCIONLARGA"] == "Golfito centro" and fila["RUTA"] is None  # la ruta de eFlow no es zona TMS
    assert [d["idExpedicionLinea"] for d in fila["DETALLES"]] == [1, 2]


def test_ingest_items_guarda_las_lineas_de_los_pedidos_destino(monkeypatch):
    items = load_stack_module("planning", "ingest_items")
    destino = [{"order_id": "ord-1", "comp": "0109", "alm": "0001", "suc": "0001", "exp": "EXP-1"}]
    monkeypatch.setattr(items.pg, "query", lambda sql, params: destino)
    corridas = []
    monkeypatch.setattr(items.pg, "run_in_transaction", lambda trabajo: trabajo(lambda sql, p: corridas.append(p)))
    n = items.sincronizar("org", ["EXP-1"], [_linea(1, 1), _linea(9, 1)])  # EXP-9 no es destino
    assert n == 1 and len(corridas) == 2  # UPSERT + borrar sobrantes
    linea = json.loads(corridas[0][0])[0]
    assert (linea["order_id"], linea["line_number"], linea["product_code"], linea["product_name"],
            linea["quantity"], linea["expiry_date"]) == ("ord-1", 1, "ART-1", None, 10, "2027-03-01")
