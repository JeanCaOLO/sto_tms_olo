"""API del tarifador / liquidador: el backend del ORM del frontend.

Implementa el contrato de `src/lib/tarifas/data/http-datasource.ts`:

    GET    /api/tarifas/{table}?q={json}   -> Row[]   q = { where, orderBy, limit, offset }
    GET    /api/tarifas/{table}/{id}       -> Row | 404
    POST   /api/tarifas/{table}            -> Row      body = la fila
    PATCH  /api/tarifas/{table}/{id}       -> Row      body = campos a mezclar
    DELETE /api/tarifas/{table}/{id}       -> 204
    POST   /api/tarifas/tx                 -> Row[]    body = { ops: [...] }, todo o nada
    POST   /api/tarifas/batch              -> Row[][]  body = { queries: [{ table, q }] }, varias lecturas en una llamada
    POST   /api/tarifas/{table}/find       -> Row[]    body = q (igual que GET, para consultas largas que no caben en la URL)

`{table}` es el nombre de tabla (o vista) del registro de esquema; se valida
contra `schema_manifest.json` (ver `tarifas_schema.py`).

Reglas:
  - Entidades EXTERNAS (viajes, transportistas, conductores, vehículos, zonas,
    países): solo lectura; cualquier escritura es 405. Sus dueños son guía de
    despacho y el catálogo (ROADMAP §8).
  - Bitácora (`tarifas_audit_log`): append-only; update/delete es 405.
  - Permisos, en dos módulos de la matriz de roles (view / create / edit / delete):
      `tarifas`         liquidar: emitir, re-liquidar y cambiar el estado de una liquidación
                        (tablas `tarifas_settlements` y `tarifas_audit_log`), y leer todo lo que el
                        cálculo necesita;
      `tarifas.config`  configurar: reglas, tarifarios, costos, variables, margen, plantillas.
    Un rol de liquidación NO puede escribir configuración. Países: se filtra y se valida contra los
    países del rol.
  - Integridad: FK y unicidad las hace cumplir Postgres; llegan como 409 con el
    SQLSTATE en `error.code` (23503 / 23505).
"""

import json

from tms_common import permissions
from tms_common.errors import HttpError
from tms_common.event import auth_user, json_body, parse_json_param, path_param, query_params, route_key
from tms_common.handler import tms_handler
from tms_common.responses import empty_response, json_response

import tarifas_carrier
from tarifas_business_rules import MARKS_TABLE, MARK_CONFLICT
import tarifas_db
import tarifas_metrics
import correspondencia
import correspondencia_rules
import proformas_api
import returns_gate
import tarifas_perms
import tarifas_proforma_content as proforma_content
from tarifas_schema import Table, table as table_def
from tarifas_sql import MAX_ROWS, build_delete, build_find, build_get, build_insert, build_insert_many, build_update

MODULE = "tarifas"
CONFIG_MODULE = "tarifas.config"
# Lo único que escribe quien liquida; todo lo demás es configuración.
LIQUIDATION_TABLES = frozenset({"tarifas_settlements", "tarifas_audit_log", "tarifas_trip_order_marks"})
PROFORMA_MODULE = "tarifas.proformas"
# Quien gestiona proformas escribe estas tablas; la plantilla del flujo y el correo son configuración.
PROFORMA_TABLES = frozenset({"tarifas_proformas", "tarifas_proforma_items", "tarifas_proforma_phases", "tarifas_proforma_claims"})
MAX_BATCH = 25  # lecturas por llamada de /batch: el catálogo de un cálculo usa ~11
TX_RETRIES = 2  # reintentos ante deadlock (40P01) o fallo de serialización (40001)
TX_OPERATIONS = {"insert": "create", "insert_many": "create", "update": "edit", "delete": "delete"}


def _write_module(table: Table) -> str:
    if table.name in PROFORMA_TABLES:
        return PROFORMA_MODULE
    return MODULE if table.name in LIQUIDATION_TABLES else CONFIG_MODULE


