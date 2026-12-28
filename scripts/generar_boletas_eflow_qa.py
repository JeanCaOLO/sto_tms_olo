"""Genera boletas de expedición de eFlow ("BOLETA DE EXPEDICIONES", una hoja por pedido) con datos REALES de QA.

Sirve para cargar en eFlow QA pedidos de prueba de Cofersa (0109) y EPA (0029) con entrega en los próximos días, y
probar el flujo Bandeja → Planificación → Cola de Priorización del TMS/OMS. No inventa clientes ni artículos.
Guía: docs/guides/boletas-prueba-eflow-qa.md

Todo se lee en SOLO LECTURA; el script solo escribe el Excel de salida:
  * eFlow QA por SQL (`EFLOW_OLO_QA_SAP`): `CLIENTES`, `ARTICULOSGESTION` + stock de `VW_INV_ALMACEN_DISPONIBLE`, y
    `EXPEDICIONESCABECERA` para numerar los pedidos después del último que ya existe.
  * API de ePRAC QA (`GET ObtenerExpediciones`): pedidos reales de los últimos `--historia-dias` días. De ahí salen el
    precio y la zona de cada artículo, las referencias de cada cliente y cuántas líneas/unidades suele tener un pedido.
  * Aurora `tms_olo` (túnel abierto): solo se usan clientes que existen en el TMS con punto de entrega con coordenadas.
    Sin eso la ingesta salta el pedido o Planificación lo deja sin zona. `--sin-aurora` lo omite.

Reglas (decididas con Eduardo el 2026-12-11):
  * Compañía 0109 o 0029, sucursal 0001, tipo EXPERP (sin Cross Docking). Clientes `DISP`. EPA: sus tiendas que ya
    tienen pedidos en QA, con el peso de esos pedidos.
  * Artículos con stock en el almacén 0001 que no manejan series, lote ni peso variable. Cofersa: solo los que ya
    tienen precio en pedidos de QA (precio = mediana). EPA va sin precio, como en QA. Cantidad: tomada de los pedidos
    reales, nunca más del 30 % del stock que queda.
  * "Fecha" = día de carga (D). "Fecha programada" = entrega. "Fecha despacho" = igual a la programada.
  * `--reparto` = pedidos con entrega a D+1, D+2, D+3 y a más de 3 días (estos quedan en Bandeja, repartidos en los
    siguientes días que no son domingo). Cada compañía se reparte en proporción.
  * Número de pedido: Cofersa `TMS0000001-N`, EPA `9900000001`, siguiendo al mayor que ya existe en QA.

Requisitos:
  * VPN hacia eFlow QA. En `.env`: `EFLOW_QA_HOST`, `EFLOW_QA_USER`, `EFLOW_QA_PASSWORD` (API) y
    `EFLOW_QA_SQL_USER`, `EFLOW_QA_SQL_PASSWORD` (SQL; servidor = el del API, o `EFLOW_QA_SQL_HOST`).
  * Para el filtro de Aurora: túnel abierto (`scripts/tunel-aurora.ps1`, `AWS_PROFILE=olo-tms`) y `TMS_DB_*` en `.env`.
  * Dependencias: `pip install -r backend/requirements-dev.txt` (python-tds, pg8000, openpyxl).

Uso (desde la raíz del repo):
    backend/.venv/Scripts/python scripts/generar_boletas_eflow_qa.py --plantilla C:/ruta/boleta.xlsx \\
        --fecha-carga 2026-12-14 --salida C:/ruta/boletas-2026-12-14.xlsx
    # Opcionales: --cofersa 150 --epa 50 --reparto 20,70,70,40 --dias-bandeja 3 --semilla 1 --sin-aurora
    #             --resumen C:/ruta/boletas.tsv
    # Un Excel por pedido en vez de un libro con una hoja por pedido: --carpeta C:/ruta/boletas en lugar de --salida.
    # Fechas exactas con cantidades fijas en algunas: --fechas-entrega 2026-12-23,2026-12-24,2026-12-25:5

La plantilla debe estar LIMPIA: solo las hojas "S.O." y "SERIES". No se versiona en el repo porque trae un vínculo
externo con datos en caché de otro libro y nombres de personas en sus propiedades.
"""
from __future__ import annotations

import argparse
import csv
import os
import random
import re
import statistics
import sys
import zipfile
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend/common-services/layers/tms_common"))

COFERSA, EPA = "0109", "0029"
ALMACEN = SUCURSAL = "0001"
TIPO = "EXPERP"
HOJA, HOJA_SERIES = "S.O.", "SERIES"
PRIMERA_LINEA, ULTIMA_LINEA = 20, 94  # 75 líneas por boleta
LINEAS_MAX = {COFERSA: 20, EPA: 30}
STOCK_MIN, STOCK_USO_MAX = 10, 0.3
SITUACIONES_HISTORIA = ("DISP", "GENE", "PREP", "EXPA", "TERM", "CERR", "ANUL")
NUMERACION = {  # compañía: (LIKE para buscar en QA, regex con el correlativo, formato)
    COFERSA: ("TMS%", re.compile(r"^TMS(\d{7})-N$"), "TMS{:07d}-N"),
    EPA: ("99%", re.compile(r"^99(\d{8})$"), "99{:08d}"),
}
ETIQUETAS = {"O9": "No. Pedido", "O10": "Fecha", "O11": "Fecha programada", "O12": "Fecha despacho"}
# Las fechas van como TEXTO ISO: el importador de eFlow lee la celda como texto y, si es una fecha de Excel, recibe su
# número de serie ("46370") y falla al guardarlo en FECHAEXPEDICION (DateTime). El ISO lo entiende sin importar el
# idioma del servidor. Visto al cargar en QA el 2026-12-11.
FORMATO_FECHA = "%Y-%m-%d %H:%M:%S"
OBSERVACIONES = "B97"  # recuadro libre bajo el Total (B97:Q101, combinado). Sin confirmar que eFlow lo importe.


def salir(mensaje: str) -> None:
    sys.exit(f"ERROR: {mensaje}")


def vacio(v) -> bool:
    return v is None or str(v).strip() in ("", "None")


