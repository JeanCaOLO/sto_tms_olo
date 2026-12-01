"""Carril independiente para recaptura: otro usuario, pedido, ruta y guía QA."""
import json
from uuid import NAMESPACE_URL, uuid5
import bcrypt
from qa_env import HERE, SOURCE, connect

pg = connect()
ids = json.loads((HERE / 'fixture.json').read_text('utf-8'))['ids']
assert not (HERE / 'recapture-fixture.json').exists(), 'Conservar carril existente; no repetir'
uid = lambda name: str(uuid5(NAMESPACE_URL, 'QA-R02-20261201:RECAPTURE:' + name))
access_path = SOURCE.parent / 'qa-access.local.json'
access = json.loads(access_path.read_text('utf-8'))
email = 'qa-r02-recapture@example.invalid'
with pg.transaction() as run:
    assert not run('SELECT id FROM tbl_app_users WHERE email=%s', [email])
    role = run("SELECT id FROM tbl_roles WHERE name='Chofer'")[0]['id']
    run('INSERT INTO tbl_app_users (id,auth_user_id,organization_id,role_id,email) VALUES (%s,%s,%s,%s,%s)',
        [uid('user'), uid('auth'), ids['organization'], role, email])
    run('INSERT INTO tbl_auth_credentials (auth_user_id,email,password_hash) VALUES (%s,%s,%s)',
        [uid('auth'), email, bcrypt.hashpw(access['password'].encode(), bcrypt.gensalt()).decode()])
    run('INSERT INTO tbl_user_scopes (id,app_user_id,country_id) VALUES (%s,%s,%s)', [uid('scope'), uid('user'), ids['country']])
    run('INSERT INTO tbl_drivers (id,organization_id,app_user_id,carrier_id,code,full_name,license_number,phone) '
        'VALUES (%s,%s,%s,%s,%s,%s,%s,%s)', [uid('driver'), ids['organization'], uid('user'), ids['carrier'], 'QA-REC', 'QA Recaptura', 'QA-REC', '00000000'])
    run('INSERT INTO tbl_vehicles (id,organization_id,carrier_id,country_id,plate,vehicle_type,capacity_weight,capacity_volume) '
        'VALUES (%s,%s,%s,%s,%s,%s,%s,%s)', [uid('vehicle'), ids['organization'], ids['carrier'], ids['country'], 'QA-REC', 'QA', 1000, 10])
    run('INSERT INTO tbl_orders (id,organization_id,customer_id,warehouse_id,branch_id,final_customer_id,order_number,order_date,delivery_date,delivery_point_id,delivery_address,delivery_city,delivery_latitude,delivery_longitude) '
        'SELECT %s,organization_id,customer_id,warehouse_id,branch_id,final_customer_id,%s,CURRENT_DATE,CURRENT_DATE,delivery_point_id,delivery_address,delivery_city,delivery_latitude,delivery_longitude FROM tbl_orders WHERE id=%s',
        [uid('order'), 'QA-R02-RECAPTURE', ids['order']])
    run('INSERT INTO tbl_order_items (id,order_id,line_number,product_code,product_name,quantity,presentation) VALUES (%s,%s,1,%s,%s,2,%s)',
        [uid('line'), uid('order'), 'QA-REC', 'QA Recaptura', 'UNIDAD'])
    run('INSERT INTO tbl_routes (id,organization_id,store_id,driver_id,vehicle_id,carrier_id,route_number,route_date,status,total_stops,completed_stops) '
        'SELECT %s,organization_id,store_id,%s,%s,carrier_id,%s,CURRENT_DATE,%s,1,0 FROM tbl_routes WHERE id=%s',
        [uid('route'), uid('driver'), uid('vehicle'), 'QA-R02-RECAPTURE', 'En tránsito', ids['route']])
    run('INSERT INTO tbl_dispatch_guides (id,organization_id,route_id,order_id,guide_number,sequence_number,status,delivery_status) '
        'VALUES (%s,%s,%s,%s,%s,1,%s,%s)', [uid('guide'), ids['organization'], uid('route'), uid('order'), 'QA-R02-RECAPTURE-G', 'Pendiente', 'pending'])
access['recapture_driver'] = email
access_path.write_text(json.dumps(access), 'utf-8')
report = {'origin': 'http://127.0.0.1:8085', 'email': email, 'route': uid('route'), 'guide': uid('guide'),
          'order': uid('order'), 'order_item': uid('line'), 'user': uid('user'),
          'action': uid('action-photo'), 'client_id': uid('client-photo'),
          'signature_action': uid('action-signature'), 'signature_client_id': uid('client-signature'),
          'transition_action': uid('action-transition')}
(HERE / 'recapture-fixture.json').write_text(json.dumps(report, indent=2), 'utf-8')
print(json.dumps(report))
