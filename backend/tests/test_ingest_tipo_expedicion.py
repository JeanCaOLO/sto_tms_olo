"""Tipo de expedición de eFlow (tpexpe) → orders.order_type, sin romper la ingesta."""

import re

import pytest
from conftest import load_stack_module


@pytest.mark.parametrize("valor, esperado", [
    ("EXPERP", "EXPERP"),
    (" recole ", "RECOLE"),
    ("EXPCRO", "EXPCRO"),
    ("", None),
    (None, None),
    ("DEMASIADO", None),  # no cabe en varchar(6)
])
def test_tipo_expedicion(valor, esperado):
    ing = load_stack_module("planning", "ingest_orders")
    assert ing._tipo_expedicion(valor) == esperado


def test_upsert_guarda_order_type_y_conserva_lo_cargado():
    ing = load_stack_module("planning", "ingest_orders")
    insert = ing._UPSERT.split("VALUES")[0]
    columnas = [c.strip() for c in insert.split("(", 1)[1].rsplit(")", 1)[0].split(",")]
    valores = ing._UPSERT.split("VALUES (", 1)[1].split(")\nON CONFLICT")[0]
    assert len(columnas) == len(re.findall(r"%s|'pending'", valores))
    assert "order_type" in columnas
    assert "order_type = COALESCE(EXCLUDED.order_type, orders.order_type)" in ing._UPSERT
