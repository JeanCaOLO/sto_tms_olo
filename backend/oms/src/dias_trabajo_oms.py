"""Días de trabajo del OMS (funciones puras, sin base de datos).

La bodega no prepara pedidos en domingo ni en feriado; el sábado sí se trabaja.
El OMS libera un pedido N días de TRABAJO antes de la salida. Este cálculo es propio
del OMS: de Planificación solo se comparte la tabla `tbl_holidays` (que carga
`feriados.py`), no el código.
"""
from __future__ import annotations

from datetime import date, timedelta

DOMINGO = 6  # date.weekday(): lunes = 0 ... domingo = 6


def es_dia_trabajo(fecha: date, no_laborables: set[date]) -> bool:
    """Falso si `fecha` es domingo o está en `no_laborables`."""
    return fecha.weekday() != DOMINGO and fecha not in no_laborables


def n_dias_trabajo_antes(fecha: date, n: int, no_laborables: set[date]) -> date:
    """Retrocede desde `fecha` contando solo días de trabajo.

    Con `n = 0` devuelve `fecha` tal cual, aunque no sea día de trabajo. Con `n > 0`
    el resultado siempre es un día de trabajo.
    """
    actual = fecha
    pendientes = n
    while pendientes > 0:
        actual -= timedelta(days=1)
        if es_dia_trabajo(actual, no_laborables):
            pendientes -= 1
    return actual
