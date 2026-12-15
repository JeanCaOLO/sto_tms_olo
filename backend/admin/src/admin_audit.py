"""Bitácora de auditoría (sql/16): consulta con filtros y eventos que solo ocurren
en el navegador (abrir un módulo, exportar, imprimir, descargar)."""

import json
from datetime import datetime

from tms_common import audit, pg
from tms_common import permissions as perms
from tms_common.errors import HttpError
from tms_common.event import json_body, path_param, query_params
from tms_common.responses import json_response

MODULE = "auditoria"
DEFAULT_LIMIT, MAX_LIMIT = 50, 200
CLIENT_ACTIONS = frozenset({"view", "export", "print", "download"})
MAX_METADATA_BYTES = 4096
# Consulta fija: cada filtro opcional va como parámetro (`%s IS NULL OR ...`), sin armar texto SQL.
# Sin "from": últimos 3 meses (solo se leen esas particiones, sql/17).
LIST_EVENTS_SQL = """
SELECT id, occurred_at, actor_type, app_user_id, actor_email, role_name, source, action, module_key,
       entity_table, entity_id, changes, request_id, ip
FROM audit.tbl_events
WHERE occurred_at >= COALESCE(%s::timestamptz, now() - interval '3 months')
  AND (%s::timestamptz IS NULL OR occurred_at < %s::timestamptz)
  AND (%s::text IS NULL OR actor_type = %s::text)
  AND (%s::uuid IS NULL OR app_user_id = %s::uuid)
  AND (%s::text IS NULL OR actor_email ILIKE %s::text)
  AND (%s::text IS NULL OR action = %s::text)
  AND (%s::text IS NULL OR module_key = %s::text)
  AND (%s::text IS NULL OR entity_table = %s::text)
  AND (%s::text IS NULL OR entity_id = %s::text)
  AND (%s::bigint IS NULL OR id < %s::bigint)
ORDER BY id DESC LIMIT %s
"""
EVENT_SQL = "SELECT * FROM audit.tbl_events WHERE id = %s"
MODULE_EXISTS_SQL = "SELECT 1 FROM tbl_app_modules WHERE key = %s"

# parámetro de consulta → cómo se transforma el valor, en el orden de LIST_EVENTS_SQL
FILTERS = {
    "from": "datetime", "to": "datetime", "actor_type": "text", "app_user_id": "text", "email": "like",
    "action": "text", "module": "text", "table": "text", "entity_id": "text", "before_id": "int",
}


def _ok(data: object, **extra: object) -> dict:
    return json_response(200, {"data": data, "error": None, **extra})


def _value(name: str, raw: str, kind: str) -> object:
    if kind == "datetime":
        try:
            return datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError as err:
            raise HttpError(400, f'"{name}" debe ser una fecha ISO 8601') from err
    if kind == "int":
        if not raw.isdigit():
            raise HttpError(400, f'"{name}" debe ser un número')
        return int(raw)
    return f"%{raw}%" if kind == "like" else raw


def _query_args(params: dict, limit: int) -> list:
    """Parámetros de LIST_EVENTS_SQL: "from" una vez; cada otro filtro dos veces (el IS NULL y la condición)."""
    values = [None if params.get(n) in (None, "") else _value(n, str(params[n]), kind) for n, kind in FILTERS.items()]
    return [values[0], *[v for value in values[1:] for v in (value, value)], limit]


def _limit(params: dict) -> int:
    raw = str(params.get("limit") or DEFAULT_LIMIT)
    if not raw.isdigit() or not 1 <= int(raw) <= MAX_LIMIT:
        raise HttpError(400, f'"limit" debe estar entre 1 y {MAX_LIMIT}')
    return int(raw)


def list_events(event: dict) -> dict:
    """Más reciente primero; paginación por cursor: next_cursor → ?before_id=.
    Sin `from` mira los últimos 3 meses; para más atrás hay que pedir `from`."""
    perms.for_event(event).require(MODULE, "view")
    params = query_params(event)
    limit = _limit(params)
    rows = pg.query(LIST_EVENTS_SQL, _query_args(params, limit + 1))
    page = rows[:limit]
    next_cursor = page[-1]["id"] if len(rows) > limit else None
    return _ok(page, next_cursor=next_cursor)


def get_event(event: dict) -> dict:
    perms.for_event(event).require(MODULE, "view")
    raw = path_param(event, "id")
    rows = pg.query(EVENT_SQL, [int(raw)]) if raw.isdigit() else []
    if not rows:
        raise HttpError(404, "Evento no encontrado")
    return _ok(rows[0])


def record_client_event(event: dict) -> dict:
    body = json_body(event)
    body = body if isinstance(body, dict) else {}
    action = body.get("action")
    if action not in CLIENT_ACTIONS:
        raise HttpError(400, f'"action" debe ser una de: {", ".join(sorted(CLIENT_ACTIONS))}')
    module_key = body.get("module_key")
    if not module_key or not pg.query(MODULE_EXISTS_SQL, [module_key]):
        raise HttpError(400, f'Módulo desconocido: "{module_key}"')
    metadata = body.get("metadata")
    if metadata is not None and (not isinstance(metadata, dict) or len(json.dumps(metadata)) > MAX_METADATA_BYTES):
        raise HttpError(400, f'"metadata" debe ser un objeto de hasta {MAX_METADATA_BYTES} bytes')
    audit.record(event, action, module_key=module_key, metadata=metadata)
    return _ok({"recorded": True})
