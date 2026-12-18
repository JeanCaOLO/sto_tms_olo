"""La salida (entrega − T-n) nunca queda antes del día en que se planifica."""
from datetime import date

from conftest import load_stack_module


def test_recorta_el_tn_para_que_la_salida_no_quede_en_el_pasado():
    ts = load_stack_module("planning", "tiempo_salida")
    viajes = [{"lead": 3}, {"lead": 1}, {"lead": 2}]
    # Caso real: planificado el 16 para entregar el 17 con T-3 → salía el 14; ahora sale el 16.
    assert ts.sin_salida_pasada(viajes, "2026-12-17", hoy=date(2026, 12, 16)) == 2
    assert [v["lead"] for v in viajes] == [1, 1, 1]
    viajes = [{"lead": 3}]
    assert ts.sin_salida_pasada(viajes, "2026-12-21", hoy=date(2026, 12, 18)) == 0 and viajes[0]["lead"] == 3
    viajes = [{"lead": 2}]
    assert ts.sin_salida_pasada(viajes, "2026-12-18", hoy=date(2026, 12, 18)) == 1 and viajes[0]["lead"] == 0
