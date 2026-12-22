"""Regresiones del correo global. El proveedor y la VPC se simulan para CI."""
import smtplib
from email.message import EmailMessage
from uuid import uuid4

import pytest

from conftest import body_of, http_event, load_stack_module
from tms_common.errors import HttpError


def setup_rule(module, **fields):
    return module.validate_rule({"name": "Regla QA", **fields}, "es")


def test_publicacion_rechaza_dos_reglas_activas_con_la_misma_prioridad():
    module = load_stack_module("tarifas", "correspondencia_rules")
    with pytest.raises(HttpError, match="prioridades distintas"):
        module.validate_config({"paused": False, "fallbackLanguage": "es", "rules": [
            {"name": "General", "enabled": True},
            {"name": "Otro envío", "enabled": True, "countryId": "b198be22-858a-42b5-936f-14b1dc7882ae"},
        ]})


def test_resolucion_usa_solo_reglas_activas_en_el_envio_automatico():
    module = load_stack_module("tarifas", "correspondencia_rules")
    rule = setup_rule(module, enabled=True)
    inactive = setup_rule(module, name="Regla pausada", priority=1)
    proforma = {"country_id": "cr", "carrier_id": "otro"}
    assert module.select_rule({"rules": [inactive, rule]}, proforma, True) is rule
    assert module.select_rule({"rules": [inactive]}, proforma, True) is None


def test_plantilla_compartida_se_resuelve_desde_la_version_publicada():
    module = load_stack_module("tarifas", "correspondencia_rules")
    template_id = str(uuid4())
    config = {"paused": False, "fallbackLanguage": "es", "rules": [
        {"name": "Activa", "enabled": True, "templateId": template_id},
        {"name": "Manual", "priority": 200, "templateId": template_id},
        {"name": "Anterior", "subject": "Asunto propio"},
    ], "templates": [{"id": template_id, "name": "Compartida", "subject": "Liquidación {number}"}]}
    published, _ = module.validate_config(config)
    assert "subject" not in published["rules"][0]
    assert published["rules"][2]["subject"] == "Asunto propio"
    for automatic in (True, False):
        selected = module.select_rule(published, {"country_id": "cr", "carrier_id": "otro"}, automatic)
        assert selected["name"] == "Activa" and selected["subject"] == "Liquidación {number}"
    config["templates"] = []
    with pytest.raises(HttpError, match="plantilla existente"):
        module.validate_config(config)


def test_correo_de_prueba_encola_un_solo_destino_y_sin_copias(monkeypatch):
    module = load_stack_module("tarifas", "correspondencia")
    monkeypatch.setattr(module, "_config", lambda run: {"version": 4})
    monkeypatch.setattr(module, "_insert", lambda run, proforma_id, origin, actor, version, rule, message:
                        (proforma_id, origin, actor, version, message))
    data = {"rule": {"name": "Prueba", "cc": ["audit@example.test"], "bcc": ["hidden@example.test"]},
            "to": ["qa@example.test"]}
    proforma, origin, actor, version, message = module._admin("test", data, "admin")
    assert (proforma, origin, actor, version) == (None, "test", "admin", 4)
    assert message["to"] == ["qa@example.test"] and message["cc"] == message["bcc"] == []
    assert message["subject"].startswith("[PRUEBA] ") and "QA-0001" in message["subject"]
    with pytest.raises(HttpError, match="un solo destinatario"):
        module._admin("test", {**data, "to": ["qa@example.test", "second@example.test"]}, "admin")


def test_html_escapa_variables_y_firma_y_elimina_copias_duplicadas():
    module = load_stack_module("tarifas", "correspondencia_rules")
    rule = setup_rule(module, format="html", body="<p>{carrier}</p>", signature='<img src="https://example.test">')
    preview = module.message(rule, {"carrier": "<b>Empresa</b>", "number": "QA-0001"},
                             ["carrier@example.test"], ["Carrier@example.test"], ["audit@example.test"])
    assert preview["body"].startswith("<p>&lt;b&gt;Empresa&lt;/b&gt;</p>")
    assert "<img" not in preview["body"]
    assert preview["cc"] == [] and preview["bcc"] == ["audit@example.test"]


def test_smtp_no_reintenta_un_resultado_incierto():
    module = load_stack_module("tarifas-mail", "smtp_transport")

    class Session:
        def mail(self, address):
            return 250, b"ok"

        def rcpt(self, address):
            return 250, b"ok"

        def data(self, message):
            raise smtplib.SMTPServerDisconnected("Sin respuesta")

    assert module.deliver(Session(), "sender@example.test", ["qa@example.test"], EmailMessage())["state"] == "unknown"


