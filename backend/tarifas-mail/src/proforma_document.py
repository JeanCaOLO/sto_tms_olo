"""PDF multipágina de la proforma desde sus liquidaciones incluidas.

Sin dependencias externas: la Lambda dibuja el PDF y lee los PNG locales con la
biblioteca estándar. Si falta un logo o un dato, el documento conserva el texto.
"""
import json
import re
import struct
import textwrap
import unicodedata
import zlib
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path

PAGE_WIDTH = 595
PAGE_HEIGHT = 842
BOTTOM = 56
ROW_HEIGHT = 68
TABLE_HEIGHT = 23
HOUSE_HEIGHT = 46
HOUSE_HEADER = 20
TOTAL_HEIGHT = 88
LOGO_DIR = Path(__file__).resolve().parent / "assets" / "logos"

TEAL = (0.0, 0.655, 0.522)
INK = (0.09, 0.12, 0.20)
MUTED = (0.39, 0.45, 0.53)
LINE = (0.86, 0.89, 0.93)
SOFT = (0.95, 0.97, 0.98)
STRIPE = (0.984, 0.988, 0.992)
WHITE = (1.0, 1.0, 1.0)
OLO_NAME = "Overseas Logistics Operations"
OLO_CONTACT = (
    "Centro logístico IRO (CLIRO), Bodega 100A",
    "200 mts al oeste de la Iglesia Católica El Coyol, Alajuela",
    "Tel: 2205 2525 | Email: Olo@Olo.com",
)

LABELS = {
    "es": {
        "title": "Proforma", "carrier": "Pagar a · Empresa transportista", "period": "Periodo", "currency": "Moneda",
        "count": "Liquidaciones", "date": "Fecha", "houses": "Casas pagadoras",
        "settlement": "Liquidación", "trip": "Viaje", "amount": "Importe", "total": "Total",
        "excluded": "Liquidaciones excluidas", "page": "Página {page} de {total}",
        "validity": "Válida por 15 días calendario desde la fecha de emisión.",
    },
    "en": {
        "title": "Pro forma", "carrier": "Pay to · Transport company", "period": "Period", "currency": "Currency",
        "count": "Settlements", "date": "Date", "houses": "Paying commercial houses",
        "settlement": "Settlement", "trip": "Trip", "amount": "Amount", "total": "Total",
        "excluded": "Excluded settlements", "page": "Page {page} of {total}",
        "validity": "Valid for 15 calendar days from the issue date.",
    },
}
CHARGE_KEYS = ("base", "discount", "client_freight", "insurance", "tax", "other")
LABELS["es"].update({
    "due": "Vencimiento: {date} · 15 días calendario desde la emisión",
    "status": "Estado", "tax_id": "Identificación fiscal",
    "departure": "Fecha de salida", "route": "Ruta / zona", "driver": "Conductor / placa",
    "orders": "Pedidos", "clients": "Clientes", "cargo": "Transportado", "base": "Base de flete",
    "discount": "Descuentos", "client_freight": "Flete por cliente", "insurance": "Seguro",
    "tax": "Impuestos", "other": "Otros cargos", "subtotal": "Subtotal", "total": "Total general",
})
LABELS["en"].update({
    "due": "Due date: {date} · 15 calendar days from issue",
    "status": "Status", "tax_id": "Tax ID",
    "departure": "Departure date", "route": "Route / zone", "driver": "Driver / plate",
    "orders": "Orders", "clients": "Clients", "cargo": "Cargo value", "base": "Base freight",
    "discount": "Discounts", "client_freight": "Freight per customer", "insurance": "Insurance",
    "tax": "Taxes", "other": "Other charges", "subtotal": "Subtotal", "total": "Grand total",
})
EN_STATUS = {"Borrador": "Draft", "En Revisión": "In review", "Aprobado": "Approved", "Pagado": "Paid", "Anulado": "Voided"}

LOGO_RESOURCES = {"ologistics": "ImOlo", "epa": "ImEpa", "cofersa": "ImCofersa"}


def _text(value) -> bytes:
    safe = " ".join(str(value if value is not None else "").split()).encode("cp1252", errors="replace")
    return safe.replace(b"\\", b"\\\\").replace(b"(", rb"\(").replace(b")", rb"\)")