HOSTS_PRODUCCION: set[str] = set()  # servidores de eFlow de producción: el SQL nunca se conecta a ellos


def cargar_env() -> None:
    """Toma de .env solo lo que usa el script (no pisa lo que ya venga en el entorno). De las variables de eFlow de
    producción solo se anota el host, para negarse a conectar ahí; sus credenciales no se cargan."""
    archivo = ROOT / ".env"
    pares = []
    if archivo.exists():
        for linea in archivo.read_text(encoding="utf-8", errors="replace").splitlines():
            s = linea.strip()
            if s and not s.startswith("#") and "=" in s:
                k, _, v = s.partition("=")
                pares.append((k.strip(), v.strip().strip('"').strip("'")))
    for k, v in pares:
        if k.startswith("EFLOW_QA_") or (k.startswith("TMS_DB_") and not k.startswith("TMS_DB_ADMIN")):
            os.environ.setdefault(k, v)
    for k, v in pares + [(k, os.environ[k]) for k in ("EFLOW_CR_HOST", "Host_EFLOW") if k in os.environ]:
        if k in ("EFLOW_CR_HOST", "Host_EFLOW") and v:
            HOSTS_PRODUCCION.add(urlparse(v).hostname if "://" in v else v.split(":")[0].strip())
    os.environ.setdefault("TMS_DB_USER", "tms_app")


# ---------------------------------------------------------------- eFlow QA por SQL (solo lectura)

def conectar_sql_qa():
    import pytds

    host = os.environ.get("EFLOW_QA_SQL_HOST") or urlparse(os.environ.get("EFLOW_QA_HOST", "")).hostname
    base = os.environ.get("EFLOW_QA_SQL_DB", "EFLOW_OLO_QA_SAP")
    usuario, clave = os.environ.get("EFLOW_QA_SQL_USER"), os.environ.get("EFLOW_QA_SQL_PASSWORD")
    if not (host and usuario and clave):
        salir("faltan EFLOW_QA_SQL_USER / EFLOW_QA_SQL_PASSWORD en .env (y EFLOW_QA_HOST o EFLOW_QA_SQL_HOST).")
    if "QA" not in base.upper():
        salir(f"la base {base!r} no es de QA; este script solo lee eFlow QA.")
    if host.strip() in HOSTS_PRODUCCION:
        salir(f"{host} es el servidor de eFlow de PRODUCCIÓN (EFLOW_CR_HOST); este script solo lee QA.")
    try:
        con = pytds.connect(server=host, port=int(os.environ.get("EFLOW_QA_SQL_PORT", "1433")), database=base,
                            user=usuario, password=clave, login_timeout=15, timeout=180, autocommit=True)
    except Exception as e:  # noqa: BLE001 - red/credenciales: se informa y se corta
        salir(f"no se pudo conectar a {host}/{base}: {e}. ¿VPN activa?")
    cur = con.cursor()
    cur.execute("SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED")  # no bloquear a eFlow mientras se lee
    return con, cur


def consultar(cur, sql: str) -> list[dict]:
    assert sql.lstrip().upper().startswith("SELECT"), "solo SELECT"
    cur.execute(sql.replace("%", "%%"))  # pytds formatea la sentencia: se escapan los % de los LIKE
    columnas = [d[0] for d in cur.description]
    return [dict(zip(columnas, fila)) for fila in cur.fetchall()]


def leer_maestros_qa() -> tuple[dict, dict, dict]:
    """(clientes DISP, artículos elegibles con stock, último correlativo de pedido por compañía)."""
    con, cur = conectar_sql_qa()
    try:
        clientes = {
            (r["IDCOMPANIA"], r["IDCLIENTE"]): (r["NOMBRECORTO"] if not vacio(r["NOMBRECORTO"]) else r["NOMBRELARGO"]).strip()
            for r in consultar(cur, f"""
                SELECT IDCOMPANIA, IDCLIENTE, NOMBRELARGO, NOMBRECORTO FROM CLIENTES
                WHERE IDCOMPANIA IN ('{COFERSA}','{EPA}') AND TPCLSI = 'DISP'""")
        }
        articulos = {
            (r["IDCOMPANIA"], r["IDARTICULO"]): {
                "desc": (r["DESCRIPCIONLARGA"] if not vacio(r["DESCRIPCIONLARGA"]) else r["DESCRIPCIONCORTA"]).strip(),
                "stock": float(r["STOCK"]), "usado": 0}
            for r in consultar(cur, f"""
                SELECT a.IDCOMPANIA, a.IDARTICULO, a.DESCRIPCIONLARGA, a.DESCRIPCIONCORTA, i.STOCK
                FROM ARTICULOSGESTION a
                JOIN (SELECT IDCOMPANIA, IDARTICULO, SUM(TOTAL) AS STOCK FROM VW_INV_ALMACEN_DISPONIBLE
                      WHERE IDALMACEN = '{ALMACEN}' AND IDSUCURSAL = '{SUCURSAL}' AND IDCOMPANIA IN ('{COFERSA}','{EPA}')
                      GROUP BY IDCOMPANIA, IDARTICULO HAVING SUM(TOTAL) >= {STOCK_MIN}) i
                  ON i.IDCOMPANIA = a.IDCOMPANIA AND i.IDARTICULO = a.IDARTICULO
                WHERE a.GESTIONSERIES = 'N' AND a.GESTIONSERIEFABRICA = 'N'
                  AND ISNULL(a.GESTIONPESOVARIABLE, 'N') NOT IN ('S', 'A') AND ISNULL(a.GESTIONLOTEPICKING, 'N') <> 'S'
                  AND ISNULL(a.GESTIONCROSS, 0) = 0""")
            if not vacio(r["DESCRIPCIONLARGA"]) or not vacio(r["DESCRIPCIONCORTA"])
        }
        ultimo = {}
        for cia, (like, regex, _) in NUMERACION.items():
            filas = consultar(cur, f"SELECT IDEXPEDICION FROM EXPEDICIONESCABECERA "
                                   f"WHERE IDCOMPANIA = '{cia}' AND IDEXPEDICION LIKE '{like}'")
            ultimo[cia] = max((int(m.group(1)) for r in filas if (m := regex.match(r["IDEXPEDICION"]))), default=0)
    finally:
        con.close()
    return clientes, articulos, ultimo


