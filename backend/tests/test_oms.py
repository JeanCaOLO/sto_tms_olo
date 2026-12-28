"""Tests del esqueleto del motor de reglas del OMS (intent 260826-modulo-oms).

Testing Posture del proyecto: el cálculo de prioridad (score) es un submódulo
PURO y se prueba sin I/O. Estos tests cargan el stack `oms` vía conftest y no
tocan DB ni red (OMS_SOURCE=mock por default). pytest, un archivo por módulo.
"""

import dataclasses
from datetime import date, datetime, timezone

import pytest

from conftest import body_of, http_event, load_stack_module, make_permissions


# --- Submódulo puro de score (el corazón testeable) ---------------------------

def test_score_ponderado_suma_por_peso_de_cada_regla():
    score = load_stack_module("oms", "score")
    models = load_stack_module("oms", "models")
    config = models.ConfiguracionReglas(pesos={"fecha_t1": 2.0, "observaciones": 0.5})
    resultados = [
        models.ResultadoRegla(regla="fecha_t1", puntos=10.0),
        models.ResultadoRegla(regla="observaciones", puntos=4.0),
    ]
    # 2.0*10 + 0.5*4 = 22
    assert score.score_ponderado(resultados, config) == 22.0


def test_score_ponderado_ignora_regla_sin_peso_configurado():
    score = load_stack_module("oms", "score")
    models = load_stack_module("oms", "models")
    config = models.ConfiguracionReglas(pesos={"fecha_t1": 1.0})  # 'observaciones' sin peso
    resultados = [
        models.ResultadoRegla(regla="fecha_t1", puntos=5.0),
        models.ResultadoRegla(regla="observaciones", puntos=99.0),
    ]
    assert score.score_ponderado(resultados, config) == 5.0


def test_score_a_prioridad_mas_score_da_menor_numero():
    score = load_stack_module("oms", "score")
    models = load_stack_module("oms", "models")
    config = models.ConfiguracionReglas(pesos={})
    p_bajo = score.score_a_prioridad(0.0, cliente_retira=False, config=config)
    p_alto = score.score_a_prioridad(50.0, cliente_retira=False, config=config)
    # Numérica invertida: más score => prioridad menor (más urgente).
    assert p_alto < p_bajo
    assert p_bajo == score.PRIORIDAD_BASE


def test_score_a_prioridad_se_acota_al_minimo():
    score = load_stack_module("oms", "score")
    models = load_stack_module("oms", "models")
    config = models.ConfiguracionReglas(pesos={})
    # Score enorme no baja de PRIORIDAD_MINIMA (1).
    assert score.score_a_prioridad(10_000.0, cliente_retira=False, config=config) == score.PRIORIDAD_MINIMA


def test_score_a_prioridad_cliente_retira_cortocircuita_a_maxima():
    score = load_stack_module("oms", "score")
    models = load_stack_module("oms", "models")
    config = models.ConfiguracionReglas(pesos={}, prioridad_cliente_retira=1)
    assert score.score_a_prioridad(0.0, cliente_retira=True, config=config) == 1


def test_score_a_prioridad_respeta_escala_por_compania():
    # Escala de Cofersa = 5: la prioridad nunca sale de 1..5 y sigue invertida
    # (más score → menor número). Score máximo → 1; score 0 → tope de la escala (5).
    score = load_stack_module("oms", "score")
    models = load_stack_module("oms", "models")
    config = models.ConfiguracionReglas(pesos={}, escala_prioridad=5)
    p_urgente = score.score_a_prioridad(score.PRIORIDAD_BASE, cliente_retira=False, config=config)
    p_sin_urgencia = score.score_a_prioridad(0.0, cliente_retira=False, config=config)
    assert p_urgente == 1
    assert p_sin_urgencia == 5
    # Cualquier score intermedio cae dentro de la escala y es monótono.
    valores = [score.score_a_prioridad(s, cliente_retira=False, config=config) for s in (0, 25, 50, 75, 100)]
    assert all(1 <= v <= 5 for v in valores)
    assert valores == sorted(valores, reverse=True)


# --- ReglaFecha (T-1, fallback por centinela) ---------------------------------

def _pedido(models, *, fecha, obs=None, exp="1", lead_time_days=None,
            numero_viaje=None, planning_run_id="plan-1"):
    return models.PedidoCandidato(
        id_almacen="0001", id_compania="0109", id_sucursal="0001", id_expedicion=exp,
        fecha_expedicion_planificada=fecha, observaciones=obs,
        lead_time_days=lead_time_days, numero_viaje=numero_viaje,
        planning_run_id=planning_run_id,
    )


def test_regla_fecha_urgente_cuando_objetivo_ya_llego():
    regla_fecha = load_stack_module("oms", "regla_fecha")
    models = load_stack_module("oms", "models")
    config = models.ConfiguracionReglas(pesos={})
    # Entrega mañana, lead_time 1 día => objetivo = hoy => urgente.
    hoy = date(2026, 10, 1)
    pedido = _pedido(models, fecha=datetime(2026, 10, 2, tzinfo=timezone.utc), lead_time_days=1)
    r = regla_fecha.evaluar(pedido, config, hoy)
    assert r.puntos == regla_fecha.PUNTOS_URGENTE


def test_regla_fecha_menos_puntos_con_mas_margen():
    regla_fecha = load_stack_module("oms", "regla_fecha")
    models = load_stack_module("oms", "models")
    config = models.ConfiguracionReglas(pesos={})
    hoy = date(2026, 10, 1)
    cercano = regla_fecha.evaluar(
        _pedido(models, fecha=datetime(2026, 10, 3, tzinfo=timezone.utc), lead_time_days=1), config, hoy)
    lejano = regla_fecha.evaluar(
        _pedido(models, fecha=datetime(2026, 10, 9, tzinfo=timezone.utc), lead_time_days=1), config, hoy)
    assert cercano.puntos > lejano.puntos


def test_regla_fecha_lead_time_dinamico_del_pedido():
    """El lead_time es por pedido (dinámico), no un parámetro de config: a mayor
    lead_time, objetivo más temprano => más urgente para la misma fecha de entrega."""
    regla_fecha = load_stack_module("oms", "regla_fecha")
    models = load_stack_module("oms", "models")
    config = models.ConfiguracionReglas(pesos={})
    hoy = date(2026, 10, 1)
    entrega = datetime(2026, 10, 6, tzinfo=timezone.utc)
    corto = regla_fecha.evaluar(_pedido(models, fecha=entrega, lead_time_days=1), config, hoy)   # objetivo 10-05
    largo = regla_fecha.evaluar(_pedido(models, fecha=entrega, lead_time_days=3), config, hoy)   # objetivo 10-03
    assert largo.puntos > corto.puntos


def test_regla_fecha_lead_time_null_usa_default():
    """lead_time_days NULL => aplica LEAD_TIME_DEFAULT_DIAS (1 día, Cofersa)."""
    regla_fecha = load_stack_module("oms", "regla_fecha")
    models = load_stack_module("oms", "models")
    config = models.ConfiguracionReglas(pesos={})
    hoy = date(2026, 10, 1)
    entrega = datetime(2026, 10, 2, tzinfo=timezone.utc)
    con_null = regla_fecha.evaluar(_pedido(models, fecha=entrega, lead_time_days=None), config, hoy)
    con_default = regla_fecha.evaluar(
        _pedido(models, fecha=entrega, lead_time_days=models.LEAD_TIME_DEFAULT_DIAS), config, hoy)
    assert con_null.puntos == con_default.puntos == regla_fecha.PUNTOS_URGENTE


def test_regla_fecha_fallback_por_centinela_no_por_null():
    regla_fecha = load_stack_module("oms", "regla_fecha")
    models = load_stack_module("oms", "models")
    config = models.ConfiguracionReglas(pesos={})
    hoy = date(2026, 10, 1)
    centinela = datetime(1900, 1, 1, tzinfo=timezone.utc)
    r = regla_fecha.evaluar(_pedido(models, fecha=centinela, lead_time_days=1), config, hoy)
    assert r.puntos == regla_fecha.PUNTOS_FALLBACK
    assert "centinela" in r.detalle.lower()


