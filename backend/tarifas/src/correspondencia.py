"""Persistencia y autorización del envío global de proformas, dentro de la VPC."""
import json
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

from tms_common import permissions
from tms_common.errors import HttpError

import correspondencia_rules as rules
import tarifas_db

CURRENT = "SELECT version, settings FROM tbl_tarifas_mail_config ORDER BY version DESC LIMIT 1"
JOB_FIELDS = (
    "id, proforma_id, origin, actor, config_version, rule_name, state, reason, gmail_id, attempts, "
    "created_at, updated_at, request_reason, reviewed_by, reviewed_at, review_note"
)
# Los datos de contacto son opcionales y no existen como columnas en todos los esquemas.
CARRIER_DOCUMENT_FIELDS = "c.tax_id, c.email, c.phone, c.address"

PROFORMA = f"""
SELECT p.id, p.country_id, p.carrier_id, p.number, p.status, p.currency, p.total_amount,
       p.carrier_name, p.email_sent_at, p.created_at, c.email AS carrier_email, k.name AS country_name,
       {CARRIER_DOCUMENT_FIELDS},
       o.name AS organization_name, to_jsonb(o)->>'address' AS organization_address,
       to_jsonb(o)->>'phone' AS organization_phone, to_jsonb(o)->>'email' AS organization_email
FROM tbl_tarifas_proformas p
LEFT JOIN tbl_carriers c ON c.id = p.carrier_id AND c.country_id = p.country_id
LEFT JOIN tbl_countries k ON k.id = p.country_id
LEFT JOIN tbl_organizations o ON o.id = k.organization_id
WHERE p.id = %s
"""
ITEMS = """
SELECT s.number, s.trip_number, s.settlement_date, i.amount, s.allocation,
       s.trip_info, s.trip->'clientCount' AS clients, s.cargo_value, s.trace, s.excluded_seqs
FROM tbl_tarifas_proforma_items i JOIN tbl_tarifas_settlements s ON s.id = i.settlement_id
WHERE i.proforma_id = %s AND i.state <> 'excluded' ORDER BY i.id LIMIT 2001
"""
EXCLUDED_ITEMS = """
SELECT s.number, i.exclusion_reason
FROM tbl_tarifas_proforma_items i JOIN tbl_tarifas_settlements s ON s.id = i.settlement_id
WHERE i.proforma_id = %s AND i.state = 'excluded' ORDER BY i.id LIMIT 2001
"""
SETTLEMENT = """
SELECT s.id, s.country_id, c.id AS carrier_id, s.number, s.currency, s.total_amount,
       COALESCE(c.name, '') AS carrier_name,
       c.email AS carrier_email, k.name AS country_name, to_jsonb(o)->>'email' AS organization_email
FROM tbl_tarifas_settlements s
JOIN tbl_countries k ON k.id = s.country_id
JOIN tbl_routes r ON r.id = s.trip_id AND r.organization_id = k.organization_id
LEFT JOIN tbl_carriers c ON c.id = r.carrier_id AND c.country_id = k.id
LEFT JOIN tbl_organizations o ON o.id = k.organization_id
WHERE s.id = %s
"""


def _record(row: dict) -> dict:
    return json.loads(json.dumps(row, default=str))


def _config(run) -> dict:
    found = run(CURRENT, [])
    if not found:
        raise HttpError(503, "Correspondencia aún no tiene configuración publicada.")
    return found[0]


def _require_configuration_access(user_id: str) -> str:
    if not user_id:
        raise HttpError(401, "Sesión no válida.")
    caller = permissions.for_user(user_id)
    caller.require("configuracion", "view")
    return caller.app_user_id


def _require_resend_admin(user_id: str) -> None:
    rows = tarifas_db.query(
        "SELECT id FROM tbl_app_users WHERE auth_user_id = %s AND is_active IS TRUE AND lower(email) = %s",
        [user_id, rules.ADMIN],
    ) if user_id else []
    if not rows:
        raise HttpError(403, "No tienes acceso a Correspondencia.")


def _values(proforma: dict) -> dict:
    return {"number": proforma["number"], "carrier": proforma["carrier_name"], "currency": proforma["currency"],
            "total": f'{proforma["currency"]} {proforma["total_amount"]:,.2f}',
            "country": proforma.get("country_name") or str(proforma["country_id"])}


