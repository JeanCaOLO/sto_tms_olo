"""Asignar camión y chofer a mano a un viaje planificado (reunión 2026-12-17).

Es la excepción para los viajes que quedaron sin camión: el coordinador elige uno de los
camiones libres ese día (uno por uno, por viaje) y confirma con su código de 4 dígitos
(sql/82). Al asignarlo, el viaje toma también un chofer libre del transportista del camión.
"""

import hashlib
import hmac
import re
import secrets

import bitacora
import plan_builder
from tms_common import pg
from tms_common.errors import HttpError

CODIGO = re.compile(r"^\d{4}$")
MAX_FALLOS = 5
MINUTOS_BLOQUEO = 15
_ITERACIONES = 200_000


def hash_codigo(codigo: str) -> str:
    sal = secrets.token_hex(16)
    h = hashlib.pbkdf2_hmac("sha256", codigo.encode(), bytes.fromhex(sal), _ITERACIONES).hex()
    return f"pbkdf2${_ITERACIONES}${sal}${h}"


def codigo_correcto(codigo: str, guardado: str) -> bool:
    try:
        _, iters, sal, h = guardado.split("$")
        calc = hashlib.pbkdf2_hmac("sha256", codigo.encode(), bytes.fromhex(sal), int(iters)).hex()
    except ValueError:
        return False
    return hmac.compare_digest(calc, h)


def verificar_codigo(app_user_id: str, codigo: str) -> None:
    """403 si el usuario no es coordinador, el código no coincide o está bloqueado. Los fallos
    se guardan (se confirman aunque luego se rechace) y al MAX_FALLOS se bloquea un rato."""
    if not CODIGO.match(codigo or ""):
        raise HttpError(400, "El código de coordinador son 4 dígitos")

    def trabajo(run):
        filas = run("""SELECT codigo_hash, fallos, bloqueado_hasta > now() AS bloqueado
                       FROM tbl_planif_coordinadores WHERE app_user_id = %s FOR UPDATE""", [app_user_id])
        if not filas:
            return "no_coordinador"
        c = filas[0]
        if c["bloqueado"]:
            return "bloqueado"
        if codigo_correcto(codigo, c["codigo_hash"]):
            run("UPDATE tbl_planif_coordinadores SET fallos = 0, bloqueado_hasta = NULL WHERE app_user_id = %s",
                [app_user_id])
            return "ok"
        fallos = c["fallos"] + 1
        if fallos >= MAX_FALLOS:
            run("""UPDATE tbl_planif_coordinadores SET fallos = 0, updated_at = now(),
                   bloqueado_hasta = now() + make_interval(mins => %s) WHERE app_user_id = %s""",
                [MINUTOS_BLOQUEO, app_user_id])
            return "bloqueado"
        run("UPDATE tbl_planif_coordinadores SET fallos = %s, updated_at = now() WHERE app_user_id = %s",
            [fallos, app_user_id])
        return "incorrecto"

    resultado = pg.run_in_transaction(trabajo)
    if resultado == "no_coordinador":
        raise HttpError(403, "Solo un coordinador con código puede asignar camión")
    if resultado == "bloqueado":
        raise HttpError(403, f"Código bloqueado por intentos fallidos; prueba en {MINUTOS_BLOQUEO} minutos")
    if resultado == "incorrecto":
        raise HttpError(403, "Código de coordinador incorrecto")


_VIAJE = """
SELECT t.id::text AS id, t.status, t.delivery_zone, t.vehicle_id::text AS vehicle_id, t.driver_id::text AS driver_id,
       t.numero_viaje, t.total_weight::float AS peso, t.total_volume::float AS volumen,
       p.plan_date::text AS d, p.country_id::text AS country
FROM tbl_plan_trips t JOIN tbl_route_plans p ON p.id = t.plan_id
WHERE t.id = %s AND p.organization_id = %s"""