# --- AnalizadorObservaciones (stub cliente retira + degradación) --------------

def test_observaciones_detecta_cliente_retira_con_stub():
    obs = load_stack_module("oms", "analizador_observaciones")
    models = load_stack_module("oms", "models")
    pedido = _pedido(models, fecha=datetime(2026, 10, 5, tzinfo=timezone.utc), obs="El cliente retira en bodega")
    r = obs.evaluar(pedido)
    assert r.cliente_retira is True
    assert r.puntos == obs.PUNTOS_CLIENTE_RETIRA


def test_observaciones_sin_texto_es_neutro():
    obs = load_stack_module("oms", "analizador_observaciones")
    models = load_stack_module("oms", "models")
    pedido = _pedido(models, fecha=datetime(2026, 10, 5, tzinfo=timezone.utc), obs="")
    r = obs.evaluar(pedido)
    assert r.cliente_retira is False
    assert r.puntos == 0.0


def test_observaciones_degrada_sin_bloquear_si_clasificador_falla():
    obs = load_stack_module("oms", "analizador_observaciones")
    models = load_stack_module("oms", "models")

    def clasificador_roto(_texto):
        raise RuntimeError("Bedrock caído")

    pedido = _pedido(models, fecha=datetime(2026, 10, 5, tzinfo=timezone.utc), obs="algo")
    r = obs.evaluar(pedido, clasificador_roto)
    assert r.cliente_retira is False
    assert r.puntos == 0.0  # no rompe la corrida


# --- ColaCandidatos (polling de columna sobre public.tbl_orders, v4) --------------

def test_cola_live_filtra_por_planning_run_id_y_oms_processed_at(monkeypatch):
    cola = load_stack_module("oms", "cola_candidatos")
    from tms_common import pg

    llamadas = []

    def fake_query(sql, params=()):
        llamadas.append((sql, list(params)))
        return [{
            "eflow_id_almacen": "0001", "eflow_id_compania": "0109",
            "eflow_id_sucursal": "0001", "eflow_id_expedicion": "P0002002260922",
            "delivery_date": datetime(2026, 10, 2, tzinfo=timezone.utc),
            "lead_time_days": 2, "numero_viaje": "20261002-001",
            "planning_run_id": "plan-1", "oms_processed_at": None,
            "observaciones": "obs", "delivery_zone": "GAM", "customer_type": "MAYOREO",
            "total_weight": 10.0, "total_volume": 1.0,
            "warehouse_id": "w1", "customer_id": "cofersa",
        }]

    monkeypatch.setenv("OMS_SOURCE", "live")
    monkeypatch.setattr(pg, "query", fake_query)

    pedidos = cola.candidatos(limite=50)
    sql, params = llamadas[0]
    # Filtro de polling v4: la columna es la única fuente de verdad de activación.
    assert "planning_run_id IS NOT NULL" in sql
    assert "oms_processed_at IS NULL" in sql
    # Lee de public.tbl_orders, no de EXPEDICIONESCABECERA; sin wms_trip_number / NUMEROVIAJEWMH.
    assert "FROM tbl_orders" in sql
    assert "EXPEDICIONESCABECERA" not in sql and "wms_trip_number" not in sql and "NUMEROVIAJEWMH" not in sql
    assert params == [50]
    assert len(pedidos) == 1
    assert pedidos[0].numero_viaje == "20261002-001"
    assert pedidos[0].lead_time_days == 2
    assert pedidos[0].pk.id_expedicion == "P0002002260922"


def test_cola_mock_refleja_el_modelo_v4():
    cola = load_stack_module("oms", "cola_candidatos")
    pedidos = cola.candidatos()
    # Todos ya corridos por Planificación (planning_run_id) y sin procesar por el OMS.
    assert all(p.planning_run_id is not None for p in pedidos)
    assert all(p.oms_processed_at is None for p in pedidos)
    # lead_time dinámico: al menos uno NULL (default) y otros con valor.
    assert any(p.lead_time_days is None for p in pedidos)
    assert any(p.lead_time_days is not None for p in pedidos)


# --- HandoffPedidosOMS ADR-013: priorizar (deja DISP) vs. liberar (GENE + costura) ---

def test_priorizar_live_deja_disp_y_no_estampa_oms_processed_at(monkeypatch):
    """(a) Priorizar hace UPDATE tbl_orders SIN 'GENE' ni oms_processed_at y NO usa la costura."""
    handoff = load_stack_module("oms", "handoff_pedidos")
    models = load_stack_module("oms", "models")
    from tms_common import pg

    llamadas = []
    monkeypatch.setenv("OMS_SOURCE", "live")
    monkeypatch.setattr(pg, "query", lambda sql, params=(): llamadas.append((sql, list(params))) or [{"id": "o-1"}])
    pedido = _pedido(models, fecha=datetime(2026, 10, 2, tzinfo=timezone.utc), exp="P0002002260922")
    registro = models.RegistroPrioridad(pk=pedido.pk, prioridad=2, score=80.0, cliente_retira=False)

    handoff.priorizar_pedido(pedido, registro, "corrida-1")

    # Una sola escritura (no hay costura en priorizar) a orders por la llave EFLOW.
    assert len(llamadas) == 1
    sql, params = llamadas[0]
    assert "UPDATE tbl_orders" in sql and "eflow_id_expedicion" in sql
    # Priorizar NO libera: no estampa oms_processed_at ni pone 'GENE'.
    assert "oms_processed_at" not in sql
    assert "wms_situation" not in sql
    assert params == [2, 80.0, handoff.ESTADO_PRIORIZADO, "corrida-1",
                      "0001", "0109", "0001", "P0002002260922"]
    # Nunca SQL contra eFlow.
    assert not any("EXPEDICIONESCABECERA" in c[0] for c in llamadas)


def test_priorizar_live_falla_si_el_pedido_no_esta_en_orders(monkeypatch):
    handoff = load_stack_module("oms", "handoff_pedidos")
    models = load_stack_module("oms", "models")
    from tms_common import pg

    monkeypatch.setenv("OMS_SOURCE", "live")
    monkeypatch.setattr(pg, "query", lambda sql, params=(): [])
    pedido = _pedido(models, fecha=datetime(2026, 10, 2, tzinfo=timezone.utc), exp="NO-EXISTE")
    registro = models.RegistroPrioridad(pk=pedido.pk, prioridad=1, score=100.0, cliente_retira=False)

    with pytest.raises(handoff.PedidoNoIngerido):
        handoff.priorizar_pedido(pedido, registro, "corrida-1")


def test_liberar_escritura2_va_por_la_costura_y_no_toca_eflow():
    """La liberación fija 'GENE' + PRIORIDAD por EscritorSituacion, nunca eFlow real."""
    handoff = load_stack_module("oms", "handoff_pedidos")
    models = load_stack_module("oms", "models")

    marcados = []

    class EscritorFake:
        def marcar_generada(self, pk, prioridad):
            marcados.append((pk, prioridad))

    pedido = _pedido(models, fecha=datetime(2026, 10, 2, tzinfo=timezone.utc), exp="1001")
    registro = models.RegistroPrioridad(pk=pedido.pk, prioridad=3, score=70.0, cliente_retira=False)
    estado = handoff.liberar_pedido(pedido, registro, escritor=EscritorFake())
    assert estado == handoff.ESTADO_COMPLETADO
    assert marcados == [(pedido.pk, 3)]


def test_liberar_completa_en_mock():
    handoff = load_stack_module("oms", "handoff_pedidos")
    models = load_stack_module("oms", "models")
    pedido = _pedido(models, fecha=datetime(2026, 10, 2, tzinfo=timezone.utc), exp="1001")
    registro = models.RegistroPrioridad(pk=pedido.pk, prioridad=1, score=100.0, cliente_retira=False)
    estado = handoff.liberar_pedido(pedido, registro)
    assert estado == handoff.ESTADO_COMPLETADO


