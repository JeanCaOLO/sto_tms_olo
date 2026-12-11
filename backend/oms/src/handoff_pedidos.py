"""HandoffPedidosOMS — adaptador de ESCRITURA del handoff (esqueleto, ADR-013).

ADR-013 DESACOPLA priorización y liberación en DOS PASADAS de un único barrido
sobre `public.tbl_orders` (grano pedido). Antes se priorizaba y liberaba en un paso;
ahora son dos funciones públicas separables:

  PASADA 1 — priorizar_pedido() (PrioritizadorPass):
    UPDATE de `public.tbl_orders` con priority, oms_score, prioritization_run_id y
    handoff_status='priorizado'. DEJA `wms_situation = DISP`, NO escribe 'GENE' y
    NO estampa `oms_processed_at`. Es idempotente por la llave EFLOW: el barrido la
    re-aplica en cada corrida sobre lo no liberado, absorbiendo los cambios de
    replan (nuevo dispatch_date/lead_time_days) sin duplicar. NO toca la costura.

  PASADA 1b — sincronizar_prioridad() (aclaración 2026-11-04, SOLO Cofersa):
    refleja en eFlow el NÚMERO de prioridad del pedido priorizado-no-liberado por la
    costura `actualizar_prioridad`, SIN cambiar la situación (queda DISP) ni estampar
    `oms_processed_at` (sigue en la cola). Para eFlow es relevante CADA cambio de
    prioridad, así que el barrido la llama la primera vez y cada vez que el número
    cambia (comparación contra la prioridad previa en `app.correr`, para no escribir
    de más). SUPERSEDE PARCIAL del ADR-013 original: la priorización ahora SÍ toca la
    costura, pero SOLO para el número de prioridad; 'GENE' y `oms_processed_at` siguen
    siendo exclusivos de la liberación. EPA (pass-through) NO se sincroniza.

  PASADA 2 — liberar_pedido() (LiberadorPass), DOS ESCRITURAS, DOS PROPÓSITOS:
    Escritura 1 (Aurora, `public.tbl_orders`): UPDATE con wms_situation='GENE',
      handoff_status y `oms_processed_at = now()`. `oms_processed_at` = LIBERADO a
      eFlow (ADR-013 precisa la lectura de ADR-007: NO es "priorizado"); saca el
      pedido de la cola de polling (ver cola_candidatos). El pedido ya está en
      orders (lo ingirió la carga desde EFLOW) y se ubica por su llave EFLOW
      (uq_order_eflow_key, sql/43). Si no está, es un error: no se liberan pedidos
      no ingeridos.
    Escritura 2 (situación del WMS): TPEXSI='GENE' + PRIORIDAD para que el WMS/EFLOW
      dispare el picking. TPEXES PERMANECE 'DISP'. GENE lo pone SOLO el OMS.

Quién decide liberar (NO vive aquí): la ventana `now() >= dispatch_date −
dias_prep_picking` (función pura `en_ventana_liberacion`) la evalúa el barrido
(`app.correr`) con el `dispatch_date` del pedido; se lee SOLO orders, nunca
plan_trips/routes. Como `dispatch_date` es igual para todos los pedidos de un
`numero_viaje`, la liberación por viaje sale "gratis": cruzan la ventana juntos.
La acción manual "Procesar a Eflow" reusa `liberar_pedido` filtrando por
`numero_viaje`, ignorando la ventana.

eFlow real es READ-ONLY: el OMS NUNCA escribe directo a eFlow. La escritura 2 va
DETRÁS DE UNA INTERFACE/COSTURA (`EscritorSituacion`): hoy el destino es la tabla
`sim_expedicionescabecera` (Aurora, temporal, `SimExpedicionesWriter`); mañana se
intercambia por el endpoint que proveerá EPRAC (`EpracEndpointWriter`) SIN tocar el
motor. NO se escribe numero_viaje en el handoff.

Orden (dentro de liberar): escritura 1 ANTES de escritura 2. SIN 2PC (no hay
transacción distribuida). Consistencia por: orden fijo + idempotencia por llave
EFLOW + reintento + `orders.handoff_status='disparo_pendiente'` tras la escritura 1,
que pasa a 'completado' tras confirmar la escritura 2. Un barrido posterior
reconcilia los que quedaron en 'disparo_pendiente'.
  ponytail: sin 2PC + reintento idempotente es una simplificación deliberada con
  techo conocido — bajo fallo entre escritura 1 y 2 queda un 'disparo_pendiente'
  que un barrido reconcilia; no hay garantía transaccional distribuida. Upgrade
  path: patrón outbox/transactional cuando el volumen lo exija.

Idempotencia: la llave EFLOW compuesta (IDALMACEN, IDCOMPANIA, IDSUCURSAL,
IDEXPEDICION) es la clave; las escrituras a orders son UPDATE por esa llave
(re-correr no duplica) y la escritura 2 es un UPSERT por esa misma llave.

TODO(EPRAC): reemplazar SimExpedicionesWriter por EpracEndpointWriter (llamada al
endpoint real de EPRAC) cuando exista. La costura ya aísla ese cambio del motor.
"""

