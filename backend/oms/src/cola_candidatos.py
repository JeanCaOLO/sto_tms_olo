"""ColaCandidatos — adaptador de LECTURA de la cola del OMS (esqueleto).

Contrato (US1, v4 — confirmado con negocio):
- Entrada: límite.
- Salida: lista de PedidoCandidato elegibles para priorizar (la "cola").
- Errores: propaga HttpError si Aurora falla; el mock no falla.

Activación por POLLING de columna sobre `public.tbl_orders` (Aurora tms_olo). La cola
es exactamente los pedidos que Planificación ya corrió y el OMS todavía no procesó:

    WHERE planning_run_id IS NOT NULL     -- Planificación ya los corrió
      AND oms_processed_at IS NULL        -- el OMS aún no los priorizó

Esa columna es la ÚNICA fuente de verdad de activación. EventBridge/evento queda
como mejora futura con infra; NO es requisito de v1 y no bloquea. El OMS ya NO lee
de EXPEDICIONESCABECERA con TPEXES/TPEXSI='DISP' ni filtra por NUMEROVIAJEWMH:
ese filtro viejo quedó eliminado del contrato.

El número de viaje es `orders.numero_viaje` (formato 'YYYYMMDD-CCCC-NNN', CCCC = compañía eFlow), NO
wms_trip_number (columna eliminada, ADR-0004 de Planificación).

Modo mock vs live (patrón del backend): OMS_SOURCE=live consulta Aurora real (vía
el helper pg del Layer tms_common); por default (mock) sirve datos fijos sin tocar
nada, coherentes con el modelo v4.
"""

from __future__ import annotations

import os
from datetime import datetime, timezone

from models import PedidoCandidato, PedidoPK

# SQL de la cola v4: polling de columna sobre public.tbl_orders. Expone la llave EFLOW,
# numero_viaje, lead_time_days (dinámico), delivery_date, observaciones, scope.
_COLA_SELECT = """
SELECT o.eflow_id_almacen,
       o.eflow_id_compania,
       o.eflow_id_sucursal,
       o.eflow_id_expedicion,
       o.delivery_date,
       o.lead_time_days,
       o.numero_viaje,
       o.planning_run_id,
       o.oms_processed_at,
       o.dispatch_date,
       o.observaciones,
       o.delivery_zone,
       z.dias_anticipo,
       fc.customer_type,
       o.total_weight,
       o.total_volume,
       o.warehouse_id,
       w.country_id,
       o.customer_id,
       o.priority
FROM tbl_orders o
LEFT JOIN tbl_final_customers fc ON fc.id = o.final_customer_id
LEFT JOIN tbl_zones z ON z.id = o.tms_zone_id
LEFT JOIN tbl_warehouses w ON w.id = o.warehouse_id
WHERE o.planning_run_id IS NOT NULL
  AND o.oms_processed_at IS NULL
"""
_ORDEN = "ORDER BY o.delivery_date NULLS LAST"

COLA_SQL = _COLA_SELECT + _ORDEN + "\nLIMIT %s\n"

# Acciones manuales: el pedido se busca en TODA la cola (sin el tope del barrido) y por la
# llave EFLOW completa; el nº de expedición solo puede repetirse entre compañías/almacenes.
POR_LLAVES_SQL = _COLA_SELECT + """  AND (o.eflow_id_almacen, o.eflow_id_compania, o.eflow_id_sucursal, o.eflow_id_expedicion)
      IN (SELECT * FROM unnest(%s::text[], %s::text[], %s::text[], %s::text[]))
""" + _ORDEN

POR_VIAJE_SQL = _COLA_SELECT + "  AND o.numero_viaje = %s\n" + _ORDEN
# Priorizados y aun no liberados de una organizacion (agenda "Por liberar pronto" del Panel).
# Los filtros opcionales (almacen, cliente, pais, paises permitidos) se agregan en
# `priorizados_pendientes`; `%s` de cada filtro se llena en el mismo orden.
PRIORIZADOS_SQL = _COLA_SELECT + "  AND o.prioritization_run_id IS NOT NULL\n  AND o.organization_id = %s\n"