def test_liberar_live_escribe_gene_y_estampa_oms_processed_at(monkeypatch):
    """(b) Liberar: UPDATE tbl_orders con 'GENE' + oms_processed_at=now() y pasa por la costura."""
    handoff = load_stack_module("oms", "handoff_pedidos")
    models = load_stack_module("oms", "models")
    from tms_common import pg

    llamadas = []
    monkeypatch.setenv("OMS_SOURCE", "live")
    monkeypatch.setattr(pg, "query", lambda sql, params=(): llamadas.append((sql, list(params))) or [{"id": "o-1"}])
    pedido = _pedido(models, fecha=datetime(2026, 10, 2, tzinfo=timezone.utc), exp="P0002002260922")
    registro = models.RegistroPrioridad(pk=pedido.pk, prioridad=2, score=80.0, cliente_retira=False)

    marcados = []
    estado = handoff.liberar_pedido(pedido, registro, escritor=_EscritorQueAnota(marcados))

    assert estado == handoff.ESTADO_COMPLETADO
    sql, params = llamadas[0]
    # Escritura 1: UPDATE tbl_orders con 'GENE' + oms_processed_at = now() (= LIBERADO).
    assert "UPDATE tbl_orders" in sql and "eflow_id_expedicion" in sql
    assert "oms_processed_at = now()" in sql
    assert params == ["GENE", handoff.ESTADO_PENDIENTE, "manual", "0001", "0109", "0001", "P0002002260922"]
    # Escritura 2 fue a la costura (API de ePRAC), nunca SQL contra eFlow.
    assert marcados == [(pedido.pk, 2)]
    assert not any("EXPEDICIONESCABECERA" in c[0] for c in llamadas)


class _EscritorQueAnota:
    """Costura fake: anota (pk, prioridad) de cada liberación."""

    def __init__(self, marcados):
        self.marcados = marcados

    def marcar_generada(self, pk, prioridad):
        self.marcados.append((pk, prioridad))


def test_el_escritor_por_defecto_es_el_api_de_eprac():
    handoff = load_stack_module("oms", "handoff_pedidos")
    assert isinstance(handoff._escritor_por_defecto(), handoff.EflowApiWriter)


def test_liberar_queda_pendiente_si_falla_la_escritura_2():
    """(c) Si la escritura 2 (costura) falla, el pedido queda 'disparo_pendiente'."""
    handoff = load_stack_module("oms", "handoff_pedidos")
    models = load_stack_module("oms", "models")

    class EscritorRoto:
        def marcar_generada(self, pk, prioridad):
            raise RuntimeError("endpoint caído")

    # En mock la escritura 1 no toca DB; el estado pendiente viene de la costura rota.
    pedido = _pedido(models, fecha=datetime(2026, 10, 2, tzinfo=timezone.utc), exp="1001")
    registro = models.RegistroPrioridad(pk=pedido.pk, prioridad=1, score=100.0, cliente_retira=False)
    estado = handoff.liberar_pedido(pedido, registro, escritor=EscritorRoto())
    assert estado == handoff.ESTADO_PENDIENTE


def test_liberar_live_falla_si_el_pedido_no_esta_en_orders(monkeypatch):
    handoff = load_stack_module("oms", "handoff_pedidos")
    models = load_stack_module("oms", "models")
    from tms_common import pg

    monkeypatch.setenv("OMS_SOURCE", "live")
    monkeypatch.setattr(pg, "query", lambda sql, params=(): [])
    pedido = _pedido(models, fecha=datetime(2026, 10, 2, tzinfo=timezone.utc), exp="NO-EXISTE")
    registro = models.RegistroPrioridad(pk=pedido.pk, prioridad=1, score=100.0, cliente_retira=False)

    with pytest.raises(handoff.PedidoNoIngerido):
        handoff.liberar_pedido(pedido, registro)


def test_liberar_cofersa_estampa_prioridad_cero_y_la_manda_a_la_costura(monkeypatch):
    """Compañía priorizada por el OMS: al liberar, orders.priority = 0 y 0 va a eFlow."""
    handoff = load_stack_module("oms", "handoff_pedidos")
    models = load_stack_module("oms", "models")
    from tms_common import pg

    llamadas = []
    monkeypatch.setenv("OMS_SOURCE", "live")
    monkeypatch.setattr(pg, "query", lambda sql, params=(): llamadas.append((sql, list(params))) or [{"id": "o-1"}])
    pedido = _pedido(models, fecha=datetime(2026, 10, 2, tzinfo=timezone.utc), exp="1001")
    registro = models.RegistroPrioridad(pk=pedido.pk, prioridad=2, score=80.0, cliente_retira=False)

    marcados = []
    estado = handoff.liberar_pedido(pedido, registro, prioridad_liberacion=0, escritor=_EscritorQueAnota(marcados))

    assert estado == handoff.ESTADO_COMPLETADO
    sql1, params1 = llamadas[0]
    # Escritura 1 fija priority = 0 (además de GENE + oms_processed_at).
    assert "priority = %s" in sql1
    assert params1 == ["GENE", handoff.ESTADO_PENDIENTE, 0, "manual", "0001", "0109", "0001", "1001"]
    # La costura (API de ePRAC) recibió la PRIORIDAD 0, no la de origen (2).
    assert marcados == [(pedido.pk, 0)]


def test_liberar_pass_through_no_toca_priority_y_conserva_la_de_origen(monkeypatch):
    """EPA (pass-through): sin prioridad_liberacion, NO se escribe orders.priority y la
    costura recibe la prioridad de EFLOW intacta."""
    handoff = load_stack_module("oms", "handoff_pedidos")
    models = load_stack_module("oms", "models")
    from tms_common import pg

    llamadas = []
    monkeypatch.setenv("OMS_SOURCE", "live")
    monkeypatch.setattr(pg, "query", lambda sql, params=(): llamadas.append((sql, list(params))) or [{"id": "o-1"}])
    pedido = _pedido(models, fecha=datetime(2026, 10, 2, tzinfo=timezone.utc), exp="1001")
    registro = models.RegistroPrioridad(pk=pedido.pk, prioridad=2, score=0.0, cliente_retira=False)

    marcados = []
    handoff.liberar_pedido(pedido, registro, escritor=_EscritorQueAnota(marcados))  # EPA: sin prioridad_liberacion

    sql1, _ = llamadas[0]
    assert "priority = %s" not in sql1  # no se toca orders.priority
    assert marcados == [(pedido.pk, 2)]  # conserva su prioridad de EFLOW


def test_barrido_libera_con_cero_las_priorizadas_y_conserva_las_pass_through(monkeypatch):
    """El barrido pasa prioridad_liberacion=0 a las compañías priorizar=true (Cofersa)
    y None a las pass-through (EPA), que conservan su prioridad."""
    app = load_stack_module("oms", "app")
    models = load_stack_module("oms", "models")

    capturado = []
    monkeypatch.setattr(app.handoff_pedidos, "liberar_pedido",
                        lambda pedido, registro, **kw: capturado.append(kw.get("prioridad_liberacion"))
                        or app.handoff_pedidos.ESTADO_COMPLETADO)

    pedido = _pedido(models, fecha=datetime(2026, 10, 2, tzinfo=timezone.utc), exp="1001")
    registro = models.RegistroPrioridad(pk=pedido.pk, prioridad=2, score=0.0, cliente_retira=False)
    cofersa = models.ConfiguracionReglas(pesos={}, priorizar=True)
    epa = models.ConfiguracionReglas(pesos={}, priorizar=False)

    app._liberar([(pedido, cofersa, registro), (pedido, epa, registro)])

    assert capturado == [app.PRIORIDAD_LIBERADO, None]  # 0 para Cofersa, None (conserva) para EPA


