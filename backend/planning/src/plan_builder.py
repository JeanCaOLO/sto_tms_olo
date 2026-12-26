"""Planificador: arma viajes sobre `orders` (eFlow ya ingestado) por CAPACIDAD
real del camión y los PERSISTE en route_plans/plan_trips/plan_stops.

Reemplaza el agrupamiento fijo de la demo: los pedidos de una zona se consolidan
en la flota propia (vehicles) por peso/volumen con margen legal CR, no por un
número fijo de paradas. Idempotente: re-planificar un día borra lo no liberado y lo
reconstruye con la cola vigente (replan); lo ya liberado a eFlow no se toca.

Qué pedido va en qué camión y en qué orden lo decide `motor_ruteo`; aquí solo se
leen los pedidos y la flota, y se persiste lo que el motor devuelve.
"""

import json
import logging
import sys
import time
import uuid

import costos
import motor_ruteo
import recolectas
import tiempo_salida
import viajes_liberados
from ruta_geo import sede_de
from tms_common import eflow_api, eflow_wmh, pg

# Coordenadas del punto de entrega por defecto del cliente destino (tbl_delivery_points →
# tbl_addresses). Respaldo cuando eFlow no trae lat/lng en el pedido: Venezuela carga sus
# ~20 mil puntos geocodificados por CSV (backend/local/ingest_delivery_points.py).
PUNTO_ENTREGA = """
LEFT JOIN LATERAL (
  SELECT a.latitude, a.longitude FROM tbl_delivery_points dp JOIN tbl_addresses a ON a.id = dp.address_id
  WHERE dp.final_customer_id = o.final_customer_id AND dp.active AND a.latitude IS NOT NULL AND a.longitude IS NOT NULL
  ORDER BY dp.is_default DESC, dp.created_at LIMIT 1) pe ON true
"""

_ORDERS = """
SELECT o.id, o.order_number, o.delivery_city,
       COALESCE(NULLIF(o.delivery_zone, ''), tz.code) AS delivery_zone,  -- sin ruta de eFlow (API): zona TMS por geocerca
       COALESCE(o.delivery_latitude, pe.latitude)::float AS lat,
       COALESCE(o.delivery_longitude, pe.longitude)::float AS lng,
       o.total_weight::float AS weight, o.total_volume::float AS volume, o.priority,
       o.final_customer_id, fc.name AS customer_name, fc.customer_type, o.es_cliente_retira,
       o.eflow_id_compania, o.eflow_id_almacen, o.eflow_id_sucursal, o.eflow_id_expedicion
FROM tbl_orders o
LEFT JOIN tbl_final_customers fc ON fc.id = o.final_customer_id
LEFT JOIN tbl_zones tz ON tz.id = o.tms_zone_id
""" + PUNTO_ENTREGA + """
WHERE o.organization_id = %s AND o.warehouse_id = %s AND o.customer_id = %s
  AND o.eflow_id_expedicion IS NOT NULL
  AND o.wms_status = 'DISP' AND o.wms_situation = 'DISP'
  AND o.delivery_date = %s::date AND """ + viajes_liberados.fuera_de_congelados("o.id") + """
ORDER BY COALESCE(NULLIF(o.delivery_zone, ''), tz.code, 'ZZZ'), o.priority NULLS LAST, o.total_weight DESC NULLS LAST
"""

# Flota propia DEL PAÍS del almacén: un plan de Venezuela no usa camiones de Costa Rica.
# Propia = sin transportista, o de un transportista marcado como flota propia
# (tbl_carriers.is_flota_propia, sql/08): la pantalla de vehículos siempre pide
# transportista. País = el del vehículo (sql/71) o, si no lo tiene, el del transportista.
_FLOTA = """
SELECT v.id, v.plate, v.capacity_weight::float AS cw, v.capacity_volume::float AS cv, v.carrier_id::text AS carrier_id
FROM tbl_vehicles v
LEFT JOIN tbl_carriers ca ON ca.id = v.carrier_id
WHERE v.organization_id = %s AND v.status = 'active'
  AND (v.carrier_id IS NULL OR ca.is_flota_propia)
  AND v.capacity_weight IS NOT NULL AND v.capacity_volume IS NOT NULL
  AND COALESCE(v.country_id, ca.country_id) = (SELECT w.country_id FROM tbl_warehouses w WHERE w.id = %s)
ORDER BY v.capacity_weight DESC, v.plate
"""

