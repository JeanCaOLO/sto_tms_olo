"""Motor de ruteo con OR-Tools (ADR-005). Mismo contrato que `motor_ruteo`:
`asignar_y_ordenar(pedidos, flota) -> viajes`.

Qué decide el solver y qué no:
- El GRUPO se respeta (regla de negocio, igual que la heurística): mayoreo por zona,
  una tienda EPA en viaje directo. Dentro de cada grupo el solver decide qué pedidos
  comparten camión y en qué orden se visitan, minimizando viajes y kilómetros de
  carretera (ida y vuelta al depósito) con la matriz de `matriz_distancias`.
- Capacidad: peso y volumen con los márgenes de `motor_ruteo`, y el tope de paradas.
- Flota: toda la flota está disponible en cada grupo, pero cada viaje que un camión
  ya hizo en el día encarece volver a usarlo (`COSTO_REUSO_KM`): las vueltas se
  reparten entre camiones y un camión solo repite cuando no queda otro que sirva.
- Un pedido que no cabe en ningún camión va solo en el más grande (la UI avisa).
- Costo (fase 6): con `costos` (de `costos.por_vehiculo`, COSTOS_MODO=reales) el solver
  minimiza COLONES: km × costo por km del tipo de camión + costo diario del camión. Sin
  `costos`, minimiza km + `COSTO_FIJO_VIAJE_KM` por viaje (comportamiento anterior).
  Los camiones de terceros llegan marcados `propio: False` y más caros.

Determinismo (el replan horario no debe reordenar lo que no cambió): búsqueda local
hasta el óptimo local, SIN metaheurística con reloj. El tiempo límite es solo una
red de seguridad: si se alcanza, la corrida se descarta y `motor_ruteo` usa la
heurística. Se detecta midiendo el reloj, no por el status: OR-Tools devuelve
"óptimo local no alcanzado" también en problemas triviales que cerró al instante.
ponytail: mejor calidad = GUIDED_LOCAL_SEARCH, pero su corte por tiempo da resultados
distintos según la máquina; activarlo exige no re-resolver días sin cambios.
"""

import logging
import math
import time

import matriz_distancias
import motor_ruteo
from ortools.constraint_solver import pywrapcp, routing_enums_pb2
from ruta_geo import SEDE_CR, Sede

# Costo de abrir un viaje, en km equivalentes: un camión más solo se justifica si
# ahorra más que esto en recorrido. ponytail: valor de arranque; calibrar con el
# costo real por tipo de camión (tablas de costeo) en la fase 6.
COSTO_FIJO_VIAJE_KM = 300
# Recargo por cada viaje que el camión ya hizo en el día: muy por encima de cualquier
# ahorro de recorrido, para que repetir camión sea el último recurso (sin jornada del
# chofer en el modelo, dos vueltas largas podrían no caber en un día).
COSTO_REUSO_KM = 5000
PENALIZACION_SIN_ASIGNAR_M = 10**9  # dejar un pedido fuera cuesta más que cualquier ruta
PENALIZACION_SIN_ASIGNAR_CENTIMOS = 10**13  # ídem con costos en céntimos de colón
TIEMPO_LIMITE_S = 10
# Atención estimada en cada parada (descarga y firma), para la duración del viaje.
MIN_POR_PARADA = 15
ESCALA = 100  # peso (kg) y volumen (m³) a enteros de centésimas

_CON_SOLUCION = (routing_enums_pb2.RoutingSearchStatus.ROUTING_SUCCESS,
                 routing_enums_pb2.RoutingSearchStatus.ROUTING_PARTIAL_SUCCESS_LOCAL_OPTIMUM_NOT_REACHED,
                 routing_enums_pb2.RoutingSearchStatus.ROUTING_OPTIMAL)

log = logging.getLogger(__name__)


def _tiene_coords(o: dict) -> bool:
    return o["lat"] is not None and o["lng"] is not None


