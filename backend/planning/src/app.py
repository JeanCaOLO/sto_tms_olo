"""Planificación: Bandeja de pedidos (cola DISP/DISP de eFlow en `orders`), planes,
replan, cambio de fecha de entrega y puente a OSRM. Rutas en ROUTES."""

import json
import re

import alertas_sin_camion
import buscar_viaje
import asignar_camion
import bandeja
import cambio_fecha
import comparacion_motores
import bitacora
import ingest_orders
import matriz_distancias
import osrm_proxy
import motor_ruteo
import pedido_articulos
import plan_builder
import plans_read
import replan
from tms_common import permissions, pg
from tms_common.errors import HttpError
from tms_common.event import auth_user, path_param, query_params
from tms_common.handler import tms_handler
from tms_common.responses import json_response

ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _app_user(event: dict) -> dict:
    rows = pg.query("SELECT id, organization_id FROM tbl_app_users WHERE auth_user_id = %s", [auth_user(event)["id"]])
    if not rows:
        raise HttpError(401, "No existe app_user para este usuario autenticado.")
    return {"id": str(rows[0]["id"]), "org": str(rows[0]["organization_id"])}


def _organization(event: dict) -> str:
    return _app_user(event)["org"]


def _warehouse(event: dict) -> str | None:
    return (event.get("headers") or {}).get("x-warehouse-id") or None


def _country(event: dict) -> str | None:
    """País del selector del headbar: filtra cuando se eligió país pero no almacén."""
    return (event.get("headers") or {}).get("x-country-id") or None


def _customer(event: dict) -> str | None:
    return (event.get("headers") or {}).get("x-customer-id") or None


def list_bandeja(event: dict) -> dict:
    """Pedidos en Bandeja: DISP/DISP de eFlow (delivery) + devoluciones abiertas (pickup)."""
    permissions.for_event(event).require("planificacion", "view")
    rows = bandeja.listar(_organization(event), _warehouse(event), _customer(event), _country(event))
    return json_response(200, {"data": rows, "error": None})


def cambiar_fecha_entrega(event: dict) -> dict:
    """Cambia la fecha de entrega de un pedido. Solo admin (reunión 2026-11-03)."""
    if not permissions.for_event(event).is_admin:
        raise HttpError(403, "Solo un administrador puede cambiar la fecha de entrega")
    fecha = (json.loads(event.get("body") or "{}")).get("delivery_date")
    if not fecha or not ISO_DATE.match(fecha):
        raise HttpError(400, "delivery_date debe tener formato YYYY-MM-DD")
    user = _app_user(event)
    data = cambio_fecha.cambiar(path_param(event, "id"), user["org"], fecha, user["id"])
    return json_response(200, {"data": data, "error": None})


def list_planes(event: dict) -> dict:
    permissions.for_event(event).require("planificacion", "view")
    data = plans_read.listar(_organization(event), _warehouse(event), _customer(event), _country(event))
    return json_response(200, {"data": data, "error": None})


def get_plan(event: dict) -> dict:
    permissions.for_event(event).require("planificacion", "view")
    plan = plans_read.obtener(_organization(event), path_param(event, "id"))
    if plan is None:
        raise HttpError(404, "plan no encontrado")
    return json_response(200, {"data": plan, "error": None})