# Camiones de transportistas TERCEROS del país del almacén (fase 6, USAR_TERCEROS=si): segunda
# opción del solver cuando la flota propia ya tiene viaje ese día.
_TERCEROS = """
SELECT v.id, v.plate, v.capacity_weight::float AS cw, v.capacity_volume::float AS cv, false AS propio,
       v.carrier_id::text AS carrier_id, v.vehicle_type
FROM tbl_vehicles v
JOIN tbl_carriers ca ON ca.id = v.carrier_id
WHERE v.organization_id = %s AND v.status = 'active' AND NOT COALESCE(ca.is_flota_propia, false)
  AND COALESCE(ca.status, 'active') = 'active'
  AND v.capacity_weight IS NOT NULL AND v.capacity_volume IS NOT NULL
  AND COALESCE(v.country_id, ca.country_id) = (SELECT w.country_id FROM tbl_warehouses w WHERE w.id = %s)
ORDER BY v.capacity_weight DESC, v.plate
"""


def flota_del_almacen(org: str, warehouse: str, solo_terceros: bool = False) -> list[dict]:
    """Flota propia del país del almacén y, con USAR_TERCEROS=si, los terceros (propio=False).
    Con `solo_terceros` (compañía que nunca va en flota propia, ver costos.solo_terceros) solo
    los terceros, con o sin el interruptor."""
    if solo_terceros:
        return [dict(c) for c in pg.query(_TERCEROS, [org, warehouse])]
    flota = [{**c, "propio": True} for c in pg.query(_FLOTA, [org, warehouse])]
    if costos.usar_terceros():
        flota += [dict(c) for c in pg.query(_TERCEROS, [org, warehouse])]
    return flota


# Sede del almacén: de dónde salen los camiones y con qué mapa se miden (ruta_geo.sede_de).
_ALMACEN = """
SELECT w.latitude::float AS lat, w.longitude::float AS lng, c.code AS pais
FROM tbl_warehouses w JOIN tbl_countries c ON c.id = w.country_id
WHERE w.id = %s
"""


def sede_del_almacen(warehouse: str, pedidos: list[dict]):
    filas = pg.query(_ALMACEN, [warehouse])
    a = filas[0] if filas else {"lat": None, "lng": None, "pais": None}
    return sede_de(a["pais"], a["lat"], a["lng"], pedidos)


# Camiones que ya tienen viaje ese día en el almacén (viajes congelados de esta compañía y
# planes de las otras): el motor usa primero los libres. ponytail: aproxima "el mismo día"
# por fecha de entrega (plan_date), no por fecha de salida; hacerlo por salida exige conocer
# el T-n del viaje nuevo antes de armarlo.
_USOS_DEL_DIA = """
SELECT t.vehicle_id::text AS id, count(*) AS n
FROM tbl_plan_trips t JOIN tbl_route_plans p ON p.id = t.plan_id
WHERE p.organization_id = %s AND p.warehouse_id = %s AND p.plan_date = %s::date
  AND t.vehicle_id IS NOT NULL AND t.status <> 'cancelled'
GROUP BY t.vehicle_id
"""


def usos_del_dia(run, org: str, warehouse: str, fecha: str) -> dict:
    return {r["id"]: r["n"] for r in run(_USOS_DEL_DIA, [org, warehouse, fecha])}


# Choferes activos sin viaje ese día (en ningún almacén), primero los que tienen la app enlazada:
# la app del chofer solo muestra los viajes con su driver_id (reunión 2026-12-17). Grupo: el
# transportista tercero, o PROPIA para los choferes de flota propia del país (los camiones propios
# suelen no tener transportista cargado). ponytail: no mira el tipo de licencia contra el camión;
# agregarlo cuando la flota tenga ese dato cargado.
_CHOFERES_LIBRES = """
SELECT d.id::text AS id, CASE WHEN ca.is_flota_propia THEN 'PROPIA' ELSE d.carrier_id::text END AS grupo
FROM tbl_drivers d
JOIN tbl_carriers ca ON ca.id = d.carrier_id
WHERE d.organization_id = %s AND d.status = 'active' AND COALESCE(ca.status, 'active') = 'active'
  AND (NOT COALESCE(ca.is_flota_propia, false) OR ca.country_id = %s)
  AND NOT EXISTS (SELECT 1 FROM tbl_plan_trips t JOIN tbl_route_plans p ON p.id = t.plan_id
                  WHERE t.driver_id = d.id AND p.plan_date = %s::date AND t.status <> 'cancelled')
ORDER BY d.app_user_id IS NULL, d.code, d.full_name
"""