def _compose(proforma: dict, config: dict, data: dict, automatic: bool, rule: dict | None,
             preview: bool = False) -> dict:
    rule = rule or rules.validate_rule({"name": "Proforma"}, config["fallbackLanguage"])
    carrier = proforma["carrier_email"]
    if automatic:
        sources = rule.get("recipientSources", ["carrier"])
        addresses = {"carrier": [carrier], "organization": [proforma.get("organization_email")], "fixed": rule["to"]}
        to = []
        for source in sources:
            to.extend(rules.recipients(addresses[source], "Destinatario de " + source, required=True))
        to = rules.recipients(list(dict.fromkeys(to)), "Para", required=True)
    else:
        suggested = [carrier] if carrier and rule["includeCarrier"] else []
        to = rules.recipients(data.get("to", suggested + rule["to"]), "Para", required=not preview)
    cc = rules.recipients(rule["cc"] if automatic else data.get("cc", rule["cc"]), "CC")
    bcc = rules.recipients(rule["bcc"] if automatic else data.get("bcc", rule["bcc"]), "CCO")
    result = rules.message(rule, _values(proforma), to, cc, bcc)
    if not automatic and "subject" in data:
        edited_format = data.get("format", result["format"])
        if edited_format != result["format"]:
            raise HttpError(409, "La plantilla cambió. Actualiza la vista previa antes de enviar.")
        result["subject"] = rules.text(data["subject"], "Asunto", 400, required=True)
        result["body"] = rules.text(data.get("body"), "Mensaje", 20000, required=True)
        if result["format"] == "html":
            rules.validate_html(result["body"])
    return result


def _insert(run, proforma_id, origin, actor, version, rule, message, state="queued", reason=None, event_key=None):
    idempotency_key = ("ON CONFLICT (proforma_id) WHERE origin IN ('manual', 'automatic') DO NOTHING"
                       if origin in ("manual", "automatic") else "")
    if event_key:
        idempotency_key = "ON CONFLICT (id) DO NOTHING"
    job_id = uuid5(NAMESPACE_URL, "urn:tms:correspondencia:" + event_key) if event_key else uuid4()
    rows = run(
        f"""
        INSERT INTO tbl_tarifas_mail_jobs
            (id, proforma_id, origin, actor, config_version, rule_name, message, state, reason, request_reason)
        VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s, %s)
        {idempotency_key} RETURNING {JOB_FIELDS}
        """,
        [str(job_id), proforma_id, origin, actor, version, (rule or {}).get("name"), json.dumps(message), state,
         None if origin == "resend" else reason, reason if origin == "resend" else None],
    )
    return _record(rows[0]) if rows else (_existing(run, proforma_id) if proforma_id else None)


def _existing(run, proforma_id):
    rows = run(f"SELECT {JOB_FIELDS} FROM tbl_tarifas_mail_jobs WHERE proforma_id = %s "
               "AND origin IN ('manual','automatic')", [proforma_id])
    return _record(rows[0]) if rows else None


def enqueue_approval(run, proforma: dict, actor: str) -> None:
    """Se invoca dentro de la misma transacción que cambia Aprobado."""
    record = _config(run)
    config = record["settings"]
    if config["paused"]:
        return
    proforma_id = proforma["id"]
    loaded = run(PROFORMA, [proforma_id])[0]
    rule = None
    try:
        rule = rules.select_rule(config, loaded, True)
        if rule is None:
            return
        message = _compose(loaded, config, {}, True, rule)
    except HttpError as err:
        _insert(run, proforma_id, "automatic", actor, record["version"], rule, {}, "blocked", str(err))
        return
    _insert(run, proforma_id, "automatic", actor, record["version"], rule, message)


def enqueue_created(run, event: str, row: dict, actor: str) -> None:
    """Las notificaciones de alta son independientes del envío del PDF aprobado."""
    found = run(CURRENT, [])
    if not found:
        return
    record = found[0]
    config = record["settings"]
    if config["paused"] or not any(rule.get("event") == event and rule["enabled"] for rule in config["rules"]):
        return
    loaded = run(PROFORMA if event == rules.CREATED else SETTLEMENT, [row["id"]])
    if not loaded:
        return
    rule = None
    key = f'{event}:{row["id"]}'
    try:
        rule = rules.select_rule(config, loaded[0], True, event)
        if rule is None:
            return
        message = {**_compose(loaded[0], config, {}, True, rule), "notificationOnly": True}
    except HttpError as err:
        _insert(run, None, "automatic", actor, record["version"], rule, {}, "blocked", str(err), event_key=key)
        return
    _insert(run, None, "automatic", actor, record["version"], rule, message, event_key=key)