# ---------------------------------------------------------------- API ePRAC QA (solo lectura)

def leer_historia(dias: int) -> dict:
    """Pedidos EXPERP reales de Cofersa/EPA en QA, resumidos para imitar precios, zonas, referencias y tamaños."""
    os.environ["EFLOW_API_WRITE"] = "off"
    from tms_common import eflow_api

    hoy, pedidos = date.today(), {}
    try:
        for situacion in SITUACIONES_HISTORIA:
            for e in eflow_api.obtener_expediciones(hoy - timedelta(days=dias), hoy + timedelta(days=60), "DISP", situacion):
                if e["idCompania"] in (COFERSA, EPA) and e.get("tpexpe") == TIPO:
                    pedidos[(e["idCompania"], e["idAlmacen"], e["idSucursal"], e["idExpedicion"])] = e
    except eflow_api.EflowApiError as e:
        salir(f"API de ePRAC QA: {e}. ¿VPN y EFLOW_QA_* en .env?")

    h = {"precio": defaultdict(list), "zona": defaultdict(Counter), "ref1": defaultdict(Counter),
         "ref2": defaultdict(Counter), "cantidades": defaultdict(list), "lineas": defaultdict(list),
         "clientes": defaultdict(Counter), "articulos": defaultdict(set), "pedidos": Counter()}
    for e in pedidos.values():
        cia, cli = e["idCompania"], e["idCliente"]
        h["pedidos"][cia] += 1
        h["clientes"][cia][cli] += 1
        for campo in ("ref1", "ref2"):
            if not vacio(e.get(campo)):
                h[campo][(cia, cli)][e[campo]] += 1
        detalles = e.get("detalles") or []
        if detalles:
            h["lineas"][cia].append(len(detalles))
        for d in detalles:
            art = d["idArticulo"]
            h["articulos"][cia].add(art)
            if not vacio(d.get("costoUnitario")):
                h["precio"][(cia, art)].append(float(d["costoUnitario"]))
            if not vacio(d.get("idZonaGeneracion")):
                h["zona"][(cia, art)][d["idZonaGeneracion"]] += 1
            if not vacio(d.get("unidadesPedidas")) and float(d["unidadesPedidas"]) >= 1:
                h["cantidades"][cia].append(int(float(d["unidadesPedidas"])))
    for cia in (COFERSA, EPA):
        if not h["lineas"][cia] or not h["cantidades"][cia]:
            salir(f"el API no trajo pedidos con líneas de {cia} en los últimos {dias} días; sube --historia-dias.")
    return h


# ---------------------------------------------------------------- Aurora (solo lectura)

def clientes_con_punto(codigos: set[tuple[str, str]]) -> set[tuple[str, str]]:
    from tms_common import pg

    try:
        filas = pg.query("""
            SELECT c.external_code AS compania, fc.external_code AS cliente
            FROM tbl_final_customers fc JOIN tbl_customers c ON c.id = fc.customer_id
            WHERE c.external_code = ANY(%s) AND fc.external_code = ANY(%s)
              AND EXISTS (SELECT 1 FROM tbl_delivery_points dp JOIN tbl_addresses a ON a.id = dp.address_id
                          WHERE dp.final_customer_id = fc.id AND dp.active
                            AND a.latitude IS NOT NULL AND a.longitude IS NOT NULL)""",
                         [[COFERSA, EPA], sorted({c for _, c in codigos})])
    except Exception as e:  # noqa: BLE001 - túnel cerrado o credenciales: se informa y se corta
        salir(f"no se pudo leer Aurora ({e}). Abre el túnel (scripts/tunel-aurora.ps1, AWS_PROFILE=olo-tms) "
              "o corre con --sin-aurora.")
    return {(r["compania"], r["cliente"]) for r in filas} & codigos


# ---------------------------------------------------------------- reparto y armado

def repartir(total: int, pesos: list[int]) -> list[int]:
    """Reparte `total` en proporción a `pesos` (resto mayor): la suma da exacta."""
    suma = sum(pesos)
    if suma == 0:
        return [0] * len(pesos)
    crudo = [total * p / suma for p in pesos]
    base = [int(x) for x in crudo]
    for i in sorted(range(len(pesos)), key=lambda i: crudo[i] - base[i], reverse=True)[: total - sum(base)]:
        base[i] += 1
    return base


def plan_de_fechas(d: date, reparto: list[int], dias_bandeja: int, n_cofersa: int, n_total: int,
                   fechas: list[tuple[date, int | None]] | None = None) -> list[tuple[str, date, int]]:
    """[(compañía, fecha de entrega, cantidad)]. Con `fechas` [(fecha, cantidad o None)], las fechas con cantidad fija
    llevan esa cantidad y el resto de los pedidos se reparte parejo entre las demás; si no, D+1..D+3 según `reparto` y
    el grupo de Bandeja en los días siguientes sin domingo."""
    if fechas:
        libres = [f for f, n in fechas if n is None]
        reparto_libre = iter(repartir(n_total - sum(n for _, n in fechas if n is not None), [1] * len(libres)))
        grupos = [(f, n if n is not None else next(reparto_libre)) for f, n in fechas]
        cofersa = repartir(n_cofersa, [n for _, n in grupos])
        plan = []
        for (fecha, n), c in zip(grupos, cofersa):
            plan += [(COFERSA, fecha, c), (EPA, fecha, n - c)]
        return [x for x in plan if x[2] > 0]
    dias = []
    x = d + timedelta(days=4)
    while len(dias) < dias_bandeja:
        if x.weekday() != 6:
            dias.append(x)
        x += timedelta(days=1)
    grupos = [(d + timedelta(days=1), reparto[0]), (d + timedelta(days=2), reparto[1]), (d + timedelta(days=3), reparto[2])]
    grupos += list(zip(dias, repartir(reparto[3], [1] * dias_bandeja)))
    cofersa = repartir(n_cofersa, [n for _, n in grupos])
    plan = []
    for (fecha, n), c in zip(grupos, cofersa):
        plan += [(COFERSA, fecha, c), (EPA, fecha, n - c)]
    return [p for p in plan if p[2] > 0]


