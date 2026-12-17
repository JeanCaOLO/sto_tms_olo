"""El planificador asigna chofer: uno libre del transportista del camión (reunión 2026-12-17)."""
from conftest import load_stack_module


def test_el_viaje_lleva_un_chofer_libre_del_transportista_del_camion():
    pb = load_stack_module("planning", "plan_builder")
    llamadas = []

    def run(sql, params):
        llamadas.append((sql, params))
        return [{"id": "t"}]
    libres = {"CA": ["D1", "D2"], "CB": ["D3"], "PROPIA": ["P1"]}
    camion = {"id": "V1", "plate": "V1", "cw": 1.0, "cv": 1.0, "propio": False, "carrier_id": "CA"}
    viaje = {"zona": "Z1", "veh": camion, "pedidos": [], "peso": 0.0, "volumen": 0.0, "lead": 1}
    pb._persistir_viaje(run, "plan", 1, viaje, "run", "20261218-0109-001", None, libres)
    pb._persistir_viaje(run, "plan", 2, viaje, "run", "20261218-0109-002", None, libres)
    pb._persistir_viaje(run, "plan", 3, viaje, "run", "20261218-0109-003", None, libres)  # ya no quedan de CA
    pb._persistir_viaje(run, "plan", 4, {**viaje, "veh": None}, "run", "20261218-0109-004", None, libres)
    propio = {**camion, "propio": True, "carrier_id": None}  # camión propio sin transportista cargado
    pb._persistir_viaje(run, "plan", 5, {**viaje, "veh": propio}, "run", "20261218-0109-005", None, libres)
    choferes = [p[-1] for s, p in llamadas if "INSERT INTO tbl_plan_trips" in s]
    assert choferes == ["D1", "D2", None, None, "P1"]
    assert libres == {"CA": [], "CB": ["D3"], "PROPIA": []}


def test_los_choferes_libres_se_agrupan_por_transportista_en_orden():
    pb = load_stack_module("planning", "plan_builder")
    filas = [{"id": "D1", "grupo": "CA"}, {"id": "D2", "grupo": "PROPIA"}, {"id": "D3", "grupo": "CA"}]
    assert pb.choferes_libres(lambda sql, params: filas, "org", "cr", "2026-12-18") == {"CA": ["D1", "D3"], "PROPIA": ["D2"]}
