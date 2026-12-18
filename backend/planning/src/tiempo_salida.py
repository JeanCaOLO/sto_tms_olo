"""T-n (días de anticipación de la salida) por tiempo real de carretera. Fase 5.

Hoy el T-n sale de la distancia en LÍNEA RECTA de la parada más lejana al depósito
(`ruta_geo.lead_time_dias`: 1 día + 1 por cada 70 km). Con `TN_MODO=carretera` sale
del tiempo de MANEJO por carretera (OSRM) del depósito a la parada más lejana:

    lead = min(1 + minutos_de_manejo_max // TN_MIN_POR_DIA, TN_MAX_DIAS)

Con 135 min por día: hasta 2 h 15 de manejo → T-1 (rutas cercanas), hasta 4 h 30 → T-2 y
de ahí en adelante T-3, el tope (`TN_MAX_DIAS`, 3 por defecto: decisión del 2026-11-16).

`dispatch_date = delivery_date - lead` es lo que usa el OMS para liberar el pedido a
eFlow: cambiar el modo mueve fechas de salida. Por eso viene APAGADO (`linea`) y la
comparación de motores mide cuántos viajes cambiarían antes de activarlo.

`TN_MIN_POR_DIA` (135 por defecto) se calibró para reproducir el T-n actual en los planes
reales de Costa Rica (ver docs/work/2026-11/2026-11-13-motor-ruteo-fases-5-6-7.md). Si
OSRM no responde, el viaje se queda con el T-n en línea recta.
"""

import os
from datetime import date, datetime, timedelta, timezone

import matriz_distancias
from ruta_geo import Sede

MODO_LINEA = "linea"
MODO_CARRETERA = "carretera"
# Calibrado 2026-11-13 sobre 236 viajes reales de Cofersa (OSRM): con 135 min/día el T-n por
# carretera coincide con el actual en 213 (90 %). Los otros 23 son inconsistencias de la regla en
# línea recta (viajes T-1 con hasta 3 h de manejo y T-2 con menos de 2 h).
MIN_POR_DIA_DEFECTO = 135.0
MAX_DIAS_DEFECTO = 3


def modo() -> str:
    return MODO_CARRETERA if os.environ.get("TN_MODO", "").strip().lower() == MODO_CARRETERA else MODO_LINEA


def min_por_dia() -> float:
    try:
        valor = float(os.environ.get("TN_MIN_POR_DIA", "") or MIN_POR_DIA_DEFECTO)
        return valor if valor > 0 else MIN_POR_DIA_DEFECTO
    except ValueError:
        return MIN_POR_DIA_DEFECTO


def max_dias() -> int:
    try:
        valor = int(os.environ.get("TN_MAX_DIAS", "") or MAX_DIAS_DEFECTO)
        return valor if valor >= 1 else MAX_DIAS_DEFECTO
    except ValueError:
        return MAX_DIAS_DEFECTO


def lead_por_minutos(minutos: float | None, por_dia: float | None = None, tope: int | None = None) -> int:
    """1 día + uno más por cada `por_dia` minutos de manejo, sin pasar de `tope`; sin dato → 1."""
    por_dia = min_por_dia() if por_dia is None else por_dia
    tope = max_dias() if tope is None else tope
    return 1 if minutos is None else min(1 + int(minutos // por_dia), tope)


def minutos_maximos(viajes: list[dict], sede: Sede) -> list[float | None]:
    """Por viaje, los minutos de manejo del depósito a su parada más lejana (por tiempo).
    None si el viaje no tiene paradas con coordenadas o si OSRM no respondió."""
    puntos, de_viaje = [], []
    for i, v in enumerate(viajes):
        for o in v["pedidos"]:
            if o["lat"] is not None and o["lng"] is not None:
                puntos.append((o["lat"], o["lng"]))
                de_viaje.append(i)
    if not puntos:
        return [None] * len(viajes)
    minutos = matriz_distancias.desde(sede.deposito, puntos, region=sede.region)
    maximos: list[float | None] = [None] * len(viajes)
    if minutos is None:
        return maximos
    for i, m in zip(de_viaje, minutos):
        maximos[i] = m if maximos[i] is None else max(maximos[i], m)
    return maximos


def ajustar(viajes: list[dict], sede: Sede, informe: dict | None = None) -> None:
    """Con `TN_MODO=carretera`, reemplaza el `lead` de cada viaje por el de carretera."""
    if informe is not None:
        informe["tn_modo"] = modo()
    if modo() != MODO_CARRETERA or not viajes:
        return
    por_dia = min_por_dia()
    for v, minutos in zip(viajes, minutos_maximos(viajes, sede)):
        if minutos is not None:
            v["lead"] = lead_por_minutos(minutos, por_dia)


# Costa Rica no tiene horario de verano: UTC-6 fijo (sin depender de tzdata en la Lambda).
_CR = timezone(timedelta(hours=-6))


def hoy_cr() -> date:
    return datetime.now(_CR).date()


def sin_salida_pasada(viajes: list[dict], fecha: str, hoy: date | None = None) -> int:
    """La salida (entrega − T-n) nunca antes del día en que se planifica: si el T-n la deja en el
    pasado (p.ej. T-3 para entregar pasado mañana), se recorta para que salga hoy. Devuelve cuántos
    viajes se recortaron. Caso real: viaje 20261217-0109-014, planificado el 16 con salida el 14."""
    dias = (date.fromisoformat(fecha) - (hoy or hoy_cr())).days
    tope = max(dias, 0)
    recortados = 0
    for v in viajes:
        if v["lead"] > tope:
            v["lead"] = tope
            recortados += 1
    return recortados
