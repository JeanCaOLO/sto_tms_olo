"""Prueba de integracion LOCAL del OMS: liberar N dias de trabajo antes de la salida.

Contra la base de QA (tunel SSM en localhost:15432, credenciales TMS_DB_* en .env,
AWS_PROFILE=olo-tms). NO es parte de la suite de pytest: hay que lanzarla a mano.

    python scripts/prueba_oms_feriados_qa.py

Que hace:
  1. Crea sus PROPIOS pedidos en tbl_orders, marcados con la llave eFlow 'ZZPF'/'ZZPF'/'ZZPF'
     (nunca existe en eFlow) y planning_run_id = '7a7a7a7a-0000-4000-8000-00000000f3a1'.
  2. Corre el barrido (`app.correr`) con EFLOW_API_WRITE=off (no llega nada a eFlow), con
     fechas de "hoy" inyectadas y la cola acotada SOLO a esos pedidos (no toca pedidos reales).
  3. Comprueba `oms_release_reason` y `oms_processed_at` de cada caso.
  4. BORRA sus pedidos siempre (try/finally), tambien si algo falla.
No modifica pedidos existentes ni tbl_holidays; no escribe en tbl_oms_logs.
"""
from __future__ import annotations

import json
import os
import sys
from datetime import date
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


def _cargar_env() -> None:
    """Carga TMS_DB_* de .env (sin las credenciales de dueño ni las de eFlow)."""
    for linea in (RAIZ / ".env").read_text(encoding="utf-8").splitlines():
        clave, _, valor = linea.partition("=")
        if clave.startswith("TMS_DB_") and "ADMIN" not in clave:
            os.environ.setdefault(clave, valor.strip().strip('"').strip("'"))


_cargar_env()
os.environ["OMS_SOURCE"] = "live"
os.environ["EFLOW_API_WRITE"] = "off"  # nada debe llegar a eFlow
os.environ.pop("EFLOW_QA_HOST", None)
sys.path[:0] = [str(RAIZ / "backend/common-services/layers/tms_common"), str(RAIZ / "backend/oms/src")]

from tms_common import permissions, pg  # noqa: E402

import app  # noqa: E402
import cola_candidatos  # noqa: E402
import feriados  # noqa: E402
import oms_log  # noqa: E402

ALMACEN = COMPANIA = SUCURSAL = "ZZPF"
CORRIDA_PLAN = "7a7a7a7a-0000-4000-8000-00000000f3a1"  # uuid marcador (planning_run_id es uuid)


def _llave(exp: str) -> tuple:
    return (ALMACEN, COMPANIA, SUCURSAL, exp)


# exp -> (salida, entrega, observaciones). Calendario 2026: 12-25 feriado (QA), 12-26 sabado.
CASOS = {
    "A1": (date(2026, 12, 26), date(2026, 12, 26), None),       # sab 26, 25 feriado -> libera el 24
    "B1": (date(2026, 10, 5), date(2026, 10, 5), None),         # lunes -> libera el sabado 3
    "C1": (date(2026, 10, 8), date(2026, 10, 8), None),         # jueves -> libera el miercoles 7
    "D1": (None, date(2026, 10, 8), None),                      # sin dispatch_date -> usa entrega
    "F1": (date(2026, 12, 1), date(2026, 12, 1), "El cliente retira en bodega"),  # retira: de inmediato
}
# (hoy, {exp: motivo esperado liberado en ESTA corrida})
SECUENCIA = [
    (date(2026, 10, 1), {"F1": "cliente_retira"}),
    (date(2026, 10, 3), {"B1": "dia_no_laborable"}),
    (date(2026, 10, 6), {}),                                    # C1 y D1 aun no
    (date(2026, 10, 7), {"C1": "ventana", "D1": "sin_fecha_salida"}),
    (date(2026, 12, 23), {}),                                   # A1 aun no (se libera el 24)
    (date(2026, 12, 24), {"A1": "dia_no_laborable"}),
]


