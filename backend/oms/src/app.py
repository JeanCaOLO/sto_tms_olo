"""API y entrypoint del motor de reglas del OMS (esqueleto de 1a entrega).

Portado: módulo NUEVO (C2-RESUELTO: motor propio del OMS, no comparte con el TMS,
no porta el AST de src/lib/tarifas/). Sigue el patrón de los módulos del backend
(context/planning/eflow): handler = tms_handler(ROUTES), funciones de ruta
(event: dict) -> dict, SQL/lógica fuera del handler.

Rutas (esqueleto):
- GET  /api/v1/oms/health                              → estado + modo (mock/live).
- POST /api/v1/oms/corridas                            → barrido ADR-013: lee la
                                       cola, PRIORIZA todo (deja DISP), SINCRONIZA a
                                       eFlow el número de prioridad de los priorizados
                                       que cambió (pasada 1b, Cofersa) y LIBERA a eFlow
                                       solo los que cruzan la ventana
                                       (`dispatch_date − dias_prep_picking`).
- POST /api/v1/oms/viajes/{numero_viaje}/procesar      → acción manual "Procesar a
                                       Eflow" (gated por rol): libera los pedidos de
                                       un viaje IGNORANDO la ventana (adelanta la
                                       salida cuando picking/packing está ocioso).
- GET  /api/v1/oms/por-liberar                        → agenda "Por liberar pronto" del Panel
                                       (dia de liberacion en dias de trabajo + motivo).
- POST /api/v1/oms/pedidos/liberar                    → acción manual "Liberar pedido"
                                       (gated por rol): igual que la de viaje pero por
                                       llave EFLOW completa en `pedidos` (+ `motivo`
                                       opcional al log).

ADR-013 desacopla PRIORIZAR (no escribe 'GENE', no estampa oms_processed_at) de
LIBERAR (escribe 'GENE' por la costura + oms_processed_at = now()). La liberación
es POR VIAJE "gratis": `dispatch_date` es igual para todos los pedidos de un
`numero_viaje`, se lee SOLO orders.

El barrido también es invocable por EventBridge (schedule: cada hora a los :15, de 05:15 a
16:15 hora de Costa Rica, todos los días; hora de corte / por compañía = futuro) reutilizando `correr()`; el handler HTTP es el
disparador manual. El schedule se cablea en infrastructure-design (DIFERIDA).
"""

from __future__ import annotations

import os
from dataclasses import asdict
from datetime import date, datetime, timezone

from tms_common import permissions
from tms_common.errors import HttpError
from tms_common import pg
from tms_common.event import auth_user, json_body, path_param
from tms_common.handler import tms_handler
from tms_common.responses import json_response

import cola_candidatos
import feriados
import handoff_pedidos
import motor_reglas
import oms_log
import reglas_config
from models import PedidoCandidato, PedidoPK, RegistroPrioridad

# Permiso de la liberación manual a eFlow ("Liberar pedido" y "Procesar a Eflow" por viaje).
# Es un módulo propio de la matriz (sql/89): lo tienen el rol Coordinador y los
# administradores (Admin, SuperAdministrador…, por código: todo el catálogo sin filas).
# Tener `oms.cola` (ver o editar la Cola) NO basta.
PERMISO_PROCESAR = ("oms.liberar", "edit")


def _modo() -> str:
    return os.environ.get("OMS_SOURCE", "mock")


def _ok(body: object) -> dict:
    return json_response(200, {"data": body, "error": None})


def _corrida_id(hoy: date) -> str:
    return f"oms-{hoy.isoformat()}-{datetime.now(timezone.utc).strftime('%H%M%S')}"


# Prioridad de respaldo para una compañía 'no priorizar' cuyo pedido llega sin
# prioridad de origen (no debería pasar: EPA la trae). Número alto = baja urgencia,
# para no colarlo como urgente por error.
PRIORIDAD_PREEXISTENTE_DEFECTO = 99

# Prioridad que se estampa al LIBERAR en una compañía priorizada por el OMS (Cofersa):
# 0 = "ya se va" (DECIDED 0..n, aclaración 2026-11-04). Se escribe en orders.priority y
# se manda a eFlow; nunca aparece en la cola (la cola solo lista los NO liberados).
PRIORIDAD_LIBERADO = 0