def _require_write(caller: permissions.Permissions, table: Table, action: str) -> None:
    """Las proformas se generan solas al liquidar: quien liquida (`tarifas`) también puede crearlas y
    sumarles liquidaciones. El estado y las fases de una proforma NO se tocan por aquí (ver proformas_api)."""
    if table.name in PROFORMA_TABLES and caller.can(MODULE, action):
        return
    caller.require(_write_module(table), action)


def _reader(event: dict) -> permissions.Permissions:
    """Leer exige poder liquidar, configurar o gestionar proformas: el cálculo y las pantallas leen lo mismo."""
    caller = tarifas_perms.for_event(event)
    if not (caller.can(MODULE, "view") or caller.can(CONFIG_MODULE, "view") or caller.can(PROFORMA_MODULE, "view")):
        caller.require(MODULE, "view")
    return caller


def _writer(event: dict, table_name: str, action: str, operation: str) -> tuple[permissions.Permissions, Table]:
    caller = tarifas_perms.for_event(event)
    tarifas_carrier.forbid_write(caller)
    table = _writable(table_name, operation)
    _require_write(caller, table, action)
    return caller, table


def _table(name: str) -> Table:
    return table_def(name)


def _writable(name: str, operation: str) -> Table:
    table = _table(name)
    if table.read_only:
        raise HttpError(405, f"{table.label}: es un dato del TMS y el liquidador solo lo lee.")
    if table.append_only and operation in ("update", "delete"):
        raise HttpError(405, f"{table.label}: es append-only, no admite {operation}.")
    return table


def _require_country(caller: permissions.Permissions, table: Table, values: object, creating: bool = False) -> None:
    """No se escribe una fila de un país que el rol no ve.

    Una fila SIN país (regla global, p. ej.) la ve cualquiera: un rol acotado a ciertos países no puede
    crearla ni volver global una fila existente, porque con eso escribiría fuera de sus países."""
    allowed = caller.country_filter
    if allowed is None or not table.has_country or not isinstance(values, dict):
        return
    country = values.get("country_id")
    if country is not None and str(country) not in allowed:
        raise HttpError(403, "Tu rol no tiene acceso a ese país.")
    if table.country_nullable and (country is None and ("country_id" in values or creating)):
        raise HttpError(403, "Tu rol solo puede escribir filas de sus países, no globales.")


AUDIT_TABLE = "tarifas_audit_log"


def _stamp_actor(caller: permissions.Permissions, event: dict, table: Table, values: object) -> object:
    """En la bitácora el QUIÉN lo pone el servidor (token), nunca el cliente.

    El cliente manda `user_name` y `role` como respaldo; acá se sobrescriben con el correo del token y el
    rol del que llama, así una entrada de bitácora no se puede escribir a nombre de otra persona."""
    if not isinstance(values, dict):
        return values
    if table.name == MARKS_TABLE:
        return {**values, "actor": caller.role_name or caller.app_user_id}
    if table.name != AUDIT_TABLE:
        return values
    stamped = dict(values)
    email = auth_user(event).get("email")
    if email:
        stamped["user_name"] = email
    if caller.role_name:
        stamped["role"] = caller.role_name
    return stamped


def _body(event: dict) -> dict:
    body = json_body(event)
    if not isinstance(body, dict):
        raise HttpError(400, "El body debe ser un objeto JSON")
    return body


# ── Lectura ────────────────────────────────────────────────────────────────────────────────────

def _reads_response(tables: list[Table], results: list[tuple[object, list]], as_list: bool = False) -> dict:
    """Respuesta de lectura; avisa cuando el tope de `MAX_ROWS` recortó el resultado.

    Una consulta sin `limit` (o con uno mayor al tope) que devuelve exactamente `MAX_ROWS` filas casi
    seguro quedó truncada, y antes nadie se enteraba: el cliente trabajaba con datos incompletos.
    Se deja una línea de log (CloudWatch) y el encabezado `X-Tarifas-Truncated`."""
    truncated = [
        t.name for t, (options, rows) in zip(tables, results)
        if len(rows) >= MAX_ROWS and not _explicit_limit(options)
    ]
    body = [rows for _, rows in results] if as_list else results[0][1]
    response = json_response(200, body)
    if truncated:
        print(json.dumps({"warning": "tarifas_find_truncated", "maxRows": MAX_ROWS, "tables": truncated}))
        response["headers"]["X-Tarifas-Truncated"] = ",".join(truncated)
    return response


