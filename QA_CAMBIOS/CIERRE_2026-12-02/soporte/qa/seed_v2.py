"""Fixture persistente NUEVO: reutiliza preparación V2 vigente; no completa negocio de UI."""
import json,sys,secrets
from datetime import date
from uuid import uuid5,NAMESPACE_URL
from qa_env import PRIVATE_ACCESS, connect,HERE,SOURCE,MANIFEST
assert len(sys.argv)==1, 'Sin resume ni argumentos'
pg=connect()
from tms_common.errors import HttpError
from mobile_api import start
from mobile_api.auth import Driver
import admin_return_requests,recolectas,returns_gate
report={'checks':[],'base_backend':'cf700b94c38400e43f770478bfd8066a1d651256','marker':'QA-CIERRE-20261202'}
def uid(label):
    return str(uuid5(NAMESPACE_URL, 'QA-CIERRE-20261202:' + label))

def check(name, condition, **details):
    report['checks'].append({'name': name, 'passed': bool(condition), **details})
    assert condition, name

def insert(run, table, label, **values):
    assert table.startswith('tbl_') and table.replace('_', '').isalnum()
    assert all(key.replace('_', '').isalnum() for key in values)
    values = {'id': uid(label), **values}
    if '--resume-seed' in sys.argv and run('SELECT id FROM ' + table + ' WHERE id=%s', [values['id']]):
        return values['id']
    columns = list(values)
    run('INSERT INTO ' + table + ' (' + ','.join('"' + key + '"' for key in columns) + ') VALUES (' +
        ','.join(['%s'] * len(columns)) + ')', [values[key] for key in columns])
    return values['id']

def event(route, body=None, **path):
    return {'routeKey': route, 'pathParameters': path, 'body': json.dumps(body) if body is not None else None,
        'requestContext': {'http': {'sourceIp': '127.0.0.1'},
            'authorizer': {'lambda': {'sub': uid('admin-auth'), 'email': 'qa-cierre-admin@example.invalid'}}}}

def data(response):
    assert response['statusCode'] in (200, 201), str(response)
    return json.loads(response['body'])['data']

def gate_blocked(route_id):
    try:
        returns_gate.check('tarifas_settlements', {'trip_id': route_id})
    except HttpError as error:
        assert error.status == 409
        return True
    return False

