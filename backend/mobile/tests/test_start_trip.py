from datetime import date

import pytest

from conftest import DRIVER, NOW, ORG, ORDER, OTHER_DRIVER, ROUTE, TRIP, body_of
from mobile_api import start

START = "POST /api/mobile/v1/viajes/{id}/iniciar"


def test_start_links_the_exact_planned_collection_stop(call,fake_db):
    prepare(fake_db)
    fake_db.answer('FROM tbl_plan_stops ps LEFT JOIN tbl_orders',[
        {'order_id':ORDER,'plan_stop_id':ORDER,'stop_type':'collection','lat':9.93,'lng':-84.08}])
    fake_db.answer('INSERT INTO tbl_dispatch_guides',[{'id':ORDER}])
    response=call(START,path={'id':TRIP})
    assert response['statusCode']==201
    binds=[params for statement,params in fake_db.calls if 'bind_return_collection_v2' in statement]
    assert len(binds)==1 and binds[0][:4]==[ORG,TRIP,ORDER,ROUTE]


@pytest.fixture(autouse=True)
def frozen_clock(monkeypatch):
    monkeypatch.setattr(start, "now", lambda: NOW)


def plan_trip(**over):
    base = {"id": TRIP, "status": "pending", "delivery_zone": "GAM", "vehicle_id": "v", "driver_id": DRIVER,
            "total_weight": 50, "total_volume": 2, "vehicle_capacity_weight": 100, "organization_id": ORG,
            "country_id": "c", "plan_date": date(2026, 10, 16), "plan_status": "confirmed", "carrier_id": "k"}
    base.update(over)
    return base


def prepare(fake_db, trip=None, existing=None, stops=2, store=True):
    fake_db.answer("WHERE pt.id = %s", [trip or plan_trip()])
    fake_db.answer("SELECT id FROM tbl_routes WHERE plan_trip_id", existing or [])
    fake_db.answer("FROM tbl_plan_stops ps LEFT JOIN tbl_orders", [
        {"order_id": ORDER, "lat": 9.94 + 0.01 * i, "lng": -84.08} for i in range(stops)])
    fake_db.answer("FROM tbl_stores WHERE organization_id", [{"id": "s", "latitude": 9.93, "longitude": -84.08}] if store else [])
    fake_db.answer("FROM tbl_zones", [{"id": "z"}])
    fake_db.answer("INSERT INTO tbl_routes", [{"id": ROUTE}])


def test_driver_starts_own_planned_trip(call, fake_db):
    prepare(fake_db)
    response = call(START, path={"id": TRIP})
    data = body_of(response)["data"]
    assert response["statusCode"] == 201 and data["created"] is True and data["route_number"] == "VJ-20261016-33333333"
    assert len(fake_db.wrote("INSERT INTO tbl_dispatch_guides")) == 2
    event = fake_db.wrote("INSERT INTO tbl_tracking_events")[0][1]
    assert event[3] == "route_started" and event[9] == "bbbbbbbb-0000-4000-8000-000000000001"
    route_params = fake_db.wrote("INSERT INTO tbl_routes")[0][1]
    assert route_params[2] == DRIVER and route_params[13] is not None       # planned_end_time calculado


def test_ambiguous_zone_does_not_create_route_guides_or_event(call, fake_db):
    prepare(fake_db)
    fake_db.answer('FROM tbl_zones', [{'id': 'zone-a'}, {'id': 'zone-b'}])
    response = call(START, path={'id': TRIP})
    assert response['statusCode'] == 409
    assert body_of(response)['error']['code'] == 'zone_ambiguous'
    assert not fake_db.wrote('INSERT INTO tbl_routes')
    assert not fake_db.wrote('INSERT INTO tbl_dispatch_guides')
    assert not fake_db.wrote('INSERT INTO tbl_tracking_events')


