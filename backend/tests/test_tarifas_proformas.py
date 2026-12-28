"""Proformas del tarifador: decisiones por fase y protección de la API genérica."""

import base64
import json
from contextlib import contextmanager
from dataclasses import replace

import pytest

from conftest import body_of, http_event, load_stack_module, make_permissions
from test_tarifas import FakeDb, USER
from tms_common import pg

DECISION = "POST /api/tarifas/proformas/{id}/decision"
CARRIER = "33333333-3333-3333-3333-333333333331"
PROFORMA = {"id": "pro_1", "country_id": "22222222-2222-2222-2222-222222222221", "carrier_id": CARRIER, "currency": "CRC", "status": "En Revisión"}


def phase(pid, position, state="pendiente", role="Jefe", user=None):
    return {"id": pid, "position": position, "name": f"Fase {position}", "state": state,
            "approver_type": "user" if user else "role", "role_name": None if user else role, "user_id": user}


class Script(FakeDb):
    """Responde el SELECT de la proforma y el de sus fases; el resto devuelve una fila."""

    def __init__(self, proforma, phases, claim=None):
        super().__init__()
        self.proforma, self.phases, self.claim = proforma, phases, claim
        self.locked_proforma = None
        self.template = []

    def query(self, sql, params=()):
        self.calls.append((sql, list(params)))
        if sql.startswith(('INSERT INTO "tbl_tarifas_proformas"', 'INSERT INTO "tbl_tarifas_proforma_phases"')):
            columns = sql.split("(", 1)[1].split(")", 1)[0].split(", ")
            return [dict(zip((column.strip('"') for column in columns), params))]
        if "FROM tbl_tarifas_proforma_flow_phases" in sql:
            return self.template
        if "FROM tbl_tarifas_proformas WHERE id" in sql:
            row = self.locked_proforma if "FOR UPDATE" in sql and self.locked_proforma else self.proforma
            return [row] if row else []
        if "FROM tbl_tarifas_settlements WHERE id" in sql:
            return [{"id": params[0], "total_amount": "10.00", "country_id": PROFORMA["country_id"],
                     "carrier_id": CARRIER, "currency": PROFORMA["currency"]}]
        if "COUNT(*)" in sql and "FROM tbl_tarifas_proforma_items" in sql:
            return [{"included_count": 1}]
        if "FROM tbl_tarifas_proforma_phases" in sql:
            return self.phases
        if "FROM tbl_tarifas_proforma_claims" in sql:
            return [self.claim] if self.claim else []
        return self.rows

    @contextmanager
    def transaction(self):
        def run(statement, params=()):
            self.tx_calls.append((statement, list(params)))
            return self.query(statement, params)
        try:
            yield run
            self.tx_state = "commit"
        except BaseException:
            self.tx_state = "rollback"
            raise


@pytest.fixture
def api(monkeypatch):
    def build(proforma=PROFORMA, phases=None, claim=None):
        db = Script(proforma, phases if phases is not None else [phase("f1", 1), phase("f2", 2, role="Gerente")], claim)
        monkeypatch.setattr(pg, "query", db.query)
        monkeypatch.setattr(pg, "transaction", db.transaction)
        return load_stack_module("tarifas"), db
    return build


def decide(app, body):
    return app.handler(http_event(DECISION, path={"id": "pro_1"}, body=body, user=USER), None)


ADMIN_ROLES = {"SuperAdministrador", "SuperUsuario", "Administrador", "Admin"}  # como tms_common.permissions


def as_role(caller_permissions, role, modules=None):
    perms = make_permissions(modules or {"tarifas.proformas": "*"})
    caller_permissions.set(type(perms)(perms.app_user_id, perms.role_id, role, role in ADMIN_ROLES, perms.modules, True, ()))


def test_el_aprobador_del_rol_avanza_a_la_siguiente_fase(api, caller_permissions):
    app, db = api()
    as_role(caller_permissions, "Jefe")
    response = decide(app, {"action": "approve", "phaseId": "f1"})
    assert response["statusCode"] == 200
    assert body_of(response)["status"] == "En Revisión"
    assert db.tx_state == "commit"
    sql = " ".join(s for s, _ in db.tx_calls)
    assert "UPDATE tbl_tarifas_proforma_phases" in sql and "UPDATE tbl_tarifas_proformas" in sql and "tarifas_audit_log" in sql