def choferes_libres(run, org: str, country: str, fecha: str) -> dict:
    """Grupo (transportista tercero o PROPIA) → ids de sus choferes libres ese día, en orden."""
    libres: dict = {}
    for r in run(_CHOFERES_LIBRES, [org, country, fecha]):
        libres.setdefault(r.get("grupo"), []).append(r["id"])
    return libres


def chofer_para(veh: dict | None, libres: dict | None) -> str | None:
    """Saca un chofer libre para el camión (de su transportista, o de flota propia si es propio);
    None si no hay camión o no quedan."""
    if not veh or libres is None:
        return None
    cola = libres.get("PROPIA" if veh.get("propio", True) else veh.get("carrier_id"))
    return cola.pop(0) if cola else None


# Viajes con camión y sin chofer de hoy en adelante: los ya liberados (que el replan no re-arma)
# o los que se quedaron sin chofer libre. Los completa la corrida de fondo.
_SIN_CHOFER = """
SELECT t.id::text AS id, p.organization_id::text AS org, p.country_id::text AS country, p.plan_date::text AS d,
       v.carrier_id::text AS carrier_id, (v.carrier_id IS NULL OR COALESCE(ca.is_flota_propia, false)) AS propio
FROM tbl_plan_trips t
JOIN tbl_route_plans p ON p.id = t.plan_id
JOIN tbl_vehicles v ON v.id = t.vehicle_id
LEFT JOIN tbl_carriers ca ON ca.id = v.carrier_id
WHERE t.driver_id IS NULL AND t.status = 'pending'
  AND p.plan_date >= (now() AT TIME ZONE 'America/Costa_Rica')::date
ORDER BY p.plan_date, t.numero_viaje"""


def completar_choferes() -> int:
    """Asigna chofer libre a cada viaje con camión que no lo tenga. Devuelve cuántos asignó."""
    def trabajo(run):
        libres_por_dia: dict = {}
        n = 0
        for t in run(_SIN_CHOFER, []):
            clave = (t["org"], t["country"], t["d"])
            if clave not in libres_por_dia:
                libres_por_dia[clave] = choferes_libres(run, *clave)
            chofer = chofer_para(t, libres_por_dia[clave])
            if chofer:
                run("UPDATE tbl_plan_trips SET driver_id = %s, updated_at = now() WHERE id = %s", [chofer, t["id"]])
                n += 1
        return n
    return pg.run_in_transaction(trabajo)


# dispatch_date = salida = delivery_date - lead_time_days; lead nunca es NULL, siempre hay salida.
_UPD_ORDER = "UPDATE tbl_orders SET numero_viaje=%s, lead_time_days=%s, dispatch_date=(delivery_date - make_interval(days => %s))::date, planning_run_id=%s, updated_at=now() WHERE id=%s"
_INS_TRIP = """
INSERT INTO tbl_plan_trips (plan_id, vehicle_id, delivery_zone, sequence_order, total_weight, total_volume,
  vehicle_plate, vehicle_capacity_weight, vehicle_capacity_volume, is_owned, status, numero_viaje, lead_time_days, driver_id)
VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'pending',%s,%s,%s) RETURNING id"""
# Zona especial: los pedidos "cliente retira" no van a viaje con camión.
ZONA_RETIRA = "RETIRA"
_INS_STOP = """
INSERT INTO tbl_plan_stops (trip_id, order_id, stop_order, order_number, customer_name, delivery_city,
  delivery_zone, latitude, longitude, weight, volume, es_cliente_retira)
VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)"""


log = logging.getLogger(__name__)

# Registro de la corrida (sql/72, ADR-005/ADR-007): entrada, resultado y parámetros del motor.
_INS_CORRIDA = """
INSERT INTO tbl_routing_runs (planning_run_id, organization_id, warehouse_id, customer_id, plan_date, plan_id,
  motor, motor_solicitado, region, deposito_origen, fuente_matriz, pedidos, viajes, km, duracion_ms, error,
  parametros, entrada, resultado, created_by)
VALUES (%s,%s,%s,%s,%s::date,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s::jsonb,%s::jsonb,%s::jsonb,%s)"""


