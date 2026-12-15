"""Stack eflow: sirve solo los datos empaquetados (mock_source) hasta que ePRAC exponga estas lecturas."""

import pytest

from conftest import body_of, http_event, load_stack_module


@pytest.fixture
def mock_app():
    return load_stack_module("eflow")


def test_health_reports_mock_mode(mock_app):
    assert body_of(mock_app.handler(http_event("GET /api/health"), None)) == {"ok": True, "pais": "cr", "mode": "mock"}


def test_trips_have_the_viaje_row_shape_and_totals(mock_app):
    trips = body_of(mock_app.handler(http_event("GET /api/viajes", query={"limit": "2"}), None))
    assert [t["trip_id"] for t in trips] == [1004, 1003]
    trip = trips[1]
    assert trip["route_codes"] == "03" and trip["customer_count"] == 5
    assert trip["driver_name"] and trip["carrier_name"] and trip["vehicle_plate"]
    assert trip["trip_created"].endswith("Z")


def test_trip_detail_orders_and_not_found(mock_app):
    trip = body_of(mock_app.handler(http_event("GET /api/viajes/{id}", path={"id": "1001"}), None))
    orders = body_of(mock_app.handler(http_event("GET /api/viajes/{id}/pedidos", path={"id": "1001"}), None))
    assert len(orders) == trip["customer_count"] == 5
    assert trip["total_weight"] == round(sum(o["total_weight"] for o in orders), 2)
    missing = mock_app.handler(http_event("GET /api/viajes/{id}", path={"id": "9"}), None)
    assert missing["statusCode"] == 404


def test_catalogs_filter_by_carrier_and_route_days(mock_app):
    drivers = body_of(mock_app.handler(http_event("GET /api/catalogos/conductores",
                                                  query={"transportistaId": "3"}), None))
    assert drivers and all(d["carrier_id"] == 3 for d in drivers)
    days = body_of(mock_app.handler(http_event("GET /api/catalogos/rutas-dias"), None))
    assert {"route_code", "route_name", "day_ids", "promesa_horas"} <= set(days[0])


def test_limit_is_clamped_and_unknown_country_falls_back_to_cr(mock_app, monkeypatch):
    vistos = []
    monkeypatch.setattr(mock_app.mock_source, "trips", lambda country, limit: vistos.append((country, limit)) or [])
    mock_app.handler(http_event("GET /api/viajes", query={"limit": "5000", "pais": "VE"}), None)
    mock_app.handler(http_event("GET /api/viajes", query={"pais": "mx"}), None)
    assert vistos == [("ve", 1000), ("cr", 100)]


def test_invalid_trip_id_is_400(mock_app):
    bad = mock_app.handler(http_event("GET /api/viajes/{id}", path={"id": "abc"}), None)
    assert bad["statusCode"] == 400 and body_of(bad) == {"error": "invalid_id"}


def test_failure_maps_to_502(mock_app, monkeypatch):
    def boom(*_args):
        raise ConnectionError("x")

    monkeypatch.setattr(mock_app.mock_source, "health", boom)
    response = mock_app.handler(http_event("GET /api/health"), None)
    assert response["statusCode"] == 502 and body_of(response)["error"] == "eflow_query_failed"