def _explicit_limit(options: object) -> bool:
    limit = options.get("limit") if isinstance(options, dict) else None
    return isinstance(limit, int) and not isinstance(limit, bool) and limit < MAX_ROWS


def list_rows(event: dict) -> dict:
    caller = _reader(event)
    table = _table(path_param(event, "table"))
    options = parse_json_param(query_params(event).get("q"), "q")
    sql, params = build_find(table, options, caller.country_filter, tarifas_carrier.read_scope(caller, table.name))
    return _reads_response([table], [(options, tarifas_db.query(sql, params))])


def find_rows(event: dict) -> dict:
    """Lo mismo que `list_rows`, con `q` en el cuerpo: una consulta con miles de ids no cabe en la URL."""
    caller = _reader(event)
    table = _table(path_param(event, "table"))
    options = _body(event)
    sql, params = build_find(table, options, caller.country_filter, tarifas_carrier.read_scope(caller, table.name))
    return _reads_response([table], [(options, tarifas_db.query(sql, params))])


def batch_rows(event: dict) -> dict:
    """Varias lecturas en UNA llamada: el catálogo de un cálculo eran ~14 requests, una por tabla.

    Cada consulta lleva las mismas reglas que `list_rows` (lista blanca, filtro de países del rol).
    Devuelve un array de resultados en el mismo orden que `queries`. Es solo lectura."""
    caller = _reader(event)
    queries = _body(event).get("queries")
    if not isinstance(queries, list) or not queries:
        raise HttpError(400, '"queries" debe ser una lista no vacía de { table, q }')
    if len(queries) > MAX_BATCH:
        raise HttpError(400, f'"queries" admite hasta {MAX_BATCH} consultas por llamada')
    planned, tables, options = [], [], []
    for item in queries:
        if not isinstance(item, dict):
            raise HttpError(400, "Cada consulta debe ser un objeto { table, q }")
        table = _table(str(item.get("table")))
        planned.append(build_find(table, item.get("q"), caller.country_filter, tarifas_carrier.read_scope(caller, table.name)))
        tables.append(table)
        options.append(item.get("q"))
    results = [(opt, tarifas_db.query(sql, params)) for opt, (sql, params) in zip(options, planned)]
    return _reads_response(tables, results, as_list=True)


def get_row(event: dict) -> dict:
    caller = _reader(event)
    table = _table(path_param(event, "table"))
    rows = tarifas_db.query(*build_get(table, path_param(event, "id"), caller.country_filter,
                                       tarifas_carrier.read_scope(caller, table.name)))
    if not rows:
        raise HttpError(404, f"{table.label} no encontrado.")
    return json_response(200, rows[0])


# ── Escrituras sueltas ─────────────────────────────────────────────────────────────────────────

def insert_row(event: dict) -> dict:
    caller, table = _writer(event, path_param(event, "table"), "create", "insert")
    values = _stamp_actor(caller, event, table, _body(event))
    proformas_api.check_direct_write(table.name, "insert", values)
    _require_country(caller, table, values, creating=True)
    returns_gate.check(table.name, values)
    statement = build_insert(table, values)
    if table.name in (proformas_api.PROFORMAS, proformas_api.PHASES):
        raise HttpError(409, "Crea la proforma y sus fases en la misma transacción.")
    if proforma_content.handles(table.name) or returns_gate.guards(table.name) or (
        correspondencia_rules.can_enqueue() and table.name in MAIL_CREATION_EVENTS
    ):
        op = {"op": "insert", "table": table.name, "values": values}
        return json_response(200, _execute_writes(caller, [(op, [("insert", statement)])])[0])
    return json_response(200, tarifas_db.query(*statement)[0])