def _parametros() -> dict:
    p = {"margen_peso": motor_ruteo.MARGEN_PESO, "margen_volumen": motor_ruteo.MARGEN_VOLUMEN,
         "max_paradas": motor_ruteo.MAX_PARADAS, "tn_modo": tiempo_salida.modo(),
         "tn_min_por_dia": tiempo_salida.min_por_dia(), "tn_max_dias": tiempo_salida.max_dias(),
         "costos_modo": costos.modo(), "usar_terceros": costos.usar_terceros(),
         "propios_una_vuelta": motor_ruteo.propios_una_vuelta(),
         "terceros_una_vuelta": motor_ruteo.terceros_una_vuelta(), "factor_tercero": costos.FACTOR_TERCERO}
    mo, ort = sys.modules.get("motor_ortools"), sys.modules.get("ortools")
    if mo is not None:  # solo si el solver se cargó en esta corrida
        p.update({"costo_fijo_viaje_km": mo.COSTO_FIJO_VIAJE_KM, "costo_reuso_km": mo.COSTO_REUSO_KM,
                  "tiempo_limite_s": mo.TIEMPO_LIMITE_S})
    if ort is not None:
        p["ortools"] = getattr(ort, "__version__", None)
    return p


def registrar_corrida(run, contexto: dict, pedidos: list[dict], flota: list[dict], sede, usos: dict,
                      viajes: list[dict], informe: dict, duracion_ms: int, costos_flota: dict | None = None) -> None:
    """Una fila en tbl_routing_runs con lo necesario para explicar y reproducir el plan.
    Corre en la transacción del plan: si el plan se revierte, el registro también."""
    entrada = {"sede": {"deposito": list(sede.deposito), "region": sede.region, "origen": sede.origen},
               "flota": [{"id": c["id"], "cw": c["cw"], "cv": c["cv"], "propio": c.get("propio", True)} for c in flota],
               # Llaves como texto: los ids de vehículo llegan como UUID y JSON no acepta esas llaves.
               "usos_previos": {str(k): n for k, n in usos.items()},
               "costos": {str(k): c for k, c in costos_flota.items()} if costos_flota else None,
               "pedidos": [{"id": o["id"], "lat": o["lat"], "lng": o["lng"], "peso": o["weight"],
                            "volumen": o["volume"], "grupo": motor_ruteo.clave(o)} for o in pedidos]}
    resultado = [{"zona": v["zona"], "camion": v["veh"]["id"] if v["veh"] else None,
                  "pedidos": [o["id"] for o in v["pedidos"]], "peso": v["peso"], "volumen": v["volumen"],
                  "lead": v["lead"], "minutos": v.get("minutos")} for v in viajes]
    run(_INS_CORRIDA, [contexto["run_id"], contexto["org"], contexto["warehouse"], contexto["customer"],
                       contexto["fecha"], contexto["plan_id"], informe.get("motor"), informe.get("motor_solicitado"),
                       sede.region, sede.origen, informe.get("fuente_matriz"), len(pedidos), len(viajes),
                       informe.get("km"), duracion_ms, informe.get("error"),
                       json.dumps({**_parametros(), "informe": {k: informe.get(k) for k in
                                                                ("costo_colones", "terceros", "tn_modo", "sin_camion",
                                                                 "salida_recortada")}},
                                  default=str),
                       json.dumps(entrada, default=str),
                       json.dumps(resultado, default=str), contexto["created_by"]])