def armar(args, clientes, articulos, ultimo, historia, aurora_ok) -> list[dict]:
    rnd = random.Random(args.semilla)
    elegible = (lambda k: k in aurora_ok) if aurora_ok is not None else (lambda k: True)

    con_historia = [c for c, _ in historia["clientes"][COFERSA].most_common() if (COFERSA, c) in clientes and elegible((COFERSA, c))]
    resto = sorted(c for (cia, c) in clientes if cia == COFERSA and elegible((cia, c)) and c not in set(con_historia))
    rnd.shuffle(con_historia)
    rnd.shuffle(resto)
    pool_cofersa = con_historia + resto
    if not pool_cofersa:
        salir("no hay clientes de Cofersa elegibles.")
    if len(pool_cofersa) < args.cofersa:
        print(f"AVISO: solo hay {len(pool_cofersa)} clientes de Cofersa elegibles; algunos se repiten.")
    tiendas = [c for c in historia["clientes"][EPA] if (EPA, c) in clientes and elegible((EPA, c))]
    if args.epa and not tiendas:
        salir("no hay tiendas de EPA elegibles (DISP en QA, con pedidos en QA y con punto en Aurora).")
    pesos_tiendas = [historia["clientes"][EPA][c] for c in tiendas]

    arts = {cia: [dict(a, id=art) for (c, art), a in articulos.items() if c == cia] for cia in (COFERSA, EPA)}
    arts[COFERSA] = [a for a in arts[COFERSA] if (COFERSA, a["id"]) in historia["precio"]]
    epa_conocidos = [a for a in arts[EPA] if a["id"] in historia["articulos"][EPA]]
    if len(epa_conocidos) >= 50:
        arts[EPA] = epa_conocidos
    for cia in (COFERSA, EPA):
        if len(arts[cia]) < LINEAS_MAX[cia]:
            salir(f"solo hay {len(arts[cia])} artículos elegibles de {cia}.")

    expediciones, correlativo, i_cofersa = [], dict(ultimo), 0
    for cia, entrega, cuantos in plan_de_fechas(args.fecha_carga, args.reparto, args.dias_bandeja, args.cofersa,
                                                args.cofersa + args.epa, args.fechas_entrega):
        for _ in range(cuantos):
            correlativo[cia] += 1
            pedido = NUMERACION[cia][2].format(correlativo[cia])
            if cia == COFERSA:
                cliente = pool_cofersa[i_cofersa % len(pool_cofersa)]
                i_cofersa += 1
            else:
                cliente = rnd.choices(tiendas, pesos_tiendas)[0]
            n = max(1, min(rnd.choice(historia["lineas"][cia]), LINEAS_MAX[cia]))
            lineas = []
            for a in rnd.sample(arts[cia], n):
                disponible = a["stock"] - a["usado"]
                cant = max(1, min(rnd.choice(historia["cantidades"][cia]), int(disponible * STOCK_USO_MAX)))
                if cant > disponible:
                    continue  # artículo agotado por los pedidos anteriores
                a["usado"] += cant
                articulos[(cia, a["id"])]["usado"] = a["usado"]
                precio = round(statistics.median(historia["precio"][(cia, a["id"])]), 2) if cia == COFERSA else None
                zona = historia["zona"][(cia, a["id"])].most_common(1)
                lineas.append({"art": a["id"], "desc": a["desc"], "zona": zona[0][0] if zona else None, "cant": cant,
                               "precio": precio, "total": round(cant * precio, 2) if precio is not None else 0})
            if not lineas:
                salir(f"{pedido}: no quedó stock para ninguna línea; baja la cantidad de pedidos.")
            total = round(sum(l["total"] for l in lineas), 2)

            def ref(campo):
                top = historia[campo][(cia, cliente)].most_common(1)
                return top[0][0] if top and cia == COFERSA else None

            expediciones.append({"cia": cia, "pedido": pedido, "cliente": cliente, "nombre": clientes[(cia, cliente)],
                                 "entrega": entrega, "lineas": lineas, "ref1": ref("ref1"), "ref2": ref("ref2"),
                                 "ref3": f"{total:.2f}" if cia == COFERSA else None})
    return expediciones


# ---------------------------------------------------------------- Excel

def validar_plantilla(wb) -> None:
    if wb.sheetnames != [HOJA, HOJA_SERIES]:
        salir(f"la plantilla debe tener solo las hojas {HOJA!r} y {HOJA_SERIES!r}; tiene {wb.sheetnames[:5]}... "
              "¿Pasaste un archivo ya generado?")
    ws = wb[HOJA]
    for celda, texto in ETIQUETAS.items():
        if str(ws[celda].value or "").strip() != texto:
            salir(f"la plantilla no tiene el formato esperado: {celda} = {ws[celda].value!r}, se esperaba {texto!r}.")


def _abrir_plantilla(plantilla_path: Path):
    """Libro de la plantilla con la hoja S.O. limpia, lista para llenar o copiar."""
    import openpyxl

    wb = openpyxl.load_workbook(plantilla_path)
    validar_plantilla(wb)
    base = wb[HOJA]
    # Sin fórmulas: openpyxl las guarda sin el resultado calculado y el importador de eFlow lee ese resultado. El número
    # de línea de la columna A (=+A20+1) le llegaba vacío: "No se puede insertar NULL en IDEXPEDICIONLINEA" (QA,
    # 2026-12-14). Van como valores fijos la columna A, el total (Q95) y la fecha del encabezado (C18).
    for r in range(PRIMERA_LINEA, ULTIMA_LINEA + 1):
        base.cell(r, 1).value = r - PRIMERA_LINEA + 1
        for c in range(2, 18):
            base.cell(r, c).value = None
        base.cell(r, 17).value = 0
    for celda in ("P3", "P4", "P5", "P6", "P7", "P8", "P18", OBSERVACIONES):  # Dua, Contenedor, Factura, Refs, Almacén destino, obs.
        base[celda].value = None
    return wb, base, base.cell(PRIMERA_LINEA, 15).number_format