def _manual(user_id: str, proforma_id: str, data: dict, preview: bool = False):
    from proformas_api import authorize_send

    authorization = authorize_send({"user_id": user_id, "proforma_id": proforma_id})
    if not authorization["ok"]:
        raise HttpError(authorization["status"], authorization["message"])
    is_resend = data.get("resend") is True
    if is_resend:
        _require_resend_admin(user_id)

    def apply(run):
        found = run(PROFORMA + " FOR UPDATE OF p", [proforma_id])
        if not found or found[0]["status"] != "Aprobado":
            raise HttpError(409, "Solo se puede enviar una proforma aprobada.")
        proforma = found[0]
        previous = _existing(run, proforma_id)
        record = _config(run)
        config = record["settings"]
        rule = rules.select_rule(config, proforma, False)
        paused_job = (previous and config["paused"] and previous["origin"] == "automatic"
                      and previous["state"] in ("queued", "retry"))
        if preview:
            resends = run(f"SELECT {JOB_FIELDS} FROM tbl_tarifas_mail_jobs WHERE proforma_id = %s "
                          "AND origin = 'resend' ORDER BY created_at DESC LIMIT 1", [proforma_id])
            result = {"job": previous, "alreadySent": bool(proforma["email_sent_at"]),
                      "resendJob": _record(resends[0]) if resends else None,
                      "message": None, "version": record["version"], "canTakeOver": bool(paused_job)}
            try:
                result["message"] = _compose(proforma, config, {}, False, rule, preview=True)
                if not result["message"]["to"]:
                    result["warning"] = "No se encontró un destinatario. Indica una dirección para continuar."
            except HttpError as err:
                result["warning"] = str(err)
            return result
        if data.get("version") not in (None, record["version"]):
            raise HttpError(409, "Cambió la configuración. Actualiza la vista previa antes de enviar.")
        origin = "manual"
        if is_resend:
            if not proforma["email_sent_at"]:
                raise HttpError(409, "Solo se puede reenviar una proforma con envío confirmado.")
            pending = run("SELECT id FROM tbl_tarifas_mail_jobs WHERE proforma_id = %s "
                          "AND origin = 'resend' AND state IN ('queued','retry','sending','unknown')", [proforma_id])
            if pending:
                raise HttpError(409, "Existe un reenvío pendiente o por verificar.")
            origin = "resend"
        elif previous and previous["state"] != "blocked" and not paused_job:
            return previous
        elif proforma["email_sent_at"]:
            return {"state": "sent", "reason": "Esta proforma ya fue enviada."}
        message = _compose(proforma, config, data, False, rule)
        if origin == "manual" and previous:
            changed = run(f"""
                UPDATE tbl_tarifas_mail_jobs SET state = 'queued', updated_at = now(), next_attempt = now(),
                    reason = NULL, actor = %s, origin = 'manual', message = %s::jsonb,
                    config_version = %s, rule_name = %s, attempts = 0
                WHERE id = %s AND (state = 'blocked' OR (%s AND origin = 'automatic' AND state IN ('queued','retry')))
                RETURNING {JOB_FIELDS}
                """, [user_id, json.dumps(message), record["version"], (rule or {}).get("name"),
                      previous["id"], bool(paused_job)])
            return _record(changed[0]) if changed else _existing(run, proforma_id)
        reason = rules.text(data.get("reason"), "Motivo", 400, required=True) if origin == "resend" else None
        return _insert(run, proforma_id, origin, user_id, record["version"], rule, message, reason=reason)

    return tarifas_db.run_in_transaction(apply)


def _publish(body, actor):
    settings, warnings = rules.validate_config(body)

    def apply(run):
        run("SELECT pg_advisory_xact_lock(830012)", [])
        current = _config(run)
        if body.get("version") != current["version"]:
            raise HttpError(409, "Otra persona publicó cambios. Vuelve a cargar la configuración.")
        result = run("INSERT INTO tbl_tarifas_mail_config(settings, actor) VALUES (%s::jsonb, %s) RETURNING version",
                     [json.dumps(settings), actor])
        return {**result[0], "settings": settings, "warnings": warnings}

    return tarifas_db.run_in_transaction(apply)