def _costo_viaje(c: dict, zona: str) -> float:
    """Colones por viaje de un camión (tercero): el monto de su tarifa para la zona si lo
    tiene, si no su monto fijo por viaje."""
    por_zona = c.get("por_zona") or {}
    return por_zona.get(zona, c.get("viaje", 0.0))


def _resolver(pedidos: list[dict], camiones: list[dict], usos: list[int],
              sede: Sede = SEDE_CR, costos: list[dict] | None = None,
              zona: str = "") -> tuple[list[tuple[int, list[dict]]], list[dict], dict]:
    """Un VRP: reparte `pedidos` entre `camiones` (un viaje cada uno, como mucho);
    `usos[v]` = viajes que el camión v ya hizo en el día (encarece repetirlo); `costos[v]`
    = costo en colones del camión v (`costos.por_vehiculo`), o None para minimizar km.
    Devuelve (rutas, sin_asignar, datos): rutas = [(índice del camión, pedidos en orden)]."""
    # Nodo 0 = depósito. Un pedido sin coordenadas se ubica en el depósito: ocupa
    # capacidad pero no mueve la ruta (luego va al final del viaje).
    puntos = [sede.deposito] + [(o["lat"], o["lng"]) if _tiene_coords(o) else sede.deposito for o in pedidos]
    matriz = matriz_distancias.construir(puntos, region=sede.region)
    metros = [[round(km * 1000) for km in fila] for fila in matriz["km"]]

    manager = pywrapcp.RoutingIndexManager(len(puntos), len(camiones), 0)
    routing = pywrapcp.RoutingModel(manager)
    if costos is None:
        routing.SetArcCostEvaluatorOfAllVehicles(routing.RegisterTransitMatrix(metros))
    else:
        # Céntimos de colón: metros/1000 × ₡/km × 100, más el cargo por parada del tercero al
        # llegar a un cliente. Una matriz por combinación distinta de costo/km y por parada.
        por_costo: dict = {}
        for v, c in enumerate(costos):
            clave = (c["km"], c.get("parada", 0.0))
            if clave not in por_costo:
                por_costo[clave] = routing.RegisterTransitMatrix(
                    [[round(m * clave[0] / 10) + (round(clave[1] * 100) if j else 0) for j, m in enumerate(fila)]
                     for fila in metros])
            routing.SetArcCostEvaluatorOfVehicle(por_costo[clave], v)

    def dimension(nombre: str, demanda: list[int], capacidad: list[int]) -> None:
        routing.AddDimensionWithVehicleCapacity(routing.RegisterUnaryTransitVector(demanda), 0, capacidad, True, nombre)

    dimension("peso", [0] + [math.ceil((o["weight"] or 0.0) * ESCALA) for o in pedidos],
              [math.floor(c["cw"] * motor_ruteo.MARGEN_PESO * ESCALA) for c in camiones])
    dimension("volumen", [0] + [math.ceil((o["volume"] or 0.0) * ESCALA) for o in pedidos],
              [math.floor(c["cv"] * motor_ruteo.MARGEN_VOLUMEN * ESCALA) for c in camiones])
    dimension("paradas", [0] + [1] * len(pedidos), [motor_ruteo.MAX_PARADAS] * len(camiones))

    if costos is None:
        for v, c in enumerate(camiones):  # + capacidad en metros: a igual recorrido, el camión más chico que alcance
            routing.SetFixedCostOfVehicle((COSTO_FIJO_VIAJE_KM + usos[v] * COSTO_REUSO_KM) * 1000 + round(c["cw"]), v)
        penalizacion = PENALIZACION_SIN_ASIGNAR_M
    else:
        # Propio: su costo diario la primera vez que sale en el día. Tercero: su tarifa por viaje
        # cada vez. Repetir un camión cuesta COSTO_REUSO_KM al costo/km más caro (último recurso).
        reuso = round(COSTO_REUSO_KM * max(c["km"] for c in costos) * 100)
        for v, (c, k) in enumerate(zip(camiones, costos)):
            fijo = round((k.get("dia", 0.0) if usos[v] == 0 else 0) * 100) + round(_costo_viaje(k, zona) * 100)
            routing.SetFixedCostOfVehicle(fijo + usos[v] * reuso + round(c["cw"]), v)
        penalizacion = PENALIZACION_SIN_ASIGNAR_CENTIMOS
    for nodo in range(1, len(puntos)):
        routing.AddDisjunction([manager.NodeToIndex(nodo)], penalizacion)

    params = pywrapcp.DefaultRoutingSearchParameters()
    params.first_solution_strategy = routing_enums_pb2.FirstSolutionStrategy.PARALLEL_CHEAPEST_INSERTION
    params.local_search_metaheuristic = routing_enums_pb2.LocalSearchMetaheuristic.GREEDY_DESCENT
    params.time_limit.FromSeconds(TIEMPO_LIMITE_S)
    inicio = time.monotonic()
    solucion = routing.SolveWithParameters(params)
    segundos = time.monotonic() - inicio
    if solucion is None or routing.status() not in _CON_SOLUCION or segundos >= TIEMPO_LIMITE_S:
        raise RuntimeError(f"OR-Tools no cerró la búsqueda (status={routing.status()}, "
                           f"{segundos:.1f} s, pedidos={len(pedidos)})")

    rutas, asignados, total_m, colones, minutos = [], set(), 0, 0.0, {}
    for v in range(len(camiones)):
        nodos, i = [], solucion.Value(routing.NextVar(routing.Start(v)))
        while not routing.IsEnd(i):
            nodos.append(manager.IndexToNode(i))
            i = solucion.Value(routing.NextVar(i))
        if not nodos:
            continue
        # Las paradas se numeran desde la más cercana al depósito, pero la matriz de
        # carretera no es simétrica: solo se invierte si el recorrido no se alarga.
        if metros[0][nodos[-1]] < metros[0][nodos[0]] and _largo(metros, nodos[::-1]) <= _largo(metros, nodos):
            nodos.reverse()
        largo = _largo(metros, nodos)
        total_m += largo
        if costos is not None:
            k = costos[v]
            colones += (largo / 1000 * k["km"] + len(nodos) * k.get("parada", 0.0) + _costo_viaje(k, zona)
                        + (k.get("dia", 0.0) if usos[v] == 0 else 0))
        # Duración estimada del viaje: manejo de ida y vuelta + atención en cada parada.
        manejo = _largo(matriz["min"], nodos)
        minutos[v] = round(manejo + len(nodos) * MIN_POR_PARADA)
        asignados.update(nodos)
        en_ruta = [pedidos[n - 1] for n in nodos]
        rutas.append((v, [o for o in en_ruta if _tiene_coords(o)] + [o for o in en_ruta if not _tiene_coords(o)]))
    sin_asignar = [o for n, o in enumerate(pedidos, start=1) if n not in asignados]
    return rutas, sin_asignar, {"km": total_m / 1000, "fuente": matriz["fuente"],
                                "colones": colones if costos is not None else None, "minutos": minutos}