def _decimal(value) -> Decimal | None:
    try:
        number = Decimal(str(value))
        return number if number.is_finite() else None
    except (InvalidOperation, ValueError, TypeError):
        return None


def _amount(value, currency) -> str:
    return f"{currency} {(_decimal(value) or Decimal(0)):,.2f}"


def _clip(value, limit: int) -> str:
    text = " ".join(str(value or "").split())
    return text if len(text) <= limit else text[:limit - 1] + "…"


def _normalized(value) -> str:
    text = unicodedata.normalize("NFD", str(value or ""))
    return "".join(char for char in text if unicodedata.category(char) != "Mn").upper().strip()


def _house_brand(code, name) -> str | None:
    tokens = set()
    for value in (code, name):
        tokens.update(token for token in re.split(r"[^A-Z0-9]+", _normalized(value)) if token)
    if "EPA" in tokens:
        return "epa"
    if "COFERSA" in tokens or "COF" in tokens:
        return "cofersa"
    return None


def _object(value) -> dict:
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except (ValueError, TypeError):
            return {}
    return value if isinstance(value, dict) else {}


def _legacy_charge_key(line: dict, amount: Decimal) -> str:
    text = _normalized(f"{line.get('ruleCode', '')} {line.get('label', '')}").replace("_", " ")
    inputs = _object(line.get("inputs"))
    if line.get("stage") == "TAX":
        return "tax"
    if amount < 0:
        return "discount"
    if re.search(r"\b(?:SEGURO|INSURANCE)\b", text):
        return "insurance"
    if line.get("stage") == "BASE":
        return "base"
    if inputs.get("clientCount") is not None and inputs.get("rate") is not None:
        return "client_freight"
    return "other"


def _charges(row: dict, total: Decimal) -> dict:
    groups = {}
    cents = Decimal("0.01")
    excluded = row.get("excluded_seqs") or []
    for line in row.get("trace") or []:
        if not isinstance(line, dict) or line.get("seq") in excluded:
            continue
        amount = _decimal(line.get("final"))
        if amount is None:
            continue
        frozen = _object(line.get("documentCharge"))
        key = frozen.get("key")
        if key == "clientFreight":
            key = "client_freight"
        if key not in CHARGE_KEYS:
            key = _legacy_charge_key(line, amount)
        displayed_amount = amount.quantize(cents, ROUND_HALF_UP)
        groups[key] = groups.get(key, Decimal(0)) + displayed_amount
    if not groups or sum(groups.values()) != total.quantize(cents, ROUND_HALF_UP):
        return {}
    return groups


def _document_row(row: dict) -> dict:
    trip = _object(row.get("trip_info"))
    destination = trip.get("destZoneName") or trip.get("destZoneCode")
    amount = _decimal(row.get("amount")) or Decimal(0)
    return {
        "number": str(row.get("number") or ""), "trip_number": str(row.get("trip_number") or ""),
        "date": str(trip.get("actualStartTime") or row.get("settlement_date") or "")[:10],
        "route": " – ".join(filter(None, (trip.get("originZoneName"), destination))),
        "driver": trip.get("driverName"), "plate": trip.get("vehiclePlate"),
        "orders": trip.get("guideCount"), "clients": row.get("clients"),
        "amount": amount, "cargo": _decimal(row.get("cargo_value")),
        "charges": _charges(row, amount),
    }