def _llenar(ws, e: dict, d: date, almacen_destino: str, formato_numero: str) -> None:
    """Escribe un pedido en la hoja `ws` (la hoja se llama como el pedido)."""
    fecha_carga, entrega = _texto_fecha(d), _texto_fecha(e["entrega"])
    ws.title = e["pedido"]
    ws.print_area = "A1:Q107"
    # C18 es la fecha que se ve en el encabezado (la plantilla trae =TODAY()). Va como fecha de Excel con el formato de
    # la plantilla, como en los dos archivos que eFlow cargó (2026-12-14 y 9900000001-test). La "Fecha" que importa
    # eFlow es P10, que sí va como texto.
    ws["C18"].value = datetime(d.year, d.month, d.day)
    ws["Q95"].value = round(sum(l["total"] for l in e["lineas"]), 2)
    ws["P6"].value, ws["P7"].value, ws["P8"].value = e["ref1"], e["ref2"], e["ref3"]
    ws["P9"].value = e["pedido"]
    ws["P10"].value, ws["P11"].value, ws["P12"].value = fecha_carga, entrega, entrega
    for celda in ("P10", "P11", "P12"):
        ws[celda].number_format = "@"
    ws["P13"].value, ws["P14"].value = e["cia"], SUCURSAL
    ws["P15"].value, ws["P16"].value, ws["P17"].value = e["cliente"], e["nombre"], TIPO
    ws["P18"].value = almacen_destino or None
    ws["P18"].number_format = "@"
    ws[OBSERVACIONES].value = e.get("observaciones")
    for i, l in enumerate(e["lineas"]):
        r = PRIMERA_LINEA + i
        ws.cell(r, 2).value = str(l["art"])
        ws.cell(r, 2).number_format = "@"
        ws.cell(r, 3).value = l["desc"]
        ws.cell(r, 7).value = l["zona"]
        ws.cell(r, 15).value = l["cant"]
        ws.cell(r, 16).value = l["precio"]
        ws.cell(r, 16).number_format = formato_numero
        ws.cell(r, 17).value = l["total"]


def _guardar(wb, salida: Path) -> None:
    series = wb[HOJA_SERIES]  # ningún artículo elegido maneja series: queda solo el encabezado, al final
    series.delete_rows(2, series.max_row)
    wb._sheets.remove(series)
    wb._sheets.append(series)
    wb.active = 0
    salida.parent.mkdir(parents=True, exist_ok=True)
    wb.save(salida)
    a_cadenas_compartidas(salida)


def _simplificar(wb) -> None:
    """Deja el libro como el de un pedido que eFlow sí carga suelto (`9900000001-test.xlsx`, 2026-12-21): solo la hoja
    del pedido. Sin la hoja SERIES (ningún artículo elegido maneja series), sin el vínculo a otro libro, sin la
    protección del libro y sin los nombres globales de la plantilla (DATA1..11, TEST*, `SL` apunta al libro vinculado).
    Con la plantilla completa, un libro de un solo pedido da en eFlow "No hay ninguna fila en la posición 1"."""
    del wb[HOJA_SERIES]
    wb.security = None
    wb._external_links = []
    for nombre in list(wb.defined_names):
        del wb.defined_names[nombre]
    wb.custom_doc_props.props = []
    wb.active = 0


def _lista_de_hojas(xlsx: Path) -> None:
    """Escribe en `docProps/app.xml` la lista de hojas (HeadingPairs/TitlesOfParts), como la guarda Excel y como la trae
    el archivo que eFlow carga. openpyxl no la escribe."""
    with zipfile.ZipFile(xlsx) as z:
        partes = {n: z.read(n) for n in z.namelist()}
    hojas = re.findall(r'<sheet [^>]*name="([^"]+)"', partes["xl/workbook.xml"].decode("utf-8"))
    titulos = "".join(f"<vt:lpstr>{h}</vt:lpstr>" for h in hojas)  # el nombre ya viene escapado como XML
    partes["docProps/app.xml"] = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties" '
        'xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes">'
        "<Application>Microsoft Excel</Application><DocSecurity>0</DocSecurity>"
        '<HeadingPairs><vt:vector size="2" baseType="variant"><vt:variant><vt:lpstr>Worksheets</vt:lpstr></vt:variant>'
        f'<vt:variant><vt:i4>{len(hojas)}</vt:i4></vt:variant></vt:vector></HeadingPairs>'
        f'<TitlesOfParts><vt:vector size="{len(hojas)}" baseType="lpstr">{titulos}</vt:vector></TitlesOfParts>'
        "</Properties>").encode("utf-8")
    with zipfile.ZipFile(xlsx, "w", zipfile.ZIP_DEFLATED) as z:
        for nombre, datos in partes.items():
            z.writestr(nombre, datos)


def _texto_fecha(d: date) -> str:
    return datetime(d.year, d.month, d.day).strftime(FORMATO_FECHA)


def escribir_excel(plantilla_path: Path, salida: Path, d: date, expediciones: list[dict], almacen_destino: str) -> None:
    """Un solo libro con una hoja por pedido."""
    wb, base, formato_numero = _abrir_plantilla(plantilla_path)
    hojas = [base] + [wb.copy_worksheet(base) for _ in range(len(expediciones) - 1)]
    for ws, e in zip(hojas, expediciones):
        _llenar(ws, e, d, almacen_destino, formato_numero)
    _guardar(wb, salida)


def escribir_carpeta(plantilla_path: Path, carpeta: Path, d: date, expediciones: list[dict],
                     almacen_destino: str) -> list[Path]:
    """Un libro por pedido (`<pedido>.xlsx`) con una sola hoja, la del pedido (ver `_simplificar`)."""
    archivos = []
    for i, e in enumerate(expediciones, 1):
        wb, base, formato_numero = _abrir_plantilla(plantilla_path)
        _llenar(base, e, d, almacen_destino, formato_numero)
        _simplificar(wb)
        archivo = carpeta / f"{e['pedido']}.xlsx"
        archivo.parent.mkdir(parents=True, exist_ok=True)
        wb.save(archivo)
        a_cadenas_compartidas(archivo)
        _lista_de_hojas(archivo)
        archivos.append(archivo)
        if i % 50 == 0:
            print(f"    {i}/{len(expediciones)} archivos")
    return archivos