def _sembrar() -> dict:
    pais = pg.query("SELECT country_id FROM tbl_holidays WHERE kind = 'oficial' LIMIT 1")[0]["country_id"]
    alm = pg.query("SELECT id, organization_id FROM tbl_warehouses WHERE country_id = %s LIMIT 1", [pais])[0]
    cliente = pg.query("SELECT customer_id FROM tbl_oms_rule_configs WHERE scope_type = 'customer' "
                       "AND priorizar AND activo LIMIT 1")[0]["customer_id"]
    branch = pg.query("SELECT id FROM tbl_branches LIMIT 1")[0]["id"]
    final = pg.query("SELECT id FROM tbl_final_customers LIMIT 1")[0]["id"]
    for exp, (salida, entrega, obs) in CASOS.items():
        pg.query(
            """INSERT INTO tbl_orders (organization_id, customer_id, order_number, order_date, warehouse_id,
                   branch_id, final_customer_id, eflow_id_almacen, eflow_id_compania, eflow_id_sucursal,
                   eflow_id_expedicion, delivery_date, dispatch_date, planning_run_id, numero_viaje,
                   observaciones, wms_situation)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'DISP')""",
            [alm["organization_id"], cliente, f"ZZ-PRUEBA-FERIADOS-{exp}", date(2026, 9, 30), alm["id"], branch,
             final, ALMACEN, COMPANIA, SUCURSAL, exp, entrega, salida, CORRIDA_PLAN,
             f"ZZPF-{exp}" if salida else None, obs])
    return {"pais": str(pais), "almacen": alm["id"]}


def _borrar() -> int:
    filas = pg.query("DELETE FROM tbl_orders WHERE eflow_id_almacen = %s AND eflow_id_compania = %s "
                     "AND eflow_id_sucursal = %s AND planning_run_id = %s RETURNING id",
                     [ALMACEN, COMPANIA, SUCURSAL, CORRIDA_PLAN])
    return len(filas)


def _estado() -> dict:
    filas = pg.query("SELECT eflow_id_expedicion AS exp, oms_release_reason AS motivo, "
                     "oms_processed_at IS NOT NULL AS liberado, wms_situation, handoff_status "
                     "FROM tbl_orders WHERE eflow_id_almacen = %s AND planning_run_id = %s",
                     [ALMACEN, CORRIDA_PLAN])
    return {f["exp"]: f for f in filas}


def _verificar(cond: bool, mensaje: str) -> None:
    print(("OK   " if cond else "FALLO"), mensaje)
    if not cond:
        raise AssertionError(mensaje)


def main() -> None:
    _borrar()  # restos de una corrida anterior interrumpida
    try:
        info = _sembrar()
        llaves = [cola_candidatos.PedidoPK(*_llave(e)) for e in CASOS]
        # La cola real traeria todos los pedidos de QA: se acota a los nuestros.
        app.cola_candidatos.candidatos = lambda **_k: cola_candidatos.por_llaves(llaves)
        app.handoff_pedidos.reconciliar_pendientes = lambda **_k: 0
        oms_log.registrar = lambda *a, **k: None  # no ensuciar tbl_oms_logs
        feriados_pais = feriados.cargar([info["pais"]], date(2026, 12, 23))
        _verificar(date(2026, 12, 25) in feriados_pais.get(info["pais"], set()), "tbl_holidays trae el 25-12 de CR")
        _verificar(all(p.country_id is not None and str(p.country_id) == info["pais"]
                       for p in cola_candidatos.por_llaves(llaves)), "la cola trae country_id del almacen")

        ya_liberados: set[str] = set()
        for hoy, esperado in SECUENCIA:
            app.correr(hoy=hoy, limite=100)
            estado = _estado()
            nuevos = {e: f["motivo"] for e, f in estado.items() if f["liberado"] and e not in ya_liberados}
            _verificar(nuevos == esperado, f"hoy={hoy}: liberados {nuevos} (esperado {esperado})")
            ya_liberados |= set(nuevos)
        estado = _estado()
        _verificar(all(f["wms_situation"] == "GENE" for e, f in estado.items() if f["liberado"]),
                   "los liberados quedan con wms_situation=GENE")
        _verificar(all(f["motivo"] is None for f in estado.values() if not f["liberado"]),
                   "los no liberados siguen con oms_release_reason NULL")

        # Liberacion manual por pedido -> 'manual' (un pedido nuevo, lejos de su ventana).
        pg.query("UPDATE tbl_orders SET oms_processed_at = NULL, oms_release_reason = NULL "
                 "WHERE eflow_id_almacen = %s AND planning_run_id = %s AND eflow_id_expedicion = 'C1'",
                 [ALMACEN, CORRIDA_PLAN])
        permissions.for_event = lambda _e: permissions.Permissions(
            "x", None, "Admin", True, {}, True, ())  # admin local
        evento = {"body": json.dumps({"pedidos": [dict(zip(
            ("id_almacen", "id_compania", "id_sucursal", "id_expedicion"), _llave("C1")))], "motivo": "prueba"})}
        app.liberar_pedidos(evento)
        _verificar(_estado()["C1"]["motivo"] == "manual", "liberacion manual escribe oms_release_reason='manual'")
    finally:
        print(f"Limpieza: {_borrar()} pedidos de prueba borrados")
        _verificar(not _estado(), "no quedan pedidos de prueba")


if __name__ == "__main__":
    main()

