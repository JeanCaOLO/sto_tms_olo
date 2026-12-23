"""Servidor local que ejecuta las Lambdas de backend/ tal cual, detrás de un
router que imita API Gateway HTTP (payload 2.0) + el Lambda authorizer.

Reemplaza a `npm run server` (Express) para desarrollo: el frontend sigue
usando el proxy de Vite /api -> http://localhost:4000.

    pip install -r backend/requirements-dev.txt
    npm run api:local          # o: python backend/local/serve.py

Lee .env.local / .env de la raíz del repo (TMS_DB_*, JWT_SECRET, EFLOW_*).
Aurora requiere el túnel SSM levantado (docs/guides/tunel-ssm-a-rds.md).
"""

import base64
import importlib.util
import json
import os
import re
import sys
import threading
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

BACKEND = Path(__file__).resolve().parent.parent
REPO = BACKEND.parent
STACKS = {
    "auth": BACKEND / "auth" / "src",
    "data": BACKEND / "data" / "src",
    "context": BACKEND / "context" / "src",
    "eflow": BACKEND / "eflow" / "src",
    "admin": BACKEND / "admin" / "src",
    "planning": BACKEND / "planning" / "src",
    "tarifas": BACKEND / "tarifas" / "src",
    # Envío de proformas por Gmail: en local usa GOOGLE_CLIENT_ID/SECRET de .env.local y guarda tokens en archivos.
    "tarifas_mail": BACKEND / "tarifas-mail" / "src",
    "oms": BACKEND / "oms" / "src",
    "tracking": BACKEND / "tracking" / "src",
    "alerts": BACKEND / "alerts" / "src",
}
AUTHORIZER = BACKEND / "common-services" / "src" / "authorizer" / "app.py"
PUBLIC_STACKS = {"eflow"}
# El callback de Google llega sin sesión del TMS (la identidad va en `state`, firmado), como en API Gateway.
PUBLIC_ROUTES = {"POST /api/auth/login", "GET /api/tarifas-mail/google/callback"}
DEFAULT_PORT = 4000
# Lambda atiende una request por contenedor y tms_common reutiliza UNA conexión
# por proceso: correr handlers en paralelo intercala lecturas del mismo socket.
HANDLER_LOCK = threading.Lock()


def load_env_files() -> None:
    for name in (".env.local", ".env"):
        path = REPO / name
        if not path.exists():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            key, sep, value = line.partition("=")
            if sep and not key.strip().startswith("#"):
                os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))
    # Igual que el stack de Tarifas, el servidor local valida las devoluciones antes de liquidar.
    os.environ.setdefault("TMS_RETURNS_GATE", "on")
    os.environ.setdefault("TRACKING_BUCKET", "local-dev")  # sin esto el detalle de tracking fallaba al firmar evidencias
    # Las evidencias de la app del chofer viven en SU bucket (backend/mobile). Sin este valor, tracking firma la lectura
    # en TRACKING_BUCKET y el enlace de la foto no abre. Se toma del .env del backend móvil para no repetirlo.
    mobile_env = BACKEND / "mobile" / ".env"
    if mobile_env.exists():
        for line in mobile_env.read_text(encoding="utf-8").splitlines():
            key, sep, value = line.partition("=")
            if sep and key.strip() == "EVIDENCE_BUCKET" and value.strip():
                os.environ.setdefault("MOBILE_EVIDENCE_BUCKET", value.strip().strip('"').strip("'"))


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def build_routes() -> list[tuple[str, re.Pattern, str, object, bool]]:
    sys.path.insert(0, str(BACKEND / "common-services" / "layers" / "tms_common"))
    sys.path[1:1] = [str(src) for src in STACKS.values()]
    routes = []
    for stack, src in STACKS.items():
        app = load_module(f"{stack}_app", src / "app.py")
        for key in app.ROUTES:
            method, path = key.split(" ", 1)
            # {nombre+} (proxy de API Gateway) toma el resto de la ruta, barras incluidas.
            con_proxy = re.sub(r"\{(\w+)\+\}", r"(?P<\1>.+)", path)
            pattern = re.compile("^" + re.sub(r"\{(\w+)\}", r"(?P<\1>[^/]+)", con_proxy) + "$")
            is_public = stack in PUBLIC_STACKS or key in PUBLIC_ROUTES
            routes.append((method, pattern, key, app.handler, is_public))
    return routes


