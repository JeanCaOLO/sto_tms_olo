"""Prepara catálogo QA y reserva controlada. `reserve` solo tras coordinación con UI nueva."""
import json
import sys
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import NAMESPACE_URL, uuid5
from qa_env import HERE, SOURCE, connect

pg = connect()
fixture = json.loads((HERE / 'fixture.json').read_text('utf-8'))['ids']
order, line = fixture['order'], fixture['order_item']
assert str(pg.query('SELECT organization_id FROM tbl_orders WHERE id=%s', [order])[0]['organization_id']) == fixture['organization']
access = json.loads((SOURCE.parent / 'qa-access.local.json').read_text('utf-8'))


def uid(name):
    return str(uuid5(NAMESPACE_URL, 'QA-R02-20261201:BALANCE:' + name))


def http(path, body, token=None):
    headers = {'Content-Type': 'application/json'}
    if token:
        headers['Authorization'] = 'Bearer ' + token
    try:
        response = urlopen(Request('http://127.0.0.1:4105' + path, data=json.dumps(body).encode(), headers=headers), timeout=15)
    except HTTPError as error:
        response = error
    with response:
        result = json.load(response)
        assert response.status in (200, 201), (response.status, result)
        return result.get('data', result)


login = http('/api/auth/login', {'email': access['admin'], 'password': access['password']})
token = login.get('access_token', login.get('token'))
assert token
mode = sys.argv[1] if len(sys.argv) > 1 else 'prepare'
assert mode in ('prepare', 'reserve'), 'Modo no autorizado'
if mode == 'prepare':
    with pg.transaction() as run:
        for number, code, name, quantity in [(2, 'QA-AGOTADO', 'QA Agotado', 1),
                                             (3, 'QA-RECUPERACION', 'QA Recuperación', 3),
                                             (4, 'QA-D1', 'QA Duplicado', 2), (5, 'QA-D2', 'QA Duplicado', 2)]:
            existing = run('SELECT id FROM tbl_order_items WHERE id=%s', [uid(code)])
            if existing:
                continue
            run('INSERT INTO tbl_order_items (id,order_id,line_number,product_code,product_name,quantity,presentation,weight,volume) '
                'VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)', [uid(code), order, number, code, name, quantity, 'UNIDAD', 1, .01])
    target, key = uid('QA-AGOTADO'), uid('reserve-exhausted')
else:
    assert (HERE / 'balance-fixture.json').exists(), 'Primero preparar catálogo'
    target, key = line, uid('reserve-stale-ui')

point = pg.query('SELECT delivery_point_id FROM tbl_orders WHERE id=%s', [order])[0]['delivery_point_id']
product = pg.query('SELECT product_code,product_name FROM tbl_order_items WHERE id=%s AND order_id=%s', [target, order])[0]
payload = {'order_id': order, 'delivery_point_id': str(point), 'idempotency_key': key,
           'items': [{'order_item_id': target, **product, 'quantity': 1, 'reason_code': 'no_solicitado',
                      'description': 'Reserva QA aislada ' + mode, 'files': []}]}
result = http('/api/v1/solicitudes-devolucion', payload, token)
report = {'mode': mode, 'request_id': result['id'], 'order': order, 'target_line': target,
          'recovery_line': uid('QA-RECUPERACION'), 'exhausted_line': uid('QA-AGOTADO'),
          'idempotency_key': key, 'note': 'Solicitud inmutable conservada; retirar solo junto con el contenedor QA exclusivo'}
(HERE / ('balance-fixture.json' if mode == 'prepare' else 'balance-reserved.json')).write_text(json.dumps(report, indent=2), 'utf-8')
print(json.dumps(report))
