"""Alertas de viajes sin camión: amarillo antes del día de salida, rojo desde ese día."""
from conftest import load_stack_module


def test_nivel_segun_los_dias_a_la_salida_y_filtro_por_pais(monkeypatch):
    al = load_stack_module("planning", "alertas_sin_camion")
    llamadas = []

    def query(sql, params):
        llamadas.append((sql, params))
        return [{"trip_id": "a", "dias": 2}, {"trip_id": "b", "dias": 0}, {"trip_id": "c", "dias": -1}]
    monkeypatch.setattr(al.pg, "query", query)
    assert [f["nivel"] for f in al.listar("org", None)] == ["amarillo", "rojo", "rojo"]
    assert "ANY" not in llamadas[0][0] and llamadas[0][1] == ["org", al.DIAS_AVISO]
    al.listar("org", ("cr",))
    assert "ANY(%s)" in llamadas[1][0] and llamadas[1][1] == ["org", al.DIAS_AVISO, ["cr"]]


def test_tambien_alerta_los_viajes_con_camion_y_sin_chofer():
    al = load_stack_module("planning", "alertas_sin_camion")
    assert "t.vehicle_id IS NULL OR t.driver_id IS NULL" in al._SQL and "AS falta" in al._SQL
