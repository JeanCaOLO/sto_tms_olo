"""Montaje HTTP local real, con identidad y filas sintéticas; no carga .env."""
import importlib.util
import json
import threading
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from conftest import make_permissions


def test_local_alerts_are_private_filtered_and_digest_is_not_http(monkeypatch, caller_permissions):
    spec = importlib.util.spec_from_file_location('qa_local_serve', Path(__file__).parents[1] / 'local/serve.py')
    serve = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(serve)
    routes = serve.build_routes()
    target = 'GET /api/v1/alerts/expirations'
    matches = [route for route in routes if route[2] == target]
    assert len(matches) == 1
    assert matches[0][4] is False
    assert not any('digest' in route[2] for route in routes)

    from tms_common import pg
    monkeypatch.setattr(pg, 'query', lambda *_: [
        dict(type=kind, entity_id=name, name=name, code=None, license_number=None,
             carrier_name=None, country_id=country, expiry_date=None, days_left=2)
        for kind, name, country in [('driver_license', 'QA CR', 'cr'),
                                    ('driver_license', 'QA VE', 've'),
                                    ('carrier_contract', 'QA contrato', 'cr')]
    ])
    caller_permissions.set(make_permissions({'conductores': ['view']}, countries=('cr',)))

    class Authorizer:
        @staticmethod
        def handler(event, _):
            return {'isAuthorized': event['headers'].get('authorization') == 'Bearer qa-synthetic',
                    'context': {'sub': 'qa-only', 'user_id': 'qa-only'}}

    class Handler(serve.ApiHandler):
        def log_message(self, *_):
            pass

    Handler.routes, Handler.authorizer = routes, Authorizer
    server = serve.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    def get(token=None, path='/api/v1/alerts/expirations'):
        headers = {'Authorization': 'Bearer ' + token} if token else {}
        try:
            response = urlopen(Request(f'http://127.0.0.1:{server.server_port}' + path, headers=headers), timeout=5)
        except HTTPError as error:
            response = error
        with response:
            return response.status, json.load(response)

    try:
        assert get()[0] == 401
        assert get('rejected')[0] == 403
        status, body = get('qa-synthetic')
        assert status == 200
        assert [row['name'] for row in body['data']] == ['QA CR']
        assert get('qa-synthetic', '/api/v1/alerts/digest')[0] == 404
        caller_permissions.set(make_permissions({}, countries=('cr',)))
        assert get('qa-synthetic')[1]['data'] == []
    finally:
        server.shutdown()
        server.server_close()
        thread.join(3)
