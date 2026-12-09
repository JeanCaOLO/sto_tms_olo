"""Predicados actuales de ORIGINS_SQL con fixtures CR/VE en memoria.

SQLite prueba relaciones y filtros, no sustituye integración PostgreSQL ni saldo.
La consulta se extrae del archivo vigente sin importar servicios ni abrir conexiones.
"""
import sqlite3

import pytest
from conftest import load_stack_module


def origins_sql():
    return load_stack_module('admin', 'admin_return_requests_sql').ORIGINS_SQL


@pytest.mark.parametrize('country', ['cr', 've'])
@pytest.mark.parametrize('mutation,eligible', [
    ('', True),
    ('UPDATE tbl_addresses SET latitude=0,longitude=0', True),
    ('DELETE FROM tbl_delivery_points', False),
    ('UPDATE tbl_delivery_points SET active=false', False),
    ('UPDATE tbl_delivery_points SET zone_id=NULL', False),
    ('UPDATE tbl_addresses SET latitude=NULL', False),
    ('UPDATE tbl_addresses SET latitude=91', False),
    ('UPDATE tbl_addresses SET longitude=-181', False),
    ("UPDATE tbl_addresses SET line1='   '", False),
    ("UPDATE tbl_zones SET country_id='foreign'", False),
    ("UPDATE tbl_warehouses SET country_id='foreign'", False),
    ("UPDATE tbl_zones SET organization_id='foreign'", False),
    ("UPDATE tbl_warehouses SET organization_id='foreign'", False),
    ("UPDATE tbl_customers SET organization_id='foreign'", False),
    ("UPDATE tbl_final_customers SET customer_id='foreign'", False),
])
def test_origin_eligibility_by_country(country, mutation, eligible):
    with sqlite3.connect(':memory:') as db:
        db.create_function('btrim', 1, lambda value: value.strip() if value is not None else None)
        db.executescript('''
            CREATE TABLE tbl_orders(id,order_number,customer_id,organization_id,final_customer_id,warehouse_id,created_at);
            CREATE TABLE tbl_customers(id,organization_id);
            CREATE TABLE tbl_final_customers(id,name,customer_id);
            CREATE TABLE tbl_delivery_points(id,name,final_customer_id,active,address_id,zone_id);
            CREATE TABLE tbl_addresses(id,line1,city,latitude,longitude,country_id);
            CREATE TABLE tbl_warehouses(id,organization_id,country_id);
            CREATE TABLE tbl_zones(id,name,organization_id,country_id);
        ''')
        company, org = f'company-{country}', f'org-{country}'
        db.execute('INSERT INTO tbl_orders VALUES(?,?,?,?,?,?,?)',
                   (f'order-{country}', f'PED-{country}', company, org, 'final', 'warehouse', '2026-11-24'))
        db.execute('INSERT INTO tbl_customers VALUES(?,?)', (company, org))
        db.execute('INSERT INTO tbl_final_customers VALUES(?,?,?)', ('final', 'Destinatario', company))
        db.execute('INSERT INTO tbl_delivery_points VALUES(?,?,?,?,?,?)', ('point', 'Punto', 'final', True, 'address', 'zone'))
        db.execute('INSERT INTO tbl_addresses VALUES(?,?,?,?,?,?)', ('address', 'Calle', 'Ciudad', 10, -66, country))
        db.execute('INSERT INTO tbl_warehouses VALUES(?,?,?)', ('warehouse', org, country))
        db.execute('INSERT INTO tbl_zones VALUES(?,?,?,?)', ('zone', 'Zona', org, country))
        if mutation:
            db.execute(mutation)
        query = origins_sql().format(filters='', limit='').replace('%s', '?')
        rows = db.execute(query, (org, company)).fetchall()
        assert bool(rows) is eligible
        assert db.execute(query, ('foreign', company)).fetchall() == []
        assert db.execute(query, (org, 'foreign')).fetchall() == []
