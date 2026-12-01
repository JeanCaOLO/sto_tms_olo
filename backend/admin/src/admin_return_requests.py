"""Cliente captura recolectas; Devoluciones revisa solicitudes con alcance operativo.

La decision comercial no planifica transporte ni recibe mercancia. Requiere SQL 67.
Organizacion, autor y empresa provienen del usuario autenticado, nunca del payload.
"""

import os
import json
import re
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_UP

from tms_common import audit, pg, permissions
from tms_common.errors import HttpError
from tms_common.event import json_body, path_param, query_params
from tms_common.responses import json_response

import admin_return_requests_sql as sql
import admin_return_request_access as access
import admin_return_tracking as tracking

MODULE = "devoluciones_solicitud"
REASONS = ("no_solicitado", "danado", "cantidad_de_mas", "rechazado", "otro")
MAX_ITEMS = 50
MAX_FILES_PER_ITEM = 5
MAX_QUANTITY = 1_000_000
CODE_LIMIT, NAME_LIMIT, DESCRIPTION_LIMIT = 100, 255, 500
MAX_PHOTO_BYTES = 5 * 1024 * 1024
MAX_VIDEO_BYTES = 50 * 1024 * 1024
FILE_MIME = {"image/jpeg": ("photo", "jpg"), "image/png": ("photo", "png"),
             "video/mp4": ("video", "mp4"), "video/quicktime": ("video", "mov")}
URL_TTL_SECONDS = 300
NUMBER_ATTEMPTS = 3
DISCOVERY_PAGE_SIZE = 25
_ROOT = "solicitudes"
_UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
_s3 = None


def _ok(data: object, status: int = 200) -> dict:
    return json_response(status, {"data": data, "error": None})


def _body(event: dict) -> dict:
    body = json_body(event)
    return body if isinstance(body, dict) else {}


def _caller(event: dict, action: str) -> tuple[permissions.Permissions, str, str]:
    """(permisos, organización, empresa) del usuario. Sin empresa asignada no puede solicitar."""
    return access.client(event, action)


def max_bytes(mime: str) -> int:
    return MAX_PHOTO_BYTES if FILE_MIME[mime][0] == "photo" else MAX_VIDEO_BYTES


def file_prefix(org: str, customer: str, user: str) -> str:
    return f"{_ROOT}/{org}/{customer}/{user}/"


def new_file_key(org: str, customer: str, user: str, mime: str) -> str:
    return f"{file_prefix(org, customer, user)}{uuid.uuid4()}.{FILE_MIME[mime][1]}"


def require_file_key(org: str, customer: str, user: str, key: object) -> str:
    """Solo llaves con la forma que genera `new_file_key` para ESTA empresa."""
    pattern = rf"{re.escape(file_prefix(org, customer, user))}[0-9a-f-]{{36}}\.(jpg|png|mp4|mov)"
    if not isinstance(key, str) or not re.fullmatch(pattern, key) or not _UUID.fullmatch(key.rsplit("/", 1)[1].split(".")[0]):
        raise HttpError(400, "Llave de archivo inválida.")
    return key


def _text(raw: object, label: str, limit: int, *, required: bool = False) -> str | None:
    if raw is not None and not isinstance(raw, str):
        raise HttpError(400, f"{label} debe ser texto.")
    value = (raw or "").strip()
    if required and not value:
        raise HttpError(400, f"{label} es obligatorio.")
    if len(value) > limit:
        raise HttpError(400, f"{label} admite hasta {limit} caracteres.")
    return value or None


