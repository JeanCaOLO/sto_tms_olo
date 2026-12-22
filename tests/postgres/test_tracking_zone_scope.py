"""Resolución real de zona en PostgreSQL local aislado, para web y móvil."""
import runpy
from uuid import uuid4

import pytest

from test_returns_concurrency import ROOT, database, pytestmark, run


@pytest.fixture(params=['backend/mobile/src/mobile_api/sql.py', 'backend/tracking/src/tracking_sql.py'])
def zones(database, request):
    connection = database.connect()
    run(connection, '''CREATE TABLE tbl_zones (
        id uuid PRIMARY KEY, organization_id uuid, country_id uuid,
        code text, name text, status text)''')
    database.tables.add('tbl_zones')
    connection.commit()
    country = str(uuid4())
    statement = runpy.run_path(str(ROOT / request.param))['ZONE_SQL']
    created = []

    def add(*, org=None, country_id=None, code='04', name='Alajuela', status='active'):
        zone_id = str(uuid4())
        run(connection, 'INSERT INTO tbl_zones VALUES (%s,%s,%s,%s,%s,%s)',
            [zone_id, org or database.org, country_id or country, code, name, status])
        created.append(zone_id)
        return zone_id

    def find(key='04'):
        return [str(row['id']) for row in run(connection, statement, [key, database.org, country, key, key])]

    try:
        yield add, find
    finally:
        connection.rollback()
        run(connection, 'DELETE FROM tbl_zones WHERE id=ANY(%s::uuid[])', [created])
        connection.commit()


def test_zone_is_scoped_to_country_and_organization(zones):
    add, find = zones
    add(country_id=str(uuid4()))
    add(org=str(uuid4()))
    expected = add()
    assert find() == [expected]


def test_inactive_zone_is_not_used(zones):
    add, find = zones
    add(status='inactive')
    assert find() == []


def test_code_has_priority_over_name(zones):
    add, find = zones
    add(code='99', name='04')
    expected = add()
    assert find() == [expected]


def test_name_remains_a_compatible_fallback(zones):
    add, find = zones
    expected = add(code='04', name='Alajuela')
    assert find('Alajuela') == [expected]


@pytest.mark.parametrize('by_name', [False, True])
def test_duplicate_best_matches_are_returned_for_explicit_rejection(zones, by_name):
    add, find = zones
    expected = {add(), add()}
    assert set(find('Alajuela' if by_name else '04')) == expected


def test_unknown_zone_does_not_choose_another(zones):
    add, find = zones
    add()
    assert find('S/R') == []