from __future__ import annotations

import logging
import os
from datetime import date, timedelta
from typing import Protocol

from models import ConfiguracionReglas, PedidoCandidato, PedidoPK, RegistroPrioridad

_log = logging.getLogger(__name__)

# Pasada 1 (priorizar) — UPDATE por la llave EFLOW, idempotente. NO toca
# wms_situation (queda DISP) NI oms_processed_at: priorizar NO libera (ADR-013).
# status (del TMS) tampoco se toca. RETURNING para detectar pedidos no ingeridos.
PRIORIZAR_PEDIDO_SQL = """
UPDATE tbl_orders
SET priority = %s, oms_score = %s, handoff_status = %s,
    prioritization_run_id = %s, updated_at = now()
WHERE eflow_id_almacen = %s AND eflow_id_compania = %s
  AND eflow_id_sucursal = %s AND eflow_id_expedicion = %s
RETURNING id
"""

# Pasada 2 (liberar), escritura 1 — UPDATE por la llave EFLOW, idempotente.
# wms_situation='GENE' + oms_processed_at = now() (= LIBERADO, saca de la cola de
# polling). status NO se toca. RETURNING para detectar pedidos no ingeridos.
LIBERAR_PEDIDO_SQL = """
UPDATE tbl_orders
SET wms_situation = %s, handoff_status = %s,
    oms_processed_at = now(), updated_at = now()
WHERE eflow_id_almacen = %s AND eflow_id_compania = %s
  AND eflow_id_sucursal = %s AND eflow_id_expedicion = %s
RETURNING id
"""

# Variante que ADEMÁS fija orders.priority al liberar. La usa una compañía PRIORIZADA
# por el OMS (Cofersa): al liberar, su prioridad pasa a 0 ("ya se va", DECIDED 0..n).
# EPA (pass-through) NO usa esta variante: conserva su prioridad de EFLOW.
LIBERAR_PEDIDO_CON_PRIORIDAD_SQL = """
UPDATE tbl_orders
SET wms_situation = %s, handoff_status = %s, priority = %s,
    oms_processed_at = now(), updated_at = now()
WHERE eflow_id_almacen = %s AND eflow_id_compania = %s
  AND eflow_id_sucursal = %s AND eflow_id_expedicion = %s
RETURNING id
"""

# Escritura 2 (SIMULADA, temporal): sim_expedicionescabecera en Aurora. TPEXSI='GENE'
# + PRIORIDAD; TPEXES NO se toca (permanece 'DISP'). Es la costura que mañana se
# reemplaza por el endpoint EPRAC. UPSERT por la llave EFLOW (pk_sim_expedicionescabecera,
# idempotente al reintentar). La tabla conserva el esquema eFlow: identificadores en
# MAYÚSCULA entrecomillada; la marca de escritura es `escrito_en` (default now()).
SIM_SITUACION_SQL = """
INSERT INTO sim_expedicionescabecera
    ("IDALMACEN", "IDCOMPANIA", "IDSUCURSAL", "IDEXPEDICION", "TPEXSI", "PRIORIDAD")
VALUES (%s, %s, %s, %s, 'GENE', %s)
ON CONFLICT ("IDALMACEN", "IDCOMPANIA", "IDSUCURSAL", "IDEXPEDICION")
DO UPDATE SET "TPEXSI" = excluded."TPEXSI", "PRIORIDAD" = excluded."PRIORIDAD", escrito_en = now()
"""

