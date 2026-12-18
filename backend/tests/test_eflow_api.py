"""Cliente del API REST de eFlow QA (tms_common.eflow_api) contra un servidor FALSO que imita el
contrato del PDF de ePRAC, más su integración: credenciales, lectura del ingest y costura del OMS."""

import json
import threading
from datetime import date
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlsplit

import pytest

from conftest import load_stack_module

ingest = load_stack_module("planning", "ingest_orders")
handoff = load_stack_module("oms", "handoff_pedidos")
models = load_stack_module("oms", "models")
from tms_common import eflow_api  # noqa: E402  (el Layer ya está en sys.path por conftest)

LLAVE = {"idAlmacen": "0001", "idCompania": "0109", "idSucursal": "0001"}


def _exp(n, fecha="2999-01-01", **extra):
    return {**LLAVE, "idExpedicion": f"EXP-{n}", "fechaExpedicion": "2026-11-10T06:00:00",
            "fechaExpedicionPlanificada": f"{fecha}T08:00:00", "fechaPlanificadaDespacho": None, "estado": "DISP",
            "situacion": "DISP", "prioridad": 101, "idCliente": "CLI-1", "muelle": "M01",
            "observaciones": "Entrega matutina", "bajada": None, "numeroViajeWmh": None, **extra}