try:
    existing_orgs = pg.query('SELECT id FROM tbl_organizations')
    assert not existing_orgs or ('--resume-seed' in sys.argv and len(existing_orgs) == 1
        and str(existing_orgs[0]['id']) == uid('org') and not pg.query('SELECT 1 FROM tbl_return_requests')), 'El contenedor ya tiene flujo iniciado; no duplicar.'
    with pg.transaction() as run:
        org = insert(run, 'tbl_organizations', 'org', name='QA R02 sintético', slug='qa-r02-local')
        country = insert(run, 'tbl_countries', 'country', organization_id=org, name='QA Costa Rica', code='CR', currency='CRC', timezone='America/Costa_Rica')
        warehouse = insert(run, 'tbl_warehouses', 'warehouse', organization_id=org, country_id=country, code='QA', name='QA almacén', timezone='America/Costa_Rica', latitude=9.93, longitude=-84.08)
        zone = insert(run, 'tbl_zones', 'zone', organization_id=org, country_id=country, name='QA zona')
        customer = insert(run, 'tbl_customers', 'customer', organization_id=org, country_id=country, warehouse_id=warehouse, code='QA', name='QA empresa')
        branch = insert(run, 'tbl_branches', 'branch', customer_id=customer, external_code='QA', name='QA sucursal')
        final = insert(run, 'tbl_final_customers', 'final', customer_id=customer, external_code='QA', name='QA destinatario', customer_type='MAYOREO')
        address = insert(run, 'tbl_addresses', 'address', country_id=country, line1='Calle ficticia QA', city='Ciudad QA', latitude=9.93, longitude=-84.08)
        point = insert(run, 'tbl_delivery_points', 'point', final_customer_id=final, name='QA punto', address_id=address, zone_id=zone)
        admin_role = insert(run, 'tbl_roles', 'admin-role', name='SuperAdministrador')
        driver_role = insert(run, 'tbl_roles', 'driver-role', name='Chofer')
        admin = insert(run, 'tbl_app_users', 'admin', auth_user_id=uid('admin-auth'), organization_id=org, customer_id=customer, role_id=admin_role, email='qa-cierre-admin@example.invalid')
        insert(run, 'tbl_user_scopes', 'admin-scope', app_user_id=admin, country_id=country)
        driver_user = insert(run, 'tbl_app_users', 'driver-user', auth_user_id=uid('driver-auth'), organization_id=org, role_id=driver_role, email='qa-cierre-driver@example.invalid')
        carrier = insert(run, 'tbl_carriers', 'carrier', organization_id=org, name='QA transportista', code='QA')
        driver_id = insert(run, 'tbl_drivers', 'driver', organization_id=org, app_user_id=driver_user, carrier_id=carrier, code='QA', full_name='QA chofer', license_number='QA', phone='00000000')
        vehicle = insert(run, 'tbl_vehicles', 'vehicle', organization_id=org, carrier_id=carrier, country_id=country, plate='QA-V2', vehicle_type='QA', capacity_weight=1000, capacity_volume=10)
        insert(run, 'tbl_stores', 'store', organization_id=org, country_id=country, warehouse_id=warehouse, name='QA origen', code='QA',
            address='Calle ficticia QA', city='Ciudad QA', latitude=9.93, longitude=-84.08, is_origin=True)
        order = insert(run, 'tbl_orders', 'order', organization_id=org, customer_id=customer, warehouse_id=warehouse, branch_id=branch, final_customer_id=final,
            order_number='QA-CIERRE-20261202-ORDER', order_date=date.today(), delivery_date=date.today(), delivery_point_id=point,
            delivery_address='Calle ficticia QA', delivery_city='Ciudad QA', delivery_zone='QA zona', delivery_latitude=9.93, delivery_longitude=-84.08)
        line = insert(run, 'tbl_order_items', 'line', order_id=order, product_code='QA-SKU', product_name='Producto QA', quantity=2, line_number=1, presentation='UNIDAD', weight=10, volume=0.04)
        plan = insert(run, 'tbl_route_plans', 'plan', organization_id=org, country_id=country, warehouse_id=warehouse, customer_id=customer, plan_date=date.today(), created_by=admin, status='draft')
        trip = insert(run, 'tbl_plan_trips', 'trip', plan_id=plan, vehicle_id=vehicle, driver_id=driver_id, delivery_zone='QA zona', vehicle_capacity_weight=1000, vehicle_capacity_volume=10, total_weight=1, total_volume=0.01)
        insert(run, 'tbl_plan_stops', 'delivery-stop', trip_id=trip, order_id=order, stop_order=1, order_number='QA-CIERRE-20261202-ORDER',
            customer_name='QA destinatario', delivery_city='Ciudad QA', delivery_zone='QA zona', latitude=9.93, longitude=-84.08, weight=1, volume=0.01)
    check('fixtures_sinteticos_creados', True)
    payload = {'order_id': order, 'delivery_point_id': point, 'idempotency_key': uid('request-key'),
        'items': [{'order_item_id': line, 'product_code': 'QA-SKU', 'product_name': 'Producto QA', 'quantity': 1,
                   'reason_code': 'no_solicitado', 'description': 'Prueba local', 'files': []}]}
    created = data(admin_return_requests.create_request(event('POST /api/v1/solicitudes-devolucion', payload)))
    request_id = created['id']
    repeated = admin_return_requests.create_request(event('POST /api/v1/solicitudes-devolucion', payload))
    check('solicitud_y_replay', repeated['statusCode'] == 200 and data(repeated)['id'] == request_id)
    snapshot = pg.query('SELECT snapshot FROM tbl_return_request_origins WHERE request_id=%s', [request_id])[0]['snapshot']
    check('snapshot_completo', snapshot['planning']['capacity_complete'] and not snapshot['planning']['missing_data'])
    with pg.transaction() as run:
        scheduled = recolectas.agendar(run, org, warehouse, customer, date.today().isoformat(), lambda row: row['delivery_zone'], admin)
    assignments = pg.query('SELECT * FROM vw_return_collection_assignments WHERE request_item_id IN (SELECT id FROM tbl_return_request_items WHERE request_id=%s)', [request_id])
    check('planificacion_asigna_v2', scheduled == 1 and len(assignments) == 1, scheduled=scheduled, assignments=len(assignments))
    pg.query("UPDATE tbl_route_plans SET status='confirmed' WHERE id=%s", [plan])
    driver = Driver(driver_user, uid('driver-auth'), org, driver_id, 'qa-cierre-driver@example.invalid', 'QA chofer')
    started = data(start.start_trip(event('POST /api/mobile/v1/viajes/{id}/iniciar', id=trip), driver))
    route_id = started['route_id']
    check('inicio_idempotente', data(start.start_trip(event('POST /api/mobile/v1/viajes/{id}/iniciar', id=trip), driver))['route_id'] == route_id)
    guides = pg.query('SELECT id,stop_type FROM tbl_dispatch_guides WHERE route_id=%s ORDER BY sequence_number', [route_id])
    check('guias_delivery_collection', len(guides) == 2 and {g['stop_type'] for g in guides} == {'delivery', 'collection'})
    check('bloqueo_antes_recolecta', gate_blocked(route_id))
    import bcrypt
    password=secrets.token_urlsafe(18)
    with pg.transaction() as run:
        for auth,email in ((uid('driver-auth'),'qa-cierre-driver@example.invalid'),(uid('admin-auth'),'qa-cierre-admin@example.invalid')):
            run('INSERT INTO tbl_auth_credentials (auth_user_id,email,password_hash) VALUES (%s,%s,%s)',[auth,email,bcrypt.hashpw(password.encode(),bcrypt.gensalt()).decode()])
        insert(run,'tbl_user_scopes','driver-scope',app_user_id=driver_user,country_id=country)
    private=PRIVATE_ACCESS
    private.write_text(json.dumps({'password':password,'driver':'qa-cierre-driver@example.invalid','admin':'qa-cierre-admin@example.invalid'}),'utf-8')
    report['ids']={'organization':org,'country':country,'warehouse':warehouse,'customer':customer,'order':order,'order_item':line,'driver':driver_id,'driver_user':driver_user,'admin_user':admin,'carrier':carrier,'zone':zone,'vehicle':vehicle,'plan':plan,'trip':trip,'route':route_id,'request':request_id,'guides':guides,'assignments':assignments}
except Exception as error:
    report['error']=str(error)
    raise
finally:
    (HERE/'fixture.json').write_text(json.dumps(report,default=str,indent=2),'utf-8')
    print(json.dumps(report,default=str))