def _registro_preexistente(pedido: PedidoCandidato) -> RegistroPrioridad:
    """Registro para una compañía que NO se prioriza (EPA): conserva la prioridad
    de origen (`orders.priority`) sin pasar por el motor. Se usa solo para la costura
    de liberación (escribir la PRIORIDAD a eFlow); el barrido no toca `orders.priority`."""
    prioridad = pedido.priority if pedido.priority is not None else PRIORIDAD_PREEXISTENTE_DEFECTO
    return RegistroPrioridad(pk=pedido.pk, prioridad=prioridad, score=0.0, cliente_retira=False)


def _resolver_registros(pedidos, resolver_config, hoy: date):
    """Resuelve (pedido, config, registro) por pedido. Las compañías con
    `priorizar=true` pasan por el motor; las de `priorizar=false` conservan su
    prioridad de origen (no se recalcula)."""
    resueltos = []
    for pedido in pedidos:
        config = resolver_config(pedido)
        if config.priorizar:
            registro = motor_reglas.priorizar_uno(pedido, config, hoy)
        else:
            registro = _registro_preexistente(pedido)
        resueltos.append((pedido, config, registro))
    return resueltos


def _offset_liberacion(pedido, config) -> int:
    """Días de anticipo de la ventana de liberación (handoff con Planificación 2026-11-09).

    FUENTE por ZONA: `pedido.dias_anticipo` sale de tbl_zones.dias_anticipo por la zona
    TMS del pedido (orders.tms_zone_id). Si el pedido NO hizo match de zona (tms_zone_id
    NULL o fuera de toda geocerca) → `dias_anticipo` es None y se cae al DEFAULT por scope
    `config.dias_prep_picking` (oms_rule_configs, default 1). Reemplaza como fuente al
    fijo por scope, manteniendo `dias_prep_picking` solo como respaldo.
    """
    return pedido.dias_anticipo if pedido.dias_anticipo is not None else config.dias_prep_picking


def _liberar(trios, motivos: dict | None = None) -> tuple[int, int, list]:
    """Pasada 2 (ADR-013): libera los trios (pedido, config, registro) dados a eFlow.

    La prioridad de LIBERACIÓN depende del scope: una compañía priorizada por el OMS
    (Cofersa) pasa a 0 al liberar ("ya se va"); una pass-through (EPA) conserva su
    prioridad de EFLOW (prioridad_liberacion=None → no se toca orders.priority).

    `motivos` = {PedidoPK: motivo} (el que calculo el barrido); sin el, la liberacion es
    MANUAL y se escribe `oms_release_reason = 'manual'`.
    Devuelve (liberados, pendientes, detalle). 'liberado' = handoff completado;
    'pendiente' = escritura 1 ok pero la costura (escritura 2) falló (reconciliable).
    """
    liberados = pendientes = 0
    detalle = []
    for pedido, config, registro in trios:
        prioridad_liberacion = PRIORIDAD_LIBERADO if config.priorizar else None
        motivo = (motivos or {}).get(pedido.pk, handoff_pedidos.MOTIVO_MANUAL)
        estado = handoff_pedidos.liberar_pedido(pedido, registro, prioridad_liberacion=prioridad_liberacion,
                                                motivo=motivo)
        if estado == handoff_pedidos.ESTADO_COMPLETADO:
            liberados += 1
        else:
            pendientes += 1
        prioridad_final = prioridad_liberacion if prioridad_liberacion is not None else registro.prioridad
        detalle.append({"pk": asdict(registro.pk), "prioridad": prioridad_final,
                        "cliente_retira": registro.cliente_retira, "estado_handoff": estado})
    return liberados, pendientes, detalle


