"""Adaptadores HTTP reales sobre la misma BD exclusiva. Sin carga de .env ni authorizer falso."""
import importlib.util
import sys
import threading
import types

from qa_env import PRIVATE_ACCESS, HERE, SOURCE, connect

connect()


def load(name, source):
    spec = importlib.util.spec_from_file_location(name, source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


web = load('qa_web_http', SOURCE / 'backend/local/serve.py')
web.ApiHandler.routes = web.build_routes()
web.ApiHandler.authorizer = web.load_module('qa_authorizer', web.AUTHORIZER)
assert any(route[2] == 'GET /api/v1/alerts/expirations' and not route[4] for route in web.ApiHandler.routes)
assert not any('digest' in route[2] for route in web.ApiHandler.routes)
sys.path[:0] = [str(SOURCE / 'backend/mobile/local')]
env = types.ModuleType('env')
env.load_env = lambda: None  # Configuración del destino ya comprobada; no leer .env compartida.
sys.modules['env'] = env
mobile = load('qa_mobile_http', SOURCE / 'backend/mobile/local/serve.py')
mobile.EVIDENCE_DIR = mobile.dev_evidence.install(HERE / 'synthetic-evidence')
# Los dos adaptadores comparten conexión: serializar también entre web y Mobile.
mobile._ONE_AT_A_TIME = web.HANDLER_LOCK
web_server = web.ThreadingHTTPServer(('127.0.0.1', 4111), web.ApiHandler)
mobile_server = mobile.ThreadingHTTPServer(('127.0.0.1', 4112), mobile.Handler)
threading.Thread(target=web_server.serve_forever, daemon=True).start()
print('QA_R02_READY web=127.0.0.1:4111 mobile=127.0.0.1:4112 database=qa_cierre', flush=True)
mobile_server.serve_forever()
