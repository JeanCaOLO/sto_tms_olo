"""Conexión del buzón global y procesamiento de trabajos desde fuera de la VPC."""
import json
import os
import smtplib
from datetime import datetime, timezone
from email.message import EmailMessage

import gmail_send
import proforma_document
import smtp_transport

def local_preview() -> bool:
    return os.environ.get("TMS_LOCAL_MAIL_PREVIEW") == "on"


def enabled() -> bool:
    if local_preview():
        return os.environ.get("TMS_GLOBAL_MAIL", "on") != "off"
    return os.environ.get("ENVIRONMENT") == "dev" and os.environ.get("TMS_GLOBAL_MAIL") == "on"


def sender() -> str:
    configured = os.environ.get("TMS_MAIL_GLOBAL_SENDER", "").strip().casefold()
    if not configured:
        raise gmail_send.MailError(503, "Configura el remitente global en el stack de correo.")
    try:
        return gmail_send.clean_recipients([configured])[0]
    except gmail_send.MailError as err:
        raise gmail_send.MailError(503, "El remitente global configurado no es válido.") from err


def call(operation: str, user_id: str = "", data: dict | None = None, proforma_id: str = ""):
    request = {"action": "correspondence", "operation": operation, "user_id": user_id,
               "data": data or {}, "proforma_id": proforma_id}
    if not local_preview() and os.environ.get("TARIFAS_FUNCTION"):
        import boto3
        response = boto3.client("lambda").invoke(
            FunctionName=os.environ["TARIFAS_FUNCTION"], Payload=json.dumps(request).encode("utf-8"))
        if response.get("FunctionError"):
            raise gmail_send.MailError(502, "No se pudo consultar Correspondencia.")
        payload = json.loads(response["Payload"].read())
    else:
        import correspondencia
        payload = correspondencia.dispatch(request)
    if not payload.get("ok"):
        raise gmail_send.MailError(payload.get("status", 502), payload.get("message", "Correspondencia no está disponible."))
    return payload.get("result")


def status(verify: bool) -> dict:
    if local_preview():
        try:
            preview_sender = sender()
        except gmail_send.MailError:
            preview_sender = None
        return {"email": preview_sender, "connected": False, "localPreview": True}
    expected_sender = sender()
    settings = smtp_transport.read_settings(expected_sender)
    result = {"email": expected_sender, "connected": settings is not None}
    if settings:
        result.update(host=settings.host, port=settings.port, security=settings.security)
    if verify and settings:
        try:
            with smtp_transport.session(settings):
                result["verifiedAt"] = datetime.now(timezone.utc).isoformat()
        except smtplib.SMTPAuthenticationError as err:
            raise gmail_send.MailError(503, "El servidor SMTP no aceptó las credenciales de AWS.") from err
        except (smtplib.SMTPException, OSError) as err:
            raise gmail_send.MailError(503, "Falló la conexión SMTP segura.") from err
    return result


def _envelope(job: dict) -> tuple[EmailMessage, list[str]]:
    message = job["message"]
    to = gmail_send.clean_recipients(message.get("to"))
    cc = gmail_send.clean_recipients(message["cc"]) if message.get("cc") else []
    bcc = gmail_send.clean_recipients(message["bcc"]) if message.get("bcc") else []
    targets = to + cc + bcc
    policy = os.environ.get("TMS_MAIL_DEV_RECIPIENTS", "").strip()
    allowed = {address.strip().casefold() for address in policy.split(",")
               if address.strip()}
    if policy != "*" and not all(email.casefold() in allowed for email in targets):
        raise gmail_send.MailError(400, "Hay destinatarios fuera de la lista de prueba de dev.")
    pdf = None
    if not message.get("notificationOnly"):
        if not job["items"] or len(job["items"]) > 2000:
            raise gmail_send.MailError(400, "La proforma no tiene una cantidad de ítems admitida para envío.")
        pdf = proforma_document.render(
            job["proforma"], job["items"], message["language"], job.get("excluded_items", []),
        )
    return gmail_send.make_message(
        sender(), to, message["subject"], message["body"], pdf, message["fileName"],
        cc=cc, html_body=message["format"] == "html"), targets


def process_one() -> dict:
    if local_preview():
        return {"processed": False}
    if not call("ready"):
        return {"processed": False}
    try:
        settings = smtp_transport.read_settings(sender())
        if not settings:
            return {"processed": False, "reason": "SMTP aún no está configurado."}
        with smtp_transport.session(settings) as client:
            return _process_claimed(client, settings.sender)
    except gmail_send.MailError as err:
        return {"processed": False, "reason": str(err)}
    except (smtplib.SMTPException, OSError):
        return {"processed": False, "reason": "No se pudo establecer la sesión SMTP."}


def _process_claimed(client, from_address: str) -> dict:
    job = call("claim")
    if not job:
        return {"processed": False}
    try:
        message, targets = _envelope(job)
        outcome = smtp_transport.deliver(client, from_address, targets, message)
    except gmail_send.MailError as err:
        outcome = {"state": "blocked", "reason": str(err)}
    except (ValueError, ArithmeticError, KeyError, TypeError):
        outcome = {"state": "blocked", "reason": "No se pudo preparar el mensaje o el PDF."}
    finished = call("finish", data={"id": job["id"], **outcome})
    return {"processed": bool(finished), "state": outcome["state"]}