def build_plan(event: dict) -> dict:
    permissions.for_event(event).require("planificacion", "edit")
    user = _app_user(event)
    warehouse = _warehouse(event)
    if not warehouse:
        raise HttpError(400, "Falta el almacén (x-warehouse-id) para planificar")
    fecha = (json.loads(event.get("body") or "{}")).get("plan_date")
    if not fecha or not ISO_DATE.match(fecha):
        raise HttpError(400, "plan_date debe tener formato YYYY-MM-DD")
    rows = pg.query("SELECT country_id FROM tbl_warehouses WHERE id = %s", [warehouse])
    if not rows:
        raise HttpError(400, "Almacén inexistente")
    # Replan: primero ingesta lo nuevo de eFlow (best-effort: si eFlow no está
    # disponible, se planifica sobre los pedidos ya ingestados), luego arma el día.
    ingesta, error = bitacora.ingestar(ingest_orders.ingest_cr)
    country = str(rows[0]["country_id"])
    # Un plan por CLIENTE (compañía) del día: planificaciones separadas Cofersa/EPA.
    custs = pg.query("""SELECT DISTINCT customer_id FROM tbl_orders WHERE organization_id=%s AND warehouse_id=%s
                        AND delivery_date=%s::date AND wms_status='DISP' AND wms_situation='DISP'
                        AND eflow_id_expedicion IS NOT NULL""", [user["org"], warehouse, fecha])
    armados = [plan_builder.construir_y_persistir(user["org"], country, warehouse, str(c["customer_id"]), fecha, user["id"])
               for c in custs]
    bitacora.registrar_corrida("planif_plan_dia", f"Planificar {fecha}", ingesta, error,
                               [fecha] if any(armados) else [], [], "manual")
    return json_response(200, {"data": {"planes": [p for p in armados if p]}, "error": None})


def get_articulos(event: dict) -> dict:
    permissions.for_event(event).require("planificacion", "view")
    data = pedido_articulos.articulos(path_param(event, "id"), _organization(event))
    return json_response(200, {"data": data, "error": None})


def replan_todo(event: dict) -> dict:
    """Replanifica TODOS los días pendientes: ingesta eFlow y arma cada día."""
    permissions.for_event(event).require("planificacion", "edit")
    user = _app_user(event)
    warehouse = _warehouse(event)
    if not warehouse:
        raise HttpError(400, "Falta el almacén (x-warehouse-id) para replanificar")
    rows = pg.query("SELECT country_id FROM tbl_warehouses WHERE id = %s", [warehouse])
    if not rows:
        raise HttpError(400, "Almacén inexistente")
    ingesta, error = bitacora.ingestar(ingest_orders.ingest_cr)
    res = replan.replanificar_todo(user["org"], str(rows[0]["country_id"]), warehouse, user["id"])
    bitacora.registrar_corrida("planif_replan_manual", "Replanificar", ingesta, error,
                               res["planificados"], res["bloqueados"], "manual")
    return json_response(200, {"data": res, "error": None})


def alertas_viajes_sin_camion(event: dict) -> dict:
    """Viajes sin camión que salen pronto (amarillo) o hoy (rojo), de los países del usuario."""
    caller = permissions.for_event(event)
    caller.require("planificacion", "view")
    data = alertas_sin_camion.listar(_organization(event), caller.country_filter)
    return json_response(200, {"data": data, "error": None})


def buscar_viajes(event: dict) -> dict:
    """Busca un viaje por nº (o el código VJ- de tracking) para ubicarlo en la matriz."""
    caller = permissions.for_event(event)
    caller.require("planificacion", "view")
    data = buscar_viaje.buscar(_organization(event), query_params(event).get("q") or "", caller.country_filter)
    return json_response(200, {"data": data, "error": None})


def camiones_del_viaje(event: dict) -> dict:
    """Camiones libres el día del viaje, para asignarle uno a mano."""
    permissions.for_event(event).require("planificacion", "view")
    data = asignar_camion.disponibles(_organization(event), path_param(event, "id"))
    return json_response(200, {"data": data, "error": None})


def asignar_camion_viaje(event: dict) -> dict:
    """Asigna a mano un camión a un viaje; exige permiso de edición y el código del coordinador."""
    permissions.for_event(event).require("planificacion", "edit")
    user = _app_user(event)
    body = json.loads(event.get("body") or "{}")
    if not body.get("vehicle_id"):
        raise HttpError(400, "Falta vehicle_id")
    # driver_id: el chofer elegido; null = "sin chofer por ahora"; ausente = uno libre automático.
    con_chofer = not ("driver_id" in body and body["driver_id"] is None)
    data = asignar_camion.asignar(user["org"], user["id"], path_param(event, "id"), str(body["vehicle_id"]),
                                  str(body.get("codigo") or ""), body.get("driver_id") or None, con_chofer)
    return json_response(200, {"data": data, "error": None})


