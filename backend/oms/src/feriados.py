"""Carga de feriados para el barrido y las acciones manuales del OMS.

Lee `tbl_holidays` (tabla compartida con Planificación; el OMS solo hace SELECT) UNA vez
por corrida, solo los de `kind = 'oficial'`, en un rango acotado alrededor de hoy.
Devuelve un dict `country_id -> set[date]`. En modo mock (sin base) devuelve vacío.
"""
from __future__ import annotations

import os
from datetime import date, datetime, timedelta, timezone

DIAS_ATRAS = 15
DIAS_ADELANTE = 60
UTC_MENOS_6 = timezone(timedelta(hours=-6))  # Costa Rica no tiene horario de verano

FERIADOS_SQL = """
SELECT country_id::text AS country_id, holiday_date
FROM tbl_holidays
WHERE kind = 'oficial'
  AND country_id::text = ANY(%s)
  AND holiday_date BETWEEN %s AND %s
"""


def hoy_cr() -> date:
    """Fecha de hoy en hora de Costa Rica (UTC−6 fijo)."""
    return datetime.now(UTC_MENOS_6).date()


def cargar(paises, hoy: date) -> dict[str, set[date]]:
    """Feriados oficiales de los `paises` (ids; None se ignora) en [hoy−15, hoy+60]."""
    ids = sorted({str(p) for p in paises if p is not None})
    if not ids or os.environ.get("OMS_SOURCE", "mock") != "live":
        return {}
    from tms_common import pg  # import local: el esqueleto corre sin el Layer en tests
    filas = pg.query(FERIADOS_SQL, [ids, hoy - timedelta(days=DIAS_ATRAS), hoy + timedelta(days=DIAS_ADELANTE)])
    resultado: dict[str, set[date]] = {}
    for fila in filas:
        resultado.setdefault(fila["country_id"], set()).add(fila["holiday_date"])
    return resultado


def de_pedido(feriados_por_pais: dict[str, set[date]], country_id) -> set[date]:
    """No laborables del país del pedido (vacío si no hay país o no hay feriados)."""
    if country_id is None:
        return set()
    return feriados_por_pais.get(str(country_id), set())