# Camiones activos del país del plan (propios y terceros activos) con cuántos viajes tienen ese
# día: se puede elegir uno ocupado para una segunda vuelta cuando se desocupe (reunión 2026-12-17).
# Libres primero, luego propios y de mayor a menor capacidad.
_DISPONIBLES = """
SELECT * FROM (
SELECT v.id::text AS id, v.plate, v.capacity_weight::float AS cw, v.capacity_volume::float AS cv,
       v.carrier_id::text AS carrier_id, v.vehicle_type,
       (v.carrier_id IS NULL OR COALESCE(ca.is_flota_propia, false)) AS propio, ca.name AS transportista,
       (SELECT count(*) FROM tbl_plan_trips t JOIN tbl_route_plans p ON p.id = t.plan_id
        WHERE t.vehicle_id = v.id AND p.plan_date = %s::date AND t.status <> 'cancelled' AND t.id <> %s)::int AS viajes_del_dia
FROM tbl_vehicles v
LEFT JOIN tbl_carriers ca ON ca.id = v.carrier_id
WHERE v.organization_id = %s AND v.status = 'active' AND COALESCE(ca.status, 'active') = 'active'
  AND v.capacity_weight IS NOT NULL AND v.capacity_volume IS NOT NULL
  AND COALESCE(v.country_id, ca.country_id) = %s
) c ORDER BY viajes_del_dia > 0, propio DESC, cw DESC, plate"""


# Choferes que pueden ir en un camión: de OLO (flota propia del país) si el camión es propio, o del
# transportista del camión si es tercero (el tercero pone camión y chofer). Con cuántos viajes tienen
# ese día; libres primero y, dentro, los que tienen la app (sin app no ven el viaje).
_CHOFERES_DEL_CAMION = """
SELECT * FROM (
SELECT d.id::text AS id, d.full_name, d.code, d.app_user_id IS NOT NULL AS con_app,
       (SELECT count(*) FROM tbl_plan_trips t JOIN tbl_route_plans p ON p.id = t.plan_id
        WHERE t.driver_id = d.id AND p.plan_date = %s::date AND t.status <> 'cancelled' AND t.id <> %s)::int AS viajes_del_dia
FROM tbl_drivers d
JOIN tbl_carriers ca ON ca.id = d.carrier_id
WHERE d.organization_id = %s AND d.status = 'active' AND COALESCE(ca.status, 'active') = 'active'
  AND CASE WHEN %s THEN COALESCE(ca.is_flota_propia, false) AND ca.country_id = %s
           ELSE d.carrier_id::text = %s END
) c ORDER BY viajes_del_dia > 0, con_app DESC, full_name"""

_CAMION_DEL_VIAJE = """
SELECT v.id::text AS id, v.plate, v.carrier_id::text AS carrier_id,
       (v.carrier_id IS NULL OR COALESCE(ca.is_flota_propia, false)) AS propio
FROM tbl_vehicles v LEFT JOIN tbl_carriers ca ON ca.id = v.carrier_id WHERE v.id = %s"""


def _viaje(run, org: str, trip_id: str) -> dict:
    filas = run(_VIAJE, [trip_id, org])
    if not filas:
        raise HttpError(404, "Viaje no encontrado")
    return filas[0]


def _editable(v: dict) -> None:
    if v["status"] != "pending":
        raise HttpError(409, "El viaje ya salió o se canceló: no se le cambian camión ni chofer")
    if v["delivery_zone"] == plan_builder.ZONA_RETIRA:
        raise HttpError(409, "Los pedidos de cliente retira no llevan camión ni chofer")


def _choferes(run, org: str, v: dict, cam: dict) -> list[dict]:
    return run(_CHOFERES_DEL_CAMION, [v["d"], v["id"], org, cam["propio"], v["country"], cam["carrier_id"] or ""])


def disponibles(org: str, trip_id: str) -> dict:
    """El viaje (peso, volumen) y los camiones que se le pueden asignar."""
    v = _viaje(pg.query, org, trip_id)
    camiones = pg.query(_DISPONIBLES, [v["d"], trip_id, org, v["country"]])
    return {"viaje": {k: v[k] for k in ("id", "numero_viaje", "peso", "volumen", "vehicle_id")}, "camiones": camiones}