def _claim() -> dict | None:
    def apply(run):
        paused = _config(run)["settings"]["paused"]
        jobs = run("""
            SELECT * FROM tbl_tarifas_mail_jobs
            WHERE state IN ('queued','retry') AND next_attempt <= now()
              AND (origin <> 'automatic' OR NOT %s)
            ORDER BY next_attempt, created_at LIMIT 1 FOR UPDATE SKIP LOCKED
            """, [paused])
        if not jobs:
            return None
        job = jobs[0]
        if job["proforma_id"]:
            found = run(PROFORMA, [job["proforma_id"]])
            if not found or found[0]["status"] != "Aprobado" or (
                found[0]["email_sent_at"] and job["origin"] != "resend"
            ):
                run("UPDATE tbl_tarifas_mail_jobs SET state = 'blocked', reason = 'Proforma no elegible', "
                    "updated_at = now() WHERE id = %s RETURNING id", [job["id"]])
                return None
            job["proforma"] = found[0]
            job["items"] = run(ITEMS, [job["proforma_id"]])
            job["excluded_items"] = run(EXCLUDED_ITEMS, [job["proforma_id"]])
        elif not job["message"].get("notificationOnly"):
            job["proforma"] = {"number": "QA-0001", "carrier_name": "Transportista de prueba", "currency": "CRC",
                               "total_amount": "117614.33", "created_at": ""}
            job["items"] = [{"number": "LIQ-QA-0001", "trip_number": "VIAJE-QA-0001",
                             "settlement_date": "", "amount": "117614.33"}]
        run("UPDATE tbl_tarifas_mail_jobs SET state = 'sending', attempts = attempts + 1, updated_at = now() "
            "WHERE id = %s RETURNING id", [job["id"]])
        job["attempts"] += 1
        return _record(job)

    return tarifas_db.run_in_transaction(apply)


def _ready() -> bool:
    # Si un proceso desapareció mientras enviaba, no se sabe si Gmail aceptó el correo.
    tarifas_db.query("UPDATE tbl_tarifas_mail_jobs SET state = 'unknown', reason = 'Confirmación pendiente', "
                     "message = '{}'::jsonb, updated_at = now() WHERE state = 'sending' "
                     "AND updated_at < now() - interval '5 minutes' RETURNING id")
    tarifas_db.query("UPDATE tbl_tarifas_mail_jobs SET message = '{}'::jsonb WHERE message <> '{}'::jsonb "
                     "AND state = 'blocked' AND updated_at < now() - interval '30 days' RETURNING id")
    tarifas_db.query("UPDATE tbl_tarifas_mail_jobs SET state = 'blocked', reason = 'Envío vencido', "
                     "message = '{}'::jsonb, updated_at = now() WHERE state IN ('queued','retry') "
                     "AND created_at < now() - interval '30 days' RETURNING id")
    paused = _config(tarifas_db.query)["settings"]["paused"]
    return bool(tarifas_db.query("SELECT id FROM tbl_tarifas_mail_jobs WHERE state IN ('queued','retry') "
                                 "AND next_attempt <= now() AND (origin <> 'automatic' OR NOT %s) LIMIT 1", [paused]))


def _job_id(value) -> str:
    try:
        return str(UUID(value))
    except (ValueError, TypeError, AttributeError) as err:
        raise HttpError(400, "Identificador de envío no válido.") from err


def _finish(data):
    state = data.get("state")
    if state not in ("sent", "blocked", "unknown", "retry"):
        raise HttpError(400, "Estado de envío no válido.")
    gmail_id = data.get("gmailId")
    if state == "sent":
        gmail_id = rules.text(gmail_id, "Confirmación de Gmail", 128, required=True)
    else:
        gmail_id = None
    job_id = _job_id(data.get("id"))
    reason = rules.text(data.get("reason", ""), "Resultado", 200)

    def apply(run):
        jobs = run("""
            UPDATE tbl_tarifas_mail_jobs SET state = CASE WHEN %s = 'retry' AND attempts >= 3 THEN 'blocked' ELSE %s END,
            reason = NULLIF(%s,''), gmail_id = %s, updated_at = now(),
            next_attempt = now() + make_interval(mins => attempts * 2),
            message = CASE WHEN %s IN ('sent','unknown') THEN '{}'::jsonb ELSE message END
            WHERE id = %s AND state = 'sending' RETURNING proforma_id
            """, [state, state, reason, gmail_id, state, job_id])
        if jobs and state == "sent" and jobs[0]["proforma_id"]:
            run("UPDATE tbl_tarifas_proformas SET email_sent_at = COALESCE(email_sent_at, now()), updated_at = now() "
                "WHERE id = %s RETURNING id", [jobs[0]["proforma_id"]])
        return bool(jobs)

    return tarifas_db.run_in_transaction(apply)