# --- Pasada 1b: sincronizar el número de prioridad a eFlow sin liberar ---------

def test_sincronizar_prioridad_usa_la_costura_sin_liberar():
    """La pasada 1b llama a `actualizar_prioridad` (número), NUNCA a `marcar_generada`
    (liberación): refleja el número en eFlow dejando la situación intacta."""
    handoff = load_stack_module("oms", "handoff_pedidos")
    models = load_stack_module("oms", "models")

    actualizados = []

    class EscritorFake:
        def actualizar_prioridad(self, pk, prioridad):
            actualizados.append((pk, prioridad))

        def marcar_generada(self, pk, prioridad):  # no debe invocarse al sincronizar
            raise AssertionError("sincronizar_prioridad NO debe liberar (marcar_generada)")

    pedido = _pedido(models, fecha=datetime(2026, 10, 4, tzinfo=timezone.utc), exp="1001", lead_time_days=1)
    registro = models.RegistroPrioridad(pk=pedido.pk, prioridad=2, score=0.0, cliente_retira=False)

    handoff.sincronizar_prioridad(pedido, registro, escritor=EscritorFake())

    assert actualizados == [(pedido.pk, 2)]


def test_barrido_sincroniza_solo_la_prioridad_cambiada_y_no_liberada(monkeypatch):
    """Pasada 1b en el barrido: sincroniza a eFlow SOLO los priorizados que siguen en
    cola (no los que se liberan en la corrida) y cuyo número cambió vs. el previo."""
    app = load_stack_module("oms", "app")
    models = load_stack_module("oms", "models")

    cofersa = models.ConfiguracionReglas(pesos={"fecha_t1": 1.0}, priorizar=True,
                                         estrategia="dias_hasta_salida", dias_prep_picking=1)

    def mk(exp, entrega, dispatch, priority):
        return models.PedidoCandidato(
            id_almacen="0001", id_compania="0109", id_sucursal="0001", id_expedicion=exp,
            fecha_expedicion_planificada=datetime(entrega.year, entrega.month, entrega.day, tzinfo=timezone.utc),
            lead_time_days=1, numero_viaje=f"v-{exp}", planning_run_id="plan-1",
            dispatch_date=datetime(dispatch.year, dispatch.month, dispatch.day, tzinfo=timezone.utc),
            customer_id="cofersa", priority=priority)

    # hoy=10-01, dias_prep_picking=1. A: dispatch 10-02 => en ventana (se libera, no sync).
    # B: fuera de ventana, priority None => cambia (4 != None) => se sincroniza con 4.
    # C: fuera de ventana, priority ya = 3 (objetivo 10-04 => 3 días) => NO se sincroniza.
    pedidos = [
        mk("A", date(2026, 10, 2), date(2026, 10, 2), None),
        mk("B", date(2026, 10, 6), date(2026, 10, 20), None),
        mk("C", date(2026, 10, 5), date(2026, 10, 20), 3),
    ]
    monkeypatch.setattr(app.cola_candidatos, "candidatos", lambda *a, **k: pedidos)

    sincronizados = []
    monkeypatch.setattr(app.handoff_pedidos, "sincronizar_prioridad",
                        lambda pedido, registro, **kw: sincronizados.append((pedido.id_expedicion, registro.prioridad)))
    monkeypatch.setattr(app.handoff_pedidos, "liberar_pedido",
                        lambda pedido, registro, **kw: app.handoff_pedidos.ESTADO_COMPLETADO)

    resumen = app.correr(hoy=date(2026, 10, 1), resolver_config=lambda _p: cofersa)

    assert sincronizados == [("B", 4)]       # solo B: priorizado, no liberado y cambió
    assert resumen["sincronizados"] == 1
    assert resumen["liberados"] == 1         # A


# --- (f') Días de anticipo por ZONA (handoff Planificación 2026-11-09) ---

def test_offset_liberacion_prefiere_zona_y_cae_al_default_por_scope():
    """`_offset_liberacion`: usa pedido.dias_anticipo (de tbl_zones) si hay match; si es
    None (pedido sin zona), cae a config.dias_prep_picking."""
    app = load_stack_module("oms", "app")
    models = load_stack_module("oms", "models")
    config = models.ConfiguracionReglas(pesos={}, priorizar=True, dias_prep_picking=1)

    def ped(dias_anticipo):
        return models.PedidoCandidato(
            id_almacen="0001", id_compania="0109", id_sucursal="0001", id_expedicion="1",
            fecha_expedicion_planificada=datetime(2026, 10, 10, tzinfo=timezone.utc),
            dias_anticipo=dias_anticipo, customer_id="cofersa")

    assert app._offset_liberacion(ped(3), config) == 3        # la zona manda
    assert app._offset_liberacion(ped(None), config) == 1     # sin zona => default por scope


def test_barrido_usa_dias_anticipo_de_la_zona_sobre_el_default(monkeypatch):
    """El barrido toma los días de anticipo de la ZONA del pedido para la ventana. Con el
    mismo dispatch, el que trae dias_anticipo=3 (zona lejana) libera y el que no trae zona
    (None → default dias_prep_picking=1) todavía no."""
    app = load_stack_module("oms", "app")
    models = load_stack_module("oms", "models")

    cofersa = models.ConfiguracionReglas(pesos={"fecha_t1": 1.0}, priorizar=True,
                                         estrategia="dias_hasta_salida", dias_prep_picking=1)

    def mk(exp, dispatch, dias_anticipo):
        return models.PedidoCandidato(
            id_almacen="0001", id_compania="0109", id_sucursal="0001", id_expedicion=exp,
            fecha_expedicion_planificada=datetime(dispatch.year, dispatch.month, dispatch.day, tzinfo=timezone.utc),
            lead_time_days=1, numero_viaje=f"v-{exp}", planning_run_id="plan-1",
            dispatch_date=datetime(dispatch.year, dispatch.month, dispatch.day, tzinfo=timezone.utc),
            dias_anticipo=dias_anticipo, customer_id="cofersa")

    # hoy=10-01, dispatch 10-03 para ambos.
    # Z: dias_anticipo=3 => apertura 09-30 => 10-01>=09-30 => LIBERA (con el default 1 NO libraría).
    # N: dias_anticipo=None => cae a dias_prep_picking=1 => apertura 10-02 => 10-01<10-02 => NO libera.
    pedidos = [mk("Z", date(2026, 10, 3), 3), mk("N", date(2026, 10, 3), None)]
    monkeypatch.setattr(app.cola_candidatos, "candidatos", lambda *a, **k: pedidos)

    liberados = []
    monkeypatch.setattr(app.handoff_pedidos, "priorizar_pedido", lambda *a, **k: None)
    monkeypatch.setattr(app.handoff_pedidos, "sincronizar_prioridad", lambda *a, **k: None)

    def _libera(pedido, registro, **kw):
        liberados.append(pedido.id_expedicion)
        return app.handoff_pedidos.ESTADO_COMPLETADO

    monkeypatch.setattr(app.handoff_pedidos, "liberar_pedido", _libera)

    resumen = app.correr(hoy=date(2026, 10, 1), resolver_config=lambda _p: cofersa)

    assert liberados == ["Z"]            # solo Z: su zona (3 días) abre la ventana
    assert resumen["liberados"] == 1


# --- (f) Ventana de liberación (predicado puro) — falla si se rompe el predicado ---

def test_en_ventana_borde_dia_de_liberacion_es_true():
    handoff = load_stack_module("oms", "handoff_pedidos")
    dispatch = date(2026, 10, 8)
    # hoy == dispatch_date − dias_prep_picking (1) => día exacto de liberación => True.
    assert handoff.en_ventana_liberacion(dispatch, date(2026, 10, 7), 1) is True