def _persistir_viaje(run, plan_id: str, seq: int, viaje: dict, run_id: str, numero: str,
                     eflow_pend: list | None = None, choferes: dict | None = None) -> None:
    """Inserta un viaje del motor (paradas ya en orden de visita) y estampa el
    resultado en orders; el nº de viaje a eFlow se junta en `eflow_pend` (API ePRAC)."""
    veh = viaje["veh"]  # None = cliente retira, o se acabó la flota (transporte asigna después)
    zona, lead = viaje["zona"], viaje["lead"]
    wmh = int(numero.replace("-", ""))  # NUMEROVIAJEWMH es bigint (nº de viaje sin guion)
    propio = veh is not None and veh.get("propio", True)  # un tercero (fase 6) no es flota propia
    trip_id = run(_INS_TRIP, [plan_id, veh["id"] if veh else None, zona, seq, viaje["peso"], viaje["volumen"],
                              veh["plate"] if veh else None, veh["cw"] if veh else None,
                              veh["cv"] if veh else None, propio, numero, lead, chofer_para(veh, choferes)])[0]["id"]
    for i, o in enumerate(viaje["pedidos"], start=1):
        run(_INS_STOP, [trip_id, o["id"], i, o["order_number"], o["customer_name"], o["delivery_city"],
                        o["delivery_zone"], o["lat"], o["lng"], o["weight"], o["volume"], o["es_cliente_retira"]])
        run(_UPD_ORDER, [numero, lead, lead, run_id, o["id"]])  # denormaliza al pedido para el OMS (lead dos veces: col + intervalo)
        if o["eflow_id_expedicion"] and eflow_pend is not None:  # se envía al API DESPUÉS de confirmar el plan
            eflow_pend.append({"idAlmacen": o["eflow_id_almacen"], "idCompania": o["eflow_id_compania"],
                                   "idSucursal": o["eflow_id_sucursal"], "idExpedicion": o["eflow_id_expedicion"],
                                   "viajeTms": numero})


def _viaje_retira(pedidos: list[dict], sede) -> dict:
    """Pseudo-viaje de cliente-retira: sin camión, sin capacidad; solo la lista."""
    peso = round(sum(o["weight"] or 0.0 for o in pedidos), 2)
    vol = round(sum(o["volume"] or 0.0 for o in pedidos), 2)
    return motor_ruteo.cerrar_viaje(ZONA_RETIRA, None, pedidos, peso, vol, sede)


def construir_y_persistir(org: str, country: str, warehouse: str, customer: str, fecha: str, created_by: str) -> str | None:
    """Planifica un día de UN cliente (compañía) sobre orders y persiste. Devuelve el
    id del route_plan, o None si no hay pedidos (borra el plan previo, no deja vacío).
    Los pedidos 'cliente retira' NO se rutean: van a una zona RETIRA sin camión."""
    pedidos = pg.query(_ORDERS, [org, warehouse, customer, fecha])
    if not pedidos:
        pg.run_in_transaction(lambda run: (viajes_liberados.borrar_no_liberado(run, org, warehouse, customer, fecha, created_by),
                                           recolectas.agendar(run, org, warehouse, customer, fecha, motor_ruteo.clave, created_by)))  # viajes congelados
        return None
    retira = [o for o in pedidos if o["es_cliente_retira"]]
    normales = [o for o in pedidos if not o["es_cliente_retira"]]
    cia = pg.query("SELECT external_code FROM tbl_customers WHERE id = %s", [customer])[0]["external_code"]
    solo_terceros = costos.solo_terceros(cia)
    flota = flota_del_almacen(org, warehouse, solo_terceros)
    if not flota and normales:
        from tms_common.errors import HttpError
        raise HttpError(409, "No hay camiones de transportistas terceros activos del país del almacén para planificar"
                        if solo_terceros else "No hay flota propia activa del país del almacén para planificar")
    sede = sede_del_almacen(warehouse, pedidos)
    costos_flota = costos.por_vehiculo(flota, sede.region)  # None salvo COSTOS_MODO=reales en Costa Rica

    run_id = str(uuid.uuid4())
    # Nº de viaje = fecha-compañía-secuencia: cada compañía numera su plan desde 001, y sin la
    # compañía Cofersa y EPA repetían el mismo nº el mismo día (el OMS libera por nº de viaje).
    prefijo = f"{fecha.replace('-', '')}-{cia or '0000'}"  # ponytail: '0000' si la compañía no tiene código eFlow (VE aún no)

    eflow_pend: list = []

    def trabajo(run):
        viajes_liberados.borrar_no_liberado(run, org, warehouse, customer, fecha, created_by)
        plan_id, seq = viajes_liberados.plan_vigente(run, org, warehouse, customer, fecha)  # seq sigue tras los congelados
        if plan_id is None:
            plan_id = run("""INSERT INTO tbl_route_plans (organization_id, country_id, warehouse_id, customer_id, plan_date, status, created_by)
                             VALUES (%s,%s,%s,%s,%s::date,'confirmed',%s) RETURNING id""",
                          [org, country, warehouse, customer, fecha, created_by])[0]["id"]
        usos = usos_del_dia(run, org, warehouse, fecha)  # ya sin los viajes no liberados de esta compañía
        choferes = choferes_libres(run, org, country, fecha)  # el planificador asigna también el chofer
        informe: dict = {}
        inicio = time.monotonic()
        viajes = motor_ruteo.asignar_y_ordenar(normales, flota, sede, usos, informe=informe, costos=costos_flota)
        tiempo_salida.ajustar(viajes, sede, informe)  # T-n por carretera si TN_MODO=carretera (fase 5)
        recortados = tiempo_salida.sin_salida_pasada(viajes, fecha)
        if recortados:
            informe["salida_recortada"] = recortados
            log.warning("plan %s %s: %s viajes con salida en el pasado, recortada a hoy", customer, fecha, recortados)
        if informe.get("sin_camion"):  # se acabó la flota: van en viajes sin camión, transporte los asigna
            log.warning("plan %s %s: %s pedidos en viajes sin camión", customer, fecha, len(informe["sin_camion"]))
        duracion_ms = round((time.monotonic() - inicio) * 1000)
        for viaje in viajes:
            seq += 1
            _persistir_viaje(run, plan_id, seq, viaje, run_id, f"{prefijo}-{seq:03d}", eflow_pend, choferes)
        if normales:
            registrar_corrida(run, {"run_id": run_id, "org": org, "warehouse": warehouse, "customer": customer,
                                    "fecha": fecha, "plan_id": plan_id, "created_by": created_by},
                              normales, flota, sede, usos, viajes, informe, duracion_ms, costos_flota)
        recolectas.agendar(run, org, warehouse, customer, fecha, motor_ruteo.clave, created_by)  # devoluciones → paradas collection
        if retira:  # grupo de cliente-retira: zona RETIRA, sin camión
            seq += 1
            viaje_retira = _viaje_retira(retira, sede)
            tiempo_salida.sin_salida_pasada([viaje_retira], fecha)
            _persistir_viaje(run, plan_id, seq, viaje_retira, run_id, f"{prefijo}-{seq:03d}", eflow_pend)
        return plan_id

    plan_id = str(pg.run_in_transaction(trabajo))
    _enviar_viajes_a_eflow(eflow_pend)
    return plan_id