def build_model(proforma: dict, items: list, language: str, excluded_items: list | None = None) -> dict:
    included = [row for row in items if isinstance(row, dict) and row.get("state", "included") != "excluded"]
    excluded = [row for row in items if isinstance(row, dict) and row.get("state") == "excluded"]
    excluded.extend(row for row in (excluded_items or []) if isinstance(row, dict))

    dates = sorted(str(row.get("settlement_date") or "")[:10] for row in included if row.get("settlement_date"))
    houses: dict[str, dict] = {}
    for row in included:
        shares = _object(row.get("allocation")).get("shares") or []
        for share in shares if isinstance(shares, list) else []:
            if not isinstance(share, dict):
                continue
            amount = _decimal(share.get("amount"))
            if amount is None:
                continue
            brand = _house_brand(share.get("code"), share.get("name"))
            key = str(share.get("customerId") or f"{brand}|{share.get('code')}|{share.get('name')}")
            if key not in houses:
                houses[key] = {
                    "key": key, "brand": brand,
                    "name": str(share.get("name") or share.get("code") or "Casa comercial"),
                    "amount": Decimal(0), "cargo": None, "orders": None,
                }
            house = houses[key]
            house["amount"] += amount
            cargo = _decimal(share.get("value"))
            if cargo is not None:
                house["cargo"] = (house["cargo"] or Decimal(0)) + cargo
            orders = share.get("orders")
            if isinstance(orders, int):
                house["orders"] = (house["orders"] or 0) + orders

    order = {"epa": 0, "cofersa": 1}
    house_rows = sorted(
        houses.values(),
        key=lambda house: (order.get(house["brand"], 2), house["name"].lower()),
    )
    for house in house_rows:
        house["amount"] = f"{house['amount']:.2f}"
    logos = [brand for brand in ("epa", "cofersa")
             if any(house["brand"] == brand and Decimal(house["amount"]) > 0 for house in house_rows)]
    rows = [_document_row(row) for row in included]
    total = sum((row["amount"] for row in rows), Decimal(0))
    discount = sum((row["charges"].get("discount", Decimal(0)) for row in rows), Decimal(0))
    tax = sum((row["charges"].get("tax", Decimal(0)) for row in rows), Decimal(0))
    issued_at = str(proforma.get("created_at") or "")[:10]
    try:
        expires_at = (date.fromisoformat(issued_at) + timedelta(days=15)).isoformat()
    except ValueError:
        expires_at = ""
    status = str(proforma.get("status") or "")

    return {
        "number": str(proforma.get("number") or ""),
        "carrier_name": str(proforma.get("carrier_name") or ""),
        "currency": str(proforma.get("currency") or ""),
        "issued_at": issued_at, "expires_at": expires_at,
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "status": EN_STATUS.get(status, status) if language == "en" else status,
        "recipient": {key: proforma.get(key) for key in ("tax_id", "phone", "email", "address")},
        "financial_summary": {"subtotal": total - discount - tax, "discount": discount, "tax": tax}
        if rows and all(row["charges"] for row in rows) else {},
        "period_from": dates[0] if dates else "",
        "period_to": dates[-1] if dates else "",
        "settlement_count": len(included),
        "total": f"{total:.2f}",
        "logos": logos,
        "rows": rows,
        "houses": house_rows,
        "exclusions": [{
            "number": str(row.get("number") or ""),
            "reason": str(row.get("exclusion_reason") or "").strip() or "—",
        } for row in excluded],
        "language": "en" if language == "en" else "es",
    }


def _table_top(page: dict) -> int:
    return 591 if page["show_summary"] else 756


