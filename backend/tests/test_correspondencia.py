"""Regresiones del correo global. El proveedor y la VPC se simulan para CI."""
import smtplib
from email.message import EmailMessage
from uuid import uuid4

import pytest

from conftest import body_of, http_event, load_stack_module
from tms_common.errors import HttpError


def setup_rule(module, **fields):
    return module.validate_rule({"name": "Regla QA", **fields}, "es")


def test_publicacion_rechaza_reglas_activas_solapadas_aunque_sus_prioridades_anteriores_difieran():
    module = load_stack_module("tarifas", "correspondencia_rules")
    with pytest.raises(HttpError, match="Ajusta sus condiciones"):
        module.validate_config({"paused": False, "fallbackLanguage": "es", "rules": [
            {"name": "General", "enabled": True},
            {"name": "Otro envío", "enabled": True, "priority": 200, "countryId": "b198be22-858a-42b5-936f-14b1dc7882ae"},
        ]})


def test_eventos_separados_y_reglas_publicadas_antes_de_la_migracion():
    module = load_stack_module("tarifas", "correspondencia_rules")
    approved, created = [setup_rule(module, enabled=True, name=event, event=event)
                         for event in (module.APPROVED, module.CREATED)]
    settings, _ = module.validate_config({"paused": False, "fallbackLanguage": "es", "rules": [approved, created]})
    data = {"country_id": "cr", "carrier_id": "transporte"}
    assert module.select_rule(settings, data, True)["event"] == module.APPROVED
    assert module.select_rule(settings, data, True, module.CREATED)["event"] == module.CREATED
    legacy = [{k: v for k, v in rule.items() if k != "event"} for rule in (approved, created)]
    legacy[0]["priority"], legacy[1]["priority"] = 200, 10
    assert module.select_rule({"rules": legacy}, data, True)["name"] == created["name"]


def test_destinos_del_evento_se_resuelven_y_deduplican_antes_de_encolar():
    module = load_stack_module("tarifas", "correspondencia")
    rule = setup_rule(module.rules, enabled=True, recipientSources=["carrier", "organization"],
                      cc=["CARRIER@example.test", "audit@example.test"])
    data = {"country_id": "cr", "number": "PRO-1", "carrier_name": "Transporte",
            "currency": "CRC", "total_amount": 125, "carrier_email": "carrier@example.test",
            "organization_email": "ops@example.test"}
    message = module._compose(data, {"fallbackLanguage": "es"}, {}, True, rule)
    assert message["to"] == ["carrier@example.test", "ops@example.test"]
    assert message["cc"] == ["audit@example.test"]
    with pytest.raises(HttpError, match="Destinatario"):
        module._compose({**data, "organization_email": None}, {"fallbackLanguage": "es"}, {}, True, rule)


def test_aviso_de_alta_se_encola_una_vez_sin_marcar_proforma_enviada(monkeypatch):
    module = load_stack_module("tarifas", "correspondencia")
    rule = setup_rule(module.rules, enabled=True, event=module.rules.CREATED)
    config = {"version": 2, "settings": {"paused": False, "fallbackLanguage": "es", "rules": [rule]}}
    loaded = {"country_id": "cr", "carrier_id": "transportista", "number": "PRO-1",
              "carrier_name": "Transporte", "currency": "CRC", "total_amount": 100,
              "carrier_email": "carrier@example.test"}
    calls = []

    def run(sql, params):
        if sql == module.CURRENT:
            return [config]
        if sql == module.PROFORMA:
            return [loaded]
        calls.append((sql, params))
        return []

    for _ in range(2):
        module.enqueue_created(run, module.rules.CREATED, {"id": "pro-1"}, "actor")
    assert len(calls) == 2 and calls[0] == calls[1]
    sql, params = calls[0]
    assert "ON CONFLICT (id) DO NOTHING" in sql and params[1] is None
    assert '"notificationOnly": true' in params[6]