def _sincronizar_prioridades(trios, corrida_id: str) -> int:
    """Pasada 1b (ADR-013, aclaración 2026-11-04): refleja en eFlow el número de
    prioridad de los pedidos priorizados-no-liberados cuya prioridad cambió (el llamador
    ya los filtró). Best-effort por pedido: si la costura de uno falla, lo registra y
    sigue; un barrido posterior reintenta cuando la prioridad vuelva a cambiar. Devuelve
    cuántos se sincronizaron."""
    sincronizados = 0
    for pedido, _config, registro in trios:
        try:
            handoff_pedidos.sincronizar_prioridad(pedido, registro)
            sincronizados += 1
        except Exception as exc:  # noqa: BLE001 — un sync fallido no aborta el barrido
            oms_log.registrar("sync_prioridad",
                              f"Sync de prioridad falló exp={pedido.id_expedicion}: {exc}",
                              level="warn", corrida_id=corrida_id,
                              detail={"pk": asdict(registro.pk), "error": str(exc)})
    return sincronizados


def correr(
    *,
    hoy: date | None = None,
    limite: int = 100,
    resolver_config=None,
) -> dict:
    """Barrido ADR-013 de punta a punta: lee la cola → PRIORIZA todo → LIBERA ventana.

    Entradas:
      - hoy: fecha de la corrida (default: hoy en hora de Costa Rica). Inyectable para tests.
      - limite: tope de pedidos a leer de la cola.
      - resolver_config: cómo resolver la ConfiguracionReglas por scope.
    Salida: resumen dict (corrida, total, priorizados, liberados, pendientes,
      prioridades). Solo se liberan los pedidos cuyo `dispatch_date` cruza la ventana
      `now() >= dispatch_date − dias_anticipo`, donde `dias_anticipo` sale de la ZONA del
      pedido (tbl_zones) y, si no hubo match de zona, del default por scope
      `dias_prep_picking` (ver `_offset_liberacion`); el resto queda priorizado-no-liberado
      (DISP) para que un barrido posterior lo libere cuando llegue su día.
    """
    hoy = hoy or feriados.hoy_cr()
    corrida_id = _corrida_id(hoy)
    resolver_config = resolver_config or reglas_config.cargar_resolver()

    try:
        pedidos: list[PedidoCandidato] = cola_candidatos.candidatos(limite=limite)
        # Feriados de los paises de los pedidos: UNA carga por corrida.
        feriados_por_pais = feriados.cargar((p.country_id for p in pedidos), hoy)
        resueltos = _resolver_registros(pedidos, resolver_config, hoy)

        # Pasada 1: priorizar SOLO las compañías con priorizar=true (deja DISP, sin
        # oms_processed_at). Las de priorizar=false (EPA) conservan su prioridad de
        # origen: el barrido NO toca orders.priority.
        for pedido, config, registro in resueltos:
            if config.priorizar:
                handoff_pedidos.priorizar_pedido(pedido, registro, corrida_id)

        # Pasada 2: liberar los que cruzan la ventana (apliquen o no priorización; por
        # viaje "gratis": mismo dispatch_date en un numero_viaje => cruzan juntos).
        en_ventana = []
        motivos = {}
        for pedido, config, registro in resueltos:
            libera, motivo = handoff_pedidos.evaluar_liberacion(
                pedido.dispatch_date, hoy, _offset_liberacion(pedido, config),
                cliente_retira=registro.cliente_retira,
                delivery_date=pedido.fecha_expedicion_planificada,
                no_laborables=feriados.de_pedido(feriados_por_pais, pedido.country_id))
            if libera:
                en_ventana.append((pedido, config, registro))
                motivos[pedido.pk] = motivo
        liberados, pendientes, prioridades = _liberar(en_ventana, motivos)

        # Pasada 1b: sincronizar a eFlow el número de prioridad de los priorizados que
        # SIGUEN en cola (no se liberaron en esta corrida) y cuyo número CAMBIÓ respecto
        # al previo (orders.priority que trae el candidato; None = primera vez). Solo
        # priorizar=true (EPA conserva su prioridad de EFLOW, no se sincroniza). A los
        # que se liberan en esta misma corrida NO se les manda el número intermedio: la
        # liberación ya les escribe el 0.
        en_ventana_pks = {
            (p.id_almacen, p.id_compania, p.id_sucursal, p.id_expedicion)
            for p, _, _ in en_ventana
        }
        a_sincronizar = [
            (pedido, config, registro)
            for pedido, config, registro in resueltos
            if config.priorizar
            and (pedido.id_almacen, pedido.id_compania, pedido.id_sucursal,
                 pedido.id_expedicion) not in en_ventana_pks
            and registro.prioridad != pedido.priority
        ]
        sincronizados = _sincronizar_prioridades(a_sincronizar, corrida_id)

        # Pasada 3 (reconciliación): re-corre la costura de los 'disparo_pendiente'
        # que un barrido previo dejó a medias (escritura 1 ok, escritura 2 falló).
        reconciliados = handoff_pedidos.reconciliar_pendientes(limite=limite)
    except Exception as exc:  # noqa: BLE001 — registra el fallo y re-lanza
        # Best-effort: si la BD está caída, este log también falla (solo CloudWatch).
        oms_log.registrar("barrido", f"Barrido FALLÓ: {exc}", level="error",
                          corrida_id=corrida_id, detail={"error": str(exc)})
        raise

    priorizados = sum(1 for _, config, _ in resueltos if config.priorizar)
    resumen = {
        "total": len(pedidos),
        "priorizados": priorizados,
        "liberados": liberados,
        "pendientes": pendientes,
        "sincronizados": sincronizados,
        "reconciliados": reconciliados,
    }
    oms_log.registrar(
        "barrido",
        f"Barrido: {priorizados} priorizados, {liberados} liberados, "
        f"{sincronizados} sincronizados, {pendientes} pendientes, {reconciliados} reconciliados",
        level="warn" if pendientes else "info",
        corrida_id=corrida_id,
        detail=resumen,
    )

    return {
        "corrida": corrida_id,
        "modo": _modo(),
        **resumen,
        "prioridades": prioridades,
    }


