"""Pedidos que SALIERON de la cola de eFlow: los saca de la bandeja en `orders`.

La ingesta solo trae la cola DISP/DISP; si eFlow despacha, cierra o mete a un viaje
un pedido, deja de venir y en `orders` quedaba DISP/DISP para siempre (bandeja con
pedidos viejos). Aquí: los DISP/DISP de Aurora que NO están en la cola que devolvió el
API de ePRAC (ObtenerExpediciones, misma ventana que la ingesta) pasan a
wms_situation = SITUACION_FUERA. Si vuelven a la cola, la ingesta los repone en DISP/DISP.
Solo pedidos NO liberados: lo liberado por el OMS queda como lo dejó el OMS.
Read-only contra eFlow (y nunca por SQL).

ponytail: el API no tiene lectura por llave (pregunta 8 a ePRAC), así que no se sabe el
estado real del que salió: se marca FUERA. Y la ventana del API es por fecha de creación:
un pedido que sigue DISP/DISP pero se creó antes de EFLOW_API_DIAS_ATRAS también sale de
la bandeja (la ingesta tampoco lo ve). Upgrade: GET por llave de ePRAC para copiar su
TPEXES/TPEXSI real, o subir EFLOW_API_DIAS_ATRAS.
"""

from tms_common import pg

SITUACION_FUERA = "FUERA"

_EN_BANDEJA = """
SELECT eflow_id_expedicion AS exp, eflow_id_compania AS cia
FROM tbl_orders
WHERE organization_id = %s AND eflow_id_expedicion IS NOT NULL
  AND wms_status = 'DISP' AND wms_situation = 'DISP' AND oms_processed_at IS NULL"""

_UPD = """
UPDATE tbl_orders SET wms_situation = %s, updated_at = now()
WHERE organization_id = %s AND eflow_id_expedicion = %s AND eflow_id_compania = %s
  AND wms_status = 'DISP' AND wms_situation = 'DISP' AND oms_processed_at IS NULL"""


def refrescar(org: str, en_cola: set[tuple[str, str]]) -> int:
    """Marca FUERA los pedidos DISP/DISP de `org` que no están en `en_cola`
    {(expedición, compañía)} = la cola completa que devolvió el API. Devuelve cuántos."""
    fuera = [(r["exp"], r["cia"]) for r in pg.query(_EN_BANDEJA, [org])
             if (str(r["exp"]), str(r["cia"])) not in en_cola]
    for exp, cia in fuera:
        pg.query(_UPD, [SITUACION_FUERA, org, exp, cia])
    return len(fuera)