# Costura de la PASADA 1b: ACTUALIZAR solo la PRIORIDAD de una expedición, sin tocar
# la situación (TPEXSI). Es el verbo "cambió la prioridad" (Cofersa), distinto de la
# liberación. En prod, con el endpoint EPRAC, esto es un UPDATE puro: el registro YA
# existe en eFlow, NO hay "primera escritura". Aquí (tabla de prueba) hacemos upsert
# solo porque la fila podría no existir todavía: el INSERT nace en 'DISP' (nunca
# 'GENE') y el DO UPDATE toca ÚNICAMENTE "PRIORIDAD" (jamás "TPEXSI", para no pisar un
# 'GENE' ya liberado). Ese upsert es un artificio de la simulación, no del contrato.
SIM_PRIORIDAD_SQL = """
INSERT INTO sim_expedicionescabecera
    ("IDALMACEN", "IDCOMPANIA", "IDSUCURSAL", "IDEXPEDICION", "TPEXSI", "PRIORIDAD")
VALUES (%s, %s, %s, %s, 'DISP', %s)
ON CONFLICT ("IDALMACEN", "IDCOMPANIA", "IDSUCURSAL", "IDEXPEDICION")
DO UPDATE SET "PRIORIDAD" = excluded."PRIORIDAD", escrito_en = now()
"""

# Estado tras la pasada de priorización: ya priorizado, aún NO liberado a eFlow.
# Distingue "en cola de liberación" de los estados de la liberación (ADR-013).
ESTADO_PRIORIZADO = "priorizado"
ESTADO_PENDIENTE = "disparo_pendiente"
ESTADO_COMPLETADO = "completado"
# Código de situación "generada" en el WMS (EFLOW TPEXSI); es lo que lee Planificación.
SITUACION_GENERADA = "GENE"
# Situaciones de eFlow que indican que GenerarAcciones YA corrió (SOAC = solicitud de acciones,
# el monitor de eFlow la pasa a GENE en ~2 min; luego PREP/EXPA). TERM/CERR/ANUL no hacen falta:
# el API las rechaza con ESTADO_INVALIDO, así que reintentar no duplica nada.
SITUACIONES_YA_GENERADAS = ("SOAC", "GENE", "PREP", "EXPA")
# Días hacia atrás (por fecha de CREACIÓN, que es como filtra el API) en que se busca el pedido.
# Más ancho que la ventana de la ingesta (EFLOW_API_DIAS_ATRAS=30) para cubrir pendientes viejos.
VENTANA_GUARDIA_DIAS = 60


class PedidoNoIngerido(Exception):
    """El pedido no existe en orders (no se cargó desde EFLOW)."""


def _modo_live() -> bool:
    return os.environ.get("OMS_SOURCE", "mock") == "live"


# --- Costura de la escritura 2 (destino intercambiable) -----------------------

class EscritorSituacion(Protocol):
    """Interface de la escritura a eFlow. DOS verbos, que mañana serán dos endpoints EPRAC:

    - `actualizar_prioridad(pk, prioridad)`: cambió la prioridad → manda SOLO el número,
      la situación NO cambia (queda DISP). (PASADA 1b, Cofersa.)
    - `marcar_generada(pk, prioridad)`: liberación → manda el número Y pone TPEXSI='GENE'.

    El OMS NUNCA escribe a eFlow real (read-only). Esta costura aísla el DESTINO:
    - hoy: `SimExpedicionesWriter` → tabla sim_expedicionescabecera (Aurora, temporal).
    - mañana: `EpracEndpointWriter` → los endpoints que proveerá EPRAC, sin tocar el motor.
    """

    def actualizar_prioridad(self, pk: PedidoPK, prioridad: int) -> None:
        """Actualiza SOLO la PRIORIDAD de la expedición en eFlow; la situación NO cambia
        (queda DISP). Idempotente por la llave EFLOW."""
        ...

    def marcar_generada(self, pk: PedidoPK, prioridad: int) -> None:
        """Deja el pedido en TPEXSI='GENE' + PRIORIDAD. Idempotente por la llave EFLOW."""
        ...