def procesar_viaje(event: dict) -> dict:
    """Acción manual "Procesar a Eflow": libera los pedidos de un viaje (gated por rol).

    Reusa la pasada de liberación de ADR-013 filtrada por `numero_viaje`, IGNORANDO
    la ventana temporal (adelanta la salida cuando picking/packing está ocioso). Body
    opcional `{"id_expediciones": [...]}` restringe a un subconjunto de pedidos del
    viaje. Prioriza esos pedidos primero (por si aún no se priorizaron) y los libera.
    """
    permissions.for_event(event).require(*PERMISO_PROCESAR)
    numero_viaje = path_param(event, "numero_viaje")
    cuerpo = json_body(event) or {}
    subconjunto = cuerpo.get("id_expediciones")
    subconjunto = set(subconjunto) if subconjunto else None

    hoy = feriados.hoy_cr()
    corrida_id = _corrida_id(hoy)

    resolver_config = reglas_config.cargar_resolver()
    try:
        # Toda la cola del viaje (sin el tope del barrido). Dentro de un viaje el nº de
        # expedición alcanza: el nº de viaje ya lleva la compañía.
        pedidos = [
            p for p in cola_candidatos.por_viaje(numero_viaje)
            if subconjunto is None or p.id_expedicion in subconjunto
        ]
        resueltos = _resolver_registros(pedidos, resolver_config, hoy)
        # Prioriza (si aplica) y libera; "Procesar a Eflow" ignora la ventana.
        for pedido, config, registro in resueltos:
            if config.priorizar:
                handoff_pedidos.priorizar_pedido(pedido, registro, corrida_id)
        liberados, pendientes, prioridades = _liberar(resueltos)
    except Exception as exc:  # noqa: BLE001 — registra el fallo y re-lanza
        oms_log.registrar("procesar_viaje", f"Procesar viaje {numero_viaje} FALLÓ: {exc}",
                          level="error", corrida_id=corrida_id, actor="manual",
                          detail={"numero_viaje": numero_viaje, "error": str(exc)})
        raise

    oms_log.registrar(
        "procesar_viaje",
        f'"Procesar a Eflow" viaje {numero_viaje}: {len(pedidos)} pedidos, {liberados} liberados, {pendientes} pendientes',
        level="warn" if pendientes else "info",
        corrida_id=corrida_id,
        actor="manual",
        detail={"numero_viaje": numero_viaje, "total": len(pedidos), "liberados": liberados,
                "pendientes": pendientes, "subconjunto": sorted(subconjunto) if subconjunto else None},
    )

    return _ok({
        "corrida": corrida_id,
        "modo": _modo(),
        "numero_viaje": numero_viaje,
        "total": len(pedidos),
        "priorizados": len(pedidos),
        "liberados": liberados,
        "pendientes": pendientes,
        "prioridades": prioridades,
    })