def _modo_live() -> bool:
    return os.environ.get("OMS_SOURCE", "mock") == "live"


def por_llaves(llaves: list[PedidoPK]) -> list[PedidoCandidato]:
    """Pedidos de la cola (planificados y sin liberar) con esas llaves EFLOW, sin límite.
    Una llave que no esté en la cola (ya liberada, sin plan o inexistente) no vuelve."""
    if not llaves:
        return []
    if _modo_live():
        from tms_common import pg

        columnas = [[getattr(k, campo) for k in llaves]
                    for campo in ("id_almacen", "id_compania", "id_sucursal", "id_expedicion")]
        return [_desde_fila(f) for f in pg.query(POR_LLAVES_SQL, columnas)]
    buscadas = set(llaves)
    return [p for p in _mock_candidatos() if p.pk in buscadas]


def por_viaje(numero_viaje: str) -> list[PedidoCandidato]:
    """Pedidos de la cola de un nº de viaje, sin límite."""
    if _modo_live():
        from tms_common import pg

        return [_desde_fila(f) for f in pg.query(POR_VIAJE_SQL, [numero_viaje])]
    return [p for p in _mock_candidatos() if p.numero_viaje == numero_viaje]


def priorizados_pendientes(organization_id: str, *, warehouse: str | None = None,
                           customer: str | None = None, country: str | None = None,
                           paises_permitidos=None) -> list[PedidoCandidato]:
    """Pedidos priorizados y aun no liberados de la organizacion, sin limite.
    `paises_permitidos`: None = todos los paises; tupla (posiblemente vacia) = solo esos.
    En mock devuelve la cola fija (sin filtros)."""
    if not _modo_live():
        return _mock_candidatos()
    from tms_common import pg
    sql, params = PRIORIZADOS_SQL, [organization_id]
    for clausula, valor in (("o.warehouse_id = %s::uuid", warehouse), ("o.customer_id = %s::uuid", customer),
                            ("w.country_id = %s::uuid", country)):
        if valor:
            sql += f"  AND {clausula}\n"
            params.append(valor)
    if paises_permitidos is not None:
        sql += "  AND w.country_id::text = ANY(%s)\n"
        params.append([str(p) for p in paises_permitidos])
    return [_desde_fila(f) for f in pg.query(sql + _ORDEN, params)]


def candidatos(*, limite: int = 100) -> list[PedidoCandidato]:
    """Devuelve la cola de pedidos candidatos a priorizar.

    En modo mock (default) sirve un dataset fijo; en `live` consulta public.tbl_orders
    con el filtro de polling (planning_run_id IS NOT NULL AND oms_processed_at IS NULL).
    """
    if _modo_live():
        from tms_common import pg  # import local: el esqueleto corre sin el Layer en tests

        filas = pg.query(COLA_SQL, [limite])
        return [_desde_fila(f) for f in filas]
    return _mock_candidatos()[:limite]


def _desde_fila(fila: dict) -> PedidoCandidato:
    """Mapea una fila de public.tbl_orders a PedidoCandidato (la llave EFLOW es la PK)."""
    return PedidoCandidato(
        id_almacen=fila["eflow_id_almacen"],
        id_compania=fila["eflow_id_compania"],
        id_sucursal=fila["eflow_id_sucursal"],
        id_expedicion=fila["eflow_id_expedicion"],
        fecha_expedicion_planificada=fila["delivery_date"],
        lead_time_days=fila.get("lead_time_days"),
        numero_viaje=fila.get("numero_viaje"),
        planning_run_id=fila.get("planning_run_id"),
        oms_processed_at=fila.get("oms_processed_at"),
        dispatch_date=fila.get("dispatch_date"),
        observaciones=fila.get("observaciones"),
        delivery_zone=fila.get("delivery_zone"),
        dias_anticipo=fila.get("dias_anticipo"),
        customer_type=fila.get("customer_type"),
        peso_total=fila.get("total_weight"),
        cubicaje_total=fila.get("total_volume"),
        country_id=fila.get("country_id"),
        warehouse_id=fila.get("warehouse_id"),
        customer_id=fila.get("customer_id"),
        priority=fila.get("priority"),
    )


