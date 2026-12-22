"""Replanificación de los días dentro de la ventana (no solo uno).

Planifica cada día con pedidos DISP/DISP dentro de la ventana de visibilidad:
desde MAÑANA hasta el HORIZONTE_DIAS-ésimo día de trabajo (lunes a sábado sin feriados,
ver dias_trabajo), con los domingos y feriados de en medio incluidos.
Hoy no se planifica y lo posterior a la ventana no se muestra hasta que avance el
día. NO toca días que ya tienen viajes despachados (completed/cancelled).
"""

import logging
import os

import bitacora
import dias_trabajo
import ingest_orders
import plan_builder
import retencion
from tms_common import pg

# Ventana de planificación (reunión 2026-10-26): 3 días; desde 2026-12-21 son días de
# trabajo, no de calendario. ponytail: constante fija; configurable por compañía si se pide.
HORIZONTE_DIAS = 3

# Por (cliente, día): cada compañía tiene su PROPIA planificación (Cofersa ≠ EPA).
# Ventana (hoy, fin]: excluye hoy, llega hasta el N-ésimo día de trabajo.
_PENDIENTES = f"""
SELECT DISTINCT customer_id::text AS cust, delivery_date::text AS d
FROM tbl_orders
WHERE organization_id = %s AND warehouse_id = %s AND eflow_id_expedicion IS NOT NULL
  AND wms_status = 'DISP' AND wms_situation = 'DISP'
  AND delivery_date >  {dias_trabajo.HOY_CR}
  AND delivery_date <= {dias_trabajo.fin_ventana_sql('warehouse_id', HORIZONTE_DIAS)}
ORDER BY d, cust"""

_BLOQUEADO = """
SELECT 1 FROM tbl_plan_trips t JOIN tbl_route_plans p ON p.id = t.plan_id
WHERE p.organization_id = %s AND p.warehouse_id = %s AND p.customer_id = %s AND p.plan_date = %s::date
  AND t.status IN ('completed', 'cancelled')
LIMIT 1"""


# Parámetros en el orden en que aparecen: dia, hoy, dia, hoy, hoy (serie), almacén.
_EN_VENTANA = ("SELECT %s::date > %s::date AND %s::date <= "
               + dias_trabajo.fin_ventana_sql("%s::uuid", HORIZONTE_DIAS, "%s::date") + " AS ok")


def en_ventana(dia: str, hoy: str, warehouse: str) -> bool:
    """El día (ISO) cae en la ventana que planifica el replan: (hoy, fin de la ventana]."""
    return pg.query(_EN_VENTANA, [dia, hoy, dia, hoy, hoy, warehouse])[0]["ok"]


def bloqueado(org: str, warehouse: str, customer: str, dia: str) -> bool:
    """El día ya tiene viajes despachados (completed/cancelled): no se re-arma."""
    return bool(pg.query(_BLOQUEADO, [org, warehouse, customer, dia]))


def replanificar_todo(org: str, country: str, warehouse: str, created_by: str) -> dict:
    """(Re)planifica todos los días pendientes, POR CLIENTE. Devuelve qué (día/cliente)
    se planificaron y cuáles se saltaron por estar ya despachados."""
    planificados: list[str] = []
    bloqueados: list[str] = []
    for r in pg.query(_PENDIENTES, [org, warehouse]):
        cust, dia = r["cust"], r["d"]
        etiqueta = f"{dia}/{cust[:8]}"
        if bloqueado(org, warehouse, cust, dia):
            bloqueados.append(etiqueta)
            continue
        if plan_builder.construir_y_persistir(org, country, warehouse, cust, dia, created_by):
            planificados.append(etiqueta)
    return {"planificados": planificados, "bloqueados": bloqueados}


# Almacenes con cola: la corrida programada no tiene usuario/almacén de un request.
# Autor (route_plans.created_by es NOT NULL): REPLAN_APP_USER_ID si está, si no el
# app_user activo más antiguo de la org. ponytail: upgrade = un app_user "Sistema".
_ALMACENES = """
SELECT DISTINCT o.organization_id::text AS org, o.warehouse_id::text AS wh, w.country_id::text AS country,
  COALESCE(%s::uuid, (SELECT u.id FROM tbl_app_users u WHERE u.organization_id = o.organization_id
                      AND u.is_active ORDER BY u.created_at LIMIT 1))::text AS autor
FROM tbl_orders o JOIN tbl_warehouses w ON w.id = o.warehouse_id
WHERE o.eflow_id_expedicion IS NOT NULL AND o.wms_status = 'DISP' AND o.wms_situation = 'DISP'"""


def ingestar_programado() -> dict:
    """Actualización de la bandeja (Scheduler cada 10 min, o backend/local/ingesta_bandeja.py):
    trae la cola DISP/DISP de eFlow a Aurora. Deja su fila en el historial y, si eFlow falla,
    LANZA para que la invocación quede como fallida (sin credenciales en el despliegue)."""
    ingesta, error = bitacora.ingestar(ingest_orders.ingest_cr)
    bitacora.registrar_ingesta(ingesta, error, "system")
    if error:
        raise RuntimeError(f"Actualizar bandeja: {error}")
    return ingesta


def replanificar_programado() -> dict:
    """Corrida horaria (EventBridge Scheduler, ver template): replanifica cada almacén con
    cola sobre lo ya ingestado. La ingesta de eFlow va aparte (ingestar_programado)."""
    almacenes = pg.query(_ALMACENES, [os.environ.get("REPLAN_APP_USER_ID") or None])
    res = {a["wh"]: replanificar_todo(a["org"], a["country"], a["wh"], a["autor"]) for a in almacenes}
    choferes = plan_builder.completar_choferes()  # también los viajes ya liberados que el replan no toca
    logging.getLogger().info("replan programado: %s; choferes asignados: %s", res, choferes)
    bitacora.registrar_corrida("planif_replan_programado", "Replan programado", None, None,
                               [d for r in res.values() for d in r["planificados"]],
                               [d for r in res.values() for d in r["bloqueados"]], "system")
    retencion.purgar()  # registro de corridas del motor de más de ROUTING_RUNS_RETENCION_DIAS
    return res