class SimExpedicionesWriter:
    """Destino ACTUAL de la escritura 2 (temporal): sim_expedicionescabecera (Aurora).

    Simula la escritura a eFlow hasta que exista el endpoint EPRAC. En mock no toca
    DB (no-op observable). NO escribe a eFlow real.
    """

    def actualizar_prioridad(self, pk: PedidoPK, prioridad: int) -> None:
        if _modo_live():
            from tms_common import pg  # import local: el esqueleto corre sin el Layer en tests

            pg.query(SIM_PRIORIDAD_SQL,
                     [pk.id_almacen, pk.id_compania, pk.id_sucursal, pk.id_expedicion, prioridad])
        # En mock: no-op (cubierto por los tests que inyectan un escritor fake).

    def marcar_generada(self, pk: PedidoPK, prioridad: int) -> None:
        if _modo_live():
            from tms_common import pg  # import local: el esqueleto corre sin el Layer en tests

            pg.query(SIM_SITUACION_SQL,
                     [pk.id_almacen, pk.id_compania, pk.id_sucursal, pk.id_expedicion, prioridad])
        # En mock: no-op (la señal queda cubierta por los tests sobre el writer).


class EflowApiWriter:
    """Destino REAL (ambiente QA) de la escritura 2: el API REST de eFlow (EPRAC).

    Mismos dos verbos de la costura, ahora contra los endpoints documentados:
    - `actualizar_prioridad` → POST CambiarPrioridadExpedicion (solo el número; la situación no cambia).
    - `marcar_generada` → CambiarPrioridadExpedicion + GenerarAcciones (el API de EPRAC genera las
      acciones de picking y pasa la situación a SOAC; el "GENE" del OMS es la marca LOCAL en
      orders.wms_situation). Si el API rechaza el expediente (p. ej. ESTADO_INVALIDO) se lanza
      EflowApiError: el handoff queda 'disparo_pendiente' y el barrido lo reintenta.
    Activo con EFLOW_API_MODE=qa; EFLOW_API_WRITE=off lo deja en solo-lectura (no envía).
    """

    @staticmethod
    def _item(pk: PedidoPK) -> dict:
        return {"idAlmacen": pk.id_almacen, "idCompania": pk.id_compania,
                "idSucursal": pk.id_sucursal, "idExpedicion": pk.id_expedicion}

    def actualizar_prioridad(self, pk: PedidoPK, prioridad: int) -> None:
        from tms_common import eflow_api  # import local: el esqueleto corre sin el Layer en tests

        eflow_api.exigir_exito(
            eflow_api.cambiar_prioridad([{**self._item(pk), "prioridad": int(prioridad)}]),
            f"CambiarPrioridad {pk.id_expedicion}")

    def marcar_generada(self, pk: PedidoPK, prioridad: int) -> None:
        from tms_common import eflow_api

        item = self._item(pk)
        eflow_api.exigir_exito(eflow_api.cambiar_prioridad([{**item, "prioridad": int(prioridad)}]),
                               f"CambiarPrioridad {pk.id_expedicion}")
        eflow_api.exigir_exito(eflow_api.generar_acciones([item]), f"GenerarAcciones {pk.id_expedicion}")

    def ya_generadas(self, pks: list[PedidoPK]) -> set[PedidoPK]:
        """De `pks`, los que eFlow ya sacó de DISP (SOAC/GENE/PREP/EXPA): sus acciones ya se
        generaron. Protección del reintento: `GenerarAcciones` sobre un pedido ya GENE responde
        OK y lo devuelve a SOAC (probado en QA 2026-11-23), lo que puede generar el picking dos
        veces. Lanza EflowApiError si no se puede consultar (el llamador no reintenta a ciegas)."""
        if not pks:
            return set()
        from tms_common import eflow_api

        hoy = date.today()
        llaves = eflow_api.llaves_en_situacion(
            SITUACIONES_YA_GENERADAS, hoy - timedelta(days=VENTANA_GUARDIA_DIAS), hoy)
        return {pk for pk in pks
                if (pk.id_almacen, pk.id_compania, pk.id_sucursal, pk.id_expedicion) in llaves}


def _escritor_por_defecto() -> EscritorSituacion:
    """Escritor de escritura 2 por defecto, según el flag EFLOW_API_MODE.

    - `mock` (default): `SimExpedicionesWriter` → sim_expedicionescabecera (Aurora).
    - `qa`: `EflowApiWriter` → API REST de eFlow QA.
    """
    try:
        from tms_common import eflow_api  # import local: el esqueleto corre sin el Layer en tests
    except ImportError:
        return SimExpedicionesWriter()
    return EflowApiWriter() if eflow_api.activo() else SimExpedicionesWriter()