def test_en_ventana_un_dia_antes_es_false():
    handoff = load_stack_module("oms", "handoff_pedidos")
    dispatch = date(2026, 10, 8)
    # Un día antes de la apertura (10-06 < 10-07) => NO libera. Falla si se usa '>' o
    # se invierte el signo de dias_prep_picking.
    assert handoff.en_ventana_liberacion(dispatch, date(2026, 10, 6), 1) is False


def test_en_ventana_despues_del_dia_sigue_true():
    handoff = load_stack_module("oms", "handoff_pedidos")
    dispatch = date(2026, 10, 8)
    assert handoff.en_ventana_liberacion(dispatch, date(2026, 10, 9), 1) is True


def test_en_ventana_dispatch_null_es_false():
    handoff = load_stack_module("oms", "handoff_pedidos")
    assert handoff.en_ventana_liberacion(None, date(2026, 10, 9), 1) is False


# --- Política dispatch_date NULL (2026-10-22): cliente-retira inmediato + fallback delivery_date ---

def test_en_ventana_cliente_retira_libera_de_inmediato():
    handoff = load_stack_module("oms", "handoff_pedidos")
    # Sin dispatch_date ni delivery_date, pero cliente-retira => libera igual.
    assert handoff.en_ventana_liberacion(None, date(2026, 10, 9), 1, cliente_retira=True) is True


def test_en_ventana_cliente_retira_ignora_dispatch_futuro():
    handoff = load_stack_module("oms", "handoff_pedidos")
    # dispatch_date lejano NO frena a cliente-retira (ignora la ventana).
    assert handoff.en_ventana_liberacion(date(2026, 12, 1), date(2026, 10, 9), 1, cliente_retira=True) is True


def test_en_ventana_dispatch_null_cae_a_delivery_date_en_ventana():
    handoff = load_stack_module("oms", "handoff_pedidos")
    # Sin dispatch_date: ancla = delivery_date. 10-08 − 1 = 10-07 <= hoy 10-07 => True.
    assert handoff.en_ventana_liberacion(
        None, date(2026, 10, 7), 1, delivery_date=date(2026, 10, 8)) is True


def test_en_ventana_dispatch_null_delivery_lejano_es_false():
    handoff = load_stack_module("oms", "handoff_pedidos")
    # Sin dispatch_date y delivery_date lejano => NO libera todavía.
    assert handoff.en_ventana_liberacion(
        None, date(2026, 10, 6), 1, delivery_date=date(2026, 10, 8)) is False


def test_en_ventana_acepta_datetime_como_dispatch():
    handoff = load_stack_module("oms", "handoff_pedidos")
    dispatch = datetime(2026, 10, 8, 0, 0, tzinfo=timezone.utc)
    assert handoff.en_ventana_liberacion(dispatch, date(2026, 10, 7), 1) is True
    assert handoff.en_ventana_liberacion(dispatch, date(2026, 10, 6), 1) is False


# --- MotorReglasOMS (orquestación) + corrida de punta a punta -----------------

def test_motor_prioriza_cliente_retira_por_encima():
    motor = load_stack_module("oms", "motor_reglas")
    cola = load_stack_module("oms", "cola_candidatos")
    pedidos = cola.candidatos()
    registros = motor.priorizar(pedidos, motor.config_por_defecto, hoy=date(2026, 10, 1))
    por_pk = {(r.pk.id_expedicion): r for r in registros}
    # El pedido 1004 trae "el cliente retira" => prioridad máxima (1).
    assert por_pk["1004"].cliente_retira is True
    assert por_pk["1004"].prioridad == 1


def test_corrida_dos_pasadas_prioriza_todo_libera_solo_ventana():
    """(e) Barrido ADR-013 en mock: prioriza los 4 y libera los que califican.

    Con hoy=2026-10-01 y dias_prep_picking=1 liberan DOS: 1001 (dispatch 10-02, cruza
    la ventana) y 1004 (cliente-retira → libera de inmediato). 1002 (10-10) y 1003
    (dispatch NULL → delivery 10-15) quedan fuera. Todos quedan priorizados.
    """
    app = load_stack_module("oms", "app")
    resumen = app.correr(hoy=date(2026, 10, 1))
    assert resumen["modo"] == "mock"
    assert resumen["total"] == 4
    assert resumen["priorizados"] == 4
    assert resumen["liberados"] == 2   # 1001 (ventana) + 1004 (cliente-retira)
    assert resumen["pendientes"] == 0
    assert len(resumen["prioridades"]) == 2  # detalle = solo lo liberado


def test_corrida_libera_mas_viajes_cuando_avanza_el_dia():
    """Avanzando `hoy`, más viajes cruzan la ventana (por viaje "gratis")."""
    app = load_stack_module("oms", "app")
    # 10-01: 1001 (ventana) + 1004 (cliente-retira) = 2.
    temprano = app.correr(hoy=date(2026, 10, 1))
    # 10-09: además abre 1002 (dispatch 10-10, apertura 10-09) = 3.
    tarde = app.correr(hoy=date(2026, 10, 9))
    assert temprano["priorizados"] == tarde["priorizados"] == 4
    assert temprano["liberados"] == 2
    assert tarde["liberados"] == 3
    assert tarde["liberados"] > temprano["liberados"]


def test_procesar_viaje_manual_ignora_la_ventana(monkeypatch):
    """(d) Acción manual: libera los pedidos de un numero_viaje ignorando la ventana.

    El pedido 1002 (viaje 20261010-002, dispatch 10-10) está MUY fuera de la ventana
    respecto a hoy, pero la acción manual lo libera igual; otro viaje NO se toca.
    """
    app = load_stack_module("oms", "app")
    libres = []
    monkeypatch.setattr(app.handoff_pedidos, "liberar_pedido",
                        lambda pedido, registro, **kw: libres.append(pedido.numero_viaje) or app.handoff_pedidos.ESTADO_COMPLETADO)

    event = http_event("POST /api/v1/oms/viajes/{numero_viaje}/procesar",
                       path={"numero_viaje": "20261010-002"})
    resp = app.procesar_viaje(event)
    data = body_of(resp)["data"]
    assert data["numero_viaje"] == "20261010-002"
    assert data["total"] == 1 and data["liberados"] == 1
    # Solo se liberó el viaje pedido, ningún otro.
    assert libres == ["20261010-002"]


def test_procesar_viaje_manual_filtra_subconjunto_de_pedidos(monkeypatch):
    """El body opcional id_expediciones restringe a un subconjunto del viaje."""
    app = load_stack_module("oms", "app")
    libres = []
    monkeypatch.setattr(app.handoff_pedidos, "liberar_pedido",
                        lambda pedido, registro, **kw: libres.append(pedido.id_expedicion) or app.handoff_pedidos.ESTADO_COMPLETADO)

    # Viaje 20261002-001 (pedido 1001); pedir un id que NO está => no libera nada.
    event = http_event("POST /api/v1/oms/viajes/{numero_viaje}/procesar",
                       path={"numero_viaje": "20261002-001"},
                       body={"id_expediciones": ["9999"]})
    resp = app.procesar_viaje(event)
    assert body_of(resp)["data"]["liberados"] == 0
    assert libres == []


@pytest.mark.parametrize("modulos", [
    {"oms.cola": ("view", "create", "edit", "delete", "export")},  # Operaciones: edita la Cola
    {"oms.liberar": ("view",)},                                     # el módulo, pero sin 'edit'
    {"oms": ("edit",)},                                             # el permiso viejo ya no vale
])
def test_procesar_viaje_manual_requiere_permiso(monkeypatch, caller_permissions, modulos):
    """La acción manual está gated por rol: sin 'edit' en 'oms.liberar' (sql/89) => 403."""
    from tms_common.errors import HttpError

    app = load_stack_module("oms", "app")
    caller_permissions.set(make_permissions(modulos))
    event = http_event("POST /api/v1/oms/viajes/{numero_viaje}/procesar",
                       path={"numero_viaje": "20261002-001"})
    with pytest.raises(HttpError) as exc:
        app.procesar_viaje(event)
    assert exc.value.status == 403


