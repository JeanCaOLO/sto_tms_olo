"""Transporte SMTP autenticado con TLS obligatorio."""
import json
import os
import smtplib
import ssl
from contextlib import contextmanager
from dataclasses import dataclass, field
from email import policy
from email.message import EmailMessage
from email.utils import formatdate, make_msgid

from gmail_send import MailError


@dataclass(frozen=True)
class Settings:
    host: str
    port: int
    user: str
    password: str = field(repr=False)
    sender: str
    security: str


def read_settings(expected_sender: str) -> Settings | None:
    import boto3

    raw = boto3.client("secretsmanager").get_secret_value(SecretId=os.environ["TMS_SMTP_SECRET_NAME"])
    values = json.loads(raw["SecretString"])
    if not values:
        return None
    try:
        host = values["SMTP_HOST"].strip()
        port = int(values["SMTP_PORT"])
        user = values["SMTP_USER"].strip()
        password = values["SMTP_PASSWORD"]
        sender = values["SMTP_FROM"].strip().casefold()
        security = str(values.get("SMTP_SECURITY") or ("tls" if port == 465 else "starttls")).lower()
    except (KeyError, TypeError, AttributeError, ValueError) as err:
        raise MailError(503, "La configuración SMTP en AWS está incompleta.") from err
    if (not all((host, user, password)) or not isinstance(password, str)
            or port not in (465, 587, 2525) or security not in ("tls", "starttls")
            or sender != expected_sender):
        raise MailError(503, "Revisa el remitente global y los parámetros SMTP de AWS.")
    return Settings(host, port, user, password, sender, security)


@contextmanager
def session(settings: Settings):
    context = ssl.create_default_context()
    timeout = 8
    if settings.security == "tls":
        client = smtplib.SMTP_SSL(settings.host, settings.port, timeout=timeout, context=context)
    else:
        client = smtplib.SMTP(settings.host, settings.port, timeout=timeout)
    try:
        client.ehlo()
        if settings.security == "starttls":
            client.starttls(context=context)
            client.ehlo()
        client.login(settings.user, settings.password)
        yield client
    finally:
        client.close()


def _refusal(status: int) -> dict:
    if 400 <= status < 500:
        return {"state": "retry", "reason": f"El servidor SMTP rechazó temporalmente el envío ({status})."}
    return {"state": "blocked", "reason": f"El servidor SMTP rechazó el envío ({status})."}


def deliver(client: smtplib.SMTP, sender: str, recipients: list[str], message: EmailMessage) -> dict:
    """Exige aceptación de todos los destinatarios antes de transmitir el mensaje."""
    message_id = make_msgid(domain=sender.split("@", 1)[1])
    message["Message-ID"] = message_id
    message["Date"] = formatdate(usegmt=True)
    payload = message.as_bytes(policy=policy.SMTP.clone(cte_type="7bit"))
    submitted = False
    try:
        code, _ = client.mail(sender)
        if code != 250:
            return _refusal(code)
        for address in recipients:
            code, _ = client.rcpt(address)
            if code not in (250, 251, 252):
                return _refusal(code)
        submitted = True
        code, _ = client.data(payload)
        if code != 250:
            return _refusal(code)
    except smtplib.SMTPResponseException as err:
        return _refusal(err.smtp_code)
    except (smtplib.SMTPException, OSError):
        if submitted:
            return {"state": "unknown", "reason": "SMTP no confirmó el resultado. Revisar antes de reenviar."}
        return {"state": "retry", "reason": "La conexión SMTP se perdió antes de transmitir el mensaje."}
    # Conserva el campo de confirmación que usa la API de Tarifas existente.
    return {"state": "sent", "gmailId": message_id}
