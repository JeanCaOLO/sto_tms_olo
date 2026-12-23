"""Monitoreo de viajes en vivo (/api/v1/tracking/*). Solo observa lo que pasa en ruta: planear, asignar y
cancelar viajes es de Planificación.

Lectura (web): lista de viajes con progreso, alertas y última posición (`include=summary` agrega los KPIs),
detalle con paradas y evidencias de entrega, y los viajes planificados
listos para iniciar.
Escritura (app del chofer; iniciar solo en pruebas): iniciar viaje desde Planificación, ingesta de posiciones
por lotes, transición de parada y evidencias de entrega (factura firmada y firma; subida directa a S3). Tracking
NO termina viajes: los termina Planificación (completar/cancelar en plan_trips) y Tracking solo lee ese estado.
No hay endpoint de completar ni de revisar.

Permisos: módulo `tracking` (view para leer; create para iniciar e ingestar; edit para transicionar paradas y
evidencias) + país de la tienda de origen de la ruta.

App del chofer (rol `Chofer`): solo opera los viajes donde `routes.driver_id` es el conductor enlazado a su
usuario (`drivers.app_user_id`). Ve `mi-viaje` y el detalle de SUS viajes y escribe posiciones,
paradas, evidencias y consentimiento; lo demás (lista general, KPIs, iniciar) es del
administrador y le responde 403. Un viaje ajeno responde 404 (no revela que existe).
"""

import base64
import gzip
import logging
import os
import re
import time
from datetime import datetime, timedelta, timezone

from tms_common import permissions, pg
from tms_common.errors import HttpError
from tms_common.event import json_body, path_param, query_params
from tms_common.handler import tms_handler
from tms_common.responses import json_response

import tracking_logic as logic
import tracking_sql as sql

log = logging.getLogger(__name__)
MODULE = "tracking"
DEFAULT_LIMIT, MAX_LIMIT = 30, 100
UNIQUE_VIOLATION = "23505"   # SQLSTATE de unicidad (lo traduce tms_common.pg a HttpError 409 con code)
GZIP_MIN_BYTES = 1024        # por debajo, comprimir no compensa el base64

_s3 = None
SUMMARY_TTL_SECONDS = 5  # KPIs: todas las pantallas del mismo alcance comparten el cálculo durante unos segundos
_SUMMARY_CACHE: dict[tuple, tuple[datetime, dict]] = {}
_URL_CACHE: dict[tuple[str, str], tuple[str, float]] = {}  # (bucket, storage_key) -> (url firmada, vence en epoch s)


def s3():
    global _s3
    if _s3 is None:
        import boto3  # perezoso: las rutas sin S3 (y el servidor local) no lo necesitan
        from botocore.config import Config
        region = os.environ.get("AWS_REGION", "us-east-2")
        _s3 = boto3.client("s3", region_name=region, endpoint_url=f"https://s3.{region}.amazonaws.com",
                           config=Config(signature_version="s3v4", s3={"addressing_style": "virtual"}))
    return _s3


def bucket() -> str:
    return os.environ["TRACKING_BUCKET"]


def evidence_bucket(stored: str | None) -> str:
    """Bucket de lectura de una evidencia. NULL = este stack (las viejas y las que sube la web); la app del chofer
    (backend/mobile) sube a su bucket propio y lo anota en la fila (sql/54). Solo se firma en buckets conocidos."""
    if stored and stored == os.environ.get("MOBILE_EVIDENCE_BUCKET"):
        return stored
    return bucket()


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _evidence_url(ev: dict) -> str | None:
    """La URL de una evidencia es accesoria: si S3 o el bucket fallan, el detalle (paradas) debe seguir cargando."""
    try:
        return _signed_get(ev["storage_key"], evidence_bucket(ev.get("storage_bucket")))
    except Exception:  # noqa: BLE001 - KeyError (sin bucket), botocore, red
        log.warning("No se pudo firmar la evidencia %s", ev.get("storage_key"), exc_info=True)
        return None


def _signed_get(key: str, bucket_name: str | None = None) -> str:
    """URL firmada de lectura. Estable: se reusa desde la caché del Lambda mientras le queden más de
    SIGNED_GET_RENEW_SECONDS; si no, se vuelve a firmar."""
    nowts = time.time()
    bucket_name = bucket_name or bucket()
    cached = _URL_CACHE.get((bucket_name, key))
    if cached and cached[1] - nowts > logic.SIGNED_GET_RENEW_SECONDS:
        return cached[0]
    url = s3().generate_presigned_url("get_object", Params={"Bucket": bucket_name, "Key": key},
                                      ExpiresIn=logic.SIGNED_GET_TTL_SECONDS)
    if len(_URL_CACHE) >= 5000:  # tope de memoria: primero se van las vencidas
        for stale in [k for k, (_, expires) in _URL_CACHE.items() if expires <= nowts]:
            del _URL_CACHE[stale]
        if len(_URL_CACHE) >= 5000:
            _URL_CACHE.clear()
    _URL_CACHE[(bucket_name, key)] = (url, nowts + logic.SIGNED_GET_TTL_SECONDS)
    return url


_SAFE_TEXT = re.compile(r"^[\w .\-]+$")  # \w ya cubre letras acentuadas (unicode)
_PAIS = re.compile(r"^[A-Z]{2,3}$")