def choferes_del_viaje(event: dict) -> dict:
    """Choferes que pueden ir en el camión del viaje (o en ?vehicle_id= si se está eligiendo camión)."""
    permissions.for_event(event).require("planificacion", "view")
    data = asignar_camion.choferes(_organization(event), path_param(event, "id"),
                                   query_params(event).get("vehicle_id") or None)
    return json_response(200, {"data": data, "error": None})


def asignar_chofer_viaje(event: dict) -> dict:
    """Asigna a mano el chofer de un viaje con camión; permiso de edición y código del coordinador."""
    permissions.for_event(event).require("planificacion", "edit")
    user = _app_user(event)
    body = json.loads(event.get("body") or "{}")
    if not body.get("driver_id"):
        raise HttpError(400, "Falta driver_id")
    data = asignar_camion.asignar_chofer(user["org"], user["id"], path_param(event, "id"), str(body["driver_id"]),
                                         str(body.get("codigo") or ""))
    return json_response(200, {"data": data, "error": None})


def osrm(event: dict) -> dict:
    """Puente al OSRM propio para el mapa del frontend (osrm_proxy). Cualquier usuario con
    sesión: lo usan Planificación y Tracking. Devuelve el JSON de OSRM tal cual."""
    auth_user(event)  # exige sesión (el authorizer ya validó el token)
    status, cuerpo = osrm_proxy.reenviar(path_param(event, "proxy"), query_params(event))
    return {"statusCode": status, "headers": {"Content-Type": "application/json", "Cache-Control": "private, max-age=300"},
            "body": cuerpo.decode("utf-8", "replace")}


ROUTES = {
    "GET /api/v1/planificacion/bandeja": list_bandeja,
    "GET /api/v1/planificacion/pedidos/{id}/articulos": get_articulos,
    "POST /api/v1/planificacion/pedidos/{id}/fecha-entrega": cambiar_fecha_entrega,
    "GET /api/v1/planificacion/planes": list_planes,
    "GET /api/v1/planificacion/planes/{id}": get_plan,
    "POST /api/v1/planificacion/planes": build_plan,
    "POST /api/v1/planificacion/planes/replanificar": replan_todo,
    "GET /api/v1/planificacion/alertas/sin-camion": alertas_viajes_sin_camion,
    "GET /api/v1/planificacion/viajes/{id}/camiones": camiones_del_viaje,
    "POST /api/v1/planificacion/viajes/{id}/camion": asignar_camion_viaje,
    "GET /api/v1/planificacion/viajes/{id}/choferes": choferes_del_viaje,
    "GET /api/v1/planificacion/viajes/buscar": buscar_viajes,
    "POST /api/v1/planificacion/viajes/{id}/chofer": asignar_chofer_viaje,
    "GET /api/v1/planificacion/osrm/{proxy+}": osrm,
}

_http_handler = tms_handler(ROUTES)
REPLAN_PROGRAMADO = "replan_programado"  # Input del Scheduler en template.yaml
INGESTA_BANDEJA = "ingesta_bandeja"  # Input del Scheduler en template.yaml
ESTADO_RUTEO = "estado_ruteo"  # Diagnóstico a mano (aws lambda invoke): motor activo, solver y OSRM
COMPARAR_MOTORES = "comparar_motores"  # A mano: heurística vs OR-Tools sobre los pedidos reales, sin persistir


def handler(event: dict, context: object) -> dict:
    """EventBridge Scheduler (bandeja cada 10 min, replan horario) o API Gateway (rutas HTTP)."""
    if isinstance(event, dict) and event.get("accion") == INGESTA_BANDEJA:
        return replan.ingestar_programado()
    if isinstance(event, dict) and event.get("accion") == REPLAN_PROGRAMADO:
        return replan.replanificar_programado()
    if isinstance(event, dict) and event.get("accion") == ESTADO_RUTEO:
        return {**motor_ruteo.estado(), **matriz_distancias.estado()}
    if isinstance(event, dict) and event.get("accion") == COMPARAR_MOTORES:
        return comparacion_motores.comparar_todo(int(event.get("dias_atras") or 0))
    return _http_handler(event, context)
