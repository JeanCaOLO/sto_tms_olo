"""Decisiones sobre las fases de una proforma: aprobar, rechazar, quitar, reenviar, apelar, reiniciar o anular.

Todo cambio de estado de una proforma o de una fase pasa por aquí (la API genérica los rechaza, ver
`check_direct_write`): así quién puede aprobar cada fase lo decide el servidor, no el navegador.
Una decisión escribe en UNA transacción: la fase, el estado de la proforma y la bitácora.
"""

import base64
import binascii
import json

from tms_common import permissions
from tms_common.errors import HttpError
from tms_common.event import auth_user, json_body, path_param
from tms_common.responses import json_response

import correspondencia
import correspondencia_rules
import proformas_flow
import tarifas_carrier
import tarifas_db
import tarifas_perms
import tarifas_sql
from tarifas_proforma_content import LOCK_PARENT_SQL

MODULE = "tarifas.proformas"
PROFORMAS = "tarifas_proformas"
PHASES = "tarifas_proforma_phases"
CLAIMS = "tarifas_proforma_claims"
ITEMS = "tarifas_proforma_items"
# Estado que toman las liquidaciones de una proforma cuando ésta cambia (anulada: se liberan en Borrador).
SETTLEMENT_STATUS = {"Anulado": "Borrador"}
# Motivo con el que se excluyen los ítems cuando el liquidador reinicia la liquidación por un reclamo.
RESTART_REASON = "Reinicio por reclamo"
# Lo único que decide un usuario transportista: aprobar o rechazar la fase que le toca.
CARRIER_ACTIONS = ("approve", "reject")
DIRECT_STATUS_MESSAGE = "El estado y las fases de una proforma cambian solo con su decisión (aprobar, rechazar, quitar fase)."
CARRIER_PREFIX = "carrier-acceptance:"
MAX_INVOICE_BYTES = 2 * 1024 * 1024


def _has_carrier_prefix(phase_id: object) -> bool:
    return isinstance(phase_id, str) and phase_id.startswith(CARRIER_PREFIX)


def _is_role_phase(phase: dict, role: str) -> bool:
    return phase.get("approver_type") == "role" and str(phase.get("role_name") or "").strip().lower() == role


def _is_carrier_phase(phase: dict) -> bool:
    return _has_carrier_prefix(phase["id"]) or _is_role_phase(phase, "transportista")


def validate_created_flow(run, proforma: dict, phases: list[dict]) -> None:
    """Comprueba que la proforma copie las fases activas y su orden sin reinterpretar la plantilla."""
    template = run(
        "SELECT name, approver_type, role_name, user_id, approver_label "
        "FROM tbl_tarifas_proforma_flow_phases WHERE country_id = %s AND active "
        "ORDER BY position, id", [proforma["country_id"]])
    if sum(_is_role_phase(row, "transportista") for row in template) != 1 or len(template) < 2:
        raise HttpError(409, "Configura una fase activa de Transportista y al menos una fase interna de aprobación.")
    user_ids = {str(row["user_id"]) for row in template if row["approver_type"] == "user"}
    if user_ids:
        eligible = run("""
            SELECT u.id::text AS id FROM tbl_app_users u LEFT JOIN tbl_roles r ON r.id = u.role_id
            WHERE u.id::text = ANY(%s::text[]) AND u.is_active
              AND u.carrier_id IS NULL AND lower(trim(COALESCE(r.name, ''))) <> 'transportista'
            """, [sorted(user_ids)])
        if {row["id"] for row in eligible} != user_ids:
            raise HttpError(409, "Selecciona una cuenta interna activa para cada fase asignada a una persona.")
    fields = ("name", "approver_type", "role_name", "user_id", "approver_label")
    actual = sorted(phases, key=lambda row: row["position"])
    if len(actual) != len(template) or any(
            row["position"] != position or any(row[key] != expected[key] for key in fields)
            for position, (row, expected) in enumerate(zip(actual, template), start=1)):
        raise HttpError(409, "El flujo de aprobación cambió. Actualiza la pantalla y vuelve a crear la proforma.")


def validate_new_phase(row: dict, parents: dict) -> None:
    is_carrier = _is_role_phase(row, "transportista")
    if (row.get("proforma_id") not in parents or row.get("state") != "pendiente"
            or type(row.get("position")) is not int or not 1 <= row["position"] <= 1000
            or (_has_carrier_prefix(row.get("id")) != is_carrier)
            or (is_carrier and row.get("id") != CARRIER_PREFIX + row["proforma_id"])
            or any(row.get(key) is not None for key in ("decided_by", "decided_at", "removed_by", "comment"))):
        raise HttpError(409, "Solo se pueden añadir fases válidas y pendientes a una proforma nueva.")