_LLAVE_1002 = {"id_almacen": "0001", "id_compania": "0109", "id_sucursal": "0001", "id_expedicion": "1002"}


def _liberar_pedidos_con(monkeypatch, app, *, priorizar: bool, body: dict):
    """Ejecuta `liberar_pedidos` con config fija; devuelve (resp, kw de liberar, logs)."""
    models = load_stack_module("oms", "models")
    config = models.ConfiguracionReglas(pesos={}, priorizar=priorizar)
    monkeypatch.setattr(app.reglas_config, "cargar_resolver", lambda: (lambda _p: config))
    capturado, logs = [], []
    monkeypatch.setattr(app.handoff_pedidos, "liberar_pedido",
                        lambda pedido, registro, **kw: capturado.append((pedido.id_expedicion, registro.prioridad, kw))
                        or app.handoff_pedidos.ESTADO_COMPLETADO)
    monkeypatch.setattr(app.oms_log, "registrar", lambda *a, **kw: logs.append((a, kw)))
    event = http_event("POST /api/v1/oms/pedidos/liberar", body=body)
    return app.liberar_pedidos(event), capturado, logs


def test_liberar_pedidos_cofersa_estampa_cero_y_audita_manual(monkeypatch):
    """Cofersa (priorizar=true): prioridad 0 (+GENE vía liberar_pedido), ignora la ventana,
    y el motivo queda en el log con actor='manual'."""
    app = load_stack_module("oms", "app")
    resp, capturado, logs = _liberar_pedidos_con(
        monkeypatch, app, priorizar=True,
        body={"pedidos": [_LLAVE_1002], "motivo": "cliente urgente"})
    data = body_of(resp)["data"]
    assert data["total"] == 1 and data["liberados"] == 1 and data["no_encontrados"] == []
    assert [c[0] for c in capturado] == ["1002"]
    assert capturado[0][2]["prioridad_liberacion"] == 0
    assert data["prioridades"][0]["prioridad"] == 0
    (_args, kw) = logs[-1]
    assert kw["actor"] == "manual" and kw["detail"]["motivo"] == "cliente urgente"


def test_liberar_pedidos_epa_conserva_prioridad_de_origen(monkeypatch):
    """EPA (pass-through): NUNCA 0; conserva la prioridad de origen (1/2) y no recalcula."""
    app = load_stack_module("oms", "app")
    resp, capturado, _logs = _liberar_pedidos_con(
        monkeypatch, app, priorizar=False, body={"pedidos": [_LLAVE_1002]})
    data = body_of(resp)["data"]
    assert data["liberados"] == 1
    assert capturado[0][2]["prioridad_liberacion"] is None
    assert data["prioridades"][0]["prioridad"] == capturado[0][1] != 0


def test_liberar_pedidos_reporta_no_encontrados_y_valida_body(monkeypatch):
    from tms_common.errors import HttpError

    app = load_stack_module("oms", "app")
    resp, capturado, _ = _liberar_pedidos_con(
        monkeypatch, app, priorizar=True, body={"pedidos": [{**_LLAVE_1002, "id_expedicion": "9999"}]})
    assert body_of(resp)["data"]["no_encontrados"] == [{**_LLAVE_1002, "id_expedicion": "9999"}]
    assert capturado == []
    for malo in ({"pedidos": []}, {"id_expediciones": ["1002"]},
                 {"pedidos": [{"id_expedicion": "1002"}]}, {"pedidos": [{**_LLAVE_1002, "id_almacen": 1}]}):
        with pytest.raises(HttpError) as exc:
            app.liberar_pedidos(http_event("POST /api/v1/oms/pedidos/liberar", body=malo))
        assert exc.value.status == 400


def test_liberar_pedidos_usa_la_llave_completa_no_solo_el_numero(monkeypatch):
    """Mismo nº de expedición en dos compañías: solo se libera el de la llave pedida."""
    app = load_stack_module("oms", "app")
    base = app.cola_candidatos._mock_candidatos()
    otro = dataclasses.replace(next(p for p in base if p.id_expedicion == "1002"), id_compania="0200")
    monkeypatch.setattr(app.cola_candidatos, "_mock_candidatos", lambda: base + [otro])
    resp, capturado, _ = _liberar_pedidos_con(
        monkeypatch, app, priorizar=True, body={"pedidos": [{**_LLAVE_1002, "id_compania": "0200"}]})
    assert body_of(resp)["data"]["liberados"] == 1
    assert len(capturado) == 1


def test_por_llaves_live_busca_toda_la_cola_por_la_llave_completa(monkeypatch):
    """En vivo la búsqueda manual no lleva el LIMIT del barrido y filtra por las 4 columnas."""
    cola = load_stack_module("oms", "cola_candidatos")
    models = load_stack_module("oms", "models")
    from tms_common import pg

    llamadas = []
    monkeypatch.setenv("OMS_SOURCE", "live")
    monkeypatch.setattr(pg, "query", lambda sql, params=None: llamadas.append((sql, params)) or [])
    assert cola.por_llaves([models.PedidoPK("0001", "0109", "0001", "1002"),
                            models.PedidoPK("0002", "0109", "0001", "1003")]) == []
    sql, params = llamadas[0]
    assert "LIMIT" not in sql and "oms_processed_at IS NULL" in sql
    assert params == [["0001", "0002"], ["0109", "0109"], ["0001", "0001"], ["1002", "1003"]]
    cola.por_viaje("20261010-002")
    assert "LIMIT" not in llamadas[1][0] and llamadas[1][1] == ["20261010-002"]


@pytest.mark.parametrize("modulos", [
    {"oms.cola": ("view", "create", "edit", "delete", "export")},  # Operaciones: edita la Cola
    {"oms.liberar": ("view",)},
    {"oms": ("edit",)},
])
def test_liberar_pedidos_requiere_permiso(caller_permissions, modulos):
    from tms_common.errors import HttpError

    app = load_stack_module("oms", "app")
    caller_permissions.set(make_permissions(modulos))
    with pytest.raises(HttpError) as exc:
        app.liberar_pedidos(http_event("POST /api/v1/oms/pedidos/liberar",
                                       body={"pedidos": [_LLAVE_1002]}))
    assert exc.value.status == 403


@pytest.mark.parametrize("rol", ["Admin", "Administrador", "SuperAdministrador", "SuperUsuario"])
def test_los_administradores_tienen_oms_liberar_sin_filas(monkeypatch, rol):
    """Admin y superadmin liberan: tienen todo el catálogo por código, sin filas en
    tbl_role_permissions (sql/89 solo le da filas al Coordinador)."""
    from tms_common import permissions, pg

    app = load_stack_module("oms", "app")
    caller = {"id": "app-1", "is_active": True, "role_id": "role-1", "role_name": rol, "all_countries": True}

    def fake_query(sql, params=()):
        if sql == permissions.CALLER_SQL:
            return [caller]
        if sql == permissions.MODULES_SQL:
            return [{"key": "oms.cola"}, {"key": "oms.liberar"}]
        raise AssertionError(sql)  # un administrador no lee tbl_role_permissions

    monkeypatch.setattr(pg, "query", fake_query)
    perms = permissions.for_user("auth-1")
    perms.require(*app.PERMISO_PROCESAR)
    assert "edit" in perms.to_json()["modules"]["oms.liberar"]


def test_liberar_pedidos_lo_puede_hacer_un_rol_no_admin_con_oms_liberar(monkeypatch, caller_permissions):
    """Coordinador (sql/89): no es administrador, pero tiene 'edit' en 'oms.liberar'."""
    app = load_stack_module("oms", "app")
    caller_permissions.set(make_permissions({"oms.liberar": ("edit",), "oms.cola": ("view",)}))
    resp, capturado, _ = _liberar_pedidos_con(monkeypatch, app, priorizar=True,
                                              body={"pedidos": [_LLAVE_1002]})
    assert body_of(resp)["data"]["liberados"] == 1
    assert [c[0] for c in capturado] == ["1002"]