def parse_items(body: dict) -> list[dict]:
    """Valida y normaliza los artículos. Lanza HttpError 400 con el motivo."""
    raw = body.get("items")
    if not isinstance(raw, list) or not raw:
        raise HttpError(400, "Agrega al menos un artículo a devolver.")
    if len(raw) > MAX_ITEMS:
        raise HttpError(400, f"Una solicitud admite hasta {MAX_ITEMS} artículos.")
    items = []
    for position, entry in enumerate(raw, start=1):
        if not isinstance(entry, dict):
            raise HttpError(400, f"Artículo {position}: formato inválido.")
        label = f"Artículo {position}"
        quantity = entry.get("quantity")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or not 0 < quantity <= MAX_QUANTITY:
            raise HttpError(400, f"{label}: la cantidad debe ser un entero mayor que 0.")
        reason = entry.get("reason_code")
        if reason not in REASONS:
            raise HttpError(400, f"{label}: motivo inválido.")
        description = _text(entry.get("description"), f"{label}: la descripción", DESCRIPTION_LIMIT)
        if reason == "otro" and not description:
            raise HttpError(400, f"{label}: describe el motivo cuando eliges «Otro».")
        files = entry.get("files", [])
        if files is None:
            files = []
        if not isinstance(files, list) or len(files) > MAX_FILES_PER_ITEM:
            raise HttpError(400, f"{label}: máximo {MAX_FILES_PER_ITEM} archivos.")
        keys = [file.get("key") if isinstance(file, dict) else None for file in files]
        if any(not isinstance(key, str) for key in keys):
            raise HttpError(400, f"{label}: llave de archivo invalida.")
        if len(set(keys)) != len(keys):
            raise HttpError(400, f"{label}: archivo repetido.")
        items.append({"line": position,
                      "order_item_id": _uuid_param(entry.get('order_item_id'), f'{label}: order_item_id'),
                      "code": _text(entry.get("product_code"), f"{label}: el código", CODE_LIMIT, required=True),
                      "name": _text(entry.get("product_name"), f"{label}: el nombre", NAME_LIMIT, required=True),
                      "quantity": quantity, "reason": reason, "description": description, "keys": keys})
    return items


def _client():
    global _s3
    if _s3 is None:
        import boto3  # perezoso: los tests no lo necesitan
        from botocore.config import Config

        region = os.environ.get("AWS_REGION", "us-east-2")
        _s3 = boto3.client("s3", region_name=region, endpoint_url=f"https://s3.{region}.amazonaws.com",
                           config=Config(signature_version="s3v4", s3={"addressing_style": "virtual"}))
    return _s3


def _bucket() -> str:
    bucket = os.environ.get("MOBILE_EVIDENCE_BUCKET")
    if not bucket:
        raise HttpError(503, "La subida de archivos no está disponible.")
    return bucket


def _head(key: str) -> dict | None:
    bucket = _bucket()
    try:
        return _client().head_object(Bucket=bucket, Key=key)
    except HttpError:
        raise
    except Exception as err:  # botocore ClientError
        if getattr(err, "response", {}).get("Error", {}).get("Code") in ("404", "NoSuchKey", "NotFound"):
            return None
        raise


def upload_url(event: dict) -> dict:
    """Formulario firmado (5 min) para subir UN archivo directo a S3."""
    body = _body(event)
    caller, org, customer = access.creator(event, body.get('customer_id'))
    mime = body.get("mime_type")
    if not isinstance(mime, str) or mime not in FILE_MIME:
        raise HttpError(400, "Solo se aceptan fotos JPG/PNG o videos MP4/MOV.")
    bucket = _bucket()
    key = new_file_key(org, customer, caller.app_user_id, mime)
    limit = max_bytes(mime)
    form = _client().generate_presigned_post(
        bucket, key, Fields={"Content-Type": mime},
        Conditions=[{"Content-Type": mime}, ["content-length-range", 1, limit]], ExpiresIn=URL_TTL_SECONDS)
    return _ok({"url": form["url"], "fields": form["fields"], "key": key, "kind": FILE_MIME[mime][0],
                "max_bytes": limit})


def _uploaded(key: str) -> tuple[str, str, int]:
    """(kind, mime, bytes) del objeto REAL en S3; lo declarado por el cliente no se usa."""
    head = _head(key)
    if head is None:
        raise HttpError(400, "Un archivo no se terminó de subir; vuelve a intentarlo.")
    mime = head.get("ContentType")
    size = int(head.get("ContentLength") or 0)
    if mime not in FILE_MIME or not 0 < size <= max_bytes(mime):
        raise HttpError(400, "Un archivo tiene un tipo o tamaño no permitido (foto hasta 5 MB, video hasta 50 MB).")
    return FILE_MIME[mime][0], mime, size


def _next_number(run, org: str) -> str:
    prefix = f"SOL-{datetime.now(timezone.utc):%Y-%m}-"
    return f"{prefix}{run(sql.NEXT_NUMBER_SQL, [org, prefix])[0]['next']:04d}"


def _origin_scope(caller, org, customer):
    filters, values = '', [org,customer]
    if access.can_choose_company(caller):
        filters += sql.ORIGIN_SCOPE_SQL
        values.append(caller.app_user_id)
    if caller.country_filter is not None:
        filters += ' AND a.country_id=ANY(%s::uuid[])'
        values.append(list(caller.country_filter))
    return filters, values


