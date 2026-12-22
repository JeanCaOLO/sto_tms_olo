"""Documento PDF de proformas generado por la Lambda de correo."""
import re
from pathlib import Path

from conftest import BACKEND, load_stack_module


def proforma(**extra):
    return {
        "number": "QA-0001", "carrier_name": "Transportes QA", "currency": "CRC",
        "total_amount": "2000.75", "created_at": "2026-12-21T10:00:00Z",
        "organization_name": "O Logistics", "organization_address": "San José",
        "organization_phone": "123", "organization_email": "ops@example.test",
        **extra,
    }


def item(number="LIQ-QA-1", amount="1200.50", **extra):
    return {
        "number": number, "trip_number": "V-QA", "settlement_date": "2026-12-21",
        "amount": amount, "state": "included", "exclusion_reason": None, **extra,
    }


def allocation(*shares):
    return {"criterion": "VALUE", "basis": "VALUE", "total": "0", "currency": "CRC", "shares": list(shares)}


def share(customer_id, code, name, amount):
    return {
        "customerId": customer_id, "code": code, "name": name, "share": "0.5",
        "amount": amount, "value": "0", "weightKg": 0, "volumeM3": 0, "orders": 1,
    }


def test_modelo_agrupa_casas_periodo_y_exclusiones():
    module = load_stack_module("tarifas-mail", "proforma_document")
    rows = [
        item(amount="1200.50", allocation=allocation(
            share("epa", "EPA", "EPA", "700.50"),
            share("cof", "COFERSA", "Cofersa", "500.00"),
        )),
        item(number="LIQ-QA-2", amount="800.25", settlement_date="2026-12-20", allocation=allocation(
            share("epa", "EPA", "EPA", "800.25"),
        )),
        item(number="LIQ-QA-3", amount="999.00", state="excluded", exclusion_reason="Monto revisado"),
    ]

    model = module.build_model(proforma(), rows, "es")

    assert model["period_from"] == "2026-12-20"
    assert model["period_to"] == "2026-12-21"
    assert model["settlement_count"] == 2
    assert model["total"] == "2000.75"
    assert model["logos"] == ["epa", "cofersa"]
    assert [(house["name"], house["amount"]) for house in model["houses"]] == [
        ("EPA", "1500.75"), ("Cofersa", "500.00"),
    ]
    assert model["exclusions"] == [{"number": "LIQ-QA-3", "reason": "Monto revisado"}]


def test_paginacion_no_pierde_filas_y_mantiene_total_en_una_pagina():
    module = load_stack_module("tarifas-mail", "proforma_document")
    rows = [item(number=f"LIQ-{i}", amount="1.00") for i in range(100)]
    model = module.build_model(proforma(), rows, "es")

    pages = module.paginate(model)

    assert len(pages) > 1
    assert [row["number"] for page in pages for row in page["rows"]] == [f"LIQ-{i}" for i in range(100)]
    assert sum(1 for page in pages if page["show_total"]) == 1
    assert pages[0]["show_summary"] is True
    assert all(not page["show_summary"] for page in pages[1:])


def test_render_incluye_logos_texto_y_paginas():
    module = load_stack_module("tarifas-mail", "proforma_document")
    rows = [item(amount="2000.75", allocation=allocation(share("epa", "EPA", "EPA", "2000.75")))]

    pdf = module.render(proforma(), rows, "es")

    assert pdf.startswith(b"%PDF-1.4")
    assert b"QA-0001" in pdf and b"LIQ-QA-1" in pdf
    assert "CRC 2,000.75".encode() in pdf
    assert b"/Subtype /Image" in pdf
    assert re.search(rb"/Count (\d+)", pdf)


def test_render_en_ingles_y_sin_logos_no_falla(monkeypatch, tmp_path):
    module = load_stack_module("tarifas-mail", "proforma_document")
    monkeypatch.setattr(module, "LOGO_DIR", tmp_path)

    pdf = module.render(proforma(organization_name="", organization_address=""), [item()], "en")

    assert pdf.startswith(b"%PDF-1.4")
    assert b"Pro forma QA-0001" in pdf
    assert b"O Logistics" in pdf
    assert b"/Subtype /Image" not in pdf


def test_png_de_los_tres_logos_se_puede_leer():
    module = load_stack_module("tarifas-mail", "proforma_document")
    for brand in ("ologistics", "epa", "cofersa"):
        image = module.load_logo(brand)
        assert image is not None, brand
        assert image["width"] > 0 and image["height"] > 0
        assert len(image["rgb"]) == image["width"] * image["height"] * 3


def test_logos_frontend_y_backend_son_identicos():
    public = BACKEND.parent / "public" / "logos" / "proformas"
    packaged = BACKEND / "tarifas-mail" / "src" / "assets" / "logos"
    for name in ("ologistics.png", "epa.png", "cofersa.png"):
        assert (public / name).read_bytes() == (packaged / name).read_bytes(), name


def test_contrato_de_datos_incluye_organizacion_reparto_y_exclusiones():
    module = load_stack_module("tarifas", "correspondencia")
    assert "tbl_organizations" in module.PROFORMA
    assert "allocation" in module.ITEMS
    assert "state = 'excluded'" in module.EXCLUDED_ITEMS
    assert "exclusion_reason" in module.EXCLUDED_ITEMS