_CAMPOS_LLAVE = ("id_almacen", "id_compania", "id_sucursal", "id_expedicion")


def _llave_texto(pk: PedidoPK) -> tuple:
    return (pk.id_almacen, pk.id_compania, pk.id_sucursal, pk.id_expedicion)


def _llaves_del_body(pedidos) -> set[PedidoPK]:
    """Valida `pedidos` del body: lista no vacía de llaves EFLOW con los 4 campos en texto."""
    error = HttpError(400, "pedidos debe ser una lista no vacía de llaves "
                           "{id_almacen, id_compania, id_sucursal, id_expedicion} en texto")
    if not isinstance(pedidos, list) or not pedidos:
        raise error
    llaves = set()
    for p in pedidos:
        if not isinstance(p, dict) or not all(isinstance(p.get(c), str) and p.get(c) for c in _CAMPOS_LLAVE):
            raise error
        llaves.add(PedidoPK(*(p[c] for c in _CAMPOS_LLAVE)))
    return llaves


def liberar_pedidos(event: dict) -> dict:
    """Acción manual "Liberar pedido" (gated por rol): libera pedidos puntuales de la cola.

    Análogo por PEDIDO de `procesar_viaje` (DECIDED 2026-11-04: la única interacción
    manual del Responsable OMS es liberar). Body:
    `{"pedidos": [{"id_almacen", "id_compania", "id_sucursal", "id_expedicion"}, ...], "motivo": "opcional"}`.
    El pedido se identifica por la llave EFLOW COMPLETA (el nº de expedición solo puede
    repetirse entre compañías) y se busca en toda la cola, sin el tope del barrido.
    Cofersa (priorizar=true): prioridad 0 + GENE + eFlow. EPA (pass-through): conserva su
    prioridad de origen. Ignora la ventana temporal. Reusa `_resolver_registros` y `_liberar`.
    """
    permissions.for_event(event).require(*PERMISO_PROCESAR)
    cuerpo = json_body(event) or {}
    solicitados = _llaves_del_body(cuerpo.get("pedidos"))
    motivo = (cuerpo.get("motivo") or "").strip() or None

    hoy = feriados.hoy_cr()
    corrida_id = _corrida_id(hoy)
    resolver_config = reglas_config.cargar_resolver()
    try:
        pedidos = cola_candidatos.por_llaves(sorted(solicitados, key=_llave_texto))
        resueltos = _resolver_registros(pedidos, resolver_config, hoy)
        for pedido, config, registro in resueltos:
            if config.priorizar:
                handoff_pedidos.priorizar_pedido(pedido, registro, corrida_id)
        liberados, pendientes, prioridades = _liberar(resueltos)
    except Exception as exc:  # noqa: BLE001 — registra el fallo y re-lanza
        oms_log.registrar("liberar_pedido", f"Liberar pedidos FALLÓ: {exc}",
                          level="error", corrida_id=corrida_id, actor="manual",
                          detail={"pedidos": [asdict(k) for k in sorted(solicitados, key=_llave_texto)],
                                  "motivo": motivo, "error": str(exc)})
        raise

    no_encontrados = [asdict(k) for k in sorted(solicitados - {p.pk for p in pedidos}, key=_llave_texto)]
    oms_log.registrar(
        "liberar_pedido",
        f'"Liberar pedido": {len(pedidos)} pedidos, {liberados} liberados, {pendientes} pendientes',
        level="warn" if pendientes else "info",
        corrida_id=corrida_id,
        actor="manual",
        detail={"pedidos": [asdict(k) for k in sorted(solicitados, key=_llave_texto)], "motivo": motivo,
                "total": len(pedidos), "liberados": liberados, "pendientes": pendientes,
                "no_encontrados": no_encontrados},
    )

    return _ok({
        "corrida": corrida_id,
        "modo": _modo(),
        "total": len(pedidos),
        "liberados": liberados,
        "pendientes": pendientes,
        "no_encontrados": no_encontrados,
        "prioridades": prioridades,
    })


