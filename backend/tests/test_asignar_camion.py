"""Asignar camión a mano con código de coordinador (reunión 2026-12-17)."""
import pytest
from conftest import load_stack_module


@pytest.fixture
def ac():
    return load_stack_module("planning", "asignar_camion")


def _coordinador(monkeypatch, ac, fila):
    escrito = []

    def run(sql, params):
        if sql.lstrip().startswith("SELECT codigo_hash"):
            return [fila] if fila else []
        escrito.append((sql, params))
        return []
    monkeypatch.setattr(ac.pg, "run_in_transaction", lambda trabajo: trabajo(run))
    return escrito


def test_el_codigo_se_guarda_con_hash_y_se_verifica(ac):
    h = ac.hash_codigo("1234")
    assert "1234" not in h and ac.codigo_correcto("1234", h) and not ac.codigo_correcto("4321", h)


def test_codigo_correcto_limpia_los_fallos(monkeypatch, ac):
    escrito = _coordinador(monkeypatch, ac, {"codigo_hash": ac.hash_codigo("1234"), "fallos": 2, "bloqueado": False})
    ac.verificar_codigo("u1", "1234")
    assert "fallos = 0" in escrito[0][0]


def test_codigo_incorrecto_suma_un_fallo_y_al_quinto_bloquea(monkeypatch, ac):
    escrito = _coordinador(monkeypatch, ac, {"codigo_hash": ac.hash_codigo("1234"), "fallos": 0, "bloqueado": False})
    with pytest.raises(ac.HttpError, match="incorrecto"):
        ac.verificar_codigo("u1", "0000")
    assert escrito[-1][1] == [1, "u1"]
    escrito = _coordinador(monkeypatch, ac, {"codigo_hash": ac.hash_codigo("1234"), "fallos": 4, "bloqueado": False})
    with pytest.raises(ac.HttpError, match="bloqueado"):
        ac.verificar_codigo("u1", "0000")
    assert "bloqueado_hasta = now()" in escrito[-1][0]


def test_bloqueado_o_sin_codigo_no_pasa_aunque_acierte(monkeypatch, ac):
    _coordinador(monkeypatch, ac, {"codigo_hash": ac.hash_codigo("1234"), "fallos": 0, "bloqueado": True})
    with pytest.raises(ac.HttpError, match="bloqueado"):
        ac.verificar_codigo("u1", "1234")
    _coordinador(monkeypatch, ac, None)
    with pytest.raises(ac.HttpError, match="Solo un coordinador"):
        ac.verificar_codigo("u1", "1234")
    with pytest.raises(ac.HttpError, match="4 dígitos"):
        ac.verificar_codigo("u1", "12a4")


def _viaje(**extra):
    return {"id": "t1", "status": "pending", "delivery_zone": "01", "vehicle_id": None, "driver_id": None,
            "numero_viaje": "20261217-0109-014", "peso": 10.0, "volumen": 1.0, "d": "2026-12-17", "country": "cr", **extra}


def _asignar(monkeypatch, ac, viaje, camiones, choferes=()):
    monkeypatch.setattr(ac, "verificar_codigo", lambda u, c: None)
    monkeypatch.setattr(ac.bitacora, "registrar", lambda *a, **k: None)
    updates = []

    def run(sql, params):
        if "FROM tbl_plan_trips t JOIN tbl_route_plans p" in sql and "WHERE t.id" in sql:
            return [viaje]
        if "FROM tbl_vehicles v" in sql:
            return camiones
        if "FROM tbl_drivers d" in sql:
            return list(choferes)
        if sql.lstrip().startswith("UPDATE tbl_plan_trips"):
            updates.append(params)
        return []
    monkeypatch.setattr(ac.pg, "run_in_transaction", lambda trabajo: trabajo(run))
    return updates


def test_asigna_el_camion_libre_y_un_chofer_de_su_transportista(monkeypatch, ac):
    cam = {"id": "V1", "plate": "CL1", "cw": 5000.0, "cv": 30.0, "carrier_id": "CA", "propio": False}
    updates = _asignar(monkeypatch, ac, _viaje(), [cam], [{"id": "D1", "grupo": "CA"}])
    assert ac.asignar("org", "u1", "t1", "V1", "1234") == {"trip_id": "t1", "vehicle_plate": "CL1", "driver_id": "D1"}
    assert updates == [["V1", "CL1", 5000.0, 30.0, False, "D1", "t1"]]


@pytest.mark.parametrize("viaje,camiones,error", [
    (_viaje(status="in_progress"), [], "ya salió"),
    (_viaje(delivery_zone="RETIRA"), [], "cliente retira"),
    (_viaje(), [{"id": "OTRO", "plate": "X", "cw": 1.0, "cv": 1.0, "carrier_id": None, "propio": True}], "no está activo"),
])
def test_no_asigna_si_el_viaje_salio_es_retira_o_el_camion_no_es_del_pais(monkeypatch, ac, viaje, camiones, error):
    updates = _asignar(monkeypatch, ac, viaje, camiones)
    with pytest.raises(ac.HttpError, match=error):
        ac.asignar("org", "u1", "t1", "V1", "1234")
    assert updates == []


def test_camion_con_chofer_elegido_o_sin_chofer_por_ahora(monkeypatch, ac):
    cam = {"id": "V1", "plate": "CL1", "cw": 5000.0, "cv": 30.0, "carrier_id": "CA", "propio": False}
    updates = _asignar(monkeypatch, ac, _viaje(), [cam], [{"id": "D7"}])
    assert ac.asignar("org", "u1", "t1", "V1", "1234", driver_id="D7")["driver_id"] == "D7"
    assert ac.asignar("org", "u1", "t1", "V1", "1234", con_chofer=False)["driver_id"] is None
    assert [u[5] for u in updates] == ["D7", None]
    with pytest.raises(ac.HttpError, match="no es del transportista"):
        ac.asignar("org", "u1", "t1", "V1", "1234", driver_id="AJENO")


def test_asignar_chofer_a_viaje_con_camion(monkeypatch, ac):
    cam = {"id": "V1", "plate": "CL1", "carrier_id": None, "propio": True}
    updates = _asignar(monkeypatch, ac, _viaje(vehicle_id="V1"), [cam], [{"id": "D1"}])
    assert ac.asignar_chofer("org", "u1", "t1", "D1", "1234") == {"trip_id": "t1", "driver_id": "D1"}
    assert updates == [["D1", "t1"]]
    with pytest.raises(ac.HttpError, match="no es del transportista"):
        ac.asignar_chofer("org", "u1", "t1", "OTRO", "1234")


def test_asignar_chofer_sin_camion_no_se_puede(monkeypatch, ac):
    updates = _asignar(monkeypatch, ac, _viaje(), [], [{"id": "D1"}])
    with pytest.raises(ac.HttpError, match="no tiene camión"):
        ac.asignar_chofer("org", "u1", "t1", "D1", "1234")
    assert updates == []