def _page_bottom(page: dict) -> int:
    bottom = _body_bottom(page)
    if page["houses"]:
        bottom -= HOUSE_HEADER + ((len(page["houses"]) + 1) // 2) * HOUSE_HEIGHT
    return bottom - (TOTAL_HEIGHT if page["show_total"] else 0)


def paginate(model: dict) -> list[dict]:
    pages: list[dict] = []

    def add_page():
        page = {"rows": [], "houses": [], "exclusions": [],
                "show_summary": not pages, "show_total": False}
        pages.append(page)
        return page

    last = add_page()
    for row in model["rows"]:
        table_start = 0 if last["show_summary"] or last["rows"] else TABLE_HEIGHT
        if _page_bottom(last) - table_start - ROW_HEIGHT < BOTTOM:
            last = add_page()
        last["rows"].append(row)
    for index in range(0, len(model["houses"]), 2):
        needed = HOUSE_HEIGHT + (0 if last["houses"] else HOUSE_HEADER)
        if index + 2 >= len(model["houses"]):
            needed += TOTAL_HEIGHT
        if _page_bottom(last) - needed < BOTTOM:
            last = add_page()
        last["houses"].extend(model["houses"][index:index + 2])
    if _page_bottom(last) - TOTAL_HEIGHT < BOTTOM:
        last = add_page()
    last["show_total"] = True

    for exclusion in model["exclusions"]:
        if _page_bottom(last) - 30 - 20 * (len(last["exclusions"]) + 1) < BOTTOM:
            last = add_page()
        last["exclusions"].append(exclusion)
    return pages


def _paeth(left: int, up: int, up_left: int) -> int:
    estimate = left + up - up_left
    distances = (abs(estimate - left), abs(estimate - up), abs(estimate - up_left))
    return (left, up, up_left)[distances.index(min(distances))]


def _png_rows(raw: bytes, width: int, height: int, channels: int) -> list[bytes]:
    stride = width * channels
    rows = []
    previous = bytearray(stride)
    offset = 0
    for _ in range(height):
        filter_type = raw[offset]
        offset += 1
        scan = raw[offset:offset + stride]
        offset += stride
        if len(scan) != stride or filter_type > 4:
            raise ValueError("PNG inválido")
        row = bytearray(stride)
        for index, value in enumerate(scan):
            left = row[index - channels] if index >= channels else 0
            up = previous[index]
            up_left = previous[index - channels] if index >= channels else 0
            if filter_type == 0:
                decoded = value
            elif filter_type == 1:
                decoded = value + left
            elif filter_type == 2:
                decoded = value + up
            elif filter_type == 3:
                decoded = value + (left + up) // 2
            else:
                decoded = value + _paeth(left, up, up_left)
            row[index] = decoded & 0xFF
        rows.append(bytes(row))
        previous = row
    return rows


def _decode_png(path: Path) -> dict | None:
    data = path.read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    offset = 8
    compressed = bytearray()
    palette = b""
    transparency = b""
    header = None
    while offset + 8 <= len(data):
        length = struct.unpack(">I", data[offset:offset + 4])[0]
        kind = data[offset + 4:offset + 8]
        payload = data[offset + 8:offset + 8 + length]
        offset += 12 + length
        if kind == b"IHDR":
            header = struct.unpack(">IIBBBBB", payload)
        elif kind == b"PLTE":
            palette = payload
        elif kind == b"tRNS":
            transparency = payload
        elif kind == b"IDAT":
            compressed.extend(payload)
        elif kind == b"IEND":
            break
    if not header:
        return None
    width, height, depth, color_type, _, _, interlace = header
    if depth != 8 or interlace != 0 or not width or not height:
        return None
    channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}.get(color_type)
    if channels is None or (color_type == 3 and not palette):
        return None
    rows = _png_rows(zlib.decompress(bytes(compressed)), width, height, channels)
    rgb = bytearray(width * height * 3)
    alpha = bytearray([255]) * (width * height)
    if color_type == 2:
        rgb[:] = b"".join(rows)
    elif color_type == 6:
        for index, row in enumerate(rows):
            for pixel in range(width):
                source = pixel * 4
                target = (index * width + pixel) * 3
                rgb[target:target + 3] = row[source:source + 3]
                alpha[index * width + pixel] = row[source + 3]
    elif color_type == 3:
        for index, row in enumerate(rows):
            for pixel, palette_index in enumerate(row):
                target = (index * width + pixel) * 3
                rgb[target:target + 3] = palette[palette_index * 3:palette_index * 3 + 3]
                if palette_index < len(transparency):
                    alpha[index * width + pixel] = transparency[palette_index]
    else:
        for index, row in enumerate(rows):
            for pixel in range(width):
                target = (index * width + pixel) * 3
                gray = row[pixel * channels]
                rgb[target:target + 3] = bytes((gray, gray, gray))
                if color_type == 4:
                    alpha[index * width + pixel] = row[pixel * 2 + 1]
    if color_type in (3, 6) and any(value < 255 for value in alpha):
        alpha_data = bytes(alpha)
    elif color_type == 4:
        alpha_data = bytes(alpha)
    else:
        alpha_data = None
    return {"width": width, "height": height, "rgb": bytes(rgb), "alpha": alpha_data}


def load_logo(brand: str) -> dict | None:
    try:
        return _decode_png(LOGO_DIR / f"{brand}.png")
    except (OSError, ValueError, zlib.error, struct.error, IndexError):
        return None