# "Por liberar pronto" es parte del Panel del OMS: se gatea con el módulo real del catálogo
# (tbl_app_modules tiene oms.panel, oms.cola…; no existe "oms" a secas, que solo dejaría pasar
# a los administradores).
PERMISO_VER = ("oms.panel", "view")
MAX_PROXIMAS = 8


def _encabezado(event: dict, nombre: str) -> str | None:
    return (event.get("headers") or {}).get(nombre) or None


def por_liberar(event: dict) -> dict:
    """GET /api/v1/oms/por-liberar: agenda "Por liberar pronto" del Panel.
    Agrupa por fecha de salida los pedidos priorizados y aun no liberados, y calcula el dia
    en que el barrido los libera (N dias de TRABAJO antes de la salida, con la misma funcion
    que usa el barrido) y su motivo (`ventana` | `dia_no_laborable`). Filtra por la
    organizacion del usuario, los paises que puede ver y los encabezados del selector
    (`x-warehouse-id`, `x-customer-id`, `x-country-id`)."""
    caller = permissions.for_event(event)
    caller.require(*PERMISO_VER)
    org = pg.query("SELECT organization_id FROM tbl_app_users WHERE auth_user_id = %s",
                   [auth_user(event)["id"]])
    if not org:
        raise HttpError(401, "No existe app_user para este usuario autenticado.")
    pedidos = cola_candidatos.priorizados_pendientes(
        str(org[0]["organization_id"]),
        warehouse=_encabezado(event, "x-warehouse-id"),
        customer=_encabezado(event, "x-customer-id"),
        country=_encabezado(event, "x-country-id"),
        paises_permitidos=caller.country_filter)
    hoy = feriados.hoy_cr()
    feriados_por_pais = feriados.cargar((p.country_id for p in pedidos), hoy)
    resolver_config = reglas_config.cargar_resolver()
    grupos: dict[tuple, dict] = {}
    for pedido in pedidos:
        if pedido.dispatch_date is None:
            continue
        apertura, motivo = handoff_pedidos.fecha_apertura(
            pedido.dispatch_date, _offset_liberacion(pedido, resolver_config(pedido)),
            feriados.de_pedido(feriados_por_pais, pedido.country_id))
        salida = handoff_pedidos._solo_fecha(pedido.dispatch_date)
        grupo = grupos.setdefault((salida, apertura, motivo), {"pedidos": 0, "viajes": set()})
        grupo["pedidos"] += 1
        if pedido.numero_viaje:
            grupo["viajes"].add(pedido.numero_viaje)
    proximas = [
        {"dispatchDate": salida.isoformat(), "ventanaAbre": apertura.isoformat(),
         "abreHoy": apertura <= hoy, "motivo": motivo,
         "pedidos": g["pedidos"], "viajes": len(g["viajes"])}
        for (salida, apertura, motivo), g in sorted(grupos.items(), key=lambda kv: (kv[0][0], kv[0][1]))
    ]
    return _ok(proximas[:MAX_PROXIMAS])


def health(_event: dict) -> dict:
    return _ok({"ok": True, "modo": _modo(), "motor": "oms-reglas"})


def ejecutar_corrida(_event: dict) -> dict:
    return _ok(correr())


ROUTES = {
    "GET /api/v1/oms/health": health,
    "POST /api/v1/oms/corridas": ejecutar_corrida,
    "POST /api/v1/oms/viajes/{numero_viaje}/procesar": procesar_viaje,
    "POST /api/v1/oms/pedidos/liberar": liberar_pedidos,
    "GET /api/v1/oms/por-liberar": por_liberar,
}

_http_handler = tms_handler(ROUTES)


def _es_evento_programado(event: object) -> bool:
    """True si el evento viene de EventBridge Scheduler (W1), no de API Gateway."""
    return isinstance(event, dict) and (
        event.get("detail-type") == "Scheduled Event" or event.get("source") == "aws.events"
    )


def handler(event: dict, context: object) -> dict:
    """Entrypoint Lambda. Dos disparadores sobre la misma función:
    - EventBridge Scheduler (W1, cada hora): corre el barrido ADR-013 (`correr()`).
    - API Gateway HTTP: despacha las rutas (health, corrida manual, procesar viaje).
    """
    if _es_evento_programado(event):
        return correr()
    return _http_handler(event, context)