class ApiHandler(BaseHTTPRequestHandler):
    routes: list = []
    authorizer = None

    def _send(self, status: int, body: str = "", headers: dict | None = None) -> None:
        self.send_response(status)
        for name, value in (headers or {"Content-Type": "application/json"}).items():
            self.send_header(name, value)
        self.end_headers()
        if body:
            self.wfile.write(body if isinstance(body, bytes) else body.encode("utf-8"))

    def _match(self, path: str):
        for method, pattern, key, handler, is_public in self.routes:
            found = pattern.match(path)
            if method == self.command and found:
                return key, handler, is_public, found.groupdict()
        return None

    def _authorize(self, headers: dict) -> dict | None:
        if not headers.get("authorization"):
            self._send(401, json.dumps({"message": "Unauthorized"}))
            return None
        with HANDLER_LOCK:
            result = self.authorizer.handler({"headers": headers}, None)
        if not result["isAuthorized"]:
            self._send(403, json.dumps({"message": "Forbidden"}))
            return None
        return {"lambda": result["context"]}

    def _event(self, key: str, url, params: dict, authorizer: dict | None) -> dict:
        length = int(self.headers.get("content-length") or 0)
        query = {k: ",".join(v) for k, v in parse_qs(url.query, keep_blank_values=True).items()}
        return {
            "routeKey": key, "rawPath": url.path, "pathParameters": params or None,
            "queryStringParameters": query or None,
            "headers": {k.lower(): v for k, v in self.headers.items()},
            "body": self.rfile.read(length).decode("utf-8") if length else None,
            "isBase64Encoded": False, "requestContext": {"authorizer": authorizer} if authorizer else {},
        }

    def _dispatch(self) -> None:
        url = urlsplit(self.path)
        matched = self._match(url.path)
        if matched is None:
            return self._send(404, json.dumps({"message": "Not Found"}))
        key, handler, is_public, params = matched
        authorizer = None
        if not is_public:
            authorizer = self._authorize({k.lower(): v for k, v in self.headers.items()})
            if authorizer is None:
                return None
        event = self._event(key, url, params, authorizer)
        with HANDLER_LOCK:
            response = handler(event, None)
        body = response.get("body", "")
        if response.get("isBase64Encoded"):  # respuesta comprimida (gzip): API Gateway la decodifica igual
            body = base64.b64decode(body)
        self._send(response["statusCode"], body, response.get("headers"))
        return None

    do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = _dispatch


def main() -> None:
    load_env_files()
    # El servidor de desarrollo puede consultar Aurora, pero no debe publicar ni encolar correo compartido.
    os.environ["TMS_LOCAL_MAIL_PREVIEW"] = "on"
    ApiHandler.routes = build_routes()
    ApiHandler.authorizer = load_module("authorizer_app", AUTHORIZER)
    enable_carrier_tracking_preview()
    port = int(os.environ.get("EFLOW_API_PORT") or DEFAULT_PORT)
    print(
        f"Lambdas locales en http://localhost:{port} ({len(ApiHandler.routes)} rutas, "
        f"OMS_SOURCE={os.environ.get('OMS_SOURCE', 'mock')})"
    )
    ThreadingHTTPServer(("127.0.0.1", port), ApiHandler).serve_forever()


def enable_carrier_tracking_preview() -> None:
    # El permiso solo se añade al proceso local para probar el filtro por empresa
    # sin habilitarlo en las APIs desplegadas de la base compartida.
    from tms_common import permissions

    for_user = permissions.for_user

    def local_for_user(auth_user_id: str) -> permissions.Permissions:
        caller = for_user(auth_user_id)
        if caller.carrier_id is None or (caller.role_name or "").strip().lower() != "transportista":
            return caller
        return replace(caller, modules={**caller.modules, "tracking": frozenset({"view"})})

    permissions.for_user = local_for_user


if __name__ == "__main__":
    main()
