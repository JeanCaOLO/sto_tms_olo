"""Buscador de viajes: por nº de viaje o por el código VJ- de tracking/liquidación."""
import pytest
from conftest import load_stack_module


@pytest.fixture
def bv(monkeypatch):
    buscar_viaje = load_stack_module("planning", "buscar_viaje")
    llamadas = []
    monkeypatch.setattr(buscar_viaje.pg, "query", lambda sql, params: llamadas.append((sql, params)) or [])
    buscar_viaje.llamadas = llamadas
    return buscar_viaje


def test_por_numero_de_viaje(bv):
    bv.buscar("org", " 0029-002 ", None)
    sql, params = bv.llamadas[0]
    assert "numero_viaje ILIKE" in sql and params == ["org", "%0029-002%"]


def test_por_codigo_vj_de_tracking_y_filtro_de_pais(bv):
    bv.buscar("org", "vj-20261217-B5F738BC", ("cr",))
    sql, params = bv.llamadas[0]
    assert "plan_date = %s::date" in sql and params == ["org", "2026-12-17", "b5f738bc%", ["cr"]]


def test_texto_corto_no_busca(bv):
    with pytest.raises(bv.HttpError):
        bv.buscar("org", "00", None)
    assert bv.llamadas == []