def _largo(matriz: list[list[float]], nodos: list[int]) -> float:
    """Recorrido depósito → nodos (en ese orden) → depósito, en las unidades de `matriz`."""
    return matriz[0][nodos[0]] + sum(matriz[a][b] for a, b in zip(nodos, nodos[1:])) + matriz[nodos[-1]][0]


def _viaje(zona: str, camion: dict, pedidos: list[dict], sede: Sede, minutos: int | None = None) -> dict:
    v = motor_ruteo.viaje(zona, camion, pedidos,
                          round(sum(o["weight"] or 0.0 for o in pedidos), 2),
                          round(sum(o["volume"] or 0.0 for o in pedidos), 2), sede)
    v["minutos"] = minutos
    return v


def asignar_y_ordenar(pedidos: list[dict], flota: list[dict], sede: Sede = SEDE_CR,
                      usos_previos: dict | None = None, informe: dict | None = None,
                      costos: dict | None = None) -> list[dict]:
    """`usos_previos` = {vehicle_id: viajes que ya tiene ese día} (viajes congelados u otras
    compañías del almacén): arrancan encareciendo esos camiones. `informe` (si se pasa) recibe
    km, colones, fuente de la matriz, viajes en terceros y pedidos sin camión. `costos` =
    {vehicle_id: costo} (todos los camiones) para minimizar colones; si falta alguno se ignora.

    Flota propia primero (mandato del 2026-09-21): mientras quede un camión propio sin viaje
    ese día, el solver solo ve camiones propios; los terceros entran cuando la flota propia
    ya salió (o si ningún propio libre puede con un pedido), aunque su tarifa sea más barata.

    Con PROPIOS_UNA_VUELTA=si un camión propio hace UN viaje por día: los que ya tienen uno
    salen de la lista. Con TERCEROS_UNA_VUELTA=si, también los terceros; si no, repiten como
    último recurso. Si no queda ningún
    camión, los pedidos que faltan salen en viajes sin camión (`informe["sin_camion"]`) y
    transporte les asigna camión después."""
    viajes: list[dict] = []
    # Ids comparados como texto: la flota trae UUID de la base y los usos pueden venir como texto.
    previos = {str(k): n for k, n in (usos_previos or {}).items()}
    usos = [previos.get(str(c["id"]), 0) for c in flota]  # viajes de cada camión en el día (compartido entre grupos)
    por_camion = [costos.get(c["id"]) for c in flota] if costos else None
    if por_camion is not None and any(c is None for c in por_camion):
        log.warning("motor ortools: faltan costos de %s camiones; se minimizan km", sum(c is None for c in por_camion))
        por_camion = None
    km, colones, fuentes, sin_camion = 0.0, 0.0, set(), []
    for zona, grupo in sorted(motor_ruteo.agrupar_por_zona(pedidos).items()):
        pendientes = grupo
        while pendientes:  # más de una pasada solo si el grupo necesita más viajes que camiones hay
            disponibles = [i for i, c in enumerate(flota) if not (usos[i] >= 1 and motor_ruteo.una_vuelta(c))]
            if not disponibles:
                viajes += motor_ruteo.viajes_sin_camion(zona, pendientes, sede)
                sin_camion += pendientes
                break
            propios_libres = [i for i in disponibles if flota[i].get("propio", True) and usos[i] == 0]
            # Escalones: primero solo propios sin viaje; si ninguno puede, todos los disponibles.
            escalones = [propios_libres, disponibles] if propios_libres and len(propios_libres) < len(disponibles) \
                else [disponibles]
            for libres in escalones:
                sub = [flota[i] for i in libres]
                rutas, resto, datos = _resolver(pendientes, sub, [usos[i] for i in libres], sede,
                                                [por_camion[i] for i in libres] if por_camion else None, zona)
                if rutas:
                    break
            if not rutas:  # ningún camión libre puede con lo que queda: el primero va solo en el más grande
                mayor = max(range(len(sub)), key=lambda j: (sub[j]["cw"], -usos[libres[j]]))
                rutas, resto, minutos = [(mayor, [pendientes[0]])], pendientes[1:], {}
            else:
                km += datos["km"]
                colones += datos["colones"] or 0.0
                fuentes.add(datos["fuente"])
                minutos = datos["minutos"]
            viajes += [_viaje(zona, sub[j], peds, sede, minutos.get(j)) for j, peds in rutas]
            for j, _ in rutas:
                usos[libres[j]] += 1
            pendientes = resto
    if sin_camion:
        log.warning("motor ortools: %s pedidos en viajes sin camión (flota ya con su vuelta del día)",
                    len(sin_camion))
    log.info("motor ortools: %s pedidos → %s viajes, %.1f km (matriz: %s)",
             len(pedidos), len(viajes), km, ",".join(sorted(fuentes)) or "-")
    if informe is not None:
        informe.update({"km": round(km, 1), "fuente_matriz": ",".join(sorted(fuentes)) or None,
                        "costo_colones": round(colones) if por_camion is not None else None,
                        "terceros": sum(1 for v in viajes if v["veh"] and not v["veh"].get("propio", True)),
                        "sin_camion": [o["id"] for o in sin_camion]})
    return viajes