def _mock_candidatos() -> list[PedidoCandidato]:
    """Dataset fijo del esqueleto: cubre los caminos que prueban las reglas.

    Todos traen planning_run_id (ya corridos por Planificación) y oms_processed_at
    NULL (aún no liberados): así reflejan la cola v4. Incluye: un pedido urgente
    (entrega mañana), uno con margen, uno sin viaje (dispatch NULL), y uno con
    observación de cliente retira. lead_time_days dinámico (uno NULL → default).

    Liberación (ADR-013 + política 2026-10-22), ancla 2026-10-01, dias_prep_picking=1:
    - 1001 (dispatch 2026-10-02) cae dentro de la ventana (10-01 >= 10-02 − 1d) → libera.
    - 1004 es cliente-retira → libera DE INMEDIATO (ignora la ventana).
    - 1002 (dispatch 2026-10-10) y 1003 (dispatch NULL → cae a delivery_date 2026-10-15)
      quedan FUERA de la ventana el 10-01; abren al avanzar el día.
    """
    _ = datetime(2026, 10, 1, 12, 0, tzinfo=timezone.utc)  # ancla temporal de referencia
    return [
        PedidoCandidato(
            id_almacen="0001", id_compania="0109", id_sucursal="0001", id_expedicion="1001",
            fecha_expedicion_planificada=datetime(2026, 10, 2, 0, 0, tzinfo=timezone.utc),
            lead_time_days=1, numero_viaje="20261002-001", planning_run_id="plan-2026-10-01-a",
            dispatch_date=datetime(2026, 10, 2, 0, 0, tzinfo=timezone.utc),
            observaciones="Entregar en recepción", delivery_zone="GAM", customer_type="MAYOREO",
            peso_total=120.5, cubicaje_total=1.2,
            country_id="cr", warehouse_id="w1", customer_id="cofersa",
        ),
        PedidoCandidato(
            id_almacen="0001", id_compania="0109", id_sucursal="0001", id_expedicion="1002",
            fecha_expedicion_planificada=datetime(2026, 10, 10, 0, 0, tzinfo=timezone.utc),
            lead_time_days=3, numero_viaje="20261010-002", planning_run_id="plan-2026-10-01-a",
            dispatch_date=datetime(2026, 10, 10, 0, 0, tzinfo=timezone.utc),
            observaciones=None, delivery_zone="Guanacaste", customer_type="TIENDA",
            peso_total=None, cubicaje_total=None,
            country_id="cr", warehouse_id="w1", customer_id="epa",
        ),
        PedidoCandidato(
            id_almacen="0002", id_compania="0109", id_sucursal="0001", id_expedicion="1003",
            fecha_expedicion_planificada=datetime(2026, 10, 15, 0, 0, tzinfo=timezone.utc),
            lead_time_days=None, numero_viaje=None, planning_run_id="plan-2026-10-01-a",
            observaciones="", delivery_zone="GAM", customer_type="MAYOREO",
            peso_total=None, cubicaje_total=None,
            country_id="cr", warehouse_id="w2", customer_id="cofersa",
        ),
        PedidoCandidato(
            id_almacen="0001", id_compania="0109", id_sucursal="0001", id_expedicion="1004",
            fecha_expedicion_planificada=datetime(2026, 10, 8, 0, 0, tzinfo=timezone.utc),
            lead_time_days=2, numero_viaje="20261008-004", planning_run_id="plan-2026-10-01-a",
            dispatch_date=datetime(2026, 10, 8, 0, 0, tzinfo=timezone.utc),
            observaciones="El cliente retira en bodega el viernes", delivery_zone="La Fortuna",
            customer_type="TIENDA", peso_total=50.0, cubicaje_total=0.4,
            country_id="cr", warehouse_id="w1", customer_id="epa",
        ),
    ]
