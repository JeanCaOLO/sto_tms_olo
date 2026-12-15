"""Pedidos que salieron de la cola de eFlow (según el API de ePRAC): dejan la bandeja."""

import subprocess
from pathlib import Path

from conftest import load_stack_module


def _preparar(monkeypatch, en_bandeja):
    sal = load_stack_module("planning", "salientes")
    updates = []

    def query(sql, params=()):
        if sql.lstrip().startswith("UPDATE"):
            updates.append(params)
            return []
        return [{"exp": e, "cia": c} for e, c in en_bandeja]

    monkeypatch.setattr(sal.pg, "query", query)
    return sal, updates


def test_marca_fuera_los_que_el_api_ya_no_devuelve(monkeypatch):
    sal, updates = _preparar(monkeypatch, [("A", "0109"), ("B", "0109"), ("C", "0029")])
    n = sal.refrescar("org", {("A", "0109"), ("C", "0029"), ("Z", "0109")})
    # A y C siguen en la cola del API: no se tocan; B ya no viene: sale de la bandeja.
    assert n == 1
    assert updates == [["FUERA", "org", "B", "0109"]]


def test_la_misma_expedicion_de_otra_compania_no_cuenta_como_en_cola(monkeypatch):
    sal, updates = _preparar(monkeypatch, [("B", "0109")])
    assert sal.refrescar("org", {("B", "0029")}) == 1
    assert updates == [["FUERA", "org", "B", "0109"]]


def test_cola_vacia_no_rompe_y_bandeja_vacia_no_escribe(monkeypatch):
    sal, updates = _preparar(monkeypatch, [])
    assert sal.refrescar("org", set()) == 0 and updates == []


def test_liberados_por_el_oms_no_se_tocan():
    """Liberado = congelado: ni la ingesta ni los salientes pisan el GENE del OMS."""
    sal = load_stack_module("planning", "salientes")
    ing = load_stack_module("planning", "ingest_orders")
    assert "oms_processed_at IS NULL" in sal._EN_BANDEJA and "oms_processed_at IS NULL" in sal._UPD
    assert ing._UPSERT.rstrip().endswith("WHERE orders.oms_processed_at IS NULL")


def test_ingesta_pasa_la_cola_completa_del_api_a_salientes(monkeypatch):
    ing = load_stack_module("planning", "ingest_orders")
    visto = {}
    monkeypatch.setattr(ing, "_eflow_api_disp_disp", lambda limite: ([], {("X", "0109")}))
    monkeypatch.setattr(ing.pg, "query", lambda sql, params=(): [])
    monkeypatch.setattr(ing.salientes, "refrescar", lambda org, en_cola: visto.setdefault("cola", en_cola) and 3)
    assert ing.ingest_cr()["salidos"] == 3 and visto["cola"] == {("X", "0109")}
    assert ing.ingest_cr(dry_run=True)["salidos"] == 0


def test_sin_simulacion_de_eflow_ni_sql_contra_eflow_en_el_codigo():
    """eFlow solo por el API de ePRAC: ni el espejo, ni el simulador, ni drivers SQL Server."""
    repo = Path(__file__).resolve().parents[2]
    patron = r"sim_expediciones|eflow_db|pytds|pymssql|eflow-sim|EFLOW_API_MODE|tbl_wms_expediciones"
    salida = subprocess.run(["git", "grep", "-l", "-i", "-E", patron, "--", "backend", "server", "src",
                             ":!backend/tests/test_salientes.py", ":!*.pem"],  # base64 de certificados
                            cwd=repo, capture_output=True, text=True).stdout
    assert salida.strip() == "", salida