def test_dev_bloquea_destinos_fuera_de_lista_y_genera_pdf_de_servidor(monkeypatch):
    module = load_stack_module("tarifas-mail", "global_mail")
    monkeypatch.setenv("TMS_MAIL_DEV_RECIPIENTS", "carrier@example.test, audit@example.test")
    monkeypatch.setenv("TMS_MAIL_GLOBAL_SENDER", "aplicacionesolo@ologistics.com")
    job = {
        "proforma": {"number": "QA-0001", "carrier_name": "Transportes QA", "currency": "CRC",
                     "total_amount": "117614.33", "created_at": "2026-12-21",
                     "organization_name": "O Logistics", "organization_address": "San José",
                     "organization_phone": "123", "organization_email": "ops@example.test"},
        "items": [{
            "number": "LIQ-QA-1", "trip_number": "V-QA", "settlement_date": "2026-12-21", "amount": "117614.33",
            "allocation": {"shares": [{"customerId": "epa", "code": "EPA", "name": "EPA", "amount": "117614.33"}]},
        }],
        "excluded_items": [{"number": "LIQ-QA-2", "exclusion_reason": "Monto revisado"}],
        "message": {"to": ["carrier@example.test"], "cc": ["audit@example.test"], "bcc": ["unknown@example.test"],
                    "subject": "Proforma QA", "body": "Prueba", "fileName": "QA-0001.pdf", "format": "text", "language": "es"},
    }
    with pytest.raises(module.gmail_send.MailError, match="fuera de la lista"):
        module._envelope(job)
    job["message"]["bcc"] = []
    mime, targets = module._envelope(job)
    assert targets == ["carrier@example.test", "audit@example.test"]
    assert mime["From"] == "aplicacionesolo@ologistics.com" and mime["Cc"] == "audit@example.test"
    pdf = next(mime.iter_attachments()).get_payload(decode=True)
    assert pdf.startswith(b"%PDF") and all(token in pdf for token in (
        b"QA-0001", b"LIQ-QA-1", b"CRC 117,614.33", b"O Logistics", b"EPA", b"Monto revisado",
    ))


def test_dev_permite_cualquier_destinatario_valido_con_politica_abierta(monkeypatch):
    module = load_stack_module("tarifas-mail", "global_mail")
    monkeypatch.setenv("TMS_MAIL_DEV_RECIPIENTS", "*")
    monkeypatch.setenv("TMS_MAIL_GLOBAL_SENDER", "aplicacionesolo@ologistics.com")
    monkeypatch.setattr(module.proforma_document, "render", lambda *args: b"%PDF")
    job = {
        "proforma": {}, "items": [{}],
        "message": {"to": ["transportista@externo.example"], "cc": ["contabilidad@otro.example"],
                    "bcc": ["auditoria@tercero.example"], "subject": "Proforma", "body": "Prueba",
                    "fileName": "proforma.pdf", "format": "text", "language": "es"},
    }
    mime, targets = module._envelope(job)
    assert targets == ["transportista@externo.example", "contabilidad@otro.example", "auditoria@tercero.example"]
    assert mime["From"] == "aplicacionesolo@ologistics.com"
    assert mime["Bcc"] is None
    job["message"]["bcc"] = ["correo-invalido"]
    with pytest.raises(module.gmail_send.MailError, match="Correo no válido"):
        module._envelope(job)
    job["message"]["to"] = []
    with pytest.raises(module.gmail_send.MailError, match="al menos un destinatario"):
        module._envelope(job)


@pytest.mark.parametrize(("is_admin", "modules", "allowed"), [
    (True, {}, True),
    (False, {"configuracion": frozenset({"view"})}, True),
    (False, {"configuracion": frozenset({"edit"})}, False),
    (False, {"tarifas.config": frozenset({"view", "edit"})}, False),
])
def test_api_de_correspondencia_usa_el_permiso_de_entrada_a_configuracion(monkeypatch, is_admin, modules, allowed):
    module = load_stack_module("tarifas", "correspondencia")
    monkeypatch.setenv("ENVIRONMENT", "dev")
    monkeypatch.setenv("TMS_GLOBAL_MAIL", "on")
    caller = module.permissions.Permissions("app-user-id", "role-id", None, is_admin, modules, True, ())
    monkeypatch.setattr(module.permissions, "for_user", lambda auth_id: caller)
    monkeypatch.setattr(module, "_config", lambda run: {"version": 4})
    monkeypatch.setattr(module.tarifas_db, "query", lambda sql: [])
    monkeypatch.setattr(module, "_publish", lambda data, actor: {"actor": actor})

    for operation, result in (("settings", {"version": 4, "versions": [], "countries": [], "carriers": []}),
                              ("publish", {"actor": "app-user-id"}), ("authorize-admin", True)):
        response = module.dispatch({"operation": operation, "user_id": "auth-user-id"})
        if allowed:
            assert response == {"ok": True, "result": result}
        else:
            assert response["status"] == 403


def test_http_no_puede_invocar_accion_interna(monkeypatch):
    app = load_stack_module("tarifas")
    route = http_event("GET /not-an-internal-route")
    route["action"] = "correspondence"
    route["operation"] = "claim"
    monkeypatch.setattr(app.correspondencia, "dispatch", lambda event: pytest.fail("Se ejecutó una acción interna por HTTP"))
    response = app.handler(route, None)
    assert response["statusCode"] in (401, 404)


@pytest.mark.parametrize("environment", ["qa", "prod"])
def test_envios_globales_no_se_habilitan_fuera_de_dev(monkeypatch, environment):
    monkeypatch.setenv("ENVIRONMENT", environment)
    monkeypatch.setenv("TMS_GLOBAL_MAIL", "on")
    app = load_stack_module("tarifas-mail")
    response = app.handler(http_event("POST /api/tarifas-mail/correspondencia/{operation}",
                                      path={"operation": "settings"}), None)
    assert response["statusCode"] == 404 and body_of(response)["data"] is None