@pytest.mark.parametrize("carrier_first", [True, False])
def test_aceptacion_y_factura_son_atomicas_y_exclusivas_del_transportista(api, caller_permissions, carrier_first):
    carrier_phase = "carrier-acceptance:pro_1"
    carrier = phase(carrier_phase, 1 if carrier_first else 2, role="Transportista")
    manager = phase("gerente", 2 if carrier_first else 1, role="Gerente")
    app, db = api(phases=[carrier, manager])
    pdf = base64.b64encode(b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n%%EOF\n").decode()
    accept = {"action": "approve", "phaseId": carrier_phase, "invoicePdf": pdf}
    as_role(caller_permissions, "Gerente")
    if carrier_first:
        assert decide(app, {"action": "approve", "phaseId": "gerente"})["statusCode"] == 403
    assert decide(app, accept)["statusCode"] == 403

    carrier_user = replace(make_permissions({"tarifas.proformas": ["view"]}), role_name="Transportista")
    caller_permissions.set(replace(carrier_user, carrier_id="otro"))
    assert decide(app, accept)["statusCode"] == 404
    caller_permissions.set(carrier_user)
    assert decide(app, accept)["statusCode"] == 404
    caller_permissions.set(replace(carrier_user, carrier_id=CARRIER))
    if not carrier_first:
        assert decide(app, accept)["statusCode"] == 403
        manager["state"] = "aprobada"
    assert decide(app, {**accept, "invoicePdf": "invalid!"})["statusCode"] == 400
    assert decide(app, {**accept, "invoicePdf": None})["statusCode"] == 400
    assert not db.tx_calls

    response = decide(app, accept)
    assert response["statusCode"] == 200
    assert body_of(response)["status"] == ("En Revisión" if carrier_first else "Aprobado")
    assert db.tx_state == "commit"
    assert any("INSERT INTO tbl_tarifas_carrier_invoices" in sql and params[-1] == pdf for sql, params in db.tx_calls)
    assert any("UPDATE tbl_tarifas_proforma_phases" in sql for sql, _ in db.tx_calls)


def test_superadministrador_no_puede_omitir_aceptacion_ni_gerencia(api, caller_permissions):
    carrier_phase = "carrier-acceptance:pro_1"
    app, db = api(phases=[phase(carrier_phase, 1, role="Transportista"), phase("gerente", 2, role="Gerente")])
    as_role(caller_permissions, "SuperAdministrador")
    for phase_id in (carrier_phase, "gerente"):
        response = decide(app, {"action": "skip", "phaseId": phase_id, "comment": "prueba de control"})
        assert response["statusCode"] == 409
    assert not db.tx_calls


@pytest.mark.parametrize("carrier_first", [True, False])
def test_alta_copia_la_plantilla_activa_en_su_orden(api, carrier_first):
    app, _ = api()
    phases = [phase("carrier-acceptance:pro_1", 1, role="Transportista"), phase("interna", 2)]
    if not carrier_first:
        phases.reverse()
    for position, row in enumerate(phases, start=1):
        row.update(position=position, approver_label=row["role_name"], proforma_id=PROFORMA["id"])
        app.proformas_api.validate_new_phase(row, {PROFORMA["id"]: PROFORMA})
    template = [dict(row) for row in phases]

    def run(sql, params):
        assert "FROM tbl_tarifas_proforma_flow_phases" in sql and "AND active" in sql
        assert params == [PROFORMA["country_id"]]
        return template

    app.proformas_api.validate_created_flow(run, PROFORMA, list(reversed(phases)))
    with pytest.raises(app.HttpError, match="flujo de aprobación cambió"):
        app.proformas_api.validate_created_flow(run, PROFORMA, phases[:1])
    with pytest.raises(app.HttpError, match="flujo de aprobación cambió"):
        app.proformas_api.validate_created_flow(run, PROFORMA, [phases[0], {**phases[1], "position": 1}])
    carrier = next(row for row in phases if row["role_name"] == "Transportista")
    with pytest.raises(app.HttpError, match="fases válidas"):
        app.proformas_api.validate_new_phase({**carrier, "id": "fase-comun"}, {PROFORMA["id"]: PROFORMA})


def test_decision_reloads_parent_after_waiting_for_content_lock(api, caller_permissions):
    app, db = api()
    as_role(caller_permissions, "Jefe")
    db.locked_proforma = {**PROFORMA, "status": "Pagado"}
    response = decide(app, {"action": "approve", "phaseId": "f1"})
    assert response["statusCode"] == 409
    assert db.tx_state == "rollback"
    assert any("FOR UPDATE" in statement for statement, _ in db.tx_calls)
    assert not any(statement.startswith("UPDATE") for statement, _ in db.tx_calls)


def test_la_ultima_fase_aprobada_deja_la_proforma_aprobada(api, caller_permissions):
    app, db = api(phases=[phase("f1", 1, "aprobada"), phase("f2", 2, role="Gerente")])
    as_role(caller_permissions, "Gerente")
    response = decide(app, {"action": "approve", "phaseId": "f2"})
    assert body_of(response)["status"] == "Aprobado"
    status_update = next(p for s, p in db.tx_calls if s.startswith("UPDATE tbl_tarifas_proformas"))
    assert status_update[0] == "Aprobado"
    sync = next(p for s, p in db.tx_calls if s.startswith("UPDATE tbl_tarifas_settlements"))
    assert sync == ["Aprobado", "pro_1"]  # las liquidaciones siguen a la proforma


def test_otro_rol_o_fuera_de_turno_es_403_y_no_escribe(api, caller_permissions):
    app, db = api()
    as_role(caller_permissions, "Gerente")
    assert decide(app, {"action": "approve", "phaseId": "f2"})["statusCode"] == 403  # no es su turno
    assert decide(app, {"action": "approve", "phaseId": "f1"})["statusCode"] == 403  # no tiene el rol
    assert db.tx_calls == []


def test_fase_de_usuario_especifico_solo_lo_aprueba_ese_usuario(api, caller_permissions):
    app, db = api(phases=[phase("f1", 1, user="app-user")])
    as_role(caller_permissions, "Cualquiera")  # app_user_id de make_permissions = "app-user"
    assert decide(app, {"action": "approve", "phaseId": "f1"})["statusCode"] == 200
    app, db = api(phases=[phase("f1", 1, user="otro")])
    assert decide(app, {"action": "approve", "phaseId": "f1"})["statusCode"] == 403


def test_rechazar_exige_motivo_y_devuelve_a_borrador(api, caller_permissions):
    app, db = api()
    as_role(caller_permissions, "Jefe")
    assert decide(app, {"action": "reject", "phaseId": "f1"})["statusCode"] == 400
    response = decide(app, {"action": "reject", "phaseId": "f1", "comment": "montos mal"})
    assert body_of(response)["status"] == "Borrador"


def test_quitar_fase_solo_superadmin_con_motivo(api, caller_permissions):
    app, db = api()
    as_role(caller_permissions, "Jefe")
    assert decide(app, {"action": "skip", "phaseId": "f2", "comment": "urgente"})["statusCode"] == 403
    as_role(caller_permissions, "SuperAdministrador")
    assert decide(app, {"action": "skip", "phaseId": "f2"})["statusCode"] == 400
    assert decide(app, {"action": "skip", "phaseId": "f2", "comment": "urgente"})["statusCode"] == 200


def test_el_superadmin_no_aprueba_por_otros(api, caller_permissions):
    app, db = api()
    as_role(caller_permissions, "SuperAdministrador")
    assert decide(app, {"action": "approve", "phaseId": "f1"})["statusCode"] == 403


def test_anular_libera_las_liquidaciones_y_pide_motivo(api, caller_permissions):
    app, db = api()
    as_role(caller_permissions, "Jefe")
    assert decide(app, {"action": "annul"})["statusCode"] == 400
    response = decide(app, {"action": "annul", "comment": "error de transportista"})
    assert body_of(response)["status"] == "Anulado"
    assert any("tarifas_proforma_items SET state = 'excluded'" in s for s, _ in db.tx_calls)
    sync = next(p for s, p in db.tx_calls if s.startswith("UPDATE tbl_tarifas_settlements"))
    assert sync == ["Borrador", "pro_1"]


def test_una_proforma_anulada_no_admite_decisiones(api, caller_permissions):
    app, db = api(proforma={**PROFORMA, "status": "Anulado"})
    as_role(caller_permissions, "Jefe")
    assert decide(app, {"action": "approve", "phaseId": "f1"})["statusCode"] == 409


def test_sin_permiso_del_modulo_es_403(api, caller_permissions):
    app, db = api()
    as_role(caller_permissions, "Jefe", modules={"tarifas": "*"})
    assert decide(app, {"action": "approve", "phaseId": "f1"})["statusCode"] == 403


@pytest.mark.parametrize("action", ["approve", "reject"])
@pytest.mark.parametrize("role", ["Liquidador", "Auditor"])
@pytest.mark.parametrize("specific_user", [False, True])
def test_dynamic_approver_can_decide_with_view_without_general_edit(api, caller_permissions, action, role, specific_user):
    app, db = api(phases=[phase("f1", 1, "aprobada"),
                         phase("f2", 2, role=role, user="app-user" if specific_user else None)])
    as_role(caller_permissions, role, modules={"tarifas.proformas": ["view"]})
    response = decide(app, {"action": action, "phaseId": "f2", "comment": "Revisión QA"})
    assert response["statusCode"] == 200
    assert body_of(response)["status"] == ("Aprobado" if action == "approve" else "Borrador")
    assert db.tx_state == "commit"
    assert not caller_permissions.value.can("tarifas.proformas", "edit")
    assert any("tarifas_audit_log" in statement for statement, _ in db.tx_calls)
    assert any("UPDATE tbl_tarifas_settlements" in statement for statement, _ in db.tx_calls)
    if action == "reject":
        assert any("INSERT INTO tbl_tarifas_proforma_claims" in statement for statement, _ in db.tx_calls)


@pytest.mark.parametrize("action", ["annul", "skip", "resubmit", "appeal", "restart"])
def test_phase_assignment_does_not_grant_management_actions(api, caller_permissions, action):
    app, db = api(phases=[phase("f1", 1, role="Liquidador")])
    as_role(caller_permissions, "Liquidador", modules={"tarifas.proformas": ["view"]})
    assert decide(app, {"action": action, "phaseId": "f1", "comment": "QA"})["statusCode"] == 403
    assert db.tx_calls == []


@pytest.mark.parametrize("target", ["f1", "f2"])
def test_view_only_does_not_bypass_assignee_or_turn(api, caller_permissions, target):
    app, db = api()
    as_role(caller_permissions, "Gerente", modules={"tarifas.proformas": ["view"]})
    assert decide(app, {"action": "approve", "phaseId": target})["statusCode"] == 403
    assert db.tx_calls == []


def test_view_only_cannot_decide_for_another_specific_user(api, caller_permissions):
    app, db = api(phases=[phase("f1", 1, user="other-user")])
    as_role(caller_permissions, "Liquidador", modules={"tarifas.proformas": ["view"]})
    assert decide(app, {"action": "approve", "phaseId": "f1"})["statusCode"] == 403
    assert db.tx_calls == []


@pytest.mark.parametrize("scope", ["country", "carrier"])
def test_view_only_assignee_is_still_restricted_by_scope(api, caller_permissions, scope):
    from dataclasses import replace
    app, db = api(phases=[phase("f1", 1, role="Liquidador")])
    as_role(caller_permissions, "Liquidador", modules={"tarifas.proformas": ["view"]})
    values = {"all_countries": False, "country_ids": ("foreign-country",)} if scope == "country" else {"carrier_id": "foreign-carrier"}
    caller_permissions.set(replace(caller_permissions.value, **values))
    assert decide(app, {"action": "approve", "phaseId": "f1"})["statusCode"] == 404
    assert db.tx_calls == []


def test_view_only_assignment_is_rechecked_after_lock(api, caller_permissions, monkeypatch):
    app, db = api(phases=[phase("f1", 1, role="Liquidador")])
    as_role(caller_permissions, "Liquidador", modules={"tarifas.proformas": ["view"]})
    original = db.query

    def changed_assignment(statement, params=()):
        if "FOR UPDATE" in statement:
            db.phases = [phase("f1", 1, role="Auditor")]
        return original(statement, params)

    monkeypatch.setattr(pg, "query", changed_assignment)
    monkeypatch.setattr(db, "query", changed_assignment)
    response = decide(app, {"action": "approve", "phaseId": "f1"})
    assert response["statusCode"] == 403
    assert db.tx_state == "rollback"
    assert not any(statement.startswith("UPDATE") for statement, _ in db.tx_calls)


def test_reenviar_solo_tras_un_rechazo(api, caller_permissions):
    app, db = api(phases=[phase("f1", 1, "rechazada"), phase("f2", 2, "pendiente", role="Gerente")])
    as_role(caller_permissions, "Jefe")
    response = decide(app, {"action": "resubmit"})
    assert body_of(response)["status"] == "En Revisión"
    app, db = api()
    assert decide(app, {"action": "resubmit"})["statusCode"] == 409


# ── Verificación que pide la Lambda de envío (invocación directa, sin HTTP) ───────────────────────

def authorize(app, caller_permissions, monkeypatch):
    monkeypatch.setattr(app.proformas_api.permissions, "for_user", lambda uid: caller_permissions.value)
    return app.handler({"action": "authorize_send", "user_id": "auth-1", "proforma_id": "pro_1"}, None)


def test_envio_permitido_solo_si_esta_aprobada_y_con_permiso(api, caller_permissions, monkeypatch):
    app, db = api(proforma={**PROFORMA, "status": "Aprobado"})
    as_role(caller_permissions, "Liquidador")
    assert authorize(app, caller_permissions, monkeypatch) == {"ok": True}

    app, db = api()  # En Revisión
    result = authorize(app, caller_permissions, monkeypatch)
    assert result["ok"] is False and result["status"] == 409

    app, db = api(proforma={**PROFORMA, "status": "Aprobado"})
    as_role(caller_permissions, "Liquidador", modules={"tarifas": "*"})  # sin tarifas.proformas
    assert authorize(app, caller_permissions, monkeypatch)["status"] == 403


def test_envio_no_alcanza_proformas_de_otro_pais(api, caller_permissions, monkeypatch):
    app, db = api(proforma={**PROFORMA, "status": "Aprobado"})
    perms = make_permissions({"tarifas.proformas": "*"}, countries=("99999999-9999-9999-9999-999999999999",))
    caller_permissions.set(perms)
    result = authorize(app, caller_permissions, monkeypatch)
    assert result["ok"] is False and result["status"] == 404


def test_authorize_send_no_se_activa_por_http(api, caller_permissions):
    app, db = api(proforma={**PROFORMA, "status": "Aprobado"})
    as_role(caller_permissions, "Liquidador")
    response = app.handler(http_event("POST /api/tarifas/{table}", path={"table": "tarifas_proformas"},
                                      body={"action": "authorize_send"}, user=USER), None)
    assert "ok" not in (body_of(response) or {})


# ── La API genérica no se salta el flujo ───────────────────────────────────────────────────────

@pytest.mark.parametrize("route,path,body", [
    ("PATCH /api/tarifas/{table}/{id}", {"table": "tarifas_proforma_phases", "id": "f1"}, {"state": "aprobada"}),
    ("PATCH /api/tarifas/{table}/{id}", {"table": "tarifas_proformas", "id": "pro_1"}, {"status": "Aprobado"}),
    ("DELETE /api/tarifas/{table}/{id}", {"table": "tarifas_proformas", "id": "pro_1"}, None),
])
def test_la_api_generica_rechaza_cambios_de_flujo(api, route, path, body):
    app, db = api()
    response = app.handler(http_event(route, path=path, body=body, user=USER), None)
    assert response["statusCode"] == 405
    assert db.calls == []


def test_quien_liquida_puede_crear_y_sumar_a_proformas_pero_no_cambiar_fases(api, caller_permissions):
    app, db = api()
    as_role(caller_permissions, "Liquidador", modules={"tarifas": "*"})  # sin tarifas.proformas
    proforma = {**PROFORMA, "id": "pro_9"}
    db.template = [
        {**phase("interna", 1), "approver_label": "Jefe"},
        {**phase("carrier-acceptance:pro_9", 2, role="Transportista"), "approver_label": "Transportista"},
    ]
    ops = [
        {"op": "insert", "table": "tarifas_proformas", "values": proforma},
        {"op": "insert", "table": "tarifas_proforma_items", "values": {
            "id": "pri_1", "proforma_id": "pro_9", "settlement_id": "liq_1", "state": "included", "amount": "10.00"}},
        {"op": "update", "table": "tarifas_proformas", "id": "pro_9", "values": {"total_amount": "10.00"}},
    ] + [{"op": "insert", "table": "tarifas_proforma_phases", "values": {**row, "proforma_id": "pro_9"}}
         for row in db.template]
    ok = app.handler(http_event("POST /api/tarifas/tx", body={"ops": ops}, user=USER), None)
    assert ok["statusCode"] == 200
    assert db.tx_state == "commit"
    stale = app.handler(http_event("POST /api/tarifas/tx", body={"ops": ops[:-1]}, user=USER), None)
    assert stale["statusCode"] == 409
    assert db.tx_state == "rollback"
    phases = app.handler(http_event("POST /api/tarifas/tx", body={"ops": [
        {"op": "update", "table": "tarifas_proforma_phases", "id": "f1", "values": {"state": "aprobada"}}]}, user=USER), None)
    assert phases["statusCode"] == 405
    # sin ninguno de los dos módulos no escribe
    as_role(caller_permissions, "Chofer", modules={"tarifas.config": "*"})
    denied = app.handler(http_event("POST /api/tarifas/tx", body={"ops": [
        {"op": "insert", "table": "tarifas_proformas", "values": {"id": "pro_8"}}]}, user=USER), None)
    assert denied["statusCode"] == 403


def test_la_api_generica_si_permite_crear_y_editar_datos(api):
    app, db = api()
    ok = app.handler(http_event("PATCH /api/tarifas/{table}/{id}", path={"table": "tarifas_proformas", "id": "pro_1"},
                                body={"total_amount": "10.50"}, user=USER), None)
    assert ok["statusCode"] == 200
    tx = app.handler(http_event("POST /api/tarifas/tx", body={"ops": [
        {"op": "update", "table": "tarifas_proforma_phases", "id": "f1", "values": {"state": "aprobada"}}]}, user=USER), None)
    assert tx["statusCode"] == 405
    assert json.loads(tx["body"])


CLAIM = {"id": "prc_1", "phase_id": "f1", "status": "abierto", "reason": "montos mal"}
REJECTED = {**PROFORMA, "status": "Borrador"}


def tx_sql(db):
    return " ".join(s for s, _ in db.tx_calls)


def test_rechazar_abre_un_reclamo_con_el_motivo(api, caller_permissions):
    app, db = api()
    as_role(caller_permissions, "Jefe")
    assert decide(app, {"action": "reject", "phaseId": "f1", "comment": "montos mal"})["statusCode"] == 200
    insert = next(p for s, p in db.tx_calls if s.startswith("INSERT INTO tbl_tarifas_proforma_claims"))
    assert "montos mal" in insert and "f1" in insert and "Fase 1" in insert


def test_apelar_solo_liquidador_o_admin_y_devuelve_la_fase(api, caller_permissions):
    phases = [phase("f1", 1, "rechazada"), phase("f2", 2, role="Gerente")]
    app, db = api(proforma=REJECTED, phases=phases, claim=CLAIM)
    as_role(caller_permissions, "Jefe")
    assert decide(app, {"action": "appeal", "comment": "sí procede"})["statusCode"] == 403
    as_role(caller_permissions, "Liquidador")
    assert decide(app, {"action": "appeal"})["statusCode"] == 400  # exige explicación
    response = decide(app, {"action": "appeal", "comment": "el monto es correcto"})
    assert body_of(response)["status"] == "En Revisión"
    assert "SET status = 'apelado'" in tx_sql(db)


def test_apelar_sin_reclamo_abierto_es_409(api, caller_permissions):
    app, db = api(proforma=REJECTED, phases=[phase("f1", 1, "rechazada")], claim=None)
    as_role(caller_permissions, "Liquidador")
    assert decide(app, {"action": "appeal", "comment": "x"})["statusCode"] == 409


def test_aprobar_tras_apelar_acepta_el_reclamo(api, caller_permissions):
    app, db = api(phases=[phase("f1", 1), phase("f2", 2, role="Gerente")], claim={**CLAIM, "status": "apelado"})
    as_role(caller_permissions, "Jefe")
    assert decide(app, {"action": "approve", "phaseId": "f1"})["statusCode"] == 200
    close = next(p for s, p in db.tx_calls if s.startswith("UPDATE tbl_tarifas_proforma_claims"))
    assert close[0] == "aceptado"


def test_rechazar_de_nuevo_tras_apelar_cierra_y_abre_otro_reclamo(api, caller_permissions):
    app, db = api(claim={**CLAIM, "status": "apelado"})
    as_role(caller_permissions, "Jefe")
    assert decide(app, {"action": "reject", "phaseId": "f1", "comment": "sigue mal"})["statusCode"] == 200
    close = next(p for s, p in db.tx_calls if s.startswith("UPDATE tbl_tarifas_proforma_claims"))
    assert close[0] == "rechazado"
    assert "INSERT INTO tbl_tarifas_proforma_claims" in tx_sql(db)


def test_reiniciar_anula_proforma_y_liquidaciones_por_reclamo(api, caller_permissions):
    app, db = api(proforma=REJECTED, phases=[phase("f1", 1, "rechazada")], claim=CLAIM)
    as_role(caller_permissions, "Jefe")
    assert decide(app, {"action": "restart"})["statusCode"] == 403
    as_role(caller_permissions, "Liquidador")
    response = decide(app, {"action": "restart"})
    assert body_of(response)["status"] == "Anulado"
    void = next(p for s, p in db.tx_calls if "void_kind = 'reclamo'" in s)
    assert void == ["montos mal", "prc_1", "pro_1"]
    assert "tarifas_proforma_items SET state = 'excluded'" in tx_sql(db)
    assert next(p for s, p in db.tx_calls if s.startswith("UPDATE tbl_tarifas_proforma_claims"))[0] == "reiniciado"


def test_los_reclamos_no_se_escriben_por_la_api_generica(api, caller_permissions):
    from proformas_api import check_direct_write  # noqa: PLC0415 — módulo del stack, ver load_stack_module
    for kind in ("insert", "update", "delete"):
        with pytest.raises(Exception):
            check_direct_write("tarifas_proforma_claims", kind, {})


# ── Usuario transportista: solo lo de su empresa ───────────────────────────────────────────────────

def as_carrier_user(caller_permissions, carrier_id=CARRIER, role="Transportista"):
    perms = make_permissions({"tarifas.proformas": ["view", "edit"]})
    caller_permissions.set(type(perms)(perms.app_user_id, perms.role_id, role, False, perms.modules, True, (), carrier_id))


def test_datos_del_destinatario_solo_para_la_proforma_de_su_empresa(api, caller_permissions):
    app, db = api()
    db.rows = [{"tax_id": "QA-TAX", "email": "qa@example.test", "phone": None, "address": "Cartago"}]
    event = http_event("GET /api/tarifas/proformas/{id}/document-recipient", path={"id": "pro_1"}, user=USER)
    as_carrier_user(caller_permissions)
    response = app.handler(event, None)
    assert response["statusCode"] == 200
    assert body_of(response)["data"] == db.rows[0]
    assert db.calls[-1][1] == [CARRIER, PROFORMA["country_id"]]

    as_carrier_user(caller_permissions, carrier_id="33333333-3333-3333-3333-333333333332")
    db.calls.clear()
    assert app.handler(event, None)["statusCode"] == 404
    assert all("tbl_carriers" not in sql for sql, _ in db.calls)


def read(app, table, q=None):
    return app.handler(http_event("GET /api/tarifas/{table}", path={"table": table},
                                  query={"q": json.dumps(q or {})}, user=USER), None)


def test_transportista_aprueba_su_fase_en_una_proforma_de_su_empresa(api, caller_permissions):
    app, db = api(phases=[phase("f1", 1, role="Transportista"), phase("f2", 2, role="Gerente")])
    as_carrier_user(caller_permissions)
    missing = decide(app, {"action": "approve", "phaseId": "f1"})
    assert missing["statusCode"] == 400
    pdf = base64.b64encode(b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n%%EOF\n").decode()
    response = decide(app, {"action": "approve", "phaseId": "f1", "invoicePdf": pdf})
    assert response["statusCode"] == 200
    assert body_of(response)["status"] == "En Revisión"  # pasa a la fase del gerente


def test_transportista_no_puede_decidir_una_fase_interna_asignada_a_su_usuario(api, caller_permissions):
    approver = make_permissions().app_user_id
    app, db = api(phases=[phase("f1", 1, user=approver)])
    as_carrier_user(caller_permissions)
    assert decide(app, {"action": "approve", "phaseId": "f1"})["statusCode"] == 403
    assert not db.tx_calls


def test_transportista_no_decide_una_proforma_de_otra_empresa(api, caller_permissions):
    app, db = api(phases=[phase("f1", 1, role="Transportista")])
    as_carrier_user(caller_permissions, carrier_id="33333333-3333-3333-3333-333333333332")
    assert decide(app, {"action": "approve", "phaseId": "f1"})["statusCode"] == 404
    assert db.tx_calls == []


@pytest.mark.parametrize("action", ["annul", "resubmit", "skip", "appeal", "restart"])
def test_transportista_solo_aprueba_o_rechaza(api, caller_permissions, action):
    app, db = api(phases=[phase("f1", 1, role="Transportista")])
    as_carrier_user(caller_permissions)
    assert decide(app, {"action": action, "phaseId": "f1", "comment": "x"})["statusCode"] == 403
    assert db.tx_calls == []


def test_lectura_de_proformas_del_transportista_se_filtra_por_su_empresa(api, caller_permissions):
    app, db = api()
    as_carrier_user(caller_permissions)
    assert read(app, "tarifas_proformas")["statusCode"] == 200
    sql, params = db.calls[-1]
    assert "carrier_id = %s::uuid" in sql and params[-1] == CARRIER


def test_lectura_de_fases_y_liquidaciones_cuelga_de_las_proformas_de_su_empresa(api, caller_permissions):
    app, db = api()
    as_carrier_user(caller_permissions)
    for table in ("tarifas_proforma_phases", "tarifas_proforma_items", "tarifas_settlements"):
        assert read(app, table)["statusCode"] == 200
        sql, params = db.calls[-1]
        assert "FROM tbl_tarifas_proformas WHERE carrier_id = %s::uuid" in sql and params[-1] == CARRIER


def test_transportista_no_lee_el_catalogo_de_tarifas_ni_escribe(api, caller_permissions):
    app, db = api()
    as_carrier_user(caller_permissions)
    assert read(app, "tarifas_pricing_rules")["statusCode"] == 403
    insert = app.handler(http_event("POST /api/tarifas/{table}", path={"table": "tarifas_proformas"}, body={"number": "x"}, user=USER), None)
    assert insert["statusCode"] == 403


def test_el_gerente_sin_empresa_ve_todas(api, caller_permissions):
    app, db = api()
    as_role(caller_permissions, "Gerente")
    assert read(app, "tarifas_proformas")["statusCode"] == 200
    assert "carrier_id = %s::uuid" not in db.calls[-1][0]
