"""Fin de la ventana de planificación contado en días de trabajo (reunión 2026-12-21).

Día de trabajo = lunes a sábado que no está en `tbl_holidays` del país del almacén. Se saltan
los dos tipos de la tabla (oficial y cierre_operacion, decisión de operación). La tabla la
mantiene el OMS; el cálculo es propio de Planificación (el OMS cuenta hacia atrás, otra regla).

La ventana es (hoy, fin]: desde mañana hasta el N-ésimo día de trabajo, con los domingos y
feriados de en medio incluidos (la fecha de entrega no se mueve: si dice domingo, se entrega
el domingo y hay que armarle viaje). La bandeja muestra lo que queda después de `fin`.
"""

HOY_CR = "(now() AT TIME ZONE 'America/Costa_Rica')::date"


def fin_ventana_sql(almacen: str, n: int, hoy: str = HOY_CR) -> str:
    """Expresión SQL con la fecha del n-ésimo día de trabajo después de `hoy` en el país del
    almacén. `almacen` y `hoy` son expresiones SQL (columna o placeholder). ponytail: busca en
    los 60 días siguientes; alcanza salvo un mes entero de feriados."""
    return f"""(SELECT d::date FROM generate_series({hoy} + 1, {hoy} + 60, interval '1 day') d
     WHERE extract(isodow FROM d) <> 7
       AND NOT EXISTS (SELECT 1 FROM tbl_holidays h JOIN tbl_warehouses hw ON hw.country_id = h.country_id
                       WHERE hw.id = {almacen} AND h.holiday_date = d::date)
     ORDER BY d OFFSET {int(n) - 1} LIMIT 1)"""