def a_cadenas_compartidas(xlsx: Path) -> None:
    """Pasa los textos de las hojas de "cadena en línea" (`t="inlineStr"`, lo que escribe openpyxl) a cadenas compartidas
    (`t="s"` + `xl/sharedStrings.xml`), como la plantilla original. El importador de eFlow no lee las cadenas en línea:
    le llegaban vacías y la validación respondía "La compañía no existe para el almacen seleccionado"
    (`SPR_EXPEDICION_IMPORT_EXCEL` con `IDCOMPANIA` nulo). Visto al cargar en QA el 2026-12-11."""
    celda = re.compile(r'<c ([^>]*?)t="inlineStr"([^>]*)><is><t(?: [^>]*)?>(.*?)</t></is></c>', re.S)
    cadenas, indice = [], {}

    def compartir(m: re.Match) -> str:
        texto = m.group(3)  # ya viene escapado como XML: se copia tal cual
        if texto not in indice:
            indice[texto] = len(cadenas)
            cadenas.append(texto)
        return f'<c {m.group(1)}t="s"{m.group(2)}><v>{indice[texto]}</v></c>'

    with zipfile.ZipFile(xlsx) as z:
        partes = {n: z.read(n) for n in z.namelist()}
    if "xl/sharedStrings.xml" in partes:
        raise RuntimeError("el libro ya trae sharedStrings.xml; no se sabe combinarlo")
    usos = 0
    for nombre in [n for n in partes if n.startswith("xl/worksheets/sheet") and n.endswith(".xml")]:
        xml = partes[nombre].decode("utf-8")
        usos += len(celda.findall(xml))
        partes[nombre] = celda.sub(compartir, xml).encode("utf-8")
        if 't="inlineStr"' in partes[nombre].decode("utf-8"):
            raise RuntimeError(f"{nombre}: quedó una cadena en línea con un formato que no se reconoce")
    partes["xl/sharedStrings.xml"] = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        f'<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" count="{usos}" uniqueCount="{len(cadenas)}">'
        + "".join(f'<si><t xml:space="preserve">{t}</t></si>' for t in cadenas) + "</sst>").encode("utf-8")
    tipos = partes["[Content_Types].xml"].decode("utf-8")
    if "/xl/sharedStrings.xml" not in tipos:
        tipos = tipos.replace("</Types>", '<Override PartName="/xl/sharedStrings.xml" ContentType="application/'
                              'vnd.openxmlformats-officedocument.spreadsheetml.sharedStrings+xml"/></Types>')
    partes["[Content_Types].xml"] = tipos.encode("utf-8")
    rels = partes["xl/_rels/workbook.xml.rels"].decode("utf-8")
    if "sharedStrings.xml" not in rels:
        rels = rels.replace("</Relationships>", '<Relationship Id="rIdCadenasCompartidas" Type="http://schemas.'
                            'openxmlformats.org/officeDocument/2006/relationships/sharedStrings" '
                            'Target="sharedStrings.xml"/></Relationships>')
    partes["xl/_rels/workbook.xml.rels"] = rels.encode("utf-8")
    with zipfile.ZipFile(xlsx, "w", zipfile.ZIP_DEFLATED) as z:
        for nombre, datos in partes.items():
            z.writestr(nombre, datos)