def _origins(run, caller, org, customer, order_id=None, point_id=None):
    filters, values = _origin_scope(caller, org, customer)
    if order_id:
        filters += ' AND o.id=%s'
        values.append(order_id)
    if point_id:
        filters += ' AND dp.id=%s'
        values.append(point_id)
    return run(sql.ORIGINS_SQL.format(filters=filters, limit=' LIMIT 100'), values)


def _discovery_cursor(raw, *, orders=False):
    if not raw:
        return None
    try:
        if len(raw) > 2048:
            raise ValueError()
        pair = json.loads(raw)
        if not isinstance(pair, list) or len(pair) != 2:
            raise ValueError()
        key, identifier = pair
        if not isinstance(key, str):
            raise ValueError()
        return [date.fromisoformat(key) if orders else key, str(uuid.UUID(identifier))]
    except (ValueError, TypeError, AttributeError) as error:
        raise HttpError(400, 'Cursor de búsqueda inválido.') from error


def _discover(event, params, kind):
    caller, org, customer = access.creator(event, params.get('customer_id'))
    scope, scope_args = _origin_scope(caller, org, customer)
    if kind == 'puntos':
        order_id = _uuid_param(params.get('order_id'), 'order_id')
        final_customer_id = _uuid_param(params.get('final_customer_id'), 'final_customer_id')
        origins = sql.ORIGINS_SQL.format(filters=scope + ' AND o.id=%s AND fc.id=%s', limit='')
        statement = sql.RETURN_ORDER_DETAIL_SQL.format(origins=origins)
        rows = pg.query(statement, [*scope_args, order_id, final_customer_id, org, order_id])
        if not rows:
            raise HttpError(404, 'Pedido sin origen operativo autorizado.')
        return _ok(rows[0])

    orders = kind == 'pedidos'
    cursor = _discovery_cursor(params.get('cursor'), orders=orders)
    filters = ''
    if orders:
        final_customer_id = _uuid_param(params.get('final_customer_id'), 'final_customer_id')
        args = [org, customer, final_customer_id, *scope_args]
        code = _text(params.get('product_code'), 'El código del artículo', CODE_LIMIT)
        if code:
            filters += (' AND EXISTS (SELECT 1 FROM tbl_order_items item'
                        ' WHERE item.order_id=candidate.id AND item.product_code=%s)')
            args.append(code)
        if cursor:
            filters += f' AND ({sql.ORDER_DATE_SQL},candidate.id)<(%s,%s::uuid)'
        statement = sql.RETURN_ORDERS_SQL
    else:
        args = [customer, *scope_args]
        name = _text(params.get('q'), 'El nombre del cliente', NAME_LIMIT)
        if name:
            filters += sql.FINAL_CUSTOMER_NAME_FILTER
            args.append(name)
        if cursor:
            filters += ' AND (lower(candidate.name),candidate.id)>(%s,%s::uuid)'
        statement = sql.FINAL_CUSTOMERS_SQL

    rows = pg.query(statement.format(scope=scope, filters=filters), [*args, *(cursor or []), DISCOVERY_PAGE_SIZE + 1])
    page = rows[:DISCOVERY_PAGE_SIZE]
    next_cursor = None
    if len(rows) > DISCOVERY_PAGE_SIZE:
        last = page[-1]
        if orders:
            next_cursor = json.dumps([(last['order_date'] or date.min).isoformat(), str(last['order_id'])])
        else:
            next_cursor = json.dumps([last['sort_name'], str(last['id'])])
    if orders:
        page = [{**row, 'order_date': row['order_date'].isoformat() if row['order_date'] else None} for row in page]
    else:
        page = [{'id': row['id'], 'name': row['name']} for row in page]
    return _ok({'items': page, 'next_cursor': next_cursor})