def _enviar_viajes_a_eflow(pendientes: list | None) -> None:
    """Por cada viaje del TMS, CrearViajeWmh (descripción `TMS <nº>`) y AsignarNumeroViajeWMH
    de sus pedidos con el journeyId que devuelve WMH (eFlow no acepta números de viaje que no existan en WMH).
    Va fuera de la transacción del plan y es best-effort: un fallo del API NO revierte el plan; queda en el log.
    Un replan crea viajes nuevos; WMH anula solo el anterior cuando pierde su último pedido (QA 2026-12-11)."""
    por_viaje: dict[str, list] = {}
    for p in pendientes or []:
        por_viaje.setdefault(p["viajeTms"], []).append(p)
    for viaje, pedidos in por_viaje.items():
        _enviar_viaje(viaje, pedidos)


def _enviar_viaje(viaje: str, pedidos: list) -> None:
    try:
        journey = eflow_wmh.crear_viaje(f"TMS {viaje}")
        if journey is None:  # EFLOW_API_WRITE=off
            return
        res = eflow_api.asignar_viaje([{**p, "numeroViajeWmh": journey} for p in pedidos])
    except eflow_api.EflowApiError:
        log.warning("eFlow: crear/asignar el viaje %s falló; el plan queda guardado", viaje, exc_info=True)
        return
    if not res.ok:  # ningún pedido entró: el viaje recién creado no sirve
        try:
            eflow_wmh.anular_viaje(journey)
        except eflow_api.EflowApiError:
            log.warning("eFlow: no se pudo anular el viaje WMH %s sin pedidos", journey, exc_info=True)
    if res.errores or res.no_procesadas:
        log.warning("eFlow viaje %s (WMH %s): %d ok, %d con error (%s)", viaje, journey, len(res.ok), len(res.errores),
                    "; ".join(f'{e.get("idExpedicion")}: {e.get("code")}' for e in res.errores[:5]))
    else:
        log.info("eFlow viaje %s → WMH %s: %d expediciones", viaje, journey, len(res.ok))