def verificar(archivos: list[Path], d: date, clientes, articulos, aurora_ok, almacen_destino: str,
              simple: bool = False) -> list[str]:
    """Relee los Excel ya guardados y los valida contra lo leído de QA (no confía en el armado). `simple` = un archivo
    por pedido (`--carpeta`): cada uno con solo la hoja del pedido, llamada como el archivo. El stock se suma entre
    todos los archivos."""
    import openpyxl

    errores, pedidos, pedido_por_art, hojas = [], set(), Counter(), []
    for archivo in archivos:
        with zipfile.ZipFile(archivo) as z:  # eFlow no lee cadenas en línea (ver a_cadenas_compartidas)
            if "xl/sharedStrings.xml" not in z.namelist() or any(
                    b't="inlineStr"' in z.read(n) for n in z.namelist() if n.startswith("xl/worksheets/")):
                errores.append(f"{archivo.name}: el libro tiene cadenas en línea: eFlow las leería vacías")
            if any(b"<f>" in z.read(n) or b"<f " in z.read(n) for n in z.namelist() if n.startswith("xl/worksheets/")):
                errores.append(f"{archivo.name}: el libro tiene fórmulas: eFlow leería su resultado, que openpyxl no guarda")
            if simple:  # ver _simplificar y _lista_de_hojas
                libro = z.read("xl/workbook.xml").decode("utf-8")
                if any("externalLink" in n for n in z.namelist()) or "<workbookProtection" in libro:
                    errores.append(f"{archivo.name}: quedó el vínculo a otro libro o la protección de la plantilla")
                if re.search(r'<definedName (?![^>]*localSheetId)', libro):
                    errores.append(f"{archivo.name}: quedaron nombres globales de la plantilla")
                if f"<vt:lpstr>{archivo.stem}</vt:lpstr>" not in z.read("docProps/app.xml").decode("utf-8"):
                    errores.append(f"{archivo.name}: docProps/app.xml no lista la hoja del pedido")
        wb = openpyxl.load_workbook(archivo)
        propias = [ws for ws in wb.worksheets if ws.title != HOJA_SERIES]
        if simple and wb.sheetnames != [archivo.stem]:
            errores.append(f"{archivo.name}: debe tener solo la hoja del pedido, llamada como el archivo ({wb.sheetnames})")
        if not simple and wb.sheetnames[-1] != HOJA_SERIES:
            errores.append(f"{archivo.name}: falta la hoja {HOJA_SERIES!r} al final")
        hojas += propias
    fecha_carga = _texto_fecha(d)
    for ws in hojas:
        cia, cli, ped = ws["P13"].value, ws["P15"].value, ws["P9"].value
        if ws["C18"].value != datetime(d.year, d.month, d.day):
            errores.append(f"{ws.title}: la fecha del encabezado C18 es {ws['C18'].value!r}")
        if ped in pedidos or ws.title != ped:
            errores.append(f"{ws.title}: pedido repetido o la hoja no se llama como el pedido")
        pedidos.add(ped)
        if clientes.get((cia, cli)) != ws["P16"].value:
            errores.append(f"{ped}: el cliente {cia}/{cli} no está DISP en QA o su nombre no coincide")
        if aurora_ok is not None and (cia, cli) not in aurora_ok:
            errores.append(f"{ped}: el cliente no tiene punto de entrega con coordenadas en Aurora")
        if ws["P14"].value != SUCURSAL or ws["P17"].value != TIPO or ws["P18"].value != (almacen_destino or None):
            errores.append(f"{ped}: sucursal, tipo de expedición o almacén destino")
        fechas = [ws[c].value for c in ("P10", "P11", "P12")]
        if (not all(isinstance(f, str) for f in fechas) or fechas[0] != fecha_carga or fechas[1] != fechas[2]
                or not fechas[1] > fecha_carga):
            errores.append(f"{ped}: fechas {ws['P10'].value} / {ws['P11'].value} / {ws['P12'].value}")
        n, total = 0, 0.0
        for r in range(PRIMERA_LINEA, ULTIMA_LINEA + 1):
            art = ws.cell(r, 2).value
            if art is None:
                if any(ws.cell(r, c).value not in (None, 0) for c in range(3, 18)):
                    errores.append(f"{ped}: fila {r} con datos y sin artículo")
                continue
            n += 1
            if ws.cell(r, 1).value != r - PRIMERA_LINEA + 1:
                errores.append(f"{ped}: fila {r} sin número de línea ({ws.cell(r, 1).value!r})")
            a = articulos.get((cia, art))
            q, p, t = ws.cell(r, 15).value, ws.cell(r, 16).value, ws.cell(r, 17).value
            if not a or ws.cell(r, 3).value != a["desc"]:
                errores.append(f"{ped}: el artículo {art} no es de {cia} con stock en QA, o su descripción no coincide")
                continue
            if not (isinstance(q, int) and q > 0):
                errores.append(f"{ped}: cantidad {q!r} en {art}")
                continue
            if cia == COFERSA and (p is None or abs(q * p - t) > 0.01):
                errores.append(f"{ped}: total {t} != {q} x {p}")
            if cia == EPA and (p is not None or t != 0):
                errores.append(f"{ped}: EPA con precio")
            pedido_por_art[(cia, art)] += q
            total += t or 0
        if n == 0:
            errores.append(f"{ped}: sin líneas")
        if cia == COFERSA and ws["P8"].value != f"{total:.2f}":
            errores.append(f"{ped}: Referencia 3 {ws['P8'].value} != total {total:.2f}")
        if not isinstance(ws["Q95"].value, (int, float)) or abs(ws["Q95"].value - total) > 0.01:
            errores.append(f"{ped}: total Q95 {ws['Q95'].value!r} != {total:.2f}")
    for (cia, art), q in pedido_por_art.items():
        if q > articulos[(cia, art)]["stock"]:
            errores.append(f"{cia}/{art}: se piden {q} y hay {articulos[(cia, art)]['stock']} en stock")
    return errores


# ---------------------------------------------------------------- main