def _planning_snapshot(origin: dict, source_items: list[dict], totals: dict) -> dict:
    """Capacidad por línea/presentación de eFlow, congelada junto al origen autorizado.

    weight/volume son totales de la línea original, no magnitudes unitarias. Se
    prorratea únicamente dentro de esa misma línea y se redondea hacia arriba a
    la precisión de origen (kg: 2 decimales; m³: 4). Un dato faltante o inválido
    sigue siendo desconocido; nunca se convierte en capacidad cero disponible.
    """
    def positive(value):
        try:
            number = Decimal(str(value))
            return number if number.is_finite() and number > 0 else None
        except InvalidOperation:
            return None

    sources = {str(row['id']): row for row in source_items}
    items, missing = [], []
    for identifier, requested in totals.items():
        row = sources.get(identifier, {})
        quantity = row.get('quantity')
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            quantity = None
        entry = {'order_item_id': identifier, 'product_code': row.get('product_code'),
                 'presentation': row.get('presentation'), 'source_quantity': quantity,
                 'requested_quantity': requested}
        for field, source, precision in (('weight_kg', 'weight', '0.01'), ('volume_m3', 'volume', '0.0001')):
            value = positive(row.get(source))
            entry['source_' + field] = str(value) if value is not None else None
            try:
                computed = ((value * requested / quantity).quantize(Decimal(precision), rounding=ROUND_UP)
                            if value is not None and quantity is not None else None)
            except InvalidOperation:
                computed = None
            entry[field] = str(computed) if computed is not None else None
        absent = [field for field in ('presentation', 'source_quantity', 'weight_kg', 'volume_m3')
                  if entry[field] is None or entry[field] == '']
        if absent:
            missing.append({'order_item_id': identifier, 'fields': absent})
        items.append(entry)
    result = {'assignment_policy': 'whole_request', 'return_warehouse_id': origin.get('warehouse_id'),
              'capacity_source': 'order_items', 'capacity_complete': bool(items) and not missing,
              'items': items, 'missing_data': missing}
    for field in ('weight_kg', 'volume_m3'):
        result[field] = (str(sum((Decimal(entry[field]) for entry in items), Decimal(0)))
                         if items and all(entry[field] is not None for entry in items) else None)
    return result


def create_request(event: dict) -> dict:
    body = _body(event)
    caller, org, customer = access.creator(event, body.get('customer_id'))
    items = parse_items(body)
    order_id = _uuid_param(body.get('order_id'), 'order_id')
    point_id = _uuid_param(body.get('delivery_point_id'), 'delivery_point_id')
    for item in items:
        for key in item['keys']:
            require_file_key(org, customer, caller.app_user_id, key)
    token = body.get('idempotency_key')
    if token is not None and (not isinstance(token, str) or not _UUID.fullmatch(token)):
        raise HttpError(400, 'idempotency_key debe ser un UUID en minusculas.')
    stable_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f'return-request:{org}:{caller.app_user_id}:{token}')) if token else None
    # Reintentos ya confirmados no dependen de que S3 siga disponible.
    if stable_id:
        previous = pg.query(sql.IDEMPOTENT_SQL, [stable_id, org, customer, caller.app_user_id])
        if previous:
            _require_same_payload(pg.query, previous[0], items, order_id, point_id)
            return _created(previous[0], 200)
    stored = {item['line']: [_uploaded(key) for key in item['keys']] for item in items}
    with pg.transaction() as run:
        run(sql.CREATE_LOCK_SQL, [f'return-requests:{org}'])
        if stable_id:
            previous = run(sql.IDEMPOTENT_SQL, [stable_id, org, customer, caller.app_user_id])
            if previous:
                _require_same_payload(run, previous[0], items, order_id, point_id)
                return _created(previous[0], 200)
        if not run(sql.ORDER_LOCK_SQL, [order_id, org, customer]):
            raise HttpError(404, 'Pedido no encontrado dentro de la empresa autorizada.')
        origins = _origins(run,caller,org,customer,order_id,point_id)
        if not origins:
            raise HttpError(422, 'El pedido no tiene un punto operativo completo y autorizado.')
        # El ingest puede actualizar magnitudes: fijar las líneas antes de leer saldo y snapshot.
        source_items = run(sql.PLANNING_ITEMS_SQL, [order_id])
        balance = {str(row['id']): row for row in run(sql.BALANCE_SQL, [org, order_id])}
        totals = {}
        for item in items:
            row = balance.get(item['order_item_id'])
            if not row or item['code'] != row['product_code']:
                raise HttpError(422, 'El artículo debe corresponder a una línea del pedido.')
            totals[item['order_item_id']] = totals.get(item['order_item_id'], 0) + item['quantity']
        if any(total > balance[key]['remaining'] for key, total in totals.items()):
            raise HttpError(409, 'La cantidad acumulada supera el saldo del pedido.', 'RETURN_BALANCE_EXCEEDED')
        created = []
        for _ in range(NUMBER_ATTEMPTS):
            params = [org, customer, caller.app_user_id, _next_number(run, org)]
            created = run(sql.INSERT_IDEMPOTENT_SQL, [stable_id, *params, caller.app_user_id]) if stable_id else run(sql.INSERT_REQUEST_SQL, [*params, caller.app_user_id])
            if created:
                break
        if not created:
            raise HttpError(409, "No se pudo generar el número de la solicitud; inténtalo de nuevo.")
        request_id = created[0]["id"]
        origin = {**origins[0], 'planning': _planning_snapshot(origins[0], source_items, totals)}
        run(sql.INSERT_ORIGIN_SQL, [request_id, order_id, point_id, json.dumps(origin, default=str)])
        for item in items:
            row = run(sql.INSERT_ITEM_SQL, [request_id, item["line"], item["code"], item["name"], item["quantity"],
                                            item["reason"], item["description"]])
            run(sql.LINK_ITEM_SQL, [item['order_item_id'], row[0]['id']])
            for key, (kind, mime, size) in zip(item["keys"], stored[item["line"]]):
                run(sql.INSERT_FILE_SQL, [row[0]["id"], key, kind, mime, size])  # unique(s3_key): reuso -> 409
        audit.record(event, "create", module_key=MODULE, entity_table="tbl_return_requests", entity_id=str(request_id),
                     metadata={"request_number": created[0]["request_number"], "items": len(items), "approval_mode": "automatic"})
    return _created(created[0], 201)