def choferes(org: str, trip_id: str, vehicle_id: str | None) -> list[dict]:
    """Choferes para el camión elegido (o el que ya tiene el viaje)."""
    v = _viaje(pg.query, org, trip_id)
    cam_id = vehicle_id or v["vehicle_id"]
    filas = pg.query(_CAMION_DEL_VIAJE, [cam_id]) if cam_id else []
    if not filas:
        raise HttpError(400, "El viaje no tiene camión: elige primero el camión")
    return _choferes(pg.query, org, v, filas[0])


def _chofer_valido(run, org: str, v: dict, cam: dict, driver_id: str) -> str:
    if not any(c["id"] == driver_id for c in _choferes(run, org, v, cam)):
        raise HttpError(409, "Ese chofer no es del transportista del camión (o no está activo)")
    return driver_id


def asignar(org: str, app_user_id: str, trip_id: str, vehicle_id: str, codigo: str,
            driver_id: str | None = None, con_chofer: bool = True) -> dict:
    """Asigna camión y, en la misma acción, chofer: el elegido (driver_id), uno libre automático
    (con_chofer y sin driver_id) o ninguno por ahora (con_chofer=False)."""
    verificar_codigo(app_user_id, codigo)

    def trabajo(run):
        v = _viaje(run, org, trip_id)
        run("SELECT 1 FROM tbl_plan_trips WHERE id = %s FOR UPDATE", [trip_id])
        _editable(v)
        cam = next((c for c in run(_DISPONIBLES, [v["d"], trip_id, org, v["country"]]) if c["id"] == vehicle_id), None)
        if cam is None:
            raise HttpError(409, "Ese camión no está activo en el país del viaje")
        if not con_chofer:
            chofer = None
        elif driver_id:
            chofer = _chofer_valido(run, org, v, cam, driver_id)
        else:
            chofer = plan_builder.chofer_para(cam, plan_builder.choferes_libres(run, org, v["country"], v["d"]))
        run("""UPDATE tbl_plan_trips SET vehicle_id = %s, vehicle_plate = %s, vehicle_capacity_weight = %s,
                 vehicle_capacity_volume = %s, is_owned = %s, driver_id = %s, updated_at = now() WHERE id = %s""",
            [cam["id"], cam["plate"], cam["cw"], cam["cv"], cam["propio"], chofer, trip_id])
        return {"viaje": v, "camion": cam, "chofer": chofer}

    r = pg.run_in_transaction(trabajo)
    bitacora.registrar("planif_asignar_camion", f"Camión {r['camion']['plate']} asignado al viaje {r['viaje']['numero_viaje']}",
                       detail={"trip_id": trip_id, "anterior": r["viaje"]["vehicle_id"], "vehicle_id": vehicle_id,
                               "driver_id": r["chofer"]}, actor=app_user_id)
    return {"trip_id": trip_id, "vehicle_plate": r["camion"]["plate"], "driver_id": r["chofer"]}


def asignar_chofer(org: str, app_user_id: str, trip_id: str, driver_id: str, codigo: str) -> dict:
    """Asigna a mano el chofer de un viaje que ya tiene camión."""
    verificar_codigo(app_user_id, codigo)

    def trabajo(run):
        v = _viaje(run, org, trip_id)
        run("SELECT 1 FROM tbl_plan_trips WHERE id = %s FOR UPDATE", [trip_id])
        _editable(v)
        filas = run(_CAMION_DEL_VIAJE, [v["vehicle_id"]]) if v["vehicle_id"] else []
        if not filas:
            raise HttpError(409, "El viaje no tiene camión: asigna primero el camión")
        chofer = _chofer_valido(run, org, v, filas[0], driver_id)
        run("UPDATE tbl_plan_trips SET driver_id = %s, updated_at = now() WHERE id = %s", [chofer, trip_id])
        return v

    v = pg.run_in_transaction(trabajo)
    bitacora.registrar("planif_asignar_chofer", f"Chofer asignado al viaje {v['numero_viaje']}",
                       detail={"trip_id": trip_id, "anterior": v["driver_id"], "driver_id": driver_id}, actor=app_user_id)
    return {"trip_id": trip_id, "driver_id": driver_id}