def update_row(event: dict) -> dict:
    caller, table = _writer(event, path_param(event, "table"), "edit", "update")
    values = _stamp_actor(caller, event, table, _body(event))
    proformas_api.check_direct_write(table.name, "update", values)
    _require_country(caller, table, values)
    row_id = path_param(event, "id")
    statement = build_update(table, row_id, values, caller.country_filter)
    if proforma_content.handles(table.name):
        op = {"op": "update", "table": table.name, "id": row_id, "values": values}
        return json_response(200, _execute_writes(caller, [(op, [("update", statement)])])[0])
    rows = tarifas_db.query(*statement)
    if not rows:
        if table.name == MARKS_TABLE:
            raise HttpError(409, MARK_CONFLICT)
        if table.name == "tarifas_settlements" and isinstance(values, dict) and "status" in values:
            # O no existe, o el estado actual no permite ese cambio (otro usuario se adelantó).
            raise HttpError(409, f"{table.label}: no existe o su estado actual no permite pasar a \"{values['status']}\".")
        raise HttpError(404, f"{table.label} no encontrado.")
    return json_response(200, rows[0])


def delete_row(event: dict) -> dict:
    caller, table = _writer(event, path_param(event, "table"), "delete", "delete")
    proformas_api.check_direct_write(table.name, "delete", None)
    rows = tarifas_db.query(*build_delete(table, path_param(event, "id"), caller.country_filter))
    if not rows:
        raise HttpError(404, f"{table.label} no encontrado.")
    return empty_response(204)


# ── Transacción ────────────────────────────────────────────────────────────────────────────────

def _planned(caller: permissions.Permissions, op: object, event: dict) -> list[tuple[str, tuple[str, list]]]:
    """Valida UNA operación y devuelve su SQL (una o varias sentencias). Todo se valida antes de abrir la transacción."""
    if not isinstance(op, dict) or op.get("op") not in TX_OPERATIONS:
        raise HttpError(400, 'Cada operación debe ser { op: "insert" | "insert_many" | "update" | "delete", table, id?, values?, rows? }')
    kind = op["op"]
    table = _writable(str(op.get("table")), kind)
    _require_write(caller, table, TX_OPERATIONS[kind])
    proformas_api.check_direct_write(table.name, "insert" if kind == "insert_many" else kind, op.get("values"))
    if kind == "insert_many":
        rows = op.get("rows")
        if isinstance(rows, list):
            rows = [_stamp_actor(caller, event, table, row) for row in rows]
        for row in rows if isinstance(rows, list) else []:
            proformas_api.check_direct_write(table.name, "insert", row)
            _require_country(caller, table, row, creating=True)
        returns_gate.check(table.name, rows)
        return [(kind, statement) for statement in build_insert_many(table, rows)]
    values = _stamp_actor(caller, event, table, op.get("values"))
    _require_country(caller, table, values, creating=(kind == "insert"))
    if kind == "insert":
        returns_gate.check(table.name, values)
        return [(kind, build_insert(table, values))]
    row_id = op.get("id")
    if not row_id:
        raise HttpError(400, f'La operación "{kind}" requiere "id"')
    if kind == "update":
        return [(kind, build_update(table, str(row_id), values, caller.country_filter))]
    return [(kind, build_delete(table, str(row_id), caller.country_filter))]


def run_transaction(event: dict) -> dict:
    caller = tarifas_perms.for_event(event)
    tarifas_carrier.forbid_write(caller)
    ops = _body(event).get("ops")
    if not isinstance(ops, list) or not ops:
        raise HttpError(400, '"ops" debe ser una lista no vacía')
    planned = [(op, _planned(caller, op, event)) for op in ops]
    return json_response(200, _execute_writes(caller, planned))


MAIL_CREATION_EVENTS = {
    "tarifas_proformas": correspondencia_rules.CREATED,
    "tarifas_settlements": correspondencia_rules.SETTLED,
}