class FakeEflow(BaseHTTPRequestHandler):
    expediciones: list = []
    llamadas: list = []          # (método, ruta, cuerpo)
    logins = 0
    rechazar_token_una_vez = False
    errores_por_id: dict = {}
    ultimo_viaje = 8215          # journeyId correlativo de WMH

    def log_message(self, *a):
        pass

    def _send(self, status, body):
        raw = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _auth_ok(self):
        return self.headers.get("Authorization") == f"Bearer tok-{FakeEflow.logins}"

    def do_POST(self):
        cuerpo = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or "{}")
        ruta = urlsplit(self.path).path
        FakeEflow.llamadas.append(("POST", ruta, cuerpo))
        if ruta == "/api/Autenticacion":
            if cuerpo.get("Password") != "pw":
                return self._send(401, {"result": {"success": False, "message": "Invalid username or password"}, "data": None})
            FakeEflow.logins += 1
            return self._send(200, {"result": {"success": True}, "data": {"token": f"tok-{FakeEflow.logins}"}})
        if FakeEflow.rechazar_token_una_vez:
            FakeEflow.rechazar_token_una_vez = False
            return self._send(401, {"success": False, "message": "expired", "errors": [{"code": "UNAUTHORIZED", "message": "x"}]})
        if not self._auth_ok():
            return self._send(401, {"success": False, "message": "no auth", "errors": []})
        if ruta == "/api/Wmh/CrearViajeWmh":
            FakeEflow.ultimo_viaje += 1
            return self._send(200, {"success": True, "message": "ok", "errors": [],
                                    "data": {**cuerpo, "journeyId": FakeEflow.ultimo_viaje}})
        if ruta == "/api/Wmh/AnularViajeWmh":
            return self._send(200, {"success": True, "message": "ok", "errors": [],
                                    "data": {"journeyId": cuerpo["journeyId"], "situation": "INVALIDATED"}})
        items = cuerpo["expediciones"]
        if len(items) > 100:
            return self._send(400, {"success": False, "message": "validación", "data": None,
                                    "errors": [{"code": "LIMITE_LOTE_EXCEDIDO", "message": "100"}]})
        ok = [i for i in items if i["idExpedicion"] not in FakeEflow.errores_por_id]
        mal = [{**{k: i[k] for k in LLAVE}, "idExpedicion": i["idExpedicion"],
                "code": FakeEflow.errores_por_id[i["idExpedicion"]], "message": "rechazada"}
               for i in items if i["idExpedicion"] in FakeEflow.errores_por_id]
        self._send(200, {"success": bool(ok) and not mal, "message": "m",
                         "data": {"total": len(items), "procesadas": len(ok), "fallidas": len(mal), "resultados": ok},
                         "errors": mal})

    def do_GET(self):
        u = urlsplit(self.path)
        FakeEflow.llamadas.append(("GET", u.path, parse_qs(u.query)))
        if u.path == "/api/TestConexion":
            return self._send(200, {"success": True, "message": "ok", "data": {"conectado": True, "baseDatos": "WMS_QA"}, "errors": []})
        if not self._auth_ok():
            return self._send(401, {"success": False, "message": "no auth", "errors": []})
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        size, page = int(q["PageSize"]), int(q["PageNumber"])
        todas = [e for e in FakeEflow.expediciones if e["estado"] == q["Estado"] and e["situacion"] == q["Situacion"]]
        pages = max(1, -(-len(todas) // size))
        self._send(200, {"success": True, "message": "ok", "errors": [], "data": {
            "items": todas[(page - 1) * size: page * size], "pageNumber": page, "pageSize": size,
            "totalRecords": len(todas), "totalPages": pages}})


@pytest.fixture
def api(monkeypatch):
    FakeEflow.expediciones, FakeEflow.llamadas, FakeEflow.logins = [], [], 0
    FakeEflow.rechazar_token_una_vez, FakeEflow.errores_por_id, FakeEflow.ultimo_viaje = False, {}, 8215
    server = HTTPServer(("127.0.0.1", 0), FakeEflow)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("EFLOW_QA_HOST", f"http://127.0.0.1:{server.server_port}/api")
    monkeypatch.setenv("EFLOW_QA_USER", "u")
    monkeypatch.setenv("EFLOW_QA_PASSWORD", "pw")
    monkeypatch.setenv("OMS_SOURCE", "live")
    monkeypatch.delenv("EFLOW_API_WRITE", raising=False)
    eflow_api.reiniciar_token()
    yield FakeEflow
    server.shutdown()
    eflow_api.reiniciar_token()


# --- configuración -----------------------------------------------------------

def test_writer_por_defecto_es_el_api():
    assert isinstance(handoff._escritor_por_defecto(), handoff.EflowApiWriter)


def test_writer_en_mock_no_llama_al_api(monkeypatch):
    monkeypatch.delenv("OMS_SOURCE", raising=False)
    handoff.EflowApiWriter().marcar_generada(PK, 0)  # sin credenciales: lanzaría si llamara


def test_credenciales_desde_el_secreto(monkeypatch):
    for k in ("EFLOW_QA_HOST", "EFLOW_QA_USER", "EFLOW_QA_PASSWORD"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("EFLOW_SECRET_NAME", "/dev/tms/eflow")
    from tms_common import secrets
    monkeypatch.setitem(secrets._cache, "/dev/tms/eflow", {"api": {"host": "http://h/api/", "user": "u", "password": "p"}})
    assert eflow_api._config() == ("http://h/api", "u", "p")


def test_sin_credenciales_lanza(monkeypatch):
    for k in ("EFLOW_QA_HOST", "EFLOW_QA_USER", "EFLOW_QA_PASSWORD", "EFLOW_SECRET_NAME"):
        monkeypatch.delenv(k, raising=False)
    with pytest.raises(eflow_api.EflowApiError, match="credenciales"):
        eflow_api._config()


# --- cliente ------------------------------------------------------------------

def test_test_conexion(api):
    assert eflow_api.test_conexion()["conectado"] is True


def test_login_invalido_lanza_error(api, monkeypatch):
    monkeypatch.setenv("EFLOW_QA_PASSWORD", "mala")
    with pytest.raises(eflow_api.EflowApiError, match="Autenticación"):
        eflow_api.obtener_expediciones(date(2026, 1, 1), date(2026, 1, 2))


def test_obtener_expediciones_recorre_paginas_y_reutiliza_token(api):
    api.expediciones = [_exp(i) for i in range(7)] + [_exp(99, situacion="SOAC")]
    items = eflow_api.obtener_expediciones(date(2026, 11, 1), date(2026, 11, 30), pagina_tam=3)
    assert [i["idExpedicion"] for i in items] == [f"EXP-{i}" for i in range(7)]
    assert api.logins == 1  # un solo login para las 3 páginas


def test_renueva_el_token_ante_401(api):
    eflow_api.cambiar_prioridad([{**LLAVE, "idExpedicion": "EXP-1", "prioridad": 3}])  # login 1
    api.rechazar_token_una_vez = True
    res = eflow_api.cambiar_prioridad([{**LLAVE, "idExpedicion": "EXP-1", "prioridad": 2}])
    assert res.exito and api.logins == 2


def test_lotes_de_100_y_sin_duplicados(api):
    items = [{**LLAVE, "idExpedicion": f"E{i}", "prioridad": 1} for i in range(230)] + [{**LLAVE, "idExpedicion": "E0", "prioridad": 1}]
    res = eflow_api.cambiar_prioridad(items)
    posts = [c for c in api.llamadas if c[1].endswith("CambiarPrioridadExpedicion")]
    assert [len(p[2]["expediciones"]) for p in posts] == [100, 100, 30]
    assert len(res.ok) == 230


def test_error_por_expediente_no_lanza_pero_exigir_exito_si(api):
    api.errores_por_id = {"EXP-2": "ESTADO_INVALIDO"}
    res = eflow_api.generar_acciones([{**LLAVE, "idExpedicion": "EXP-1"}, {**LLAVE, "idExpedicion": "EXP-2"}])
    assert len(res.ok) == 1 and res.error_de("EXP-2")["code"] == "ESTADO_INVALIDO"
    with pytest.raises(eflow_api.EflowApiError, match="ESTADO_INVALIDO"):
        eflow_api.exigir_exito(res, "GenerarAcciones")


def test_solo_lectura_no_envia_escrituras(api, monkeypatch):
    monkeypatch.setenv("EFLOW_API_WRITE", "off")
    res = eflow_api.asignar_viaje([{**LLAVE, "idExpedicion": "EXP-1", "numeroViajeWmh": 20261120}])
    assert not res.errores and not [c for c in api.llamadas if "AsignarNumeroViajeWMH" in c[1]]


def test_sin_red_da_error_claro(monkeypatch):
    monkeypatch.setenv("EFLOW_QA_HOST", "http://127.0.0.1:1/api")
    monkeypatch.setenv("EFLOW_QA_USER", "u")
    monkeypatch.setenv("EFLOW_QA_PASSWORD", "pw")
    eflow_api.reiniciar_token()
    with pytest.raises(eflow_api.EflowApiError, match="No se pudo conectar"):
        eflow_api.test_conexion()


# --- planificación: crear el viaje en WMH y asignar su journeyId (API v3.5.1.1) --

def _pend(n, viaje="20261120-0109-001"):
    return {**LLAVE, "idExpedicion": f"EXP-{n}", "viajeTms": viaje}


def test_plan_crea_el_viaje_en_wmh_y_asigna_su_journey_id(api, monkeypatch):
    monkeypatch.delenv("EFLOW_WMH_USUARIO", raising=False)
    pb = load_stack_module("planning", "plan_builder")
    pb._enviar_viajes_a_eflow([_pend(1), _pend(2), _pend(3, "20261120-0109-002")])
    creados = [c[2] for c in api.llamadas if c[1].endswith("CrearViajeWmh")]
    assert creados == [{"description": "TMS 20261120-0109-001", "createdBy": "admin", "situation": "DISP"},
                       {"description": "TMS 20261120-0109-002", "createdBy": "admin", "situation": "DISP"}]
    asignados = [c[2]["expediciones"] for c in api.llamadas if c[1].endswith("AsignarNumeroViajeWMH")]
    assert asignados == [[{**LLAVE, "idExpedicion": "EXP-1", "numeroViajeWmh": 8216},
                          {**LLAVE, "idExpedicion": "EXP-2", "numeroViajeWmh": 8216}],
                         [{**LLAVE, "idExpedicion": "EXP-3", "numeroViajeWmh": 8217}]]
    api.llamadas.clear()
    pb._enviar_viajes_a_eflow(None)  # modo mock: nada que enviar
    assert api.llamadas == []


def test_plan_anula_el_viaje_wmh_si_ningun_pedido_entra(api, monkeypatch):
    monkeypatch.setenv("EFLOW_WMH_USUARIO", "tms")
    api.errores_por_id = {"EXP-1": "ESTADO_INVALIDO"}
    load_stack_module("planning", "plan_builder")._enviar_viajes_a_eflow([_pend(1)])
    assert next(c[2] for c in api.llamadas if c[1].endswith("CrearViajeWmh"))["createdBy"] == "tms"
    assert [c[2] for c in api.llamadas if c[1].endswith("AnularViajeWmh")] == [{"journeyId": 8216}]


def test_plan_con_escritura_apagada_no_crea_ni_asigna(api, monkeypatch):
    monkeypatch.setenv("EFLOW_API_WRITE", "off")
    load_stack_module("planning", "plan_builder")._enviar_viajes_a_eflow([_pend(1)])
    assert not [c for c in api.llamadas if c[0] == "POST" and "Autenticacion" not in c[1]]


# --- costura del OMS ----------------------------------------------------------

PK = models.PedidoPK("0001", "0109", "0001", "EXP-1")


def _rutas(api):
    return [c[1] for c in api.llamadas if c[0] == "POST" and "Autenticacion" not in c[1]]


def test_writer_actualizar_prioridad_manda_solo_el_numero(api):
    handoff.EflowApiWriter().actualizar_prioridad(PK, 3)
    assert _rutas(api) == ["/api/Expediciones/CambiarPrioridadExpedicion"]
    cuerpo = next(c[2] for c in api.llamadas if c[1].endswith("CambiarPrioridadExpedicion"))
    assert cuerpo["expediciones"][0] == {**LLAVE, "idExpedicion": "EXP-1", "prioridad": 3}


def test_writer_marcar_generada_prioridad_y_generar_acciones(api):
    handoff.EflowApiWriter().marcar_generada(PK, 0)
    assert _rutas(api) == ["/api/Expediciones/CambiarPrioridadExpedicion", "/api/Expediciones/GenerarAcciones"]


def test_writer_propaga_el_rechazo_del_api(api):
    api.errores_por_id = {"EXP-1": "ESTADO_INVALIDO"}
    with pytest.raises(eflow_api.EflowApiError):
        handoff.EflowApiWriter().marcar_generada(PK, 0)


# --- reintento de 'disparo_pendiente': no generar acciones dos veces ------------

def test_llaves_en_situacion_junta_las_situaciones_pedidas(api):
    api.expediciones = [_exp(1, situacion="GENE"), _exp(2, situacion="SOAC"), _exp(3), _exp(4, situacion="CERR")]
    llaves = eflow_api.llaves_en_situacion(("SOAC", "GENE"), date(2026, 1, 1), date(2026, 12, 31))
    assert llaves == {("0001", "0109", "0001", "EXP-1"), ("0001", "0109", "0001", "EXP-2")}


def _pendientes_en_aurora(monkeypatch, *ids):
    """OMS en vivo con Aurora falsa: RECONCILIAR_SQL devuelve esos pendientes; el resto, nada."""
    from tms_common import pg

    completados = []

    def fake_query(sql, params=()):
        if sql == handoff.RECONCILIAR_SQL:
            return [{"eflow_id_almacen": "0001", "eflow_id_compania": "0109", "eflow_id_sucursal": "0001",
                     "eflow_id_expedicion": i, "priority": 0} for i in ids]
        if sql == handoff._COMPLETAR_SQL:
            completados.append(params[3])
        return []

    monkeypatch.setenv("OMS_SOURCE", "live")
    monkeypatch.setattr(pg, "query", fake_query)
    return completados


def _expediciones_enviadas(api, ruta):
    return [e["idExpedicion"] for c in api.llamadas if c[0] == "POST" and c[1].endswith(ruta)
            for e in c[2]["expediciones"]]


def test_reintento_no_vuelve_a_generar_acciones_si_ya_salio_de_disp(api, monkeypatch):
    # EXP-1 ya está GENE en eFlow (la primera vez sí pasó); EXP-2 sigue DISP (la primera vez falló).
    api.expediciones = [_exp(1, situacion="GENE"), _exp(2)]
    completados = _pendientes_en_aurora(monkeypatch, "EXP-1", "EXP-2")

    assert handoff.reconciliar_pendientes(escritor=handoff.EflowApiWriter()) == 2
    assert _expediciones_enviadas(api, "GenerarAcciones") == ["EXP-2"]
    assert sorted(_expediciones_enviadas(api, "CambiarPrioridadExpedicion")) == ["EXP-1", "EXP-2"]
    assert sorted(completados) == ["EXP-1", "EXP-2"]


def test_reintento_no_hace_nada_si_no_puede_consultar_eflow(api, monkeypatch):
    completados = _pendientes_en_aurora(monkeypatch, "EXP-1")

    def caido(*a, **k):
        raise eflow_api.EflowApiError("API caída")

    monkeypatch.setattr(eflow_api, "llaves_en_situacion", caido)
    assert handoff.reconciliar_pendientes(escritor=handoff.EflowApiWriter()) == 0
    assert _expediciones_enviadas(api, "GenerarAcciones") == [] and completados == []


# --- lectura del ingest -------------------------------------------------------

def test_ingest_lee_la_cola_del_api_con_la_forma_del_sql(api, monkeypatch):
    monkeypatch.setenv("EFLOW_API_DIAS_ATRAS", "0")
    api.expediciones = [
        _exp(1, "2999-01-02"),
        _exp(2, "2999-01-01"),
        _exp(3, "2000-01-01"),                       # fecha vencida: fuera
        _exp(4, "2999-01-03", numeroViajeWmh=555),   # ya tiene viaje: fuera
    ]
    filas, en_cola = ingest._eflow_api_disp_disp(500)
    assert [f["IDEXPEDICION"] for f in filas] == ["EXP-2", "EXP-1"]  # ordenadas por fecha
    # en_cola = TODO lo DISP/DISP del API (también vencidos y con viaje): base de los salientes.
    assert en_cola == {(f"EXP-{n}", "0109") for n in (1, 2, 3, 4)}
    f = filas[0]
    assert f["FECHA"] == "2999-01-01" and f["TPEXES"] == "DISP" and f["PESOPEDIDO_TOTAL"] is None
    assert f["IDCLIENTE"] == "CLI-1" and f["OBSERVACIONES"] == "Entrega matutina"