def _invoice_pdf(value) -> str:
    if not isinstance(value, str) or len(value) > ((MAX_INVOICE_BYTES + 2) // 3) * 4:
        raise HttpError(400, "Adjunta una factura PDF de hasta 2 MB.")
    try:
        pdf = base64.b64decode(value, validate=True)
    except (ValueError, binascii.Error) as err:
        raise HttpError(400, "El archivo de la factura no es válido.") from err
    if len(pdf) > MAX_INVOICE_BYTES or not pdf.startswith(b"%PDF-") or not pdf.rstrip().endswith(b"%%EOF"):
        raise HttpError(400, "El archivo de la factura debe ser un PDF válido de hasta 2 MB.")
    return value


def get_invoice(event: dict) -> dict:
    caller = tarifas_perms.for_event(event)
    caller.require(MODULE, "view")
    _, phases = _load(path_param(event, "id"), caller)
    phase_ids = [p["id"] for p in phases if _is_carrier_phase(p) and p["state"] == "aprobada"]
    if not phase_ids:
        raise HttpError(404, "Factura no encontrada.")
    rows = tarifas_db.query(
        "SELECT encode(pdf, 'base64') AS pdf FROM tbl_tarifas_carrier_invoices "
        "WHERE phase_id = ANY(%s::text[]) ORDER BY id DESC LIMIT 1", [phase_ids])
    if not rows:
        raise HttpError(404, "Factura no encontrada.")
    response = json_response(200, {"data": {"pdf": rows[0]["pdf"].replace("\n", "")}})
    response["headers"]["Cache-Control"] = "no-store"
    return response


def get_document_recipient(event: dict) -> dict:
    caller = tarifas_perms.for_event(event)
    caller.require(MODULE, "view")
    proforma, _ = _load(path_param(event, "id"), caller)
    rows = tarifas_db.query(
        f"SELECT {correspondencia.CARRIER_DOCUMENT_FIELDS} FROM tbl_carriers c WHERE c.id = %s AND c.country_id = %s",
        [proforma["carrier_id"], proforma["country_id"]],
    )
    response = json_response(200, {"data": rows[0] if rows else {}})
    response["headers"]["Cache-Control"] = "no-store"
    return response


def get_trip_origins(event: dict) -> dict:
    caller = tarifas_perms.for_event(event)
    caller.require(MODULE, "view")
    proforma, _ = _load(path_param(event, "id"), caller)
    rows = tarifas_db.query("""
        WITH trip_warehouses AS (
            SELECT DISTINCT s.id AS settlement_id, w.id AS warehouse_id
            FROM tbl_tarifas_proforma_items i
            JOIN tbl_tarifas_settlements s ON s.id = i.settlement_id
            JOIN tbl_routes r ON r.id = s.trip_id
            LEFT JOIN tbl_plan_trips t ON t.id = r.plan_trip_id
            LEFT JOIN tbl_route_plans p ON p.id = t.plan_id
            LEFT JOIN tbl_stores st ON st.id = r.store_id
            JOIN tbl_warehouses w ON w.id = COALESCE(p.warehouse_id, st.warehouse_id)
              AND w.organization_id = r.organization_id AND w.country_id = s.country_id
            WHERE i.proforma_id = %s
        ), warehouse_zones AS MATERIALIZED (
            SELECT w.id, z.name
            FROM (SELECT DISTINCT warehouse_id FROM trip_warehouses) tw
            JOIN tbl_warehouses w ON w.id = tw.warehouse_id
            JOIN tbl_zones z ON z.id = public.fn_zona_tms(w.latitude::numeric, w.longitude::numeric, w.id)
        )
        SELECT t.settlement_id, z.name FROM trip_warehouses t JOIN warehouse_zones z ON z.id = t.warehouse_id
        """, [proforma["id"]])
    return json_response(200, {"data": {row["settlement_id"]: row["name"] for row in rows}})


def check_direct_write(table: str, kind: str, values: object) -> None:
    """La API genérica no puede saltarse el flujo: ni cambiar fases ni el estado de una proforma."""
    if correspondencia_rules.enabled():
        if table == "tarifas_proforma_email_config":
            raise HttpError(405, "Configura el correo desde Correspondencia.")
        if table == PROFORMAS and isinstance(values, dict) and (
                kind == "update" and "email_sent_at" in values or values.get("email_sent_at") is not None):
            raise HttpError(405, "La confirmación de envío se registra desde Correspondencia.")
    if table == CLAIMS and kind in ("insert", "update", "delete"):
        raise HttpError(405, "Los reclamos cambian solo con la decisión de la proforma (rechazar, apelar, reiniciar).")
    if table == ITEMS and kind == "delete":
        raise HttpError(405, "Un ítem de proforma no se borra: se excluye con motivo.")
    if table == PHASES and kind in ("update", "delete"):
        raise HttpError(405, DIRECT_STATUS_MESSAGE)
    if table == PROFORMAS and kind == "delete":
        raise HttpError(405, "Una proforma no se borra: se anula.")
    if table == PROFORMAS and kind == "update" and isinstance(values, dict) and "status" in values:
        raise HttpError(405, DIRECT_STATUS_MESSAGE)
    if table == PROFORMAS and kind == "insert" and isinstance(values, dict) and values.get("status") != "En Revisión":
        raise HttpError(405, "Una proforma nueva debe comenzar en revisión.")


def _load(proforma_id: str, caller: permissions.Permissions, run=None) -> tuple[dict, list[dict]]:
    sql, params = "SELECT id, country_id, carrier_id, status FROM tbl_tarifas_proformas WHERE id = %s", [proforma_id]
    query = run or tarifas_db.query
    rows = query(LOCK_PARENT_SQL if run else sql, params)
    if not rows or not _in_scope(caller, rows[0]["country_id"]) or not tarifas_carrier.owns(caller, rows[0]["carrier_id"]):
        raise HttpError(404, "Proforma no encontrada.")
    phases = query(
        "SELECT id, position, name, state, approver_type, role_name, user_id FROM tbl_tarifas_proforma_phases "
        "WHERE proforma_id = %s ORDER BY position", [proforma_id])
    return rows[0], phases


def _open_claim(proforma_id: str, run=None) -> dict | None:
    """El reclamo vigente de la proforma: abierto (espera al liquidador) o apelado (espera a la fase)."""
    rows = (run or tarifas_db.query)(
        "SELECT id, phase_id, status, reason FROM tbl_tarifas_proforma_claims "
        "WHERE proforma_id = %s AND status IN ('abierto', 'apelado') ORDER BY created_at DESC LIMIT 1", [proforma_id])
    return rows[0] if rows else None


def _in_scope(caller: permissions.Permissions, country_id: object) -> bool:
    allowed = caller.country_filter
    return allowed is None or str(country_id) in allowed


def _phase_sql(fields: dict, actor: str) -> tuple[str, list]:
    if fields.get("reset"):
        return ("UPDATE tbl_tarifas_proforma_phases SET state = 'pendiente', decided_by = NULL, decided_at = NULL, "
                "comment = NULL WHERE id = %s RETURNING id", [])
    removed = ", removed_by = %s" if fields.get("removed") else ""
    sql = ("UPDATE tbl_tarifas_proforma_phases SET state = %s, decided_by = %s, decided_at = now(), comment = %s"
           f"{removed} WHERE id = %s AND state = 'pendiente' RETURNING id")
    params = [fields["state"], actor, fields.get("comment")] + ([actor] if fields.get("removed") else [])
    return sql, params


def _audit_sql(proforma_id: str, action: str, actor: str, role: str | None, before: str, after: str, reason: str | None):
    return ("INSERT INTO tbl_tarifas_audit_log (id, entity, entity_id, action, user_name, role, before, after, reason, created_at) "
            "VALUES (%s, 'proforma', %s, %s, %s, %s, %s::jsonb, %s::jsonb, %s, now()) RETURNING id",
            [tarifas_sql.new_id("audit"), proforma_id, action, actor, role or "desconocido",
             json.dumps({"status": before}), json.dumps({"status": after}), reason])


def decide(event: dict) -> dict:
    """POST /api/tarifas/proformas/{id}/decision — body: { action, phaseId?, comment? }."""
    caller = tarifas_perms.for_event(event)
    proforma_id = path_param(event, "id")
    body = json_body(event)
    if not isinstance(body, dict):
        raise HttpError(400, "El body debe ser un objeto JSON")
    action = str(body.get("action") or "")
    # Aprobar/rechazar corresponde al aprobador de la fase, no a quien puede editar
    # proformas en general. La lectura permite llegar a esa validación; _plan vuelve
    # a comprobar asignación y turno, también después del bloqueo transaccional.
    # Las demás operaciones conservan el permiso de edición y sus reglas propias.
    if action not in CARRIER_ACTIONS or not caller.can(MODULE, "view"):
        caller.require(MODULE, "edit")
    proforma, phases = _load(proforma_id, caller)
    if caller.carrier_id is not None and action not in CARRIER_ACTIONS:
        raise HttpError(403, "Tu usuario de transportista solo puede aprobar o rechazar.")
    actor = auth_user(event).get("email") or caller.app_user_id
    claim = _open_claim(proforma_id) if action in ("approve", "reject", "appeal", "restart") else None
    plan = _plan(proforma, phases, action, body, caller, claim)
    requested_phase_id = body.get("phaseId")
    invoice = None
    if action == "approve" and any(p["id"] == requested_phase_id and _is_carrier_phase(p) for p in phases):
        invoice = _invoice_pdf(body.get("invoicePdf"))
    comment = str(body.get("comment") or "").strip() or None

    def apply(run) -> list:
        nonlocal proforma, phases, claim, plan
        proforma, phases = _load(proforma_id, caller, run)
        claim = _open_claim(proforma_id, run) if action in ("approve", "reject", "appeal", "restart") else None
        plan = _plan(proforma, phases, action, body, caller, claim)
        if action == "approve" and any(p["id"] == requested_phase_id and _is_carrier_phase(p) for p in phases):
            run("INSERT INTO tbl_tarifas_carrier_invoices (phase_id, actor_id, pdf) "
                "VALUES (%s, %s, decode(%s, 'base64')) RETURNING id",
                [requested_phase_id, caller.app_user_id, invoice or _invoice_pdf(body.get("invoicePdf"))])
        for phase_id, fields in plan["changes"]:
            sql, params = _phase_sql(fields, actor)
            rows = run(sql, params + [phase_id])
            if not rows:  # otro usuario decidió esta fase antes: se revierte todo
                raise HttpError(409, "La fase ya fue decidida por otra persona. Actualiza la pantalla.")
        run("UPDATE tbl_tarifas_proformas SET status = %s, updated_at = now() WHERE id = %s RETURNING id",
            [plan["status"], proforma_id])
        # El estado de las liquidaciones incluidas sigue al de la proforma (anulada = vuelven a Borrador).
        if action == "restart":
            # Reinicio por reclamo: las liquidaciones se anulan con el motivo del reclamo y el viaje vuelve a "Por liquidar".
            run("UPDATE tbl_tarifas_settlements SET status = 'Anulado', void_kind = 'reclamo', void_reason = %s, claim_id = %s, "
                "updated_at = now() WHERE id IN (SELECT settlement_id FROM tbl_tarifas_proforma_items "
                "WHERE proforma_id = %s AND state <> 'excluded') AND status IN ('Borrador', 'En Revisión', 'Aprobado') "
                "AND superseded_by IS NULL RETURNING id", [claim["reason"], claim["id"], proforma_id])
        else:
            run("UPDATE tbl_tarifas_settlements SET status = %s, updated_at = now() "
                "WHERE id IN (SELECT settlement_id FROM tbl_tarifas_proforma_items WHERE proforma_id = %s AND state <> 'excluded') "
                "AND status IN ('Borrador', 'En Revisión', 'Aprobado') AND superseded_by IS NULL RETURNING id",
                [SETTLEMENT_STATUS.get(plan["status"], plan["status"]), proforma_id])
        for sql, params in _claim_sql(action, proforma, phases, claim, body, actor, caller, comment):
            run(sql, params)
        if action == "restart":
            run("UPDATE tbl_tarifas_proforma_items SET state = 'excluded', exclusion_reason = %s "
                "WHERE proforma_id = %s AND state <> 'excluded' RETURNING id", [RESTART_REASON, proforma_id])
        if action == "annul":
            run("UPDATE tbl_tarifas_proforma_items SET state = 'excluded', exclusion_reason = 'Proforma anulada' "
                "WHERE proforma_id = %s AND state <> 'excluded' RETURNING id", [proforma_id])
        sql, params = _audit_sql(proforma_id, action, actor, caller.role_name, proforma["status"], plan["status"],
                                 (str(body.get("comment") or "").strip() or None))
        run(sql, params)
        if (correspondencia_rules.can_enqueue() and proforma["status"] != "Aprobado"
                and plan["status"] == "Aprobado"):
            correspondencia.enqueue_approval(run, proforma, actor)
        return []

    tarifas_db.run_in_transaction(apply, retries=2)
    return json_response(200, {"status": plan["status"], "phases": _load(proforma_id, caller)[1]})


def _claim_sql(action: str, proforma: dict, phases: list[dict], claim: dict | None, body: dict, actor: str,
               caller: permissions.Permissions, comment: str | None) -> list[tuple[str, list]]:
    """Efecto de la decisión sobre el reclamo: un rechazo lo abre, apelar lo pasa a la fase, aprobar tras apelar
    lo acepta, rechazar de nuevo tras apelar lo cierra como rechazado y abre otro, reiniciar lo cierra."""
    ops: list[tuple[str, list]] = []
    close = "UPDATE tbl_tarifas_proforma_claims SET status = %s, resolved_by = %s, resolved_at = now() WHERE id = %s RETURNING id"
    if action == "reject":
        phase = next(p for p in phases if p["id"] == body.get("phaseId"))
        if claim and claim["status"] == "apelado":
            ops.append((close, ["rechazado", actor, claim["id"]]))
        ops.append(("INSERT INTO tbl_tarifas_proforma_claims (id, country_id, proforma_id, phase_id, phase_name, raised_by, "
                    "raised_role, reason, status, created_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'abierto', now()) RETURNING id",
                    [tarifas_sql.new_id("prc"), proforma["country_id"], proforma["id"], phase["id"], phase["name"],
                     actor, caller.role_name, comment]))
    elif action == "approve" and claim and claim["status"] == "apelado" and claim["phase_id"] == body.get("phaseId"):
        ops.append((close, ["aceptado", actor, claim["id"]]))
    elif action == "appeal":
        ops.append(("UPDATE tbl_tarifas_proforma_claims SET status = 'apelado', appeal_reason = %s, appealed_by = %s, "
                    "appealed_at = now() WHERE id = %s RETURNING id", [comment, actor, claim["id"]]))
    elif action == "restart":
        ops.append((close, ["reiniciado", actor, claim["id"]]))
    return ops


def authorize_send(event: dict) -> dict:
    """Invocación directa (no HTTP) de la Lambda de envío, que corre fuera de la VPC y no ve Aurora.

    `{ "action": "authorize_send", "user_id": <auth id>, "proforma_id": ... }` -> `{ ok, status?, message? }`.
    Solo se puede enviar una proforma APROBADA, de un país del usuario, con permiso de editar proformas."""
    try:
        caller = permissions.for_user(str(event.get("user_id") or ""))
        caller.require(MODULE, "edit")
        tarifas_carrier.forbid_write(caller)  # enviar el correo no es cosa del transportista
        proforma, _ = _load(str(event.get("proforma_id") or ""), caller)
    except HttpError as err:
        return {"ok": False, "status": err.status, "message": str(err)}
    if proforma["status"] != "Aprobado":
        return {"ok": False, "status": 409, "message": f'La proforma está "{proforma["status"]}": solo se envía una aprobada.'}
    return {"ok": True}


def _plan(proforma: dict, phases: list[dict], action: str, body: dict, caller: permissions.Permissions,
          claim: dict | None = None) -> dict:
    status = proforma["status"]
    if action == "restart":
        if not proformas_flow.can_manage(caller.role_name, caller.is_admin):
            raise HttpError(403, "Solo el liquidador puede reiniciar la liquidación por un reclamo.")
        if claim is None or claim["status"] != "abierto" or status != "Borrador":
            raise HttpError(409, "Solo se puede reiniciar una proforma con un reclamo abierto.")
        return {"changes": [], "status": "Anulado"}
    if action == "appeal" and (claim is None or claim["status"] != "abierto"):
        raise HttpError(409, "Solo se puede apelar un reclamo abierto.")
    if action == "annul":
        if status in ("Anulado", "Pagado"):
            raise HttpError(409, f'Una proforma "{status}" no se puede anular.')
        if not str(body.get("comment") or "").strip():
            raise HttpError(400, "Indica el motivo de la anulación.")
        return {"changes": [], "status": "Anulado"}
    if status in ("Anulado", "Pagado"):
        raise HttpError(409, f'La proforma está "{status}": ya no admite decisiones.')
    phase_id = body.get("phaseId")
    if any(phase["id"] == phase_id and _is_carrier_phase(phase) for phase in phases):
        if action == "skip":
            raise HttpError(409, "La aceptación y factura del transportista son obligatorias.")
        if action in CARRIER_ACTIONS and str(proforma["carrier_id"]) != caller.carrier_id:
            raise HttpError(403, "Solo el transportista de la proforma puede decidir esta fase.")
    elif action in CARRIER_ACTIONS and caller.carrier_id is not None:
        raise HttpError(403, "Tu usuario solo puede decidir la fase de transportista.")
    if action == "skip" and any(_is_carrier_phase(phase) for phase in phases):
        if any(phase["id"] == body.get("phaseId") and _is_role_phase(phase, "gerente") for phase in phases):
            raise HttpError(409, "La aprobación del gerente es obligatoria.")
    return proformas_flow.plan_decision(
        phases, body.get("phaseId"), action,
        user_id=caller.app_user_id, role_name=caller.role_name, is_admin=caller.is_admin, comment=body.get("comment"))