def _execute_writes(caller, planned):

    def apply(run) -> list:
        results: list = []
        notifications = []
        parents: dict[str, dict] = {}
        new_phases: dict[str, list[dict]] = {}
        returns_gate.recheck(run, [op for op, _ in planned])
        content = proforma_content.ContentChanges(run, caller)
        for op, statements in planned:
            content.before(op)
            for kind, (sql, params) in statements:
                rows = run(sql, params)
                if kind in ("insert", "insert_many"):
                    if op["table"] == proformas_api.PROFORMAS:
                        parents.update((row["id"], row) for row in rows)
                    if op["table"] == proformas_api.PHASES:
                        for row in rows:
                            proformas_api.validate_new_phase(row, parents)
                            new_phases.setdefault(row["proforma_id"], []).append(row)
                mail_event = MAIL_CREATION_EVENTS.get(op["table"])
                if mail_event and kind in ("insert", "insert_many") and correspondencia_rules.can_enqueue():
                    notifications.extend((mail_event, row) for row in rows)
                if kind not in ("insert", "insert_many") and not rows:
                    if op["table"] == MARKS_TABLE and kind == "update":
                        raise HttpError(409, MARK_CONFLICT)
                    # Lanzar acá dispara el ROLLBACK: o se aplica todo o nada.
                    raise HttpError(404, "Una de las filas de la transacción no existe: no se guardó nada.")
                if kind == "insert_many":
                    results.extend(rows)
                else:
                    results.append(rows[0] if kind != "delete" else None)
        content.finish()
        for parent_id, parent in parents.items():
            proformas_api.validate_created_flow(run, parent, new_phases.get(parent_id, []))
        for event, row in notifications:
            correspondencia.enqueue_created(run, event, row, caller.app_user_id)
        return results

    # Las operaciones ya están planificadas (solo SQL), así que repetir ante deadlock es seguro.
    return tarifas_db.run_in_transaction(apply, retries=TX_RETRIES)


# El orden importa para el servidor local (serve.py busca la primera ruta que
# calza): `/tx` va antes que `/{table}`. API Gateway prioriza la ruta literal.
# Lecturas que viajan por POST (cuerpo grande): no son escrituras, así que no pasan por la
# auditoría de actor de `tms_handler` (2 sentencias extra por request).
READ_POSTS = {
    "POST /api/tarifas/batch": batch_rows,
    "POST /api/tarifas/{table}/find": find_rows,
}

ROUTES = {
    "POST /api/tarifas/tx": run_transaction,
    "POST /api/tarifas/proformas/{id}/decision": proformas_api.decide,
    "GET /api/tarifas/proformas/{id}/invoice": proformas_api.get_invoice,
    "GET /api/tarifas/proformas/{id}/trip-origins": proformas_api.get_trip_origins,
    "GET /api/tarifas/proformas/{id}/document-recipient": proformas_api.get_document_recipient,
    **READ_POSTS,
    "GET /api/tarifas/{table}": list_rows,
    "GET /api/tarifas/{table}/{id}": get_row,
    "POST /api/tarifas/{table}": insert_row,
    "PATCH /api/tarifas/{table}/{id}": update_row,
    "DELETE /api/tarifas/{table}/{id}": delete_row,
}

def _as_get(key: str) -> str:
    return "GET " + key.split(" ", 1)[1]


_writes = tms_handler({key: fn for key, fn in ROUTES.items() if key not in READ_POSTS})
_reads = tms_handler({_as_get(key): fn for key, fn in READ_POSTS.items()})


def handler(event: dict, context: object) -> dict:
    """Despacha la request y deja una línea de métricas (ver `tarifas_metrics`)."""
    if "requestContext" not in event and "routeKey" not in event:
        if event.get("action") == "authorize_send":
            return proformas_api.authorize_send(event)
        if event.get("action") == "correspondence":
            return correspondencia.dispatch(event)
    key = route_key(event)
    tarifas_metrics.start()
    status = 500
    try:
        if key in READ_POSTS:
            response = _reads({**event, "routeKey": _as_get(key)}, context)
        else:
            response = _writes(event, context)
        status = response.get("statusCode", 200)
        return response
    finally:
        table = (event.get("pathParameters") or {}).get("table")
        tarifas_metrics.finish(key, table, status)
