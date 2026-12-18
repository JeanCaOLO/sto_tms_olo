"""Alertas de viajes sin camión o sin chofer (reunión 2026-12-17).

Sin chofer el viaje no aparece en la app del chofer; con flota propia el chofer es de OLO y,
mientras OLO tenga pocos choferes cargados, la mayoría de los viajes propios queda sin chofer.

Viajes pendientes sin camión o sin chofer (no cliente-retira) que salen en los próximos DIAS_AVISO días:
amarillo antes del día de salida, rojo el día de salida (o si ya pasó y siguen sin camión,
mientras no haya pasado la entrega). Salida = entrega − lead_time_days, como en el OMS.
"""

from tms_common import pg

DIAS_AVISO = 2

_SQL = """
SELECT t.id::text AS trip_id, t.numero_viaje, t.delivery_zone, p.plan_date::text AS delivery_date,
       CASE WHEN t.vehicle_id IS NULL THEN 'camion' ELSE 'chofer' END AS falta,
       (p.plan_date - COALESCE(t.lead_time_days, 0))::text AS salida,
       (p.plan_date - COALESCE(t.lead_time_days, 0) - h.hoy)::int AS dias,
       (SELECT count(*) FROM tbl_plan_stops s WHERE s.trip_id = t.id)::int AS pedidos
FROM tbl_plan_trips t
JOIN tbl_route_plans p ON p.id = t.plan_id
CROSS JOIN (SELECT (now() AT TIME ZONE 'America/Costa_Rica')::date AS hoy) h
WHERE p.organization_id = %s AND t.status = 'pending' AND (t.vehicle_id IS NULL OR t.driver_id IS NULL)
  AND COALESCE(t.delivery_zone, '') <> 'RETIRA'
  AND p.plan_date >= h.hoy
  AND p.plan_date - COALESCE(t.lead_time_days, 0) <= h.hoy + %s::int{paises}
ORDER BY dias, t.numero_viaje"""


def listar(org: str, paises: tuple[str, ...] | None) -> list[dict]:
    filtro, extra = ("", []) if paises is None else (" AND p.country_id::text = ANY(%s)", [list(paises)])
    filas = pg.query(_SQL.format(paises=filtro), [org, DIAS_AVISO, *extra])
    return [{**f, "nivel": "rojo" if f["dias"] <= 0 else "amarillo"} for f in filas]