def _literal(value) -> str | None:
    """Literal SQL de un valor inofensivo (uuid, entero, palabra simple) o None si requiere parámetro."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return str(value)
    if isinstance(value, str) and (logic.is_uuid(value) or _SAFE_TEXT.match(value)):
        return f"'{value}'"
    return None


def _rq(query: str, params=()) -> list[dict]:
    """Lectura con un solo viaje de red: pg8000 usa 3 round-trips por consulta con parámetros y 1 sin
    ellos. Solo se inlinan uuids, enteros y palabras simples (ya validados); lo demás va como parámetro."""
    values = list(params)
    literals = []
    for value in values:
        if isinstance(value, (list, tuple)):
            items = [_literal(v) for v in value]
            literals.append(f"ARRAY[{', '.join(items)}]" if items and None not in items else None)
        else:
            literals.append(_literal(value))
    if None in literals or query.count("%s") != len(literals):
        return pg.query(query, values)
    parts = query.split("%s")
    return pg.query("".join(a + b for a, b in zip(parts, literals + [""])), [])


def _ok(data: object, status: int = 200) -> dict:
    return json_response(status, {"data": data, "error": None})


def _caller(event: dict, action: str, *, driver_ok: bool = False, client_ok: bool = False,
            carrier_ok: bool = False):
    caller = permissions.for_event(event)
    caller.require(MODULE, action)
    if caller.carrier_id is not None or (caller.role_name or "").strip().lower() == "transportista":
        if not carrier_ok or action != "view" or caller.carrier_id is None:
            raise HttpError(403, "Tu usuario transportista solo puede consultar los viajes de su empresa.")
    if caller.role_name == logic.DRIVER_ROLE and not driver_ok:
        raise HttpError(403, "Esta acción es del administrador.")
    # El rol Cliente solo ve SU entrega (`mis-entregas`): la lista y el detalle general muestran todos los viajes.
    if caller.role_name == logic.CLIENT_ROLE and not client_ok:
        raise HttpError(403, "Esta vista es solo de tu entrega.")
    rows = _rq(sql.ORG_SQL, [caller.app_user_id])
    if not rows or rows[0]["organization_id"] is None:
        raise HttpError(403, "Tu usuario no pertenece a una organización.")
    return caller, str(rows[0]["organization_id"])


def _my_driver(caller) -> str | None:
    """Conductor enlazado al usuario (drivers.app_user_id); None si no hay."""
    rows = pg.query(sql.DRIVER_BY_USER_SQL, [caller.app_user_id])
    return str(rows[0]["id"]) if rows else None


def _own_or_404(caller, driver_id, what: str) -> None:
    """El rol Chofer solo accede a lo que es de su conductor; el resto (administrador) no se restringe."""
    if caller.role_name != logic.DRIVER_ROLE:
        return
    mine = _my_driver(caller)
    if mine is None:
        raise HttpError(403, "Tu usuario no está enlazado a un conductor.")
    if driver_id is None or str(driver_id) != mine:
        raise HttpError(404, f"{what} no encontrado")


def _check_country(caller, country_id) -> None:
    allowed = caller.country_filter
    if allowed is not None and country_id is not None and str(country_id) not in allowed:
        raise HttpError(403, "Tu rol no tiene acceso a ese país.")


def _iso(value) -> str | None:
    if value is None:
        return None
    return (value if value.tzinfo else value.replace(tzinfo=timezone.utc)).isoformat()


def _float(value) -> float | None:
    return None if value is None else float(value)


def _coords(lat, lng) -> tuple[float, float] | None:
    return None if lat is None or lng is None else (float(lat), float(lng))


def _rej(pos: dict, reason: str) -> dict:
    return {"client_id": pos["client_id"], "reason": reason}


# --- vista de viajes ----------------------------------------------------------------------------------

def _live(state: str, position, guides: list[dict], now: datetime, last_at=None) -> dict:
    """ETA y retraso de las paradas pendientes: la MISMA regla para la lista y el detalle. Solo viajes en
    tránsito. Sin posición, o con la señal caducada (`offline`: la posición ya no dice dónde está el camión),
    no hay ETA: los retrasos quedan en None; el aviso es `no_signal`, no un retraso de días."""
    if state != "active":
        return {"by_stop": {}, "next_stop_id": None, "delay_min": None}
    if position is not None and logic.signal(last_at, now) == "offline":
        position = None
    result = logic.stop_metrics(position, logic.stop_inputs(guides), now)
    if position is None:
        for metrics in result["by_stop"].values():
            metrics["eta_at"] = metrics["delay_min"] = None
        result["delay_min"] = None
    return result


def _stopped(route_ids: list[str], now: datetime) -> dict[str, int]:
    """Minutos detenidos por ruta: UNA consulta de posiciones recientes para todas las rutas (tope de ventana)."""
    if not route_ids:
        return {}
    query = sql.STOPPED_SINCE_SQL.format(window=logic.STOPPED_WINDOW_MIN, radius=logic.STOPPED_RADIUS_M)
    return logic.stopped_from_since(_rq(query, [route_ids]), now)


def _origin(row: dict) -> tuple[float, float] | None:
    """Sede del viaje (ver logic.origin_coords: sedes fijas de prueba)."""
    return logic.origin_coords(row.get("country"), row.get("customer_code"), row["origin_lat"], row["origin_lng"])


def _batch(rows: list[dict], now: datetime) -> dict:
    """Progreso, paradas y minutos detenidos de una página de viajes: una consulta por dato, nunca por viaje."""
    ids = [str(r["id"]) for r in rows]
    active = [str(r["id"]) for r in rows if logic.route_state(r["status"]) == "active"]
    counts = {str(c["route_id"]): c for c in _rq(sql.PROGRESS_SQL, [ids])} if ids else {}
    guides: dict[str, list] = {}
    for guide in (_rq(sql.STOPS_BATCH_SQL, [active]) if active else []):
        guides.setdefault(str(guide["route_id"]), []).append(guide)
    return {"counts": counts, "guides": guides, "stopped": _stopped(active, now)}


def _list_item(row: dict, batch: dict, now: datetime) -> dict:
    rid = str(row["id"])
    state = logic.route_state(row["status"])
    live = _live(state, _coords(row["last_lat"], row["last_lng"]), batch["guides"].get(rid, []), now,
                 row["last_position_at"])
    return _viaje(row, batch["counts"].get(rid), live, batch["stopped"].get(rid, 0), now)


def _viaje(row: dict, counts: dict | None, live: dict, stopped: int, now: datetime) -> dict:
    """Vista de un viaje (contrato v2). `live` viene de `_live`; `stopped` son minutos detenido."""
    state = logic.route_state(row["status"])
    presence_status, presence_seen = row.get("presence_status"), row.get("presence_seen_at")
    active = state == "active"
    position_sig = logic.signal(row["last_position_at"], now) if active else "none"
    sig = logic.signal(row["last_position_at"], now, presence_status, presence_seen) if active else "none"
    counts = counts or {"total": 0, "delivered": 0, "failed": 0}
    done = int(counts["delivered"]) + int(counts["failed"])
    total = int(counts["total"])
    position = _coords(row["last_lat"], row["last_lng"])
    phase = None
    if state == "active":
        departed = (row["departed_at"] is not None or done > 0
                    or logic.is_departed(position, _origin(row)))
        phase = "en_ruta" if departed else "por_salir"
    delay = live["delay_min"]
    late_days = logic.days_late(row["due_date"], now, row["timezone"]) if state == "active" else 0
    return {
        "id": str(row["id"]),
        "route_number": row["route_number"],
        "state": state,
        "phase": phase,
        "signal": sig,
        "color": logic.map_color(state, sig),
        "driver_name": row["driver_name"],
        "plate": row["plate"],
        "zone_name": row["zone_name"],
        "country": row["country"],
        "timezone": row["timezone"],
        "started_at": _iso(row["actual_start_time"]),
        "ended_at": _iso(row["actual_end_time"]),
        "planned_end_at": _iso(row["planned_end_time"]),
        "route_date": row["route_date"].isoformat() if row["route_date"] else None,
        "due_date": row["due_date"].isoformat() if row["due_date"] else None,
        "assigned_at": _iso(row["assigned_at"]),
        "days_late": late_days,
        "position": None if position is None else {
            "lat": position[0], "lng": position[1],
            "speed_mps": _float(row["speed_mps"]), "recorded_at": _iso(row["last_position_at"]),
        },
        "progress": {"total": total, "done": done, "delivered": int(counts["delivered"]),
                     "failed": int(counts["failed"]), "percent": round(done * 100 / total) if total else 0},
        "delay_min": delay,
        # Presencia del chofer en la app (login / latido / logout); None si nunca abrió la app.
        "presence": None if presence_status is None else {"status": presence_status,
                                                            "last_seen_at": _iso(presence_seen)},
        "alerts": logic.alerts(state, sig, int(counts["failed"]), late_days, stopped, position_sig),
    }


def _scope(caller, org_id: str, query: dict, *, only_active: bool) -> tuple[list[str], list]:
    """Alcance de lista y KPI por organización, empresa, estado y país."""
    where, params = ["r.organization_id = %s"], [org_id]
    if caller.carrier_id is not None:
        where.append("r.carrier_id = %s")
        params.append(caller.carrier_id)
    if only_active:
        # Activo = en tránsito en Tracking Y no terminado en Planificación (que es quien cierra el viaje).
        where.append(f"lower(r.status) = ANY(%s) AND {sql.OPEN_IN_PLAN}")
        params.append(logic.ACTIVE_STATUS_SQL_VALUES)
    raw = (query.get("pais") or "").strip().upper()
    if raw:
        if not _PAIS.match(raw):
            raise HttpError(400, "pais inválido")
        where.append("co.code = %s")
        params.append(raw)
    allowed = caller.country_filter
    if allowed is not None:
        where.append("s.country_id = ANY(%s::uuid[])")
        params.append(list(allowed))
    return where, params


def _summary(caller, org_id: str, query: dict, now: datetime) -> dict:
    """KPIs de TODOS los viajes activos del alcance (no solo la página), con caché de SUMMARY_TTL_SECONDS por
    (organización, país pedido, países del rol): N pantallas abiertas cuestan un cálculo, no N."""
    allowed = caller.country_filter
    key = (org_id, caller.carrier_id, (query.get("pais") or "").strip().upper(),
           None if allowed is None else tuple(sorted(allowed)))
    hit = _SUMMARY_CACHE.get(key)
    if hit and timedelta(0) <= now - hit[0] < timedelta(seconds=SUMMARY_TTL_SECONDS):
        return dict(hit[1])
    data = _compute_summary(caller, org_id, query, now)
    if len(_SUMMARY_CACHE) >= 200:
        _SUMMARY_CACHE.clear()
    _SUMMARY_CACHE[key] = (now, data)
    return dict(data)


def _compute_summary(caller, org_id: str, query: dict, now: datetime) -> dict:
    where, params = _scope(caller, org_id, query, only_active=True)
    rows = _rq(f"SELECT {sql.VIAJE_COLUMNS} {sql.VIAJE_JOINS} WHERE {' AND '.join(where)} ORDER BY sort_at DESC",
               params)
    batch = _batch(rows, now)
    return _kpis([_list_item(row, batch, now) for row in rows], caller, org_id, query, now)


def _kpis(viajes: list[dict], caller, org_id: str, query: dict, now: datetime) -> dict:
    """KPIs a partir de TODOS los viajes activos del alcance ya armados (la lista los reusa si caben en la página)."""
    late = sum(any(a["code"] == logic.ALERT_LATE for a in v["alerts"]) for v in viajes)
    no_signal = sum(any(a["code"] == logic.ALERT_NO_SIGNAL for a in v["alerts"]) for v in viajes)
    deliveries_total = sum(v["progress"]["total"] for v in viajes)
    deliveries_done = sum(v["progress"]["done"] for v in viajes)
    # Completados hoy en el día local del país (timezone de countries).
    where, params = _scope(caller, org_id, query, only_active=False)
    # Acotado a viajes creados en los últimos 30 días: sin esto la consulta escanea todo el histórico de la org.
    where += ["r.created_at >= %s", f"lower({sql.STATUS_EXPR}) = ANY(%s)", f"{sql.END_EXPR} IS NOT NULL",
              f"({sql.END_EXPR} AT TIME ZONE coalesce(co.timezone, 'UTC'))::date"
              " = (%s::timestamptz AT TIME ZONE coalesce(co.timezone, 'UTC'))::date"]
    params += [now - timedelta(days=30), logic.COMPLETED_STATUS_SQL_VALUES, now]
    today = _rq(sql.COMPLETED_TODAY_SQL.format(where=" AND ".join(where)), params)
    return {
        "active": len(viajes),
        "on_time": len(viajes) - late,
        "late": late,
        "no_signal": no_signal,
        "completed_today": int(today[0]["n"]) if today else 0,
        "deliveries_total": deliveries_total,          # paradas de los viajes en curso (se mueve con cada entrega)
        "deliveries_done": deliveries_done,
        "deliveries_remaining": deliveries_total - deliveries_done,
    }


def _route_access(caller, org_id: str, route_id: str) -> dict:
    rows = _rq(sql.ROUTE_ROW_SQL, [route_id])
    if not rows or str(rows[0]["organization_id"]) != org_id:
        raise HttpError(404, "Viaje no encontrado")
    if caller.carrier_id is not None and str(rows[0]["carrier_id"]) != caller.carrier_id:
        raise HttpError(404, "Viaje no encontrado")
    _check_country(caller, rows[0]["country_id"])
    _own_or_404(caller, rows[0]["driver_id"], "Viaje")
    return rows[0]


def _event(run, org_id, route_id, guide_id, event_type, event_status, notes, user_id, lat=None, lng=None, when=None,
           distance_m=None):
    run(sql.INSERT_EVENT_SQL, [org_id, route_id, guide_id, event_type, event_status, when or _now(),
                               lat, lng, notes, user_id, distance_m])


# --- lectura -------------------------------------------------------------------------------------

def list_viajes(event: dict) -> dict:
    caller, org_id = _caller(event, "view", carrier_ok=True)
    query = query_params(event)
    try:
        limit = max(1, min(int(query.get("limit") or DEFAULT_LIMIT), MAX_LIMIT))
    except ValueError:
        raise HttpError(400, "limit inválido") from None
    only_active = str(query.get("activos", "")).lower() in ("1", "true", "si", "sí")
    where, params = _scope(caller, org_id, query, only_active=only_active)
    search = (query.get("q") or "").strip()
    if search:
        where.append("(r.route_number ILIKE %s OR d.full_name ILIKE %s OR v.plate ILIKE %s)")
        params += [f"%{search}%"] * 3
    cursor = query.get("cursor")
    if cursor:
        sort_at, _, last_id = cursor.partition("|")
        try:
            logic.parse_time(sort_at, "cursor")
        except ValueError:
            raise HttpError(400, "cursor inválido") from None
        if not logic.is_uuid(last_id):
            raise HttpError(400, "cursor inválido")
        where.append("(COALESCE(r.actual_start_time, r.created_at), r.id) < (%s::timestamptz, %s::uuid)")
        params += [sort_at, last_id]
    rows = _rq(
        f"SELECT {sql.VIAJE_COLUMNS} {sql.VIAJE_JOINS} WHERE {' AND '.join(where)} "
        "ORDER BY sort_at DESC, r.id DESC LIMIT %s", params + [limit + 1])
    page, has_more = rows[:limit], len(rows) > limit
    now = _now()
    batch = _batch(page, now)
    items = [_list_item(row, batch, now) for row in page]
    data = {"items": items,
            "next_cursor": f"{_iso(page[-1]['sort_at'])}|{page[-1]['id']}" if has_more else None}
    # El resumen solo viaja en la primera página (sin cursor).
    if not cursor and "summary" in (query.get("include") or "").split(","):
        if only_active and not search and not has_more:
            # La página ya ES el conjunto de viajes activos del alcance: se evita repetir lista y lote (~5 consultas).
            data["summary"] = _kpis(items, caller, org_id, query, now)
        else:
            data["summary"] = _summary(caller, org_id, query, now)
    return _ok(data)


def get_viaje(event: dict) -> dict:
    caller, org_id = _caller(event, "view", driver_ok=True, carrier_ok=True)
    route_id = path_param(event, "id")
    if not logic.is_uuid(route_id):
        raise HttpError(404, "Viaje no encontrado")
    _route_access(caller, org_id, route_id)
    return _ok(_detail(route_id, driver=caller.role_name == logic.DRIVER_ROLE))


def _stop_view(g: dict, live: dict, evidences: dict, driver: bool) -> dict:
    sid = str(g["id"])
    metrics = live["by_stop"].get(sid)
    delay = None
    if g["actual_arrival_time"] is not None and g["planned_arrival_time"] is not None:
        gap = logic._aware(g["actual_arrival_time"]) - logic._aware(g["planned_arrival_time"])
        delay = round(gap.total_seconds() / 60)
    stop = {
        "id": sid, "guide_number": g["guide_number"], "sequence": g["sequence_number"],
        "state": logic.guide_state(g["delivery_status"], g["status"]),
        "type": g.get("stop_type") if g.get("stop_type") in ("delivery", "collection") else "delivery",
        **({'collection':g['collection']} if g.get('collection') else {}),
        "order_number": g["order_number"], "invoice_number": g["invoice_number"],
        "customer_name": g["customer_name"], "company_name": g.get("company_name"),
        "address": g["delivery_address"], "city": g["delivery_city"],
        "lat": _float(g["latitude"]), "lng": _float(g["longitude"]),
        "arrived_at": _iso(g["actual_arrival_time"]), "recipient_name": g["recipient_name"],
        # Tiempo en el sitio detectado por GPS (radio de 150 m); null mientras no haya llegado o si no hay GPS.
        "site_arrived_at": _iso(g.get("site_arrived_at")), "site_departed_at": _iso(g.get("site_departed_at")),
        "dwell_seconds": g.get("dwell_seconds"),
        "evidences": evidences.get(sid, []),
        "planned_arrival_at": _iso(g["planned_arrival_time"]),
        "distance_m": metrics["distance_m"] if metrics else None,
        "eta_at": _iso(metrics["eta_at"]) if metrics else None,
        "delay_min": metrics["delay_min"] if metrics else delay,
    }
    if driver:  # la app del chofer necesita contacto y carga para entregar; la web no
        stop.update({"customer_phone": g["customer_phone"], "items": g["total_items"],
                     "weight": _float(g["total_weight"])})
    return stop


def _detail(route_id: str, *, driver: bool = False) -> dict:
    """Detalle de un viaje: paradas con evidencias (solo factura firmada y firma). La app del chofer no
    recibe URLs firmadas de evidencias (no las usa)."""
    now = _now()
    row = _rq(sql.ROUTE_ONE_SQL, [route_id])[0]
    guides = _rq(sql.GUIDES_SQL, [route_id])
    counts = {"total": len(guides),
              "delivered": sum(logic.guide_state(g["delivery_status"], g["status"]) == logic.GUIDE_DELIVERED for g in guides),
              "failed": sum(logic.guide_state(g["delivery_status"], g["status"]) == logic.GUIDE_FAILED for g in guides)}
    evidences: dict[str, list] = {}
    for ev in _rq(sql.EVIDENCES_SQL, [route_id]):
        evidences.setdefault(str(ev["dispatch_guide_id"]), []).append({
            "id": str(ev["id"]), "kind": ev["kind"], "mime_type": ev["mime_type"],
            "captured_at": _iso(ev["captured_at"]), "order_number": ev.get("order_number"),
            "url": None if driver else _evidence_url(ev)})
    state = logic.route_state(row["status"])
    position = _coords(row["last_lat"], row["last_lng"])
    origin = _origin(row)
    live = _live(state, position, guides, now, row["last_position_at"])
    stopped = _stopped([route_id] if state == "active" else [], now).get(route_id, 0)
    data = _viaje(row, counts, live, stopped, now)
    data.update({
        "origin": None if origin is None else {"lat": origin[0], "lng": origin[1], "name": row["origin_name"]},
        "next_stop_id": live["next_stop_id"],
        "departed_at": _iso(row["departed_at"]),
        "stops": [_stop_view(g, live, evidences, driver) for g in guides],
    })
    return data


def _client_item(row: dict, guides: list[dict], live: dict, state: str, position, done: int, now: datetime) -> dict:
    """UNA entrega del cliente. Solo datos de su parada: ni las otras paradas, ni el chofer, ni la placa."""
    sid = str(row["id"])
    gstate = logic.guide_state(row["delivery_status"], row["status"])
    metrics = live["by_stop"].get(sid)
    ahead = sum(1 for g in guides if str(g["id"]) != sid and logic.guide_state(g["delivery_status"], g["status"])
                == logic.GUIDE_PENDING and g["sequence_number"] < row["sequence_number"])
    if gstate == logic.GUIDE_DELIVERED:
        status = "entregado"
    elif gstate == logic.GUIDE_FAILED:
        status = "no_entregado"
    elif state != "active":
        status = "cerrado"
    else:
        status = "en_camino" if row["departed_at"] is not None or done > 0 else "listo"
    # El camión se muestra solo mientras viene hacia ella: una vez entregada, el cliente deja de ver por dónde anda.
    truck = None
    if status in ("listo", "en_camino") and position is not None:
        truck = {"lat": position[0], "lng": position[1], "recorded_at": _iso(row["last_position_at"]),
                 "signal": logic.signal(row["last_position_at"], now)}
    return {
        "id": sid, "status": status, "point_name": row["point_name"], "order_number": row["order_number"],
        "address": row["delivery_address"], "city": row["delivery_city"],
        "lat": _float(row["latitude"]), "lng": _float(row["longitude"]),
        "planned_arrival_at": _iso(row["planned_arrival_time"]),
        "eta_at": _iso(metrics["eta_at"]) if metrics and status == "en_camino" else None,
        "distance_m": metrics["distance_m"] if metrics and status == "en_camino" else None,
        "stops_ahead": ahead if status in ("listo", "en_camino") else None,
        "delivered_at": _iso(row["actual_arrival_time"]) if status in ("entregado", "no_entregado") else None,
        "site_arrived_at": _iso(row.get("site_arrived_at")), "site_departed_at": _iso(row.get("site_departed_at")),
        "dwell_seconds": row.get("dwell_seconds"), "truck": truck,
    }


def list_mis_entregas(event: dict) -> dict:
    """Vista del rol Cliente: SUS paradas (su punto de entrega, `tracking_client_access`) en viajes en ruta o recién
    cerrados, y las ya planificadas para hoy. Sin vínculo no ve nada. El ETA se calcula con toda la ruta, pero solo
    se devuelve lo suyo."""
    caller, org_id = _caller(event, "view", client_ok=True)
    if caller.role_name != logic.CLIENT_ROLE:
        raise HttpError(403, "Esta vista es del rol Cliente.")
    now = _now()
    since = now - timedelta(hours=logic.CLIENT_RECENT_HOURS)
    rows = _rq(sql.CLIENT_GUIDES_SQL, [caller.app_user_id, org_id, org_id, logic.ACTIVE_STATUS_SQL_VALUES, since])
    by_route: dict[str, list] = {}
    for row in rows:
        if logic.route_state(row["route_status"]) in ("active", "completed"):
            by_route.setdefault(str(row["route_id"]), []).append(row)
    guides_by_route: dict[str, list] = {}
    # El ETA solo necesita estados y coordenadas: una lectura para todos los viajes del cliente.
    for guide in (_rq(sql.STOPS_BATCH_SQL, [list(by_route)]) if by_route else []):
        guides_by_route.setdefault(str(guide["route_id"]), []).append(guide)
    items = []
    for route_id, mine in by_route.items():
        state = logic.route_state(mine[0]["route_status"])
        guides = guides_by_route.get(route_id, [])
        position = _coords(mine[0]["last_lat"], mine[0]["last_lng"])
        live = _live(state, position, guides, now, mine[0]["last_position_at"])
        done = sum(logic.guide_state(g["delivery_status"], g["status"]) != logic.GUIDE_PENDING for g in guides)
        items += [_client_item(row, guides, live, state, position, done, now) for row in mine]
    for row in _rq(sql.CLIENT_PLANNED_SQL, [caller.app_user_id, org_id, org_id]):
        items.append({"id": f"{row['trip_id']}:{row['stop_order']}", "status": "listo", "point_name": row["point_name"],
                      "order_number": row["order_number"], "address": row["delivery_address"],
                      "city": row["delivery_city"], "lat": None, "lng": None, "planned_arrival_at": None,
                      "eta_at": None, "distance_m": None, "stops_ahead": None, "delivered_at": None,
                      "site_arrived_at": None, "site_departed_at": None, "dwell_seconds": None, "truck": None})
    order = {"en_camino": 0, "listo": 1, "entregado": 2, "no_entregado": 3, "cerrado": 4}
    items.sort(key=lambda item: order[item["status"]])
    return _ok({"view": "client", "items": items})


def summary(event: dict) -> dict:
    """DEPRECADO: usar GET /viajes?include=summary. Se mantiene para clientes que aún lo llaman."""
    caller, org_id = _caller(event, "view", carrier_ok=True)
    return _ok(_summary(caller, org_id, query_params(event), _now()))


def list_choferes(event: dict) -> dict:
    """Choferes con la app abierta en los últimos 30 min, con o sin viaje (`route_id` None = en línea sin viaje).
    `signal` sale de la presencia (latido / logout); un logout explícito aparece como `offline`."""
    caller, org_id = _caller(event, "view", carrier_ok=True)
    params: list = [logic.ACTIVE_STATUS_SQL_VALUES, org_id]
    country = ""
    allowed = caller.country_filter
    if allowed is not None:
        country = "AND ca.country_id = ANY(%s::uuid[])"
        params.append(list(allowed))
    raw = (query_params(event).get("pais") or "").strip().upper()
    if raw:
        if not _PAIS.match(raw):
            raise HttpError(400, "pais inválido")
        country += " AND co.code = %s"
        params.append(raw)
    now = _now()
    route_scope = ""
    if caller.carrier_id is not None:
        country += " AND d.carrier_id = %s"
        params.append(caller.carrier_id)
        route_scope = "AND r.carrier_id = d.carrier_id AND r.organization_id = dp.organization_id"
    rows = pg.query(sql.DRIVERS_PRESENCE_SQL.format(country=country, route_scope=route_scope), params)
    return _ok([{"driver_id": str(r["id"]), "driver_name": r["full_name"], "country": r["country"],
                 "signal": logic.signal(None, now, r["status"], r["last_seen_at"]),
                 "last_seen_at": _iso(r["last_seen_at"]), "battery_pct": r["battery_pct"],
                 "route_id": None if r["route_id"] is None else str(r["route_id"])} for r in rows])


def list_planificados(event: dict) -> dict:
    caller, org_id = _caller(event, "view", carrier_ok=True)
    allowed = caller.country_filter
    params = [org_id]
    country = ""
    if allowed is not None:
        country = "AND rp.country_id = ANY(%s::uuid[])"
        params.append(list(allowed))
    raw = (query_params(event).get("pais") or "").strip().upper()
    if raw:
        if not _PAIS.match(raw):
            raise HttpError(400, "pais inválido")
        country += " AND rp.country_id IN (SELECT id FROM tbl_countries WHERE code = %s)"
        params.append(raw)
    if caller.carrier_id is not None:
        country += " AND COALESCE(d.carrier_id, v.carrier_id) = %s"
        params.append(caller.carrier_id)
    rows = pg.query(sql.PLANNED_SQL.format(country=country), params)
    return _ok([{"plan_trip_id": str(r["plan_trip_id"]), "plan_date": r["plan_date"].isoformat(),
                 "zone": r["delivery_zone"], "plate": r["plate"], "driver_name": r["driver_name"],
                 "stops": int(r["stops"])} for r in rows])


# --- escritura -----------------------------------------------------------------------------------

def start_viaje(event: dict) -> dict:
    """Puente Planificación → ejecución: crea routes + dispatch_guides desde plan_trips/plan_stops."""
    caller, org_id = _caller(event, "create")
    trip_id = path_param(event, "id")
    if not logic.is_uuid(trip_id):
        raise HttpError(404, "Viaje planificado no encontrado")

    def work(run):
        run(sql.LOCK_COLLECTION_PLAN_TRIP_SQL, [trip_id, org_id])
        rows = run(sql.PLAN_TRIP_SQL, [trip_id])
        if not rows or str(rows[0]["organization_id"]) != org_id:
            raise HttpError(404, "Viaje planificado no encontrado")
        trip = rows[0]
        _check_country(caller, trip["country_id"])
        existing = run(sql.ROUTE_BY_PLAN_TRIP_SQL, [trip_id])
        if existing:
            return {"route_id": str(existing[0]["id"]), "created": False}
        if trip["plan_status"] != "confirmed":
            raise HttpError(409, "El plan debe estar confirmado para iniciar el viaje.")
        if trip["status"] != "pending":
            raise HttpError(409, "El viaje planificado ya no está pendiente.")
        stops = run(sql.PLAN_STOPS_SQL, [trip_id])
        if not stops:
            raise HttpError(409, "El viaje planificado no tiene paradas.")
        stores = run(sql.ORIGIN_STORE_SQL, [org_id, trip["country_id"]])
        if not stores:
            raise HttpError(409, "No hay una tienda de origen configurada para el país del plan.")
        zone = run(sql.ZONE_SQL, [trip["delivery_zone"], org_id, trip["country_id"],
                                  trip["delivery_zone"], trip["delivery_zone"]]) if trip["delivery_zone"] else []
        if len(zone) > 1:
            raise HttpError(409, "Hay varias zonas activas para el país y la zona del viaje. Revisa el catálogo.",
                            code="zone_ambiguous")
        route_number = f"VJ-{trip['plan_date'].strftime('%Y%m%d')}-{str(trip['id'])[:8].upper()}"
        # Horas planificadas (salida = ahora): referencia fija para medir el retraso. Planificación no las guarda.
        origin = logic.origin_coords(trip.get("country"), trip.get("customer_code"),
                                     stores[0]["latitude"], stores[0]["longitude"])
        plan = logic.plan_schedule(origin, [{"lat": _float(st["lat"]), "lng": _float(st["lng"])} for st in stops],
                                   _now())
        if origin is None:
            # Sin coordenadas de la sede no hay primer tramo que estimar: sin hora planificada no hay falso retraso.
            plan = {"arrivals": [None] * len(stops), "end": None, "total_km": None}
        capacity = None
        if trip["total_weight"] is not None and trip["vehicle_capacity_weight"]:
            capacity = round(float(trip["total_weight"]) * 100 / float(trip["vehicle_capacity_weight"]), 2)
        route = run(sql.INSERT_ROUTE_SQL, [
            org_id, stores[0]["id"], trip["driver_id"], trip["vehicle_id"], trip["carrier_id"], route_number,
            trip["plan_date"], len(stops), trip["total_weight"], trip["total_volume"],
            "Iniciado desde Planificación (tracking en vivo).", zone[0]["id"] if zone else None, trip_id,
            plan["end"], plan["total_km"], capacity])
        route_id = route[0]["id"]
        for index, stop in enumerate(stops, start=1):
            guide = run(sql.INSERT_GUIDE_SQL, [org_id, route_id, stop["order_id"], f"{route_number}-{index}", index,
                                               "Generada al iniciar el viaje desde Planificación.",
                                               plan["arrivals"][index - 1], stop.get("stop_type") or "delivery"])
            if stop.get('plan_stop_id') and stop.get('stop_type') == 'collection':
                run(sql.BIND_COLLECTION_SQL, [org_id, trip_id, stop['plan_stop_id'],
                                              route_id, guide[0]['id'], caller.app_user_id])
            if stop.get("return_id"):
                run(sql.LINK_RETURN_SQL, [guide[0]["id"], stop["return_id"]])
        _event(run, org_id, route_id, None, "route_started", "info", "Viaje iniciado", caller.app_user_id)
        return {"route_id": str(route_id), "created": True, "route_number": route_number}

    try:
        result = pg.run_in_transaction(work)
    except HttpError as err:
        # Dos "iniciar" a la vez para el mismo plan: el índice único uidx_routes_plan_trip gana y el otro
        # recupera la ruta ya creada (idempotente, no es un error).
        if getattr(err, "code", None) != UNIQUE_VIOLATION:
            raise
        existing = pg.query(sql.ROUTE_BY_PLAN_TRIP_SQL, [trip_id])
        if not existing:
            raise
        return _ok({"route_id": str(existing[0]["id"]), "created": False}, 200)
    return _ok(result, 201 if result["created"] else 200)


def _ingest(run, org_id: str, valid: list[dict], device_id, now: datetime, mine: str | None) -> dict:
    """Escritura de un lote dentro de UNA transacción: puntos, última posición por viaje y salida de la sede."""
    rejected = []
    routes = {str(r["id"]): r for r in run(sql.ROUTES_FOR_POSITIONS_SQL,
                                           [org_id, sorted({p["route_id"] for p in valid})])}
    if mine is not None:
        # Un viaje ajeno se trata como inexistente: se rechaza el punto y no se escribe nada de él.
        routes = {rid: r for rid, r in routes.items() if str(r["driver_id"] or "") == mine}
    accepted = []
    for pos in valid:
        route = routes.get(pos["route_id"])
        if route is None:
            rejected.append(_rej(pos, "viaje no encontrado"))
        elif not logic.route_accepts(logic.route_state(route["status"]), route["actual_end_time"], now):
            rejected.append(_rej(pos, "viaje no activo"))
        else:
            accepted.append((pos, route))
    if not accepted:
        return {"accepted": 0, "duplicates": 0, "rejected": rejected}

    values, params = [], []
    for pos, route in accepted:
        values.append(sql.POSITION_PLACEHOLDERS)
        params += [org_id, pos["route_id"], route["vehicle_id"], route["driver_id"], device_id,
                   pos["client_id"], pos["latitude"], pos["longitude"], pos["accuracy_m"], pos["speed_mps"],
                   pos["heading_deg"], pos["battery_pct"], pos["is_mock"], pos["recorded_at"]]
    stored = {str(r["client_id"]) for r in run(
        f"INSERT INTO tbl_tracking_positions ({sql.POSITION_COLUMNS}) VALUES {', '.join(values)} "
        "ON CONFLICT (client_id) DO NOTHING RETURNING client_id", params)}
    fresh = [(pos, route) for pos, route in accepted if str(pos["client_id"]) in stored]

    # Solo un punto nuevo, fiable y de viaje ACTIVO mueve la última posición (la gracia no la mueve).
    newest: dict[str, dict] = {}
    for pos, route in fresh:
        if not logic.positions_usable(pos["is_mock"], pos["accuracy_m"]) or logic.route_state(route["status"]) != "active":
            continue
        best = newest.get(pos["route_id"])
        if best is None or pos["recorded_at"] > best["recorded_at"]:
            newest[pos["route_id"]] = pos
    if newest:
        last_params = []
        for route_id, pos in newest.items():
            last_params += [route_id, org_id, pos["latitude"], pos["longitude"], pos["speed_mps"],
                            pos["heading_deg"], pos["battery_pct"], pos["recorded_at"]]
        run(sql.UPSERT_LAST_POSITIONS_SQL.format(values=", ".join([sql.LAST_POSITION_ROW] * len(newest))),
            last_params)

    # Primera salida de la sede (> 300 m): se fija una sola vez, con la primera posición que la muestra.
    by_route: dict[str, list] = {}
    for pos, route in fresh:
        if route["departed_at"] is None and logic.positions_usable(pos["is_mock"], pos["accuracy_m"]):
            by_route.setdefault(pos["route_id"], []).append(pos)
    for route_id, points in by_route.items():
        route = routes[route_id]
        points.sort(key=lambda p: p["recorded_at"])
        departed = logic.first_departure(points, _origin(route))
        if departed is not None:
            run(sql.SET_DEPARTED_SQL, [departed, route_id])
    return {"accepted": len(stored), "duplicates": len(accepted) - len(stored), "rejected": rejected}


def ingest_positions(event: dict) -> dict:
    caller, org_id = _caller(event, "create", driver_ok=True)
    body = json_body(event)
    positions = body.get("positions") if isinstance(body, dict) else None
    if not isinstance(positions, list) or not positions:
        raise HttpError(400, "positions debe ser una lista no vacía")
    if len(positions) > logic.MAX_BATCH:
        raise HttpError(400, f"Máximo {logic.MAX_BATCH} posiciones por lote")
    now, rejected, valid = _now(), [], []
    for raw in positions:
        try:
            valid.append(logic.validate_position(raw, now))
        except ValueError as err:
            rejected.append({"client_id": raw.get("client_id") if isinstance(raw, dict) else None, "reason": str(err)})
    if not valid:
        return _ok({"accepted": 0, "duplicates": 0, "rejected": rejected})
    mine = None
    if caller.role_name == logic.DRIVER_ROLE:
        mine = _my_driver(caller)
        if mine is None:
            raise HttpError(403, "Tu usuario no está enlazado a un conductor.")
    device_id = body.get("device_id") if isinstance(body.get("device_id"), str) else None
    result = pg.run_in_transaction(lambda run: _ingest(run, org_id, valid, device_id, now, mine))
    return _ok({"accepted": result["accepted"], "duplicates": result["duplicates"],
                "rejected": rejected + result["rejected"]})


def _guide_access(caller, org_id: str, guide_id: str) -> dict:
    if not logic.is_uuid(guide_id):
        raise HttpError(404, "Parada no encontrada")
    rows = _rq(sql.GUIDE_ROW_SQL, [guide_id])
    if not rows or str(rows[0]["organization_id"]) != org_id:
        raise HttpError(404, "Parada no encontrada")
    _check_country(caller, rows[0]["country_id"])
    _own_or_404(caller, rows[0]["driver_id"], "Parada")
    return rows[0]


def transition_stop(event: dict) -> dict:
    caller, org_id = _caller(event, "edit", driver_ok=True)
    guide_id = path_param(event, "id")
    body = json_body(event)
    body = body if isinstance(body, dict) else {}
    target = body.get("to")
    if target not in logic.GUIDE_STATUS_TEXT:
        raise HttpError(400, "to debe ser pending, delivered o failed")
    is_driver = caller.role_name == logic.DRIVER_ROLE
    if is_driver and target == logic.GUIDE_PENDING:
        raise HttpError(403, "El chofer no puede deshacer una entrega.")
    reason = (body.get("reason") or "").strip() or None
    if target == logic.GUIDE_FAILED and not reason:
        raise HttpError(400, "Una entrega fallida requiere un motivo")
    try:
        when = logic.parse_time(body["occurred_at"], "occurred_at") if body.get("occurred_at") else _now()
    except ValueError as err:
        raise HttpError(400, str(err)) from None
    lat, lng = logic.coords(body)
    guide = _guide_access(caller, org_id, guide_id)
    if logic.route_state(guide["route_status"]) != "active":
        raise HttpError(409, "El viaje no está en tránsito.")
    route_id = str(guide["route_id"])
    receiver = (body.get("receiver_name") or "").strip() or None
    note = f"{guide['notes'] or ''}\nFallo: {reason}".strip() if reason and target == logic.GUIDE_FAILED else None
    # Geocerca (auditoría): distancia del dispositivo al punto. Fuera de 150 m, "Entregado" exige motivo.
    # El administrador puede entregar sin lat/lng (no se mide); el chofer siempre debe enviar la ubicación.
    if is_driver and target == logic.GUIDE_DELIVERED and (lat is None or lng is None):
        raise HttpError(400, "No se puede entregar sin la ubicación del dispositivo (lat/lng).")
    distance_m = None if target == logic.GUIDE_PENDING else logic.distance_to_stop_m(
        lat, lng, guide["stop_lat"], guide["stop_lng"])
    outside = target == logic.GUIDE_DELIVERED and distance_m is not None and distance_m > logic.GEOFENCE_M
    if outside and not reason:
        raise HttpError(400, f"Estás a {distance_m} m del punto de entrega (máximo {logic.GEOFENCE_M} m): "
                             "indica el motivo.")
    event_type = {"delivered": "delivery_completed", "failed": "delivery_failed", "pending": "stop_reverted"}[target]
    event_status = {"delivered": "success", "failed": "error", "pending": "info"}[target]

    def work(run):
        run(sql.COLLECTION_GUIDE_LOCK_SQL,[guide_id])
        if run(sql.COLLECTION_LINK_SQL,[guide_id]):
            raise HttpError(409, 'Esta recolecta se ejecuta desde la app con cantidades e identidades por intento.')
        run(sql.UPDATE_GUIDE_SQL, [target, logic.GUIDE_STATUS_TEXT[target], None if target == "pending" else when,
                                   receiver, note, guide_id])
        counts = run(sql.COUNT_DONE_SQL, [route_id])[0]
        run(sql.SET_COMPLETED_STOPS_SQL, [int(counts["done"]), route_id])
        _event(run, org_id, route_id, guide_id, event_type, event_status, reason, caller.app_user_id,
               lat, lng, when, distance_m)
        if outside:
            _event(run, org_id, route_id, guide_id, "geofence_out", "warning",
                   f"Entrega fuera de la geocerca ({distance_m} m): {reason}", caller.app_user_id, lat, lng, when)
        return {"stop_id": guide_id, "state": target, "done": int(counts["done"]), "pending": int(counts["pending"]),
                "distance_m": distance_m}

    return _ok(pg.run_in_transaction(work))


def evidence_upload_url(event: dict) -> dict:
    caller, org_id = _caller(event, "edit", driver_ok=True)
    guide_id = path_param(event, "id")
    kind, mime = logic.require_evidence_request(json_body(event))
    guide = _guide_access(caller, org_id, guide_id)
    key = logic.new_evidence_key(str(guide["route_id"]), guide_id, mime)
    form = s3().generate_presigned_post(
        bucket(), key, Fields={"Content-Type": mime},
        Conditions=[{"Content-Type": mime}, ["content-length-range", 1, logic.MAX_EVIDENCE_BYTES]],
        ExpiresIn=logic.URL_TTL_SECONDS)
    return _ok({"url": form["url"], "fields": form["fields"], "key": key, "kind": kind,
                "max_bytes": logic.MAX_EVIDENCE_BYTES})


def _head(key: str) -> dict | None:
    try:
        return s3().head_object(Bucket=bucket(), Key=key)
    except Exception as err:  # botocore ClientError (sin importar botocore aquí)
        code = getattr(err, "response", {}).get("Error", {}).get("Code")
        if code in ("404", "NoSuchKey", "NotFound"):
            return None
        raise


def evidence_confirm(event: dict) -> dict:
    caller, org_id = _caller(event, "edit", driver_ok=True)
    guide_id = path_param(event, "id")
    body = json_body(event)
    body = body if isinstance(body, dict) else {}
    kind, _ = logic.require_evidence_request({"kind": body.get("kind"), "mime_type": "image/jpeg"})
    lat, lng = logic.coords(body)
    guide = _guide_access(caller, org_id, guide_id)
    route_id = str(guide["route_id"])
    key = logic.require_evidence_key(route_id, guide_id, body.get("key"))
    head = logic.require_uploaded_image(_head(key))
    client_id = body.get("client_id") if logic.is_uuid(body.get("client_id")) else None
    try:
        captured = logic.parse_time(body["captured_at"], "captured_at") if body.get("captured_at") else _now()
    except ValueError as err:
        raise HttpError(400, str(err)) from None

    def work(run):
        created = run(sql.INSERT_EVIDENCE_SQL, [org_id, route_id, guide_id, kind, key, head["ContentType"],
                                                int(head["ContentLength"]), captured, lat,
                                                lng, client_id, caller.app_user_id])
        if kind == "signature":
            run(sql.SET_GUIDE_SIGNATURE_SQL, [key, guide_id])
        elif kind in ("photo_invoice", "photo_product"):
            run(sql.SET_GUIDE_PHOTO_SQL, [key, guide_id])
        return {"evidence_id": str(created[0]["id"]) if created else None, "duplicate": not created}

    return _ok(pg.run_in_transaction(work), 201)


def record_consent(event: dict) -> dict:
    """Consentimiento GPS del chofer (B6): una fila por usuario y versión del aviso; repetirlo no duplica."""
    caller, org_id = _caller(event, "view", driver_ok=True)
    body = json_body(event)
    body = body if isinstance(body, dict) else {}
    version = (body.get("version") or "").strip() if isinstance(body.get("version"), str) else ""
    if not version or len(version) > 40:
        raise HttpError(400, "version es obligatoria (máx. 40 caracteres)")
    device_id = body.get("device_id") if isinstance(body.get("device_id"), str) else None
    created = pg.query(sql.INSERT_CONSENT_SQL, [org_id, caller.app_user_id, version, device_id])
    row = created or pg.query(sql.CONSENT_SQL, [caller.app_user_id, version])
    return _ok({"version": version, "consented_at": _iso(row[0]["consented_at"]) if row else None,
                "duplicate": not created}, 201 if created else 200)


def my_trips(event: dict) -> dict:
    """Agenda del chofer: sus viajes en tránsito (con paradas y horas) y los planificados por iniciar."""
    caller, org_id = _caller(event, "view", driver_ok=True)
    driver_id = _my_driver(caller)
    if driver_id is None:
        raise HttpError(403, "Tu usuario no está enlazado a un conductor.")
    now = _now()
    routes = pg.query(sql.MY_ROUTES_SQL, [org_id, driver_id, logic.ACTIVE_STATUS_SQL_VALUES])
    items = []
    for row in routes:
        data = _detail(str(row["id"]), driver=True)
        data.update({"kind": "route", "route_id": data["id"]})
        items.append(data)
    planned = pg.query(sql.MY_PLANNED_SQL, [org_id, driver_id, now.date() - timedelta(days=1)])
    stops_by_trip: dict[str, list] = {}
    if planned:
        for st in pg.query(sql.MY_PLANNED_STOPS_SQL, [[str(p["plan_trip_id"]) for p in planned]]):
            stops_by_trip.setdefault(str(st["trip_id"]), []).append({
                "id": str(st["order_id"]), "sequence": st["stop_order"], "state": logic.GUIDE_PENDING,
                "order_number": st["order_number"], "invoice_number": st["invoice_number"],
                "customer_name": st["customer_name"], "company_name": st.get("company_name"),
                "customer_phone": st["customer_phone"],
                "address": st["delivery_address"], "city": st["delivery_city"],
                "items": st["total_items"], "weight": _float(st["total_weight"]),
                "lat": _float(st["latitude"]), "lng": _float(st["longitude"])})
    for trip in planned:
        stops = stops_by_trip.get(str(trip["plan_trip_id"]), [])
        items.append({
            "kind": "planned", "id": str(trip["plan_trip_id"]), "route_id": None, "route_number": None,
            "state": "planned", "phase": "por_salir", "plan_date": trip["plan_date"].isoformat(),
            "zone_name": trip["delivery_zone"], "plate": trip["plate"], "driver_name": trip["driver_name"],
            "progress": {"total": len(stops), "done": 0, "delivered": 0, "failed": 0, "percent": 0},
            "stops": stops})
    return _ok({"items": items})


ROUTES = {
    "GET /api/v1/tracking/mi-viaje": my_trips,
    "POST /api/v1/tracking/consentimiento-gps": record_consent,
    "GET /api/v1/tracking/mis-entregas": list_mis_entregas,
    "GET /api/v1/tracking/viajes": list_viajes,
    "GET /api/v1/tracking/viajes/{id}": get_viaje,
    "GET /api/v1/tracking/planificados": list_planificados,
    "GET /api/v1/tracking/choferes": list_choferes,
    "GET /api/v1/tracking/resumen": summary,
    "POST /api/v1/tracking/viajes/{id}/iniciar": start_viaje,
    "POST /api/v1/tracking/posiciones": ingest_positions,
    "POST /api/v1/tracking/paradas/{id}/transicion": transition_stop,
    "POST /api/v1/tracking/paradas/{id}/evidencias/upload-url": evidence_upload_url,
    "POST /api/v1/tracking/paradas/{id}/evidencias": evidence_confirm,
}

_handler = tms_handler(ROUTES)


def _accepts_gzip(event: dict) -> bool:
    headers = event.get("headers") or {}
    value = next((v for k, v in headers.items() if str(k).lower() == "accept-encoding"), "")
    return "gzip" in (value or "").lower()


def _gzip_response(event: dict, response: dict) -> dict:
    """Comprime el cuerpo en base64 (isBase64Encoded, lo decodifica API Gateway HTTP API) si el cliente
    acepta gzip y el cuerpo pasa de GZIP_MIN_BYTES. Sin cambios en tms_common."""
    body = response.get("body")
    if (not _accepts_gzip(event) or not isinstance(body, str) or response.get("isBase64Encoded")
            or len(body.encode("utf-8")) <= GZIP_MIN_BYTES):
        return response
    packed = base64.b64encode(gzip.compress(body.encode("utf-8"), compresslevel=6)).decode("ascii")
    headers = {**(response.get("headers") or {}), "Content-Encoding": "gzip", "Vary": "Accept-Encoding"}
    return {**response, "headers": headers, "body": packed, "isBase64Encoded": True}


def handler(event: dict, context: object) -> dict:
    return _gzip_response(event, _handler(event, context))
