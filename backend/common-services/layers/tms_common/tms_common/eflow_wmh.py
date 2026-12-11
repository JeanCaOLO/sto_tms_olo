"""Viajes WMH por el API de ePRAC (v3.5.1.1): CrearViajeWmh y AnularViajeWmh.

AsignarNumeroViajeWMH solo acepta viajes que ya existen en WMH (journeyId correlativo que asigna WMH), así que
el TMS crea el viaje primero y asigna el journeyId devuelto. Probado contra QA el 2026-12-11.
"""

from __future__ import annotations

import logging
import os

from tms_common import eflow_api
from tms_common.eflow_api import EflowApiError

log = logging.getLogger(__name__)
DESCRIPCION_MAX = 80
# ponytail: `admin` es el único código que WMH QA aceptó; ePRAC debe dar un usuario propio del TMS (EFLOW_WMH_USUARIO).
USUARIO_DEFAULT = "admin"


def _usuario() -> str:
    return os.environ.get("EFLOW_WMH_USUARIO", "").strip() or USUARIO_DEFAULT


def _post(ruta: str, cuerpo: dict) -> dict:
    status, body = eflow_api._autenticado("POST", ruta, cuerpo)
    if status != 200 or not body.get("success"):
        raise EflowApiError(f"{ruta} falló (HTTP {status}): {body.get('message')}", status, body.get("errors"))
    return body.get("data") or {}


def crear_viaje(descripcion: str) -> int | None:
    """Crea el viaje en WMH (situación DISP) y devuelve su journeyId. None si EFLOW_API_WRITE=off."""
    if not eflow_api.escritura_habilitada():
        log.warning("EFLOW_API_WRITE=off: no se crea el viaje WMH %s", descripcion)
        return None
    data = _post("/Wmh/CrearViajeWmh", {"description": descripcion[:DESCRIPCION_MAX],
                                        "createdBy": _usuario(), "situation": "DISP"})
    return int(data["journeyId"])


def anular_viaje(journey_id: int) -> None:
    """Anula el viaje (INVALIDATED). WMH lo rechaza si tiene órdenes (VIAJE_CON_ORDENES)."""
    _post("/Wmh/AnularViajeWmh", {"journeyId": journey_id})
