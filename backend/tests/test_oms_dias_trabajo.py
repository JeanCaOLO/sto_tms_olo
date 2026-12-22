"""OMS: liberar N días de TRABAJO antes de la salida (sin domingos ni feriados de CR).

Cubre el cálculo puro (`dias_trabajo_oms`, `handoff_pedidos.evaluar_liberacion`), la carga de
feriados, el motivo `oms_release_reason` (barrido y acciones manuales), la cola con
`country_id` y el endpoint `GET /api/v1/oms/por-liberar`.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from conftest import body_of, http_event, load_stack_module

# Calendario de referencia (2026): 2026-10-03 sáb, 10-04 dom, 10-05 lun, 12-26 sáb.
FERIADOS_NAVIDAD = {date(2026, 12, 24), date(2026, 12, 25)}


def _dt(d: date) -> datetime:
    return datetime(d.year, d.month, d.day, tzinfo=timezone.utc)


# --- dias_trabajo_oms (funciones puras) -------------------------------------------
def test_es_dia_trabajo_domingo_y_feriado_no_sabado_si():
    dt = load_stack_module("oms", "dias_trabajo_oms")
    assert dt.es_dia_trabajo(date(2026, 10, 3), set())          # sábado: se trabaja
    assert not dt.es_dia_trabajo(date(2026, 10, 4), set())      # domingo
    assert not dt.es_dia_trabajo(date(2026, 12, 25), FERIADOS_NAVIDAD)
    assert dt.es_dia_trabajo(date(2026, 12, 23), FERIADOS_NAVIDAD)


def test_n_dias_trabajo_antes_cero_devuelve_la_misma_fecha():
    dt = load_stack_module("oms", "dias_trabajo_oms")
    assert dt.n_dias_trabajo_antes(date(2026, 10, 4), 0, set()) == date(2026, 10, 4)  # aunque sea domingo


def test_n_dias_trabajo_antes_salta_domingo():
    dt = load_stack_module("oms", "dias_trabajo_oms")
    assert dt.n_dias_trabajo_antes(date(2026, 10, 5), 1, set()) == date(2026, 10, 3)   # lun -> sáb


def test_n_dias_trabajo_antes_n2_cruza_domingo_y_feriado():
    dt = load_stack_module("oms", "dias_trabajo_oms")
    # Salida mar 13-10; lun 12-10 feriado, dom 11-10: cuenta sáb 10 (1) y vie 9 (2).
    assert dt.n_dias_trabajo_antes(date(2026, 10, 13), 2, {date(2026, 10, 12)}) == date(2026, 10, 9)


# --- evaluar_liberacion: apertura y motivo ------------------------------------
def test_salida_lunes_n1_libera_el_sabado_dia_no_laborable():
    h = load_stack_module("oms", "handoff_pedidos")
    salida = _dt(date(2026, 10, 5))
    assert h.evaluar_liberacion(salida, date(2026, 10, 3), 1) == (True, "dia_no_laborable")
    assert h.evaluar_liberacion(salida, date(2026, 10, 2), 1) == (False, None)  # viernes: aún no


def test_salida_26_dic_con_24_y_25_feriados_libera_el_23():
    h = load_stack_module("oms", "handoff_pedidos")
    salida = _dt(date(2026, 12, 26))
    assert h.fecha_apertura(salida, 1, FERIADOS_NAVIDAD) == (date(2026, 12, 23), "dia_no_laborable")
    assert h.evaluar_liberacion(salida, date(2026, 12, 22), 1, no_laborables=FERIADOS_NAVIDAD) == (False, None)
    assert h.evaluar_liberacion(salida, date(2026, 12, 23), 1, no_laborables=FERIADOS_NAVIDAD) == (True, "dia_no_laborable")
    # Sin la tabla de feriados el 25 sería el día de liberación (calendario).
    assert h.fecha_apertura(salida, 1) == (date(2026, 12, 25), "ventana")


def test_salida_jueves_normal_libera_el_miercoles_ventana():
    h = load_stack_module("oms", "handoff_pedidos")
    salida = _dt(date(2026, 10, 8))
    assert h.fecha_apertura(salida, 1, set()) == (date(2026, 10, 7), "ventana")
    assert h.evaluar_liberacion(salida, date(2026, 10, 7), 1) == (True, "ventana")
    assert h.evaluar_liberacion(salida, date(2026, 10, 6), 1) == (False, None)


def test_salida_en_feriado_o_domingo_se_libera_el_dia_de_trabajo_anterior():
    h = load_stack_module("oms", "handoff_pedidos")
    # Salida el feriado vie 25-12, N=1: el 24 es día de trabajo -> ventana normal.
    assert h.fecha_apertura(_dt(date(2026, 12, 25)), 1, {date(2026, 12, 25)}) == (date(2026, 12, 24), "ventana")
    # Con el 24 también feriado, retrocede hasta el 23.
    assert h.fecha_apertura(_dt(date(2026, 12, 25)), 1, FERIADOS_NAVIDAD) == (date(2026, 12, 23), "dia_no_laborable")
    # Salida un domingo, N=1: el sábado, que es día de trabajo (calendario: sáb).
    assert h.fecha_apertura(_dt(date(2026, 10, 4)), 1, set()) == (date(2026, 10, 3), "ventana")


def test_n2_cruzando_domingo_y_feriado():
    h = load_stack_module("oms", "handoff_pedidos")
    salida = _dt(date(2026, 10, 13))
    assert h.fecha_apertura(salida, 2, {date(2026, 10, 12)}) == (date(2026, 10, 9), "dia_no_laborable")
    # Mismo caso sin feriado: solo el domingo -> vie 9 -> ... sáb 10 (1), vie 9 (2) = 9? No: lun 12 (1), sáb 10 (2).
    assert h.fecha_apertura(salida, 2, set()) == (date(2026, 10, 10), "dia_no_laborable")


def test_sin_dispatch_date_usa_delivery_date_y_motivo_sin_fecha_salida():
    h = load_stack_module("oms", "handoff_pedidos")
    entrega = _dt(date(2026, 10, 8))
    assert h.evaluar_liberacion(None, date(2026, 10, 7), 1, delivery_date=entrega) == (True, "sin_fecha_salida")
    assert h.evaluar_liberacion(None, date(2026, 10, 6), 1, delivery_date=entrega) == (False, None)


def test_sin_ninguna_fecha_no_se_libera():
    h = load_stack_module("oms", "handoff_pedidos")
    assert h.evaluar_liberacion(None, date(2026, 10, 7), 1) == (False, None)


def test_cliente_retira_libera_de_inmediato_con_su_motivo():
    h = load_stack_module("oms", "handoff_pedidos")
    assert h.evaluar_liberacion(_dt(date(2027, 1, 1)), date(2026, 10, 1), 1, cliente_retira=True) == (True, "cliente_retira")


def test_set_vacio_igual_salta_domingos_y_no_restringe_liberar_en_feriado():
    h = load_stack_module("oms", "handoff_pedidos")
    assert h.fecha_apertura(_dt(date(2026, 10, 5)), 1, set()) == (date(2026, 10, 3), "dia_no_laborable")
    # El barrido corre un feriado (25-12) y el pedido ya está en su ventana: se libera.
    assert h.evaluar_liberacion(_dt(date(2026, 12, 26)), date(2026, 12, 25), 1, no_laborables=FERIADOS_NAVIDAD)[0]


def test_en_ventana_liberacion_sigue_devolviendo_bool_y_acepta_feriados():
    h = load_stack_module("oms", "handoff_pedidos")
    assert h.en_ventana_liberacion(_dt(date(2026, 12, 26)), date(2026, 12, 23), 1, no_laborables=FERIADOS_NAVIDAD) is True
    assert h.en_ventana_liberacion(_dt(date(2026, 12, 26)), date(2026, 12, 22), 1, no_laborables=FERIADOS_NAVIDAD) is False


# --- SQL: el motivo se escribe en las dos escrituras ----------------------------
def _pedido(models, **kw):
    base = dict(id_almacen="0001", id_compania="0109", id_sucursal="0001", id_expedicion="9001",
                fecha_expedicion_planificada=_dt(date(2026, 12, 26)), dispatch_date=_dt(date(2026, 12, 26)),
                numero_viaje="20261226-0109-001", planning_run_id="plan-1", customer_id="cofersa",
                country_id="cr", warehouse_id="w1")
    base.update(kw)
    return models.PedidoCandidato(**base)


class _Escritor:
    def marcar_generada(self, pk, prioridad):
        pass


def test_liberar_escribe_el_motivo_en_ambas_escrituras_con_y_sin_prioridad(monkeypatch):
    h = load_stack_module("oms", "handoff_pedidos")
    models = load_stack_module("oms", "models")
    from tms_common import pg
    llamadas = []
    monkeypatch.setenv("OMS_SOURCE", "live")
    monkeypatch.setattr(pg, "query", lambda sql, params=(): llamadas.append((sql, list(params))) or [{"id": "o"}])
    pedido = _pedido(models)
    registro = models.RegistroPrioridad(pk=pedido.pk, prioridad=2, score=0.0, cliente_retira=False)
    h.liberar_pedido(pedido, registro, motivo="dia_no_laborable", escritor=_Escritor())
    h.liberar_pedido(pedido, registro, prioridad_liberacion=0, motivo="ventana", escritor=_Escritor())
    assert len(llamadas) == 4  # dos UPDATE por liberación (pendiente y completado)
    for sql, _ in llamadas:
        assert "oms_release_reason = %s" in sql
    assert [p[2] for _, p in llamadas[:2]] == ["dia_no_laborable", "dia_no_laborable"]
    assert [p[3] for _, p in llamadas[2:]] == ["ventana", "ventana"]  # tras priority
    assert [p[2] for _, p in llamadas[2:]] == [0, 0]


def test_liberar_sin_motivo_explicito_es_manual(monkeypatch):
    h = load_stack_module("oms", "handoff_pedidos")
    models = load_stack_module("oms", "models")
    from tms_common import pg
    llamadas = []
    monkeypatch.setenv("OMS_SOURCE", "live")
    monkeypatch.setattr(pg, "query", lambda sql, params=(): llamadas.append(list(params)) or [{"id": "o"}])
    pedido = _pedido(models)
    h.liberar_pedido(pedido, models.RegistroPrioridad(pk=pedido.pk, prioridad=2, score=0.0, cliente_retira=False),
                     escritor=_Escritor())
    assert all(p[2] == "manual" for p in llamadas)


# --- Cola: trae el país del almacén ---------------------------------------------
def test_cola_trae_country_id_del_almacen(monkeypatch):
    cola = load_stack_module("oms", "cola_candidatos")
    from tms_common import pg
    llamadas = []
    fila = {"eflow_id_almacen": "0001", "eflow_id_compania": "0109", "eflow_id_sucursal": "0001",
            "eflow_id_expedicion": "9001", "delivery_date": _dt(date(2026, 12, 26)),
            "warehouse_id": "w1", "country_id": "pais-cr", "customer_id": "c1"}
    monkeypatch.setenv("OMS_SOURCE", "live")
    monkeypatch.setattr(pg, "query", lambda sql, params=(): llamadas.append(sql) or [fila])
    pedidos = cola.candidatos(limite=10)
    assert llamadas[0].count("JOIN tbl_warehouses w ON w.id = o.warehouse_id") == 1
    assert "w.country_id" in llamadas[0]
    assert pedidos[0].country_id == "pais-cr"


def test_resolucion_de_scope_con_country_id_lleno_no_cambia_si_no_hay_filas_de_pais(monkeypatch):
    """`reglas_config` ya resuelve CUSTOMER -> WAREHOUSE -> COUNTRY -> GLOBAL: con country_id
    lleno solo cambia el resultado si existe una fila scope=country (hoy no hay ninguna)."""
    rc = load_stack_module("oms", "reglas_config")
    models = load_stack_module("oms", "models")
    from tms_common import pg
    base = {"customer_id": None, "warehouse_id": None, "country_id": None, "priorizar": True, "reglas": {},
            "dias_prep_picking": 1, "escala_prioridad": 100, "estrategia": None, "ancla_fecha": None,
            "prioridad_piso": None}
    filas = [{**base, "scope_type": "global"},
             {**base, "scope_type": "customer", "customer_id": "cofersa", "priorizar": False}]
    monkeypatch.setenv("OMS_SOURCE", "live")
    monkeypatch.setattr(pg, "query", lambda sql, params=(): filas)
    resolver = rc.cargar_resolver()
    sin_pais = _pedido(models, customer_id="otro", country_id=None)
    con_pais = _pedido(models, customer_id="otro", country_id="pais-cr")
    assert resolver(sin_pais).priorizar == resolver(con_pais).priorizar is True
    assert resolver(_pedido(models, customer_id="cofersa", country_id="pais-cr")).priorizar is False


# --- feriados.py ---------------------------------------------------------------
def test_feriados_cargar_mock_devuelve_vacio():
    f = load_stack_module("oms", "feriados")
    assert f.cargar(["pais-cr"], date(2026, 12, 1)) == {}


def test_feriados_cargar_live_una_consulta_acotada_y_solo_oficiales(monkeypatch):
    f = load_stack_module("oms", "feriados")
    from tms_common import pg
    llamadas = []
    filas = [{"country_id": "pais-cr", "holiday_date": date(2026, 12, 25)},
             {"country_id": "pais-cr", "holiday_date": date(2026, 12, 24)}]
    monkeypatch.setenv("OMS_SOURCE", "live")
    monkeypatch.setattr(pg, "query", lambda sql, params=(): llamadas.append((sql, list(params))) or filas)
    res = f.cargar(["pais-cr", "pais-cr", None], date(2026, 12, 20))
    assert len(llamadas) == 1
    sql, params = llamadas[0]
    assert "kind = 'oficial'" in sql
    assert params == [["pais-cr"], date(2026, 12, 5), date(2027, 2, 18)]  # hoy-15 .. hoy+60
    assert res == {"pais-cr": {date(2026, 12, 24), date(2026, 12, 25)}}
    assert f.de_pedido(res, "pais-cr") == res["pais-cr"]
    assert f.de_pedido(res, None) == set() and f.de_pedido(res, "otro") == set()
    assert f.cargar([None], date(2026, 12, 20)) == {}  # sin países no consulta


def test_hoy_cr_es_utc_menos_6():
    f = load_stack_module("oms", "feriados")
    esperado = (datetime.now(timezone.utc) - timedelta(hours=6)).date()
    assert f.hoy_cr() in {esperado, esperado + timedelta(days=1)}  # tolera el cruce de medianoche


# --- Barrido: motivo por pedido -------------------------------------------------
def _barrido(monkeypatch, pedidos, hoy, feriados_por_pais):
    app = load_stack_module("oms", "app")
    models = load_stack_module("oms", "models")
    config = models.ConfiguracionReglas(pesos={"fecha_t1": 1.0}, priorizar=False)  # pass-through: sin motor
    monkeypatch.setattr(app.cola_candidatos, "candidatos", lambda *a, **k: pedidos)
    monkeypatch.setattr(app.feriados, "cargar", lambda paises, h: feriados_por_pais)
    monkeypatch.setattr(app.handoff_pedidos, "reconciliar_pendientes", lambda **k: 0)
    liberados = []
    monkeypatch.setattr(app.handoff_pedidos, "liberar_pedido",
                        lambda pedido, registro, **kw: liberados.append((pedido.id_expedicion, kw["motivo"]))
                        or app.handoff_pedidos.ESTADO_COMPLETADO)
    monkeypatch.setattr(app.oms_log, "registrar", lambda *a, **k: None)
    app.correr(hoy=hoy, resolver_config=lambda _p: config)
    return liberados


def test_barrido_libera_el_23_dic_con_motivo_dia_no_laborable(monkeypatch):
    models = load_stack_module("oms", "models")
    pedido = _pedido(models, id_expedicion="A1")
    ferias = {"cr": FERIADOS_NAVIDAD}
    assert _barrido(monkeypatch, [pedido], date(2026, 12, 22), ferias) == []
    assert _barrido(monkeypatch, [pedido], date(2026, 12, 23), ferias) == [("A1", "dia_no_laborable")]


def test_barrido_motivos_por_pedido_ventana_y_sin_fecha_de_salida(monkeypatch):
    models = load_stack_module("oms", "models")
    normal = _pedido(models, id_expedicion="N", dispatch_date=_dt(date(2026, 10, 8)),
                     fecha_expedicion_planificada=_dt(date(2026, 10, 8)))
    sin_salida = _pedido(models, id_expedicion="S", dispatch_date=None,
                         fecha_expedicion_planificada=_dt(date(2026, 10, 8)))
    res = _barrido(monkeypatch, [normal, sin_salida], date(2026, 10, 7), {})
    assert sorted(res) == [("N", "ventana"), ("S", "sin_fecha_salida")]


def test_barrido_usa_la_fecha_de_costa_rica_por_defecto(monkeypatch):
    app = load_stack_module("oms", "app")
    visto = []
    monkeypatch.setattr(app.feriados, "hoy_cr", lambda: date(2026, 12, 23))
    monkeypatch.setattr(app.cola_candidatos, "candidatos", lambda *a, **k: [])
    monkeypatch.setattr(app.feriados, "cargar", lambda p, h: visto.append(h) or {})
    monkeypatch.setattr(app.handoff_pedidos, "reconciliar_pendientes", lambda **k: 0)
    monkeypatch.setattr(app.oms_log, "registrar", lambda *a, **k: None)
    app.correr(resolver_config=lambda _p: None)
    assert visto == [date(2026, 12, 23)]


# --- Acciones manuales: motivo 'manual' ------------------------------------------
def test_acciones_manuales_escriben_motivo_manual(monkeypatch):
    app = load_stack_module("oms", "app")
    capturado = []
    monkeypatch.setattr(app.handoff_pedidos, "liberar_pedido",
                        lambda pedido, registro, **kw: capturado.append(kw["motivo"])
                        or app.handoff_pedidos.ESTADO_COMPLETADO)
    monkeypatch.setattr(app.oms_log, "registrar", lambda *a, **k: None)
    app.procesar_viaje(http_event("POST /api/v1/oms/viajes/{numero_viaje}/procesar",
                                  path={"numero_viaje": "20261010-002"}))
    llave = {"id_almacen": "0001", "id_compania": "0109", "id_sucursal": "0001", "id_expedicion": "1002"}
    app.liberar_pedidos(http_event("POST /api/v1/oms/pedidos/liberar", body={"pedidos": [llave], "motivo": "urgente"}))
    assert capturado == ["manual", "manual"]


# --- GET /api/v1/oms/por-liberar -------------------------------------------------
def test_por_liberar_calcula_el_dia_de_liberacion_en_dias_de_trabajo(monkeypatch):
    app = load_stack_module("oms", "app")
    models = load_stack_module("oms", "models")
    pedidos = [
        _pedido(models, id_expedicion="A", numero_viaje="V1"),                       # sáb 26-12 -> mié 23
        _pedido(models, id_expedicion="B", numero_viaje="V1"),
        _pedido(models, id_expedicion="C", numero_viaje="V2", dispatch_date=_dt(date(2026, 12, 29)),
                fecha_expedicion_planificada=_dt(date(2026, 12, 29))),               # mar 29 -> lun 28
        _pedido(models, id_expedicion="D", dispatch_date=None),                      # sin salida: se omite
    ]
    visto = {}
    monkeypatch.setattr(app.pg, "query", lambda sql, params=(): [{"organization_id": "org-1"}])
    monkeypatch.setattr(app.cola_candidatos, "priorizados_pendientes",
                        lambda org, **kw: visto.update(org=org, **kw) or pedidos)
    monkeypatch.setattr(app.feriados, "hoy_cr", lambda: date(2026, 12, 23))
    monkeypatch.setattr(app.feriados, "cargar", lambda paises, h: {"cr": FERIADOS_NAVIDAD})
    monkeypatch.setattr(app.reglas_config, "cargar_resolver",
                        lambda: (lambda _p: models.ConfiguracionReglas(pesos={}, priorizar=True)))
    resp = app.por_liberar(http_event("GET /api/v1/oms/por-liberar",
                                      user={"id": "u1", "email": "a@b.c"}))
    data = body_of(resp)["data"]
    assert visto["org"] == "org-1"
    assert data == [
        {"dispatchDate": "2026-12-26", "ventanaAbre": "2026-12-23", "abreHoy": True,
         "motivo": "dia_no_laborable", "pedidos": 2, "viajes": 1},
        {"dispatchDate": "2026-12-29", "ventanaAbre": "2026-12-28", "abreHoy": False,
         "motivo": "ventana", "pedidos": 1, "viajes": 1},
    ]


def test_por_liberar_requiere_permiso_de_lectura(caller_permissions):
    import pytest
    from conftest import make_permissions
    from tms_common.errors import HttpError
    app = load_stack_module("oms", "app")
    # "oms" a secas no existe en el catálogo de módulos: no debe bastar.
    for modulos in ({"planificacion": ("view",)}, {"oms": ("view",)}, {"oms.cola": ("view", "edit")}):
        caller_permissions.set(make_permissions(modulos))
        with pytest.raises(HttpError) as exc:
            app.por_liberar(http_event("GET /api/v1/oms/por-liberar", user={"id": "u1", "email": "a@b.c"}))
        assert exc.value.status == 403


def test_por_liberar_deja_pasar_a_un_rol_no_admin_con_lectura_del_panel(monkeypatch, caller_permissions):
    """Un rol como Operaciones (oms.panel: view, sin ser admin) tiene que ver la agenda."""
    from conftest import make_permissions
    app = load_stack_module("oms", "app")
    caller_permissions.set(make_permissions({"oms.panel": ("view",)}))
    monkeypatch.setattr(app.pg, "query", lambda sql, params=(): [{"organization_id": "org-1"}])
    monkeypatch.setattr(app.cola_candidatos, "priorizados_pendientes", lambda org, **kw: [])
    monkeypatch.setattr(app.feriados, "cargar", lambda paises, h: {})
    monkeypatch.setattr(app.reglas_config, "cargar_resolver", lambda: (lambda _p: None))
    resp = app.por_liberar(http_event("GET /api/v1/oms/por-liberar", user={"id": "u1", "email": "a@b.c"}))
    assert body_of(resp)["data"] == []


def test_priorizados_pendientes_filtra_por_org_y_encabezados(monkeypatch):
    cola = load_stack_module("oms", "cola_candidatos")
    from tms_common import pg
    llamadas = []
    monkeypatch.setenv("OMS_SOURCE", "live")
    monkeypatch.setattr(pg, "query", lambda sql, params=(): llamadas.append((sql, list(params))) or [])
    cola.priorizados_pendientes("org-1", warehouse="w1", customer=None, country="pais-cr",
                                paises_permitidos=("pais-cr",))
    sql, params = llamadas[0]
    assert "prioritization_run_id IS NOT NULL" in sql and "oms_processed_at IS NULL" in sql
    assert "o.organization_id = %s" in sql and "o.warehouse_id = %s::uuid" in sql
    assert "o.customer_id" not in sql.split("WHERE")[1]
    assert params == ["org-1", "w1", "pais-cr", ["pais-cr"]]


def test_el_input_del_scheduler_se_reconoce_como_evento_programado():
    """template.yaml (ScheduleV2) manda este Input; app.handler debe correr el barrido, no la API."""
    import json
    import re
    from pathlib import Path
    app = load_stack_module("oms", "app")
    plantilla = (Path(__file__).resolve().parent.parent / "oms" / "template.yaml").read_text(encoding="utf-8")
    entrada = json.loads(re.search(r"Input: '(\{.*\})'", plantilla).group(1))
    assert app._es_evento_programado(entrada)
    assert "Type: ScheduleV2" in plantilla and "ScheduleExpressionTimezone: America/Costa_Rica" in plantilla
    assert "Default: cron(15 5-16 * * ? *)" in plantilla