# --- Reconciliación: re-ejecuta la escritura 2 de los 'disparo_pendiente' -------
# Un pedido queda 'disparo_pendiente' cuando la escritura 1 (orders: GENE +
# oms_processed_at) se hizo pero la escritura 2 (costura) falló. Ya salió de la cola
# (oms_processed_at sellado), así que el barrido normal NO lo reintenta: esta pasada
# re-corre la costura por la llave EFLOW y, si pasa, lo deja 'completado'. Idempotente.
RECONCILIAR_SQL = """
SELECT eflow_id_almacen, eflow_id_compania, eflow_id_sucursal, eflow_id_expedicion, priority
FROM tbl_orders
WHERE handoff_status = 'disparo_pendiente'
ORDER BY oms_processed_at NULLS FIRST
LIMIT %s
"""

_COMPLETAR_SQL = """
UPDATE tbl_orders SET handoff_status = 'completado', updated_at = now()
WHERE eflow_id_almacen = %s AND eflow_id_compania = %s
  AND eflow_id_sucursal = %s AND eflow_id_expedicion = %s
"""


def reconciliar_pendientes(limite: int = 100, escritor: EscritorSituacion | None = None) -> int:
    """Re-ejecuta la costura de los pedidos en 'disparo_pendiente'. Devuelve cuántos
    quedaron 'completado'. En mock es no-op (0). Best-effort por pedido: si la costura
    de uno vuelve a fallar, se salta (queda pendiente) y sigue con el resto.

    Si el escritor sabe consultar eFlow (`ya_generadas`, API real), antes de reintentar se
    mira qué pedidos ya salieron de DISP: a esos NO se les vuelve a llamar GenerarAcciones
    (solo se reenvía la prioridad, idempotente). Si esa consulta falla, no se reintenta nada
    en este barrido: mejor esperar al siguiente que generar el picking dos veces."""
    if not _modo_live():
        return 0
    from tms_common import pg  # import local: el esqueleto corre sin el Layer en tests

    escritor = escritor or _escritor_por_defecto()
    pendientes = [(PedidoPK(f["eflow_id_almacen"], f["eflow_id_compania"],
                            f["eflow_id_sucursal"], f["eflow_id_expedicion"]), f["priority"])
                  for f in pg.query(RECONCILIAR_SQL, [limite])]
    ya_generadas: set[PedidoPK] = set()
    consultar = getattr(escritor, "ya_generadas", None)
    if pendientes and consultar is not None:
        try:
            ya_generadas = consultar([pk for pk, _ in pendientes])
        except Exception:  # noqa: BLE001 — sin saber la situación en eFlow no se reintenta
            _log.warning("reconciliar: no se pudo consultar la situación en eFlow; se reintenta en el "
                         "próximo barrido (%d pendientes)", len(pendientes), exc_info=True)
            return 0
    completados = 0
    for pk, prioridad in pendientes:
        try:
            if pk in ya_generadas:
                escritor.actualizar_prioridad(pk, prioridad)
            else:
                escritor.marcar_generada(pk, prioridad)
        except Exception:  # noqa: BLE001 — sigue con los demás; este queda pendiente
            continue
        pg.query(_COMPLETAR_SQL, [pk.id_almacen, pk.id_compania, pk.id_sucursal, pk.id_expedicion])
        completados += 1
    return completados


# --- Ventana de liberación (predicado puro, ADR-013) --------------------------

def _solo_fecha(valor: date) -> date:
    """Normaliza a `date` (acepta `date` o `datetime`) para comparar días, no horas."""
    return valor.date() if hasattr(valor, "date") else valor