def _created(row, status):
    return _ok({**{key: str(row[key]) for key in ('id', 'request_number', 'status')},
                'approval_mode': row.get('approval_mode', 'legacy')}, status)


def _require_same_payload(run, request, incoming, order_id, point_id):
    origins = run(sql.ORIGIN_SQL, [request['id']])
    if not origins or str(origins[0]['order_id']) != order_id or str(origins[0]['delivery_point_id']) != point_id:
        raise HttpError(409, 'La clave idempotente ya se uso con otro origen.')
    files = run(sql.FILES_SQL, [request['id']])
    saved = [{"line": row['line_number'], 'code': row['product_code'], 'name': row['product_name'],
              'order_item_id': str(row['order_item_id']),
              'quantity': row['quantity'], 'reason': row['reason_code'], 'description': row['description'],
              'keys': sorted(f['s3_key'] for f in files if f['item_id'] == row['id'])}
             for row in run(sql.ITEMS_SQL, [request['id']])]
    normalized = [{**item, 'keys': sorted(item['keys'])} for item in incoming]
    if saved != normalized:
        raise HttpError(409, 'La clave idempotente ya se uso con otro contenido.')


def list_mine(event: dict) -> dict:
    caller, org, customer = _caller(event, "view")
    return _ok(tracking.attach(pg.query,pg.query(sql.MINE_SQL, [org, customer, caller.app_user_id])))


def get_assignment(event):
    """Solo la empresa asignada al propio usuario; sin catalogo ni selector."""
    params = query_params(event)
    discovery = params.get('buscar')
    if discovery in ('clientes', 'pedidos', 'puntos'):
        return _discover(event, params, discovery)
    if params.get('origenes') == '1':
        caller, org, customer = access.creator(event, params.get('customer_id'))
        if params.get('order_id'):
            order_id = _uuid_param(params['order_id'], 'order_id')
            if not pg.query(sql.ORDER_LOCK_SQL.replace(' FOR UPDATE', ''), [order_id, org, customer]):
                raise HttpError(404, 'Pedido no encontrado.')
            if not _origins(pg.query,caller,org,customer,order_id):
                raise HttpError(404, 'Pedido sin origen operativo autorizado.')
            return _ok(pg.query(sql.BALANCE_SQL, [org, order_id]))
        return _ok(_origins(pg.query,caller,org,customer))
    if params.get('empresas') == '1':
        country = _uuid_param(params['pais'], 'pais') if params.get('pais') else None
        _, _, rows = access.creation_companies(event, country=country)
        return _ok(rows)
    _, row = access.client_context(event, None)
    return _ok({'id': str(row['customer_id']), 'name': row['customer_name']})


def _uuid_param(value, label):
    if not isinstance(value, str) or not _UUID.fullmatch(value.lower()):
        raise HttpError(400, f'{label} debe ser un UUID valido.')
    return value.lower()


def _request(event, run, scope, *, lock=False):
    request_id = _uuid_param(path_param(event, 'requestId'), 'requestId')
    statement, params = scope
    rows = run(sql.DETAIL_SQL.format(source=sql.REQUEST_FROM_SQL, access=statement,
                                    lock='FOR UPDATE OF r' if lock else ''), [request_id, *params])
    if not rows:
        raise HttpError(404, 'Solicitud no encontrada.')
    return rows[0]