def test_existing_route_is_not_rewritten_after_zone_catalog_changes(call, fake_db):
    prepare(fake_db, existing=[{'id': ROUTE}])
    fake_db.answer('FROM tbl_zones', [{'id': 'zone-a'}, {'id': 'zone-b'}])
    response = call(START, path={'id': TRIP})
    assert response['statusCode'] == 200
    assert body_of(response)['data']['route_id'] == ROUTE
    assert not fake_db.wrote('INSERT INTO tbl_routes')


def test_zone_lookup_uses_the_plan_country(call, fake_db):
    prepare(fake_db, trip=plan_trip(country_id='country-cr'))
    fake_db.answer('FROM tbl_zones', lambda params: [{'id': 'zone-cr'}] if params[2] == 'country-cr' else [])
    response = call(START, path={'id': TRIP})
    assert response['statusCode'] == 201
    assert fake_db.wrote('INSERT INTO tbl_routes')[0][1][11] == 'zone-cr'


def test_first_guide_is_planned_after_the_drive_from_the_origin(call, fake_db):
    prepare(fake_db)
    call(START, path={"id": TRIP})
    first, second = (g[1][-2] for g in fake_db.wrote("INSERT INTO tbl_dispatch_guides"))
    assert first > NOW and second > first                                       # llegada 1 > ahora; 2 después de 5 min de servicio


def test_second_start_returns_the_same_route_without_writing(call, fake_db):
    prepare(fake_db, existing=[{"id": ROUTE}])
    response = call(START, path={"id": TRIP})
    assert response["statusCode"] == 200 and body_of(response)["data"] == {"route_id": ROUTE, "created": False}
    assert not fake_db.wrote("INSERT INTO tbl_routes") and not fake_db.wrote("INSERT INTO tbl_dispatch_guides")


def test_trip_of_another_driver_or_org_is_not_found(call, fake_db):
    prepare(fake_db, trip=plan_trip(driver_id=OTHER_DRIVER))
    assert call(START, path={"id": TRIP})["statusCode"] == 404
    prepare(fake_db, trip=plan_trip(organization_id="otra-org"))
    assert call(START, path={"id": TRIP})["statusCode"] == 404
    assert call(START, path={"id": "no-es-uuid"})["statusCode"] == 404
    assert not fake_db.wrote("INSERT INTO tbl_routes")


@pytest.mark.parametrize("trip,stops,store", [
    (plan_trip(plan_status="draft"), 2, True), (plan_trip(status="done"), 2, True), (plan_trip(), 0, True),
    (plan_trip(), 2, False)])
def test_start_conflicts(call, fake_db, trip, stops, store):
    prepare(fake_db, trip=trip, stops=stops, store=store)
    assert call(START, path={"id": TRIP})["statusCode"] == 409
    assert not fake_db.wrote("INSERT INTO tbl_routes")


def test_start_without_origin_coordinates_has_no_planned_times(call, fake_db):
    prepare(fake_db)
    fake_db.answer("FROM tbl_stores WHERE organization_id", [{"id": "s", "latitude": None, "longitude": None}])
    call(START, path={"id": TRIP})
    assert all(g[1][-2] is None for g in fake_db.wrote("INSERT INTO tbl_dispatch_guides"))


def test_cannot_start_another_trip_while_current_has_pending_stops(call, fake_db):
    prepare(fake_db)
    fake_db.answer("SELECT r.id FROM tbl_routes r", [{"id": "otra-ruta"}])
    response = call(START, path={"id": TRIP})
    assert response["statusCode"] == 409 and body_of(response)["error"]["code"] == "trip_in_progress"
    assert not fake_db.wrote("INSERT INTO tbl_routes")


def test_can_start_when_previous_trip_is_fully_done(call, fake_db):
    prepare(fake_db)                       # sin ruta inconclusa: la consulta no devuelve filas
    assert call(START, path={"id": TRIP})["statusCode"] == 201


def test_cannot_start_a_trip_without_a_carrier(call, fake_db):
    prepare(fake_db, trip=plan_trip(carrier_id=None))
    response = call(START, path={"id": TRIP})
    assert response["statusCode"] == 409 and body_of(response)["error"]["code"] == "no_carrier"
    assert not fake_db.wrote("INSERT INTO tbl_routes")
