"""Buscador de viajes de Planificación: por nº de viaje del TMS (o parte) o por el código de la ruta
de tracking/liquidación "VJ-AAAAMMDD-XXXXXXXX" (fecha del plan + 8 primeros caracteres del id del viaje).
Devuelve la fecha y la zona para ubicarlo en la matriz."""

import re

from tms_common import pg
from tms_common.errors import HttpError

_VJ = re.compile(r"^VJ-(\d{4})(\d{2})(\d{2})-([0-9A-F]{8})$", re.IGNORECASE)
MAX = 10

_SQL = """
SELECT t.id::text AS trip_id, t.numero_viaje, t.delivery_zone, p.plan_date::text AS delivery_date, t.status
FROM tbl_plan_trips t JOIN tbl_route_plans p ON p.id = t.plan_id
WHERE p.organization_id = %s AND {cond}{paises}
ORDER BY p.plan_date DESC, t.numero_viaje LIMIT {max}"""


def buscar(org: str, texto: str, paises: tuple[str, ...] | None) -> list[dict]:
    texto = (texto or "").strip()
    if len(texto) < 3:
        raise HttpError(400, "Escribe al menos 3 caracteres del nº de viaje")
    vj = _VJ.match(texto)
    if vj:
        cond, params = "p.plan_date = %s::date AND t.id::text LIKE %s", [f"{vj[1]}-{vj[2]}-{vj[3]}", vj[4].lower() + "%"]
    else:
        cond, params = "t.numero_viaje ILIKE %s", ["%" + texto.replace("%", "").replace("_", r"\_") + "%"]
    filtro, extra = ("", []) if paises is None else (" AND p.country_id::text = ANY(%s)", [list(paises)])
    return pg.query(_SQL.format(cond=cond, paises=filtro, max=MAX), [org, *params, *extra])