def get_request(event):
    request = _request(event, pg.query, access.read_filter(event))
    tracking.attach(pg.query,[request])
    items = pg.query(sql.ITEMS_SQL, [request['id']])
    files = pg.query(sql.FILES_SQL, [request['id']])
    return _ok({'request': request, 'items': [{**item, 'files': [
        {k: v for k,v in f.items() if k not in ('s3_key', 'item_id')} for f in files if f['item_id'] == item['id']
    ]} for item in items]})


def _page_number(raw, label, minimum, maximum):
    if not isinstance(raw, str) or not re.fullmatch(r'[0-9]{1,9}', raw) or not minimum <= int(raw) <= maximum:
        raise HttpError(400, f'{label} debe ser un entero entre {minimum} y {maximum}.')
    return int(raw)


def list_inbox(event):
    caller, org = access.operator(event, 'view')
    scope, values = access.request_operator_filter(caller, org)
    params = query_params(event)
    scope_values = list(values)
    country_filters, country_values = '', []
    if params.get('pais'):
        country_filters = f' AND {sql.OPERATIONAL_COUNTRY} = %s::uuid'
        country_values = [_uuid_param(params['pais'], 'pais')]
    limit = _page_number(params.get('limit', '25'), 'limit', 1, 100)
    offset = _page_number(params.get('offset', '0'), 'offset', 0, 1_000_000)
    filters = ''
    if params.get('estado'):
        if params['estado'] not in ('pendiente_asignacion', 'aprobada', 'rechazada'):
            raise HttpError(400, 'Estado de solicitud invalido.')
        filters += ' AND r.status = %s'
        values.append(params['estado'])
    if params.get('empresa'):
        filters += ' AND r.customer_id = %s'
        values.append(_uuid_param(params['empresa'], 'empresa'))
    filters += country_filters
    values.extend(country_values)
    rows = pg.query(sql.INBOX_SQL.format(source=sql.REQUEST_FROM_SQL, access=scope, filters=filters),
                    [*values, limit + 1, offset])
    companies = pg.query(sql.INBOX_COMPANIES_SQL.format(source=sql.REQUEST_FROM_SQL, access=scope,
                          filters=country_filters), [*scope_values, *country_values])
    return _ok({'items': tracking.attach(pg.query,rows[:limit]), 'companies': companies, 'limit': limit, 'offset': offset, 'has_more': len(rows) > limit})


def _decide(event, target):
    caller, org = access.operator(event, 'edit')
    reason = _text(_body(event).get('reason'), 'El motivo de rechazo', 500, required=True) if target == 'rechazada' else None
    with pg.transaction() as run:
        request = _request(event, run, access.request_operator_filter(caller, org), lock=True)
        if request['status'] == target and request['rejection_reason'] == reason:
            return _ok(request)
        if request['status'] != 'pendiente_asignacion':
            raise HttpError(409, 'La solicitud ya tiene otra decision comercial.')
        updated = run(sql.DECIDE_SQL, [target, caller.app_user_id, reason, request['id'], org])
        if not updated:
            raise HttpError(409, 'La solicitud cambio de estado; recarga e intentalo de nuevo.')
        audit.record(event, 'update', module_key=access.OPERATOR_MODULE, entity_table='tbl_return_requests',
                     entity_id=str(request['id']), metadata={'action': target, 'reason': reason})
    return _ok(updated[0])


def approve_request(event):
    return _decide(event, 'aprobada')


def reject_request(event):
    return _decide(event, 'rechazada')


def file_url(event):
    request = _request(event, pg.query, access.read_filter(event))
    file_id = _uuid_param(path_param(event, 'fileId'), 'fileId')
    files = pg.query(sql.FILES_SQL, [request['id']])
    file = next((f for f in files if str(f['id']) == file_id), None)
    if file is None:
        raise HttpError(404, 'Archivo no encontrado.')
    # Acepta archivos historicos por su relacion persistida, sin aceptar una llave enviada por URL.
    prefix = f"{_ROOT}/{request['organization_id']}/{request['customer_id']}/"
    key = file['s3_key']
    if not key.startswith(prefix) or '..' in key.split('/'):
        raise HttpError(404, 'Archivo no encontrado.')
    bucket = _bucket()
    url = _client().generate_presigned_url('get_object', Params={'Bucket': bucket, 'Key': key}, ExpiresIn=URL_TTL_SECONDS)
    return _ok({'url': url, 'kind': file['kind'], 'mime_type': file['mime_type'], 'expires_in': URL_TTL_SECONDS})
