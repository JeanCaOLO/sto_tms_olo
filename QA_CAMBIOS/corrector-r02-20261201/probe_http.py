"""Solo login/lecturas del fixture propio; no expone tokens ni contraseñas."""
import json
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from qa_env import HERE, SOURCE, connect

pg = connect()
access = json.loads((SOURCE.parent / 'qa-access.local.json').read_text('utf-8'))
fixture = json.loads((HERE / 'fixture.json').read_text('utf-8'))['ids']
report = {'checks': []}


def http(port, path, body=None, token=None):
    headers = {'Content-Type': 'application/json'}
    if token:
        headers['Authorization'] = 'Bearer ' + token
    request = Request(f'http://127.0.0.1:{port}' + path,
                      data=json.dumps(body).encode() if body is not None else None, headers=headers)
    try:
        response = urlopen(request, timeout=15)
    except HTTPError as error:
        response = error
    with response:
        return response.status, json.load(response)


try:
    for port, login, email in [(4105, '/api/auth/login', access['admin']),
                              (4106, '/api/mobile/v1/auth/login', access['driver'])]:
        status, body = http(port, login, {'email': email, 'password': access['password']})
        assert status == 200, (port, status, body)
        data = body.get('data', body)
        token = data.get('access_token', data.get('token', data.get('session', {}).get('access_token')))
        assert token, (port, list(data))
        report['checks'].append({'port': port, 'login': status})
        if port == 4105:
            assert http(port, '/api/v1/alerts/expirations')[0] == 401
            assert http(port, '/api/v1/alerts/expirations', token='invalid')[0] == 403
            assert http(port, '/api/v1/alerts/expirations', token=token)[0] == 200
            assert http(port, '/api/v1/alerts/digest', token=token)[0] == 404
            report['checks'].append({'alerts': [401, 403, 200], 'digest': 404})
        else:
            guide = next(row['id'] for row in fixture['guides'] if row['stop_type'] == 'delivery')
            status, body = http(port, f'/api/mobile/v1/paradas/{guide}/articulos', token=token)
            assert status == 200, body
            items = body['data']['items']
            assert items[0]['order_item_id'] == fixture['order_item'] and items[0]['remaining'] == 1, items
            report['checks'].append({'catalog': status, 'items': items})
            status, body = http(port, '/api/mobile/v1/mi-viaje', token=token)
            assert status == 200
            report['checks'].append({'trips': status, 'items': [
                {key: trip.get(key) for key in ('id', 'kind', 'route_id', 'phase')}
                for trip in body['data']['items']]})
except Exception as error:
    report['error'] = str(error)
    raise
finally:
    (HERE / 'http-probe.json').write_text(json.dumps(report, default=str, indent=2), 'utf-8')
    print(json.dumps(report, default=str))