def test_reprioriza_idempotente_sin_duplicar_el_no_liberado():
    """(f/idempotencia) Un pedido priorizado-no-liberado se re-prioriza en otro barrido
    sin duplicar: dos corridas con el mismo `hoy` dan el mismo conteo liberado."""
    app = load_stack_module("oms", "app")
    r1 = app.correr(hoy=date(2026, 10, 1))
    r2 = app.correr(hoy=date(2026, 10, 1))
    assert r1["priorizados"] == r2["priorizados"] == 4
    assert r1["liberados"] == r2["liberados"] == 2


def test_health_route():
    app = load_stack_module("oms", "app")
    resp = app.handler(http_event("GET /api/v1/oms/health"), None)
    assert resp["statusCode"] == 200
    assert body_of(resp)["data"]["ok"] is True


# --- Config por scope (reglas_config): mapeo del jsonb por regla ---------------

def test_config_desde_fila_mapea_reglas_aplica_peso_prioridad():
    """El jsonb `reglas` (por regla) se traduce a ConfiguracionReglas: solo entran
    al score las reglas con aplica=true; prioridad de cliente-retira sale de su regla."""
    rc = load_stack_module("oms", "reglas_config")
    fila = {
        "scope_type": "global", "customer_id": None, "warehouse_id": None, "country_id": None,
        "priorizar": True, "dias_prep_picking": 2,
        "reglas": {
            "fecha_t1": {"aplica": True, "peso": 1.5},
            "observaciones": {"aplica": False, "peso": 9.0},  # desactivada: no pesa
            "cliente_retira": {"aplica": True, "peso": 0.0, "prioridad": 2},
        },
    }
    cfg = rc.config_desde_fila(fila)
    assert cfg.pesos == {"fecha_t1": 1.5, "cliente_retira": 0.0}
    assert cfg.prioridad_cliente_retira == 2
    assert cfg.dias_prep_picking == 2
    assert cfg.priorizar is True


def test_config_desde_fila_acepta_jsonb_como_string():
    """Si el driver devuelve el jsonb como str (en vez de dict), se parsea igual."""
    rc = load_stack_module("oms", "reglas_config")
    fila = {"priorizar": False, "dias_prep_picking": 1,
            "reglas": '{"fecha_t1": {"aplica": true, "peso": 1.0}}'}
    cfg = rc.config_desde_fila(fila)
    assert cfg.pesos == {"fecha_t1": 1.0}
    assert cfg.priorizar is False


def test_barrido_salta_priorizacion_si_priorizar_false():
    """Compañía con priorizar=false (como EPA): el barrido NO la prioriza
    (priorizados=0); conserva su prioridad de origen y solo libera por fecha."""
    app = load_stack_module("oms", "app")
    models = load_stack_module("oms", "models")
    cfg = models.ConfiguracionReglas(pesos={}, priorizar=False)
    resumen = app.correr(hoy=date(2026, 10, 1), resolver_config=lambda _p: cfg)
    assert resumen["priorizados"] == 0


def test_config_desde_fila_lee_estrategia_y_default():
    """La fila puede traer el esquema de numeración (`estrategia`); sin ella, default."""
    rc = load_stack_module("oms", "reglas_config")
    con = rc.config_desde_fila({"priorizar": True, "dias_prep_picking": 1,
                                "reglas": {}, "estrategia": "dias_hasta_salida"})
    sin = rc.config_desde_fila({"priorizar": True, "dias_prep_picking": 1, "reglas": {}})
    assert con.estrategia == "dias_hasta_salida"
    assert sin.estrategia == "escala_lineal"


# --- regla_fecha: la fecha de alistado objetivo como fuente única ------------------

def test_fecha_alistado_objetivo_resta_lead_time():
    """objetivo = entrega − lead_time_days; None cuando la fecha es el centinela/default."""
    regla_fecha = load_stack_module("oms", "regla_fecha")
    models = load_stack_module("oms", "models")
    entrega = datetime(2026, 10, 6, tzinfo=timezone.utc)
    assert regla_fecha.fecha_alistado_objetivo(_pedido(models, fecha=entrega, lead_time_days=3)) == date(2026, 10, 3)
    centinela = datetime(1900, 1, 1, tzinfo=timezone.utc)
    assert regla_fecha.fecha_alistado_objetivo(_pedido(models, fecha=centinela, lead_time_days=1)) is None


# --- EstrategiasPrioridad: el esquema de numeración por compañía ------------------

def _ctx(estrategias, models, *, pedido, hoy, score=0.0, cliente_retira=False, config=None):
    return estrategias.ContextoPrioridad(
        pedido=pedido, hoy=hoy, score=score, cliente_retira=cliente_retira,
        config=config if config is not None else models.ConfiguracionReglas(pesos={}),
    )


def test_estrategia_dias_hasta_salida_numera_por_dias():
    """Cofersa: el número = días hasta la salida/alistado. Mañana=1, pasado=2, etc."""
    estrategias = load_stack_module("oms", "estrategias_prioridad")
    models = load_stack_module("oms", "models")
    hoy = date(2026, 10, 1)
    # lead_time 1 => objetivo = entrega − 1. entrega 10-03 → objetivo 10-02 → 1 día.
    casos = {date(2026, 10, 3): 1, date(2026, 10, 4): 2, date(2026, 10, 5): 3}
    for entrega, esperado in casos.items():
        pedido = _pedido(models, fecha=datetime(entrega.year, entrega.month, entrega.day, tzinfo=timezone.utc),
                         lead_time_days=1)
        assert estrategias.dias_hasta_salida(_ctx(estrategias, models, pedido=pedido, hoy=hoy)) == esperado


def test_estrategia_dias_hasta_salida_nunca_baja_de_1_en_la_cola():
    """El 0 se reserva para el liberado: aunque la fecha ya llegó o pasó, la cola es >= 1."""
    estrategias = load_stack_module("oms", "estrategias_prioridad")
    models = load_stack_module("oms", "models")
    hoy = date(2026, 10, 1)
    hoy_mismo = _pedido(models, fecha=datetime(2026, 10, 2, tzinfo=timezone.utc), lead_time_days=1)  # objetivo 10-01
    pasado = _pedido(models, fecha=datetime(2026, 9, 29, tzinfo=timezone.utc), lead_time_days=1)     # objetivo 09-28
    assert estrategias.dias_hasta_salida(_ctx(estrategias, models, pedido=hoy_mismo, hoy=hoy)) == 1
    assert estrategias.dias_hasta_salida(_ctx(estrategias, models, pedido=pasado, hoy=hoy)) == 1


def test_estrategia_dias_hasta_salida_cliente_retira_es_maxima_de_la_cola():
    estrategias = load_stack_module("oms", "estrategias_prioridad")
    models = load_stack_module("oms", "models")
    pedido = _pedido(models, fecha=datetime(2026, 10, 20, tzinfo=timezone.utc), lead_time_days=1)  # lejos
    ctx = _ctx(estrategias, models, pedido=pedido, hoy=date(2026, 10, 1), cliente_retira=True)
    assert estrategias.dias_hasta_salida(ctx) == estrategias.PRIORIDAD_MINIMA_COLA == 1


def test_estrategia_dias_hasta_salida_centinela_es_urgente():
    """Fecha centinela/default (el cliente no mandó fecha, caso Cofersa) → piso (urgente)."""
    estrategias = load_stack_module("oms", "estrategias_prioridad")
    models = load_stack_module("oms", "models")
    pedido = _pedido(models, fecha=datetime(1900, 1, 1, tzinfo=timezone.utc), lead_time_days=1)
    assert estrategias.dias_hasta_salida(_ctx(estrategias, models, pedido=pedido, hoy=date(2026, 10, 1))) == 1