def _reconcile(data: dict, actor: str):
    """La revisión se respalda con evidencia externa. No se reintenta automáticamente."""
    job_id = _job_id(data.get("id"))
    note = rules.text(data.get("note"), "Evidencia de revisión", 400, required=True)
    accepted = data.get("accepted")
    if type(accepted) is not bool:
        raise HttpError(400, "Indica si se confirmó la aceptación del correo.")

    def apply(run):
        jobs = run("SELECT proforma_id FROM tbl_tarifas_mail_jobs WHERE id = %s", [job_id])
        if not jobs:
            raise HttpError(404, "No existe el envío.")
        parent = jobs[0]["proforma_id"]
        if parent:
            run("SELECT id FROM tbl_tarifas_proformas WHERE id = %s FOR UPDATE", [parent])
        rows = run(f"""
            UPDATE tbl_tarifas_mail_jobs SET state = %s, reviewed_by = %s, reviewed_at = now(),
                review_note = %s, reason = %s, updated_at = now()
            WHERE id = %s AND state = 'unknown' RETURNING {JOB_FIELDS}
            """, ["sent" if accepted else "blocked", actor, note,
                  "Aceptación confirmada en revisión" if accepted else "No aceptado, según revisión", job_id])
        if not rows:
            raise HttpError(409, "El envío ya no está pendiente de verificación.")
        if accepted and parent:
            run("UPDATE tbl_tarifas_proformas SET email_sent_at = COALESCE(email_sent_at, now()), updated_at = now() "
                "WHERE id = %s RETURNING id", [parent])
        return _record(rows[0])

    return tarifas_db.run_in_transaction(apply)


def dispatch(event: dict) -> dict:
    try:
        if not rules.enabled():
            raise HttpError(404, "Correspondencia no está habilitada en este ambiente.")
        op = event.get("operation")
        if rules.local_preview() and op not in (
            "manual-preview", "authorize-admin", "settings", "version", "history", "preview"
        ):
            raise HttpError(403, "En localhost solo se permite revisar Correspondencia y preparar borradores.")
        data = event.get("data") or {}
        user_id = str(event.get("user_id") or "")
        if not isinstance(data, dict):
            raise HttpError(400, "Cuerpo no válido.")
        if op in ("manual", "manual-preview"):
            result = _manual(user_id, event.get("proforma_id", ""), data, preview=op == "manual-preview")
        elif op == "claim":
            result = _claim()
        elif op == "ready":
            result = _ready()
        elif op == "finish":
            result = _finish(data)
        else:
            actor = _require_configuration_access(user_id)
            result = _admin(op, data, actor)
        return {"ok": True, "result": result}
    except HttpError as err:
        return {"ok": False, "status": err.status, "message": str(err)}


def _admin(op: str, data: dict, actor: str):
    if op == "authorize-admin":
        return True
    if op == "settings":
        current = _config(tarifas_db.query)
        current["versions"] = tarifas_db.query("SELECT version, actor, created_at FROM tbl_tarifas_mail_config "
                                               "ORDER BY version DESC LIMIT 25")
        current["countries"] = tarifas_db.query("SELECT id, name FROM tbl_countries ORDER BY name")
        current["carriers"] = tarifas_db.query("SELECT id, name, country_id FROM tbl_carriers ORDER BY name")
        return _record(current)
    if op == "version":
        try:
            version = int(data.get("version", ""))
        except (ValueError, TypeError) as err:
            raise HttpError(400, "Versión no válida.") from err
        found = tarifas_db.query("SELECT settings FROM tbl_tarifas_mail_config WHERE version = %s", [version])
        if not found:
            raise HttpError(404, "No existe la versión solicitada.")
        return found[0]["settings"]
    if op == "publish":
        return _publish(data, actor)
    if op == "history":
        return [_record(row) for row in tarifas_db.query(f"SELECT {JOB_FIELDS} FROM tbl_tarifas_mail_jobs "
                                                        "ORDER BY created_at DESC LIMIT 100")]
    if op == "resolve":
        return _reconcile(data, actor)
    if op in ("preview", "test"):
        fallback = data.get("fallbackLanguage", "es")
        if op == "preview":
            rule = rules.validate_rule(data.get("rule"), fallback)
            to = rules.recipients(data.get("to", ["transportista@example.test"]), "Para", required=True)
            return rules.message(rule, rules.SAMPLE, to, rule["cc"], rule["bcc"])
        rule = rules.validate_rule(data.get("rule", {"name": "Prueba SMTP"}), fallback)
        to = rules.recipients(data.get("to"), "Para", required=True)
        if len(to) != 1:
            raise HttpError(400, "Indica un solo destinatario para la prueba.")
        message = rules.message(rule, rules.SAMPLE, to, [], [])
        message["subject"] = "[PRUEBA] " + message["subject"]
        record = _config(tarifas_db.query)
        return _insert(tarifas_db.query, None, "test", actor, record["version"], rule, message)
    raise HttpError(404, "Operación de Correspondencia desconocida.")