def test_aviso_no_genera_adjunto(monkeypatch):
    module = load_stack_module("tarifas-mail", "global_mail")
    monkeypatch.setenv("TMS_MAIL_DEV_RECIPIENTS", "*")
    monkeypatch.setenv("TMS_MAIL_GLOBAL_SENDER", "aplicacionesolo@ologistics.com")
    job = {"message": {"notificationOnly": True, "to": ["carrier@example.test"],
                       "subject": "Nueva proforma", "body": "Aviso", "format": "text", "fileName": "proforma.pdf"}}
    message, recipients = module._envelope(job)
    assert recipients == ["carrier@example.test"]
    assert list(message.iter_attachments()) == []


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
                     "organization_name": "Organización QA", "organization_address": "San José",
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
        b"QA-0001", b"LIQ-QA-1", b"CRC 117,614.33", b"Overseas Logistics Operations",
        b"Olo@Olo.com", b"EPA", b"Monto revisado",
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


def test_local_habilita_vista_previa_sin_variables_ni_conexion_smtp(monkeypatch):
    monkeypatch.setenv("TMS_LOCAL_MAIL_PREVIEW", "on")
    for key in ("ENVIRONMENT", "TMS_GLOBAL_MAIL", "TMS_MAIL_GLOBAL_SENDER", "TMS_SMTP_SECRET_NAME"):
        monkeypatch.delenv(key, raising=False)
    worker = load_stack_module("tarifas-mail", "global_mail")
    tariff = load_stack_module("tarifas", "correspondencia")
    assert worker.enabled() and tariff.rules.enabled()
    assert not tariff.rules.can_enqueue()
    monkeypatch.setattr(worker.smtp_transport, "read_settings", lambda *args: pytest.fail("SMTP real"))
    monkeypatch.setattr(worker, "call", lambda *args: pytest.fail("La vista previa no ejecuta el worker"))
    assert worker.status(True) == {"email": None, "connected": False, "localPreview": True}
    assert worker.process_one() == {"processed": False}
    for operation in ("publish", "manual", "test", "claim", "ready", "finish", "resolve"):
        result = tariff.dispatch({"operation": operation, "user_id": "auth-user-id"})
        assert result["status"] == 403
    monkeypatch.setattr(tariff, "_require_configuration_access", lambda _: "admin-local")
    result = tariff.dispatch({"operation": "preview", "user_id": "auth-user-id", "data": {"rule": {"name": "Local"}}})
    assert result["ok"] and "QA-0001" in result["result"]["subject"]


@pytest.mark.parametrize(("configured", "expected"), [
    (" NO-REPLY-TMS@ologistics.com ", "no-reply-tms@ologistics.com"),
    ("dirección-inválida", None),
])
def test_remitente_configurado_en_conexion_y_vista_previa_local(monkeypatch, configured, expected):
    monkeypatch.setenv("TMS_LOCAL_MAIL_PREVIEW", "on")
    monkeypatch.setenv("TMS_MAIL_GLOBAL_SENDER", configured)
    app = load_stack_module("tarifas-mail")
    worker = app.global_mail
    monkeypatch.setattr(worker.smtp_transport, "read_settings", lambda *args: pytest.fail("SMTP real"))
    monkeypatch.setattr(worker, "call", lambda *args, **kwargs: {})

    status = worker.status(True)
    assert status == {"email": expected, "connected": False, "localPreview": True}
    response = app.handler(http_event("GET /api/tarifas-mail/proformas/{id}/preview",
                                      path={"id": "pro-local"},
                                      user={"id": "qa-user", "email": "qa@example.test"}), None)
    assert response["statusCode"] == 200
    assert body_of(response)["data"] == {"from": expected, "localPreview": True}


def test_local_bloquea_envio_legacy_aunque_global_este_apagado(monkeypatch):
    monkeypatch.setenv("TMS_LOCAL_MAIL_PREVIEW", "on")
    monkeypatch.setenv("TMS_GLOBAL_MAIL", "off")
    app = load_stack_module("tarifas-mail")
    params = {"id": "pro-local"}
    response = app.handler(http_event("POST /api/tarifas-mail/proformas/{id}/send", path=params), None)
    assert response["statusCode"] == 403


@pytest.mark.parametrize("environment", ["qa", "prod"])
def test_envios_globales_no_se_habilitan_fuera_de_dev(monkeypatch, environment):
    monkeypatch.setenv("ENVIRONMENT", environment)
    monkeypatch.setenv("TMS_GLOBAL_MAIL", "on")
    app = load_stack_module("tarifas-mail")
    response = app.handler(http_event("POST /api/tarifas-mail/correspondencia/{operation}",
                                      path={"operation": "settings"}), None)
    assert response["statusCode"] == 404 and body_of(response)["data"] is None