def test_estrategia_escala_lineal_preserva_el_calculo_de_score():
    """La estrategia default delega en score.score_a_prioridad (comportamiento intacto)."""
    estrategias = load_stack_module("oms", "estrategias_prioridad")
    score = load_stack_module("oms", "score")
    models = load_stack_module("oms", "models")
    config = models.ConfiguracionReglas(pesos={}, escala_prioridad=5)
    pedido = _pedido(models, fecha=datetime(2026, 10, 5, tzinfo=timezone.utc))
    ctx = _ctx(estrategias, models, pedido=pedido, hoy=date(2026, 10, 1), score=42.0, config=config)
    assert estrategias.escala_lineal(ctx) == score.score_a_prioridad(42.0, cliente_retira=False, config=config)


def test_resolver_estrategia_cae_a_default_si_nombre_desconocido():
    estrategias = load_stack_module("oms", "estrategias_prioridad")
    assert estrategias.resolver("dias_hasta_salida") is estrategias.dias_hasta_salida
    assert estrategias.resolver(None) is estrategias.escala_lineal
    assert estrategias.resolver("no_existe") is estrategias.escala_lineal


def test_motor_usa_la_estrategia_de_la_config():
    """El motor numera según la estrategia de la config resuelta por scope: con
    'dias_hasta_salida', la prioridad del pedido = días hasta su salida (no el score)."""
    motor = load_stack_module("oms", "motor_reglas")
    models = load_stack_module("oms", "models")
    config = models.ConfiguracionReglas(pesos={"fecha_t1": 1.0}, estrategia="dias_hasta_salida")
    pedido = _pedido(models, fecha=datetime(2026, 10, 4, tzinfo=timezone.utc), lead_time_days=1)  # objetivo 10-03 → 2
    registros = motor.priorizar([pedido], lambda _p: config, hoy=date(2026, 10, 1))
    assert registros[0].prioridad == 2


def test_resolver_live_lee_estrategia_y_el_motor_numera_por_dias(monkeypatch):
    """Integración (BD→config→motor, Aurora espiada): en live, cargar_resolver lee la
    columna `estrategia` de oms_rule_configs; un pedido de Cofersa (estrategia
    dias_hasta_salida) se numera por días hasta la salida, no por el score."""
    rc = load_stack_module("oms", "reglas_config")
    motor = load_stack_module("oms", "motor_reglas")
    models = load_stack_module("oms", "models")
    from tms_common import pg

    def fake_query(sql, params=()):
        assert "estrategia" in sql  # la lectura de config incluye la columna nueva
        return [
            {"scope_type": "global", "customer_id": None, "warehouse_id": None, "country_id": None,
             "priorizar": True, "reglas": {"fecha_t1": {"aplica": True, "peso": 1.0}},
             "dias_prep_picking": 1, "escala_prioridad": 100, "estrategia": "escala_lineal"},
            {"scope_type": "customer", "customer_id": "cofersa", "warehouse_id": None, "country_id": None,
             "priorizar": True, "reglas": {"fecha_t1": {"aplica": True, "peso": 1.0}},
             "dias_prep_picking": 1, "escala_prioridad": 5, "estrategia": "dias_hasta_salida"},
        ]

    monkeypatch.setenv("OMS_SOURCE", "live")
    monkeypatch.setattr(pg, "query", fake_query)

    resolver = rc.cargar_resolver()
    pedido = models.PedidoCandidato(
        id_almacen="0001", id_compania="0109", id_sucursal="0001", id_expedicion="1",
        fecha_expedicion_planificada=datetime(2026, 10, 4, tzinfo=timezone.utc),  # objetivo 10-03 → 2 días
        lead_time_days=1, planning_run_id="plan-1", customer_id="cofersa")
    registros = motor.priorizar([pedido], resolver, hoy=date(2026, 10, 1))
    assert registros[0].prioridad == 2


# --- EstrategiasPrioridad: parámetros por config (ancla + piso) --------------------

def test_fecha_entrega_helper_devuelve_fecha_o_none_por_centinela():
    regla_fecha = load_stack_module("oms", "regla_fecha")
    models = load_stack_module("oms", "models")
    assert regla_fecha.fecha_entrega(
        _pedido(models, fecha=datetime(2026, 10, 6, tzinfo=timezone.utc))) == date(2026, 10, 6)
    assert regla_fecha.fecha_entrega(
        _pedido(models, fecha=datetime(1900, 1, 1, tzinfo=timezone.utc))) is None


def test_dias_hasta_salida_ancla_entrega_vs_alistado():
    """El ancla es parámetro: 'alistado' resta lead_time; 'entrega' usa la fecha cruda.
    Misma entrega (10-05, lead 3) → alistado objetivo 10-02 (1 día) vs entrega (4 días)."""
    estrategias = load_stack_module("oms", "estrategias_prioridad")
    models = load_stack_module("oms", "models")
    hoy = date(2026, 10, 1)
    pedido = _pedido(models, fecha=datetime(2026, 10, 5, tzinfo=timezone.utc), lead_time_days=3)
    alistado = models.ConfiguracionReglas(pesos={}, estrategia="dias_hasta_salida", ancla_fecha="alistado")
    entrega = models.ConfiguracionReglas(pesos={}, estrategia="dias_hasta_salida", ancla_fecha="entrega")
    assert estrategias.dias_hasta_salida(_ctx(estrategias, models, pedido=pedido, hoy=hoy, config=alistado)) == 1
    assert estrategias.dias_hasta_salida(_ctx(estrategias, models, pedido=pedido, hoy=hoy, config=entrega)) == 4


def test_dias_hasta_salida_piso_configurable_permite_cero():
    """prioridad_piso define el mínimo de la cola: default 1 nunca da 0; piso 0 sí."""
    estrategias = load_stack_module("oms", "estrategias_prioridad")
    models = load_stack_module("oms", "models")
    hoy = date(2026, 10, 1)
    pedido = _pedido(models, fecha=datetime(2026, 10, 2, tzinfo=timezone.utc), lead_time_days=1)  # objetivo 10-01 → 0 días
    piso1 = models.ConfiguracionReglas(pesos={}, estrategia="dias_hasta_salida", prioridad_piso=1)
    piso0 = models.ConfiguracionReglas(pesos={}, estrategia="dias_hasta_salida", prioridad_piso=0)
    assert estrategias.dias_hasta_salida(_ctx(estrategias, models, pedido=pedido, hoy=hoy, config=piso1)) == 1
    assert estrategias.dias_hasta_salida(_ctx(estrategias, models, pedido=pedido, hoy=hoy, config=piso0)) == 0
    # cliente-retira también respeta el piso configurado.
    assert estrategias.dias_hasta_salida(
        _ctx(estrategias, models, pedido=pedido, hoy=hoy, cliente_retira=True, config=piso0)) == 0


def test_config_desde_fila_lee_ancla_y_piso_sin_coaccionar_cero():
    rc = load_stack_module("oms", "reglas_config")
    con = rc.config_desde_fila({"priorizar": True, "dias_prep_picking": 1, "reglas": {},
                                "estrategia": "dias_hasta_salida", "ancla_fecha": "entrega",
                                "prioridad_piso": 0})
    sin = rc.config_desde_fila({"priorizar": True, "dias_prep_picking": 1, "reglas": {}})
    assert con.ancla_fecha == "entrega" and con.prioridad_piso == 0  # 0 NO se coacciona a 1
    assert sin.ancla_fecha == "alistado" and sin.prioridad_piso == 1  # defaults


def test_nombres_de_estrategia_son_fuente_unica_en_models():
    """El registro usa las constantes de models (no literales sueltos)."""
    estrategias = load_stack_module("oms", "estrategias_prioridad")
    models = load_stack_module("oms", "models")
    assert estrategias.resolver(models.ESTRATEGIA_DIAS_HASTA_SALIDA) is estrategias.dias_hasta_salida
    assert estrategias.resolver(models.ESTRATEGIA_ESCALA_LINEAL) is estrategias.escala_lineal