def en_ventana_liberacion(dispatch_date, hoy: date, dias_prep_picking: int,
                          *, cliente_retira: bool = False, delivery_date=None) -> bool:
    """¿El pedido entra en la ventana de liberación? PURA respecto al reloj (`hoy`
    inyectado), para probarla sin DB. Reglas (política de producto, 2026-10-22):

    - CLIENTE-RETIRA: se libera DE INMEDIATO (el cliente recoge en bodega; no hay
      viaje que esperar, es alta prioridad). Ignora la ventana.
    - Con `dispatch_date`: `now() >= dispatch_date − dias_prep_picking`. `dispatch_date`
      es igual para todos los pedidos de un `numero_viaje` (lo estampa Planificación),
      así que la liberación por viaje sale "gratis": cruzan la ventana juntos.
    - `dispatch_date` NULL (p.ej. pedido sin coordenadas): se cae a `delivery_date`
      como ancla (`now() >= delivery_date − dias_prep_picking`). Si tampoco hay
      fecha => False (no se libera por barrido; queda para "Procesar a Eflow" manual).
    """
    if cliente_retira:
        return True
    ancla = dispatch_date if dispatch_date is not None else delivery_date
    if ancla is None:
        return False
    apertura = _solo_fecha(ancla) - timedelta(days=dias_prep_picking)
    return _solo_fecha(hoy) >= apertura


# --- Pasada 1: priorizar (deja DISP, NO libera) -------------------------------

def priorizar_pedido(
    pedido: PedidoCandidato,
    registro: RegistroPrioridad,
    corrida: str,
    *,
    estado: str = ESTADO_PRIORIZADO,
) -> None:
    """Pasada de PRIORIZACIÓN (ADR-013): UPDATE de prioridad/score/corrida en orders.

    DEJA `wms_situation = DISP` (no escribe 'GENE'), NO estampa `oms_processed_at` y
    NO llama a la costura: priorizar no libera. Idempotente por la llave EFLOW:
    re-correr el barrido re-prioriza lo no liberado sin duplicar, absorbiendo los
    cambios de replan (nuevo dispatch_date/lead_time_days).

    Entradas: el candidato (llave EFLOW), el resultado del motor (prioridad/score) y
    el id de corrida (prioritization_run_id, trazabilidad).
    Errores: propaga HttpError (vía pg) si Aurora falla y PedidoNoIngerido si el
      pedido no está en orders. En mock es un no-op observable.
    """
    params = [
        registro.prioridad, registro.score, estado, corrida,
        pedido.id_almacen, pedido.id_compania, pedido.id_sucursal, pedido.id_expedicion,
    ]
    _update_orders(PRIORIZAR_PEDIDO_SQL, params, pedido)


# --- Pasada 1b: sincronizar el número de prioridad a eFlow (sin liberar) -------

def sincronizar_prioridad(
    pedido: PedidoCandidato,
    registro: RegistroPrioridad,
    *,
    escritor: EscritorSituacion | None = None,
) -> None:
    """Pasada 1b (aclaración 2026-11-04, SOLO Cofersa): refleja en eFlow el NÚMERO de
    prioridad de un pedido priorizado-no-liberado, por la costura `actualizar_prioridad`.

    NO cambia la situación (queda DISP), NO estampa `oms_processed_at` y NO saca el
    pedido de la cola: solo sincroniza el número para que eFlow lo vea bajar hacia la
    salida. El llamador (`app.correr`) decide CUÁNDO llamarla: la primera vez y cada vez
    que la prioridad cambia (comparando contra la previa), nunca para EPA (pass-through).

    En vivo escribe hoy a sim_expedicionescabecera; mañana al endpoint EPRAC (UPDATE
    puro, el registro ya existe). En mock es un no-op observable. La costura se inyecta
    para tests (default SimExpedicionesWriter). Propaga el error de la costura: el barrido
    lo captura best-effort por pedido y lo reintenta en una corrida posterior.
    """
    escritor = escritor or _escritor_por_defecto()
    escritor.actualizar_prioridad(pedido.pk, registro.prioridad)


# --- Pasada 2: liberar (GENE + oms_processed_at + costura) ---------------------

