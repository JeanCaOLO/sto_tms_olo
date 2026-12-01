"""API simulada de QA, solo localhost. Sin BD, AWS, datos reales ni escrituras de negocio."""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import time
from uuid import uuid5, NAMESPACE_URL

ROOT = Path(__file__).resolve().parent
def uid(name):
    return str(uuid5(NAMESPACE_URL, 'qa-mobile-ui-20261127:' + name))

STOP_NAMES = ['QA Normal', 'QA Sin cache', 'QA Vacio', 'QA Lento']
STOPS = [uid(name) for name in STOP_NAMES]
CONTROL = ROOT / 'mock-control.json'
if not CONTROL.exists():
    CONTROL.write_text(json.dumps({'remaining': 1, 'status': {}, 'empty': [STOPS[2]], 'delay': {STOPS[3]: 12},
        'stop_ids': dict(zip(STOP_NAMES, STOPS))}, indent=2), encoding='utf-8')

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def send(self, status, data=None, message=None):
        payload = {'data': data, 'error': {'message': message} if message else None}
        raw = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)
        with (ROOT / 'mock-requests.jsonl').open('a', encoding='utf-8') as log:
            log.write(json.dumps({'method': self.command, 'path': self.path, 'status': status}) + '\n')

    def do_GET(self):
        if self.path == '/api/mobile/v1/salud':
            return self.send(200, {'ok': True})
        if self.path == '/api/mobile/v1/mi-viaje':
            stops = [dict(id=sid, sequence=i + 1, state='pending', type='delivery', order_number='QA-SIMULADO',
                invoice_number=None, customer_name=name, company_name='QA SIMULADO', customer_phone=None,
                address='Direccion ficticia de QA', city='Ciudad QA', items=4, weight=2, lat=None, lng=None,
                evidence_kinds=[]) for i, (sid, name) in enumerate(zip(STOPS, STOP_NAMES))]
            return self.send(200, {'items': [dict(kind='route', id=uid('trip'), route_id=uid('route'),
                route_number='QA SIMULADO', state='active', phase='en_ruta', plate='QA', zone_name='QA',
                driver_name='QA SIMULADO', next_stop_id=STOPS[0],
                progress=dict(total=4, done=0, delivered=0, failed=0, percent=0, remaining=4), stops=stops)]})
        if self.path.startswith('/api/mobile/v1/paradas/') and self.path.endswith('/articulos'):
            sid = self.path.split('/')[-2]
            if sid not in STOPS:
                return self.send(404, message='Parada no simulada')
            control = json.loads(CONTROL.read_text(encoding='utf-8-sig'))
            time.sleep(control.get('delay', {}).get(sid, 0))
            status = control.get('status', {}).get(sid, 503 if sid == STOPS[1] else 200)
            if status != 200:
                return self.send(status, message='Fallo de catalogo simulado QA')
            catalog = [dict(line_number=i + 1, product_code=code, product_name=name, quantity=2,
                remaining=remaining, order_item_id=uid(code), presentation='UNIDAD') for i, (code, name, remaining) in enumerate([
                    ('A-1', 'QA Pintura', control.get('remaining', 1)), ('B-0', 'QA Agotado', 0),
                    ('D-1', 'QA Duplicado', 2), ('D-2', 'QA Duplicado', 2)])]
            return self.send(200, {'stop_id': sid, 'items': [] if sid in control.get('empty', []) else catalog})
        self.send(404, message='Endpoint no simulado')

    def do_POST(self):
        if self.path in ('/api/mobile/v1/auth/login', '/api/mobile/v1/auth/refresh'):
            return self.send(200, dict(access_token='qa-simulation-not-valid-elsewhere', refresh_token='qa-simulation-only',
                expires_in=3600, user=dict(id=uid('user'), email='qa-retest@example.invalid'),
                driver=dict(id=uid('driver'), name='QA SIMULADO')))
        if self.path in ('/api/mobile/v1/presencia/heartbeat', '/api/mobile/v1/auth/logout'):
            return self.send(200, {'ok': True, 'status': 'online'})
        # Todo envío de negocio queda bloqueado; el simulador no reenvía a ningún backend real.
        self.send(409, message='QA simulado: envio de negocio bloqueado')

ThreadingHTTPServer(('127.0.0.1', 4107), Handler).serve_forever()