def main() -> None:
    p = argparse.ArgumentParser(description="Boletas de expedición de prueba con datos reales de eFlow QA.")
    p.add_argument("--plantilla", required=True, type=Path, help="boleta limpia (hojas S.O. y SERIES)")
    destino = p.add_mutually_exclusive_group(required=True)
    destino.add_argument("--salida", type=Path, help="un solo Excel con una hoja por pedido")
    destino.add_argument("--carpeta", type=Path, help="carpeta con un Excel por pedido (<pedido>.xlsx) que trae solo la hoja del pedido; "
                              "se crea si no existe")
    p.add_argument("--fecha-carga", required=True, type=date.fromisoformat, help="día en que se carga en QA (D)")
    p.add_argument("--cofersa", type=int, default=150)
    p.add_argument("--epa", type=int, default=50)
    p.add_argument("--reparto", default="20,70,70,40", help="pedidos a D+1, D+2, D+3 y a más de 3 días")
    p.add_argument("--dias-bandeja", type=int, default=3, help="días (sin domingo) para el grupo de más de 3 días")
    p.add_argument("--fechas-entrega", help="fechas exactas (AAAA-MM-DD,...): reparte los pedidos parejo entre ellas "
                                            "e ignora --reparto y --dias-bandeja. AAAA-MM-DD:N fija N pedidos en esa "
                                            "fecha y el resto se reparte entre las demás")
    p.add_argument("--historia-dias", type=int, default=400, help="días de pedidos reales que se leen del API")
    p.add_argument("--semilla", type=int, help="para repetir el mismo resultado (por defecto, la fecha de carga)")
    p.add_argument("--sin-aurora", action="store_true", help="no filtrar por clientes con punto de entrega en Aurora")
    p.add_argument("--resumen", type=Path, help="TSV con un renglón por pedido")
    p.add_argument("--almacen-destino", default=ALMACEN,
                   help=f"valor de 'Id Almacén Destino' (por defecto {ALMACEN}, el almacén de QA); '' lo deja vacío")
    p.add_argument("--sobrescribir", action="store_true",
                   help="permite reemplazar --salida, o escribir en una --carpeta que ya tiene archivos .xlsx")
    p.add_argument("--observaciones", help="texto de observaciones para todos los pedidos (p. ej. 'CLIENTE RETIRA EN "
                                           "BODEGA' para probar pickup)")
    args = p.parse_args()

    n_total = args.cofersa + args.epa
    args.reparto = [int(x) for x in args.reparto.split(",")]
    if args.fechas_entrega:
        fechas: dict[date, int | None] = {}
        try:
            for x in args.fechas_entrega.split(","):
                if x.strip():
                    f, _, n = x.strip().partition(":")
                    fechas[date.fromisoformat(f)] = int(n) if n else None
        except ValueError:
            salir("--fechas-entrega debe ser una lista AAAA-MM-DD o AAAA-MM-DD:N separada por comas.")
        args.fechas_entrega = sorted(fechas.items())
        fijos = sum(n for n in fechas.values() if n is not None)
        if any(n is not None and n < 0 for n in fechas.values()) or fijos > n_total or (
                None not in fechas.values() and fijos != n_total):
            salir(f"las cantidades fijas de --fechas-entrega ({fijos}) no cuadran con {n_total} pedidos.")
        if args.fechas_entrega[0][0] <= args.fecha_carga:
            salir("todas las --fechas-entrega deben ser posteriores a --fecha-carga.")
        for f, _ in args.fechas_entrega:
            if f.weekday() == 6:
                print(f"AVISO: {f} cae domingo; Cofersa casi no entrega en domingo.")
    elif len(args.reparto) != 4 or any(x < 0 for x in args.reparto) or sum(args.reparto) != args.cofersa + args.epa:
        salir(f"--reparto necesita 4 números que sumen {args.cofersa + args.epa} (Cofersa + EPA).")
    if args.dias_bandeja < 1:
        salir("--dias-bandeja debe ser al menos 1.")
    if args.semilla is None:
        args.semilla = int(args.fecha_carga.strftime("%Y%m%d"))
    if not args.plantilla.exists():
        salir(f"no existe la plantilla {args.plantilla}")
    if args.salida:
        if args.salida.resolve() == args.plantilla.resolve():
            salir("--salida no puede ser la plantilla: hay que conservarla limpia para la próxima vez.")
        if args.salida.exists() and not args.sobrescribir:
            salir(f"{args.salida} ya existe; usa --sobrescribir o cambia --salida.")
    else:
        if args.carpeta.resolve() == args.plantilla.resolve().parent:
            salir("--carpeta no puede ser la carpeta de la plantilla.")
        if args.carpeta.is_dir() and any(args.carpeta.glob("*.xlsx")) and not args.sobrescribir:
            salir(f"{args.carpeta} ya tiene archivos .xlsx; usa --sobrescribir o cambia --carpeta.")
    if args.fecha_carga < date.today():
        print(f"AVISO: la fecha de carga {args.fecha_carga} ya pasó.")
    for k in range(1, 4) if not args.fechas_entrega else ():
        if (args.fecha_carga + timedelta(days=k)).weekday() == 6:
            print(f"AVISO: D+{k} cae domingo; Cofersa casi no entrega en domingo.")

    cargar_env()
    print("1/5 Maestros de eFlow QA (SQL)...")
    clientes, articulos, ultimo = leer_maestros_qa()
    print(f"    {len(clientes)} clientes DISP, {len(articulos)} artículos con stock; "
          f"último pedido de prueba: Cofersa {ultimo[COFERSA]}, EPA {ultimo[EPA]}")
    print(f"2/5 Pedidos reales de QA (API, {args.historia_dias} días)...")
    historia = leer_historia(args.historia_dias)
    print(f"    {dict(historia['pedidos'])} pedidos EXPERP")
    if args.sin_aurora:
        print("3/5 Aurora: omitido (--sin-aurora). Puede haber pedidos que la ingesta salte o que queden sin zona.")
        aurora_ok = None
    else:
        print("3/5 Clientes con punto de entrega en Aurora...")
        aurora_ok = clientes_con_punto(set(clientes))
        print(f"    {Counter(c for c, _ in aurora_ok)}")
    print("4/5 Armando y escribiendo el Excel...")
    expediciones = armar(args, clientes, articulos, ultimo, historia, aurora_ok)
    for e in expediciones:
        e["observaciones"] = args.observaciones
    if args.carpeta:
        if args.sobrescribir:
            for viejo in args.carpeta.glob("*.xlsx"):
                viejo.unlink()
        archivos = escribir_carpeta(args.plantilla, args.carpeta, args.fecha_carga, expediciones, args.almacen_destino)
    else:
        escribir_excel(args.plantilla, args.salida, args.fecha_carga, expediciones, args.almacen_destino)
        archivos = [args.salida]
    print("5/5 Verificando el Excel guardado...")
    errores = verificar(archivos, args.fecha_carga, clientes, articulos, aurora_ok, args.almacen_destino,
                        simple=bool(args.carpeta))

    if args.resumen:
        with open(args.resumen, "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f, delimiter="\t")
            w.writerow(["compania", "pedido", "cliente", "nombre", "fecha_carga", "entrega", "lineas", "unidades", "total"])
            for e in expediciones:
                w.writerow([e["cia"], e["pedido"], e["cliente"], e["nombre"], args.fecha_carga, e["entrega"],
                            len(e["lineas"]), sum(l["cant"] for l in e["lineas"]), e["ref3"] or ""])

    print(f"\n{len(expediciones)} boletas en {args.salida or args.carpeta}"
          + (f" ({len(archivos)} archivos)" if args.carpeta else ""))
    print("Entrega      Cofersa  EPA")
    por_fecha = Counter((e["entrega"], e["cia"]) for e in expediciones)
    for fecha in sorted({e["entrega"] for e in expediciones}):
        print(f"{fecha} D+{(fecha - args.fecha_carga).days}  {por_fecha[(fecha, COFERSA)]:7d}  {por_fecha[(fecha, EPA)]:3d}")
    for cia in (COFERSA, EPA):
        mis = [e for e in expediciones if e["cia"] == cia]
        if mis:
            print(f"{cia}: pedidos {mis[0]['pedido']}..{mis[-1]['pedido']}, {len({e['cliente'] for e in mis})} clientes, "
                  f"{sum(len(e['lineas']) for e in mis)} líneas")
    if errores:
        print(f"\nVERIFICACIÓN: {len(errores)} errores")
        print("\n".join(errores[:40]))
        sys.exit(1)
    print("\nVERIFICACIÓN: sin errores")


if __name__ == "__main__":
    main()