def liberar_pedido(
    pedido: PedidoCandidato,
    registro: RegistroPrioridad,
    *,
    prioridad_liberacion: int | None = None,
    escritor: EscritorSituacion | None = None,
) -> str:
    """Pasada de LIBERACIÓN (ADR-013): las dos escrituras del handoff a eFlow.

    Escritura 1 (orders): wms_situation='GENE' + `oms_processed_at = now()` (=
    LIBERADO, saca el pedido de la cola). Escritura 2: fija la situación del WMS por
    la costura `EscritorSituacion` (hoy sim_expedicionescabecera). Orden fijo 1→2,
    sin 2PC; si la 2 falla, deja 'disparo_pendiente' para reconciliar (no lanza).

    `prioridad_liberacion` (DECIDED 0..n, aclaración 2026-11-04): prioridad a ESTAMPAR
    al liberar. Para una compañía priorizada por el OMS (Cofersa) el barrido pasa 0
    ("ya se va"): se escribe en orders.priority y se manda a eFlow. Para EPA
    (pass-through) el barrido pasa None → NO se toca orders.priority y la costura
    recibe la prioridad de origen (su prioridad de EFLOW, intacta).

    ponytail: OQ-REL1 (abierta, no bloquea v1, sin reconciliación aquí) — un pedido
    ya liberado (oms_processed_at sellado) que un replan mueva a otro viaje/fecha
    queda potencialmente stale; `oms_processed_at` NO se limpia automáticamente.
    Upgrade path: reconciliación cuando el negocio lo pida.

    Entradas: el candidato (llave EFLOW), el resultado del motor, la prioridad de
    liberación (opcional) y la costura de la escritura 2 (inyectable para tests;
    default SimExpedicionesWriter → sim_expedicionescabecera; mañana EpracEndpointWriter).
    Salida: 'completado' si ambas ok; 'disparo_pendiente' si la 1 ok pero la 2 falló.
    Errores: la escritura 1 propaga HttpError (vía pg) y PedidoNoIngerido si el
      pedido no está en orders; un fallo en la escritura 2 NO lanza.
    """
    escritor = escritor or _escritor_por_defecto()
    # Prioridad que se manda a eFlow: la de liberación si se indicó (Cofersa → 0),
    # si no, la de origen (EPA conserva su prioridad de EFLOW).
    prioridad_eflow = prioridad_liberacion if prioridad_liberacion is not None else registro.prioridad

    # --- Escritura 1: public.tbl_orders (Aurora). Idempotente por la llave EFLOW. ---
    _liberar_orders(pedido, ESTADO_PENDIENTE, prioridad_liberacion)

    # --- Escritura 2: fijar la situación del WMS vía la costura. Sin 2PC. ---
    try:
        escritor.marcar_generada(pedido.pk, prioridad_eflow)
    except Exception:  # noqa: BLE001 — no romper: queda pendiente para reconciliar
        _log.warning("liberar %s: la escritura a eFlow falló; queda disparo_pendiente",
                     pedido.id_expedicion, exc_info=True)
        return ESTADO_PENDIENTE

    # Confirmar: el pedido pasa a handoff_status='completado'.
    _liberar_orders(pedido, ESTADO_COMPLETADO, prioridad_liberacion)
    return ESTADO_COMPLETADO


def _liberar_orders(pedido: PedidoCandidato, estado: str, prioridad: int | None = None) -> None:
    # Sin prioridad → no se toca orders.priority (EPA). Con prioridad → se estampa
    # (Cofersa al liberar: 0). Idempotente al repetir la escritura con el mismo valor.
    if prioridad is None:
        params = [
            SITUACION_GENERADA, estado,
            pedido.id_almacen, pedido.id_compania, pedido.id_sucursal, pedido.id_expedicion,
        ]
        _update_orders(LIBERAR_PEDIDO_SQL, params, pedido)
    else:
        params = [
            SITUACION_GENERADA, estado, prioridad,
            pedido.id_almacen, pedido.id_compania, pedido.id_sucursal, pedido.id_expedicion,
        ]
        _update_orders(LIBERAR_PEDIDO_CON_PRIORIDAD_SQL, params, pedido)


def _update_orders(sql: str, params: list, pedido: PedidoCandidato) -> None:
    """UPDATE de orders por la llave EFLOW. En live exige RETURNING no vacío.

    En mock no hay DB: la escritura es un no-op observable (el estado se infiere del
    valor devuelto por la función llamadora). Centraliza el chequeo PedidoNoIngerido
    de las dos pasadas.
    """
    if _modo_live():
        from tms_common import pg  # import local: el esqueleto corre sin el Layer en tests
        if not pg.query(sql, params):
            raise PedidoNoIngerido(
                f"Pedido {pedido.id_almacen}/{pedido.id_compania}/{pedido.id_sucursal}/{pedido.id_expedicion} "
                "no está en orders: hay que cargarlo desde EFLOW antes de procesarlo."
            )