def _load_logos(model: dict) -> dict:
    images = {}
    for brand in ("ologistics", *model["logos"]):
        image = load_logo(brand)
        if image:
            images[brand] = image
    return images


class _Pdf:
    def __init__(self):
        self.objects = [b""]

    def add(self, payload: bytes) -> int:
        self.objects.append(payload.encode() if isinstance(payload, str) else payload)
        return len(self.objects) - 1

    def set(self, object_id: int, payload: bytes) -> None:
        self.objects[object_id] = payload.encode() if isinstance(payload, str) else payload

    def build(self) -> bytes:
        document = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
        offsets = [0]
        for index, payload in enumerate(self.objects[1:], 1):
            offsets.append(len(document))
            document.extend(f"{index} 0 obj\n".encode() + payload + b"\nendobj\n")
        xref = len(document)
        document.extend(f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode())
        for offset in offsets[1:]:
            document.extend(f"{offset:010d} 00000 n \n".encode())
        document.extend(f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
        return bytes(document)


def _color(color) -> bytes:
    return f"{color[0]:.3f} {color[1]:.3f} {color[2]:.3f}".encode()


def _text_at(value, x, y, size=10, font="F1", color=INK) -> bytes:
    return (
        f"BT /{font} {size} Tf ".encode() + _color(color) + b" rg "
        + f"{x} {y} Td (".encode() + _text(value) + b") Tj ET\n"
    )


def _rect(x, y, width, height, color) -> bytes:
    return _color(color) + f" rg {x} {y} {width} {height} re f\n".encode()


def _stroke(x1, y1, x2, y2, color=LINE, width=1) -> bytes:
    return _color(color) + f" RG {width} w {x1} {y1} m {x2} {y2} l S\n".encode()


def _image_at(resource: str, x: float, y: float, width: float, height: float) -> bytes:
    return f"q {width:.2f} 0 0 {height:.2f} {x:.2f} {y:.2f} cm /{resource} Do Q\n".encode()


def _fit_logo(image: dict, x: float, y: float, max_width: float, max_height: float) -> bytes:
    scale = min(max_width / image["width"], max_height / image["height"])
    width, height = image["width"] * scale, image["height"] * scale
    return _image_at(LOGO_RESOURCES[image["brand"]], x + (max_width - width) / 2,
                     y + (max_height - height) / 2, width, height)


def _image_object(image: dict, data: bytes, color_space: str, smask: int | None = None) -> bytes:
    compressed = zlib.compress(data, 9)
    mask = f" /SMask {smask} 0 R" if smask else ""
    header = (
        f"<< /Type /XObject /Subtype /Image /Width {image['width']} /Height {image['height']} "
        f"/ColorSpace /{color_space} /BitsPerComponent 8 /Filter /FlateDecode{mask} "
        f"/Length {len(compressed)} >>\nstream\n"
    ).encode()
    return header + compressed + b"\nendstream"


def _summary_card(output: bytearray, x: int, width: int, label: str, value: str, value_size=10) -> None:
    output.extend(_rect(x, 601, width, 26, SOFT))
    output.extend(_text_at(label.upper(), x + 10, 617, 7, "F1", MUTED))
    output.extend(_text_at(_clip(value, max(8, width // 6)), x + 10, 606, value_size, "F2", INK))


def _draw_first_header(output: bytearray, model: dict, labels: dict, images: dict) -> None:
    output.extend(_text_at(labels["title"], 465, 800, 19, "F2", TEAL))
    output.extend(_text_at(f"{labels['date']}: {model['issued_at']}", 465, 781, 10, "F1", MUTED))
    output.extend(_text_at(model["number"], 465, 765, 11, "F2", INK))
    issuer_x = 36
    if "ologistics" in images:
        output.extend(_fit_logo({**images["ologistics"], "brand": "ologistics"}, 36, 769, 66, 36))
        issuer_x = 112
    output.extend(_text_at(OLO_NAME, issuer_x, 800, 14, "F2", INK))
    for index, value in enumerate(OLO_CONTACT):
        output.extend(_text_at(value, issuer_x, 784 - index * 13, 9, "F1", MUTED))

    output.extend(_stroke(36, 744, 559, 744, TEAL, 2))
    output.extend(_rect(36, 635, 315, 95, SOFT))
    output.extend(_rect(359, 635, 200, 95, SOFT))
    output.extend(_text_at(labels["carrier"], 46, 715, 8, "F1", MUTED))
    recipient = textwrap.wrap(model["carrier_name"] or "—", width=42, max_lines=2, placeholder="…")
    y = 701
    for line in recipient:
        output.extend(_text_at(line, 46, y, 12, "F2", INK))
        y -= 12
    contact = model["recipient"]
    for value in (
        f"{labels['tax_id']} {contact['tax_id']}" if contact["tax_id"] else None,
        *textwrap.wrap(contact["address"] or "", width=64, max_lines=2, placeholder="…"),
        contact["phone"], contact["email"],
    ):
        if value:
            output.extend(_text_at(_clip(value, 68), 46, y, 8, "F1", MUTED))
            y -= 9
    output.extend(_text_at(labels["status"].upper(), 369, 715, 7, "F1", MUTED))
    output.extend(_text_at(model["status"] or "—", 369, 701, 10, "F2", INK))

    period = model["period_from"] if model["period_from"] == model["period_to"] else (
        f"{model['period_from']} – {model['period_to']}"
    )
    _summary_card(output, 36, 210, labels["period"], period or "—", 9)
    _summary_card(output, 254, 130, labels["currency"], model["currency"])
    _summary_card(output, 392, 167, labels["count"], str(model["settlement_count"]))


def _draw_compact_header(output: bytearray, model: dict, labels: dict, images: dict) -> None:
    title_x = 36
    if "ologistics" in images:
        output.extend(_fit_logo({**images["ologistics"], "brand": "ologistics"}, 36, 791, 35, 22))
        title_x = 80
    output.extend(_text_at(f"{labels['title']} {model['number']}", title_x, 800, 12, "F2", INK))
    output.extend(_text_at(_clip(model["carrier_name"], 42), 373, 800, 9, "F1", MUTED))
    output.extend(_stroke(36, 772, 559, 772, TEAL, 2))


def _body_bottom(page: dict) -> int:
    return _table_top(page) - (
        TABLE_HEIGHT + len(page["rows"]) * ROW_HEIGHT if page["show_summary"] or page["rows"] else 0
    )


def _draw_house_totals(output: bytearray, page: dict, model: dict, labels: dict, images: dict) -> None:
    if not page["houses"]:
        return
    top = _body_bottom(page)
    output.extend(_text_at(labels["houses"].upper(), 36, top - 13, 8, "F2", MUTED))
    for index, house in enumerate(page["houses"]):
        x = 36 + index % 2 * 266
        y = top - HOUSE_HEADER - (index // 2 + 1) * HOUSE_HEIGHT
        width = 257
        right = x + width - 7
        output.extend(_rect(x, y + 3, width, 40, STRIPE))
        output.extend(_stroke(x, y + 3, x + width, y + 3, LINE, 0.5))
        brand = house["brand"]
        has_logo = brand in images and Decimal(house["amount"]) > 0
        if has_logo:
            output.extend(_rect(x + 5, y + 9, 68, 28, LINE))
            output.extend(_rect(x + 5.5, y + 9.5, 67, 27, WHITE))
            size = (47, 20) if brand == "epa" else (60, 20)
            output.extend(_fit_logo({**images[brand], "brand": brand}, x + 39 - size[0] / 2, y + 13, *size))
        name = textwrap.wrap(house["name"], width=21 if has_logo else 32, max_lines=2, placeholder="…")
        name_x = x + (79 if has_logo else 7)
        for offset, line in enumerate(name):
            output.extend(_text_at(line, name_x, y + 31 - offset * 9, 8, "F2"))
        if house["orders"] is not None:
            output.extend(_text_at(f"{labels['orders']} {house['orders']}", name_x, y + 10, 6.5, "F1", MUTED))
        output.extend(_money_right(house["amount"], model, right, y + 30, 8, "F2"))
        if house["cargo"] is not None:
            output.extend(_text_at(labels["cargo"], right - 41, y + 19, 6, "F1", MUTED))
            output.extend(_money_right(house["cargo"], model, right, y + 9, 6.5))


def _money_right(value, model, right, y, size=9, font="F1") -> bytes:
    amount = _amount(value, model["currency"])
    # Helvetica tiene dígitos tabulares. Los códigos ISO de moneda ocupan tres letras.
    width = sum(0.278 if char in " ,." else 0.556 if char.isdigit() else 0.67 for char in amount) * size
    return _text_at(amount, round(right - width, 2), y, size, font)


def _draw_table(output: bytearray, model: dict, page: dict, labels: dict) -> None:
    top = _table_top(page)
    output.extend(_rect(36, top - TABLE_HEIGHT, 523, TABLE_HEIGHT, SOFT))
    output.extend(_stroke(36, top - TABLE_HEIGHT, 559, top - TABLE_HEIGHT, LINE, 0.5))
    columns = (43, 165, 232, 340, 443, 510)
    for x, label in zip(columns, ("trip", "departure", "route", "driver", "orders", "total")):
        title = "Total" if label == "total" else labels[label]
        output.extend(_text_at(title, x, top - 15, 8, "F2"))
    for index, row in enumerate(page["rows"]):
        bottom = top - TABLE_HEIGHT - (index + 1) * ROW_HEIGHT
        if index % 2:
            output.extend(_rect(36, bottom, 523, ROW_HEIGHT, STRIPE))
        y = bottom + 54
        output.extend(_text_at(_clip(row["trip_number"] or "—", 24), columns[0], y, 8, "F2"))
        output.extend(_text_at(_clip(row["number"], 24), columns[0], y - 11, 8, "F1", MUTED))
        output.extend(_text_at(row["date"] or "—", columns[1], y, 8))
        for offset, line in enumerate(textwrap.wrap(row["route"] or "—", width=23, max_lines=3, placeholder="…")):
            output.extend(_text_at(line, columns[2], y - offset * 9, 8))
        driver = textwrap.wrap(row["driver"] or "—", width=22, max_lines=2, placeholder="…")
        for offset, line in enumerate(driver):
            output.extend(_text_at(line, columns[3], y - offset * 9, 8))
        if row["plate"]:
            output.extend(_text_at(_clip(row["plate"], 17), columns[3], y - len(driver) * 9, 8, "F1", MUTED))
        output.extend(_text_at(row["orders"] if row["orders"] is not None else "—", columns[4], y, 8))
        clients = row["clients"] if row["clients"] is not None else "—"
        output.extend(_text_at(f"{labels['clients']} {clients}", columns[4], y - 11, 7, "F1", MUTED))
        output.extend(_money_right(row["amount"], model, 551, y, 8, "F2"))
        output.extend(_rect(43, bottom + 3, 508, 25, SOFT))
        output.extend(_rect(43, bottom + 3, 1.5, 25, TEAL))
        output.extend(_stroke(36, bottom, 559, bottom, LINE, 0.5))
        values = (row["cargo"], *(row["charges"].get(key) for key in CHARGE_KEYS))
        for cell, (key, value) in enumerate(zip(("cargo", *CHARGE_KEYS), values)):
            x = 50 + cell * 72
            output.extend(_text_at(labels[key], x, bottom + 18, 6.8, "F1", MUTED))
            output.extend(_text_at(_amount(value, model["currency"]) if value is not None else "—", x, bottom + 7, 7.5))


def _draw_total(output: bytearray, model: dict, page: dict, labels: dict) -> None:
    bottom = _page_bottom(page)
    height = 75 if model["financial_summary"] else 35
    output.extend(_rect(340, bottom + 5, 219, height, SOFT))
    if model["financial_summary"]:
        for index, key in enumerate(("subtotal", "discount", "tax")):
            y = bottom + 66 - 13 * index
            output.extend(_text_at(labels[key], 350, y, 8))
            output.extend(_money_right(model["financial_summary"][key], model, 549, y, 8, "F2"))
    output.extend(_stroke(350, bottom + 29, 549, bottom + 29, TEAL, 1.5))
    output.extend(_text_at(labels["total"], 350, bottom + 14, 10, "F2"))
    output.extend(_money_right(model["total"], model, 549, bottom + 14, 12, "F2"))


def _draw_exclusions(output: bytearray, page: dict, model: dict, labels: dict) -> None:
    if not page["exclusions"]:
        return
    top = _page_bottom(page)
    output.extend(_text_at(labels["excluded"].upper(), 36, top - 16, 8, "F2", MUTED))
    box_top = top - 22
    output.extend(_rect(36, box_top - 20 * len(page["exclusions"]), 523, 20 * len(page["exclusions"]), SOFT))
    for index, exclusion in enumerate(page["exclusions"]):
        y = box_top - 14 - index * 20
        output.extend(_text_at(_clip(exclusion["number"], 24), 44, y, 9, "F1", INK))
        output.extend(_text_at(_clip(exclusion["reason"], 76), 190, y, 9, "F1", MUTED))


def _draw_footer(output: bytearray, model: dict, labels: dict, page_number: int, total: int) -> None:
    output.extend(_stroke(36, 46, 559, 46, LINE, 0.5))
    validity = labels["due"].format(date=model["expires_at"]) if model["expires_at"] else labels["validity"]
    output.extend(_text_at(validity, 36, 33, 8, "F1", MUTED))
    if page_number == total:
        generated = "Generated" if model["language"] == "en" else "Generado"
        output.extend(_text_at(f"{generated}: {model['generated_at']}", 36, 20, 7, "F1", MUTED))
    output.extend(_text_at(labels["page"].format(page=page_number, total=total), 475, 28, 8, "F1", MUTED))


def _draw_page(page: dict, model: dict, labels: dict, images: dict, page_number: int, total: int) -> bytes:
    output = bytearray()
    if page["show_summary"]:
        _draw_first_header(output, model, labels, images)
    else:
        _draw_compact_header(output, model, labels, images)
    if page["show_summary"] or page["rows"]:
        _draw_table(output, model, page, labels)
    _draw_house_totals(output, page, model, labels, images)
    if page["show_total"]:
        _draw_total(output, model, page, labels)
    _draw_exclusions(output, page, model, labels)
    _draw_footer(output, model, labels, page_number, total)
    return bytes(output)


def _build_pdf(pages: list[dict], model: dict, images: dict) -> bytes:
    pdf = _Pdf()
    pdf.add(b"")  # 1: catálogo, se completa al final
    pdf.add(b"")  # 2: páginas, se completa al final
    regular = pdf.add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    bold = pdf.add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>")

    image_ids = {}
    for brand, image in images.items():
        alpha_id = None
        if image.get("alpha") is not None:
            alpha_id = pdf.add(_image_object(image, image["alpha"], "DeviceGray"))
        image_ids[brand] = pdf.add(_image_object(image, image["rgb"], "DeviceRGB", alpha_id))

    labels = LABELS[model["language"]]
    page_ids = []
    for index, page in enumerate(pages, 1):
        stream = _draw_page(page, model, labels, images, index, len(pages))
        content_id = pdf.add(f"<< /Length {len(stream)} >>\nstream\n".encode() + stream + b"endstream")
        xobjects = " ".join(
            f"/{LOGO_RESOURCES[brand]} {image_ids[brand]} 0 R" for brand in images
        )
        resources = f"/Font << /F1 {regular} 0 R /F2 {bold} 0 R >>"
        if xobjects:
            resources += f" /XObject << {xobjects} >>"
        page_ids.append(pdf.add(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {PAGE_WIDTH} {PAGE_HEIGHT}] "
            f"/Resources << {resources} >> /Contents {content_id} 0 R >>"
        ))
    pdf.set(2, f"<< /Type /Pages /Count {len(pages)} /Kids [{' '.join(f'{page_id} 0 R' for page_id in page_ids)}] >>".encode())
    pdf.set(1, b"<< /Type /Catalog /Pages 2 0 R >>")
    return pdf.build()


def render(proforma: dict, items: list, language: str, excluded_items: list | None = None) -> bytes:
    model = build_model(proforma, items, language, excluded_items)
    return _build_pdf(paginate(model), model, _load_logos(model))
