"""PDF multipágina de la proforma desde sus liquidaciones incluidas.

Sin dependencias externas: la Lambda dibuja el PDF y lee los PNG locales con la
biblioteca estándar. Si falta un logo o un dato, el documento conserva el texto.
"""
import json
import re
import struct
import unicodedata
import zlib
from decimal import Decimal, InvalidOperation
from pathlib import Path

PAGE_WIDTH = 595
PAGE_HEIGHT = 842
BOTTOM = 56
ROW_HEIGHT = 24
LOGO_DIR = Path(__file__).resolve().parent / "assets" / "logos"

TEAL = (0.0, 0.655, 0.522)
INK = (0.09, 0.12, 0.20)
MUTED = (0.39, 0.45, 0.53)
LINE = (0.86, 0.89, 0.93)
SOFT = (0.95, 0.97, 0.98)
WHITE = (1.0, 1.0, 1.0)

LABELS = {
    "es": {
        "title": "Proforma", "carrier": "Transportista", "period": "Periodo", "currency": "Moneda",
        "count": "Liquidaciones", "date": "Fecha", "houses": "Subtotales por casa comercial",
        "settlement": "Liquidación", "trip": "Viaje", "amount": "Importe", "total": "Total",
        "excluded": "Liquidaciones excluidas", "page": "Página {page} de {total}",
    },
    "en": {
        "title": "Pro forma", "carrier": "Carrier", "period": "Period", "currency": "Currency",
        "count": "Settlements", "date": "Date", "houses": "Subtotals by commercial house",
        "settlement": "Settlement", "trip": "Trip", "amount": "Amount", "total": "Total",
        "excluded": "Excluded settlements", "page": "Page {page} of {total}",
    },
}
LOGO_RESOURCES = {"ologistics": "ImOlo", "epa": "ImEpa", "cofersa": "ImCofersa"}


def _text(value) -> bytes:
    safe = " ".join(str(value or "").split()).encode("cp1252", errors="replace")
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


def _allocation(value) -> dict:
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except (ValueError, TypeError):
            return {}
    return value if isinstance(value, dict) else {}


def _organization(proforma: dict) -> dict | None:
    organization = {
        key: str(proforma.get(f"organization_{key}") or "").strip()
        for key in ("name", "address", "phone", "email")
    }
    return organization if any(organization.values()) else None


def build_model(proforma: dict, items: list, language: str, excluded_items: list | None = None) -> dict:
    included = [row for row in items if isinstance(row, dict) and row.get("state", "included") != "excluded"]
    excluded = [row for row in items if isinstance(row, dict) and row.get("state") == "excluded"]
    excluded.extend(row for row in (excluded_items or []) if isinstance(row, dict))

    dates = sorted(str(row.get("settlement_date") or "")[:10] for row in included if row.get("settlement_date"))
    houses: dict[str, dict] = {}
    for row in included:
        shares = _allocation(row.get("allocation")).get("shares") or []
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
                    "amount": Decimal(0),
                }
            houses[key]["amount"] += amount

    order = {"epa": 0, "cofersa": 1}
    house_rows = sorted(
        houses.values(),
        key=lambda house: (order.get(house["brand"], 2), house["name"].lower()),
    )
    for house in house_rows:
        house["amount"] = f"{house['amount']:.2f}"
    logos = [brand for brand in ("epa", "cofersa") if any(house["brand"] == brand for house in house_rows)]
    total = sum((_decimal(row.get("amount")) or Decimal(0) for row in included), Decimal(0))

    return {
        "number": str(proforma.get("number") or ""),
        "carrier_name": str(proforma.get("carrier_name") or ""),
        "currency": str(proforma.get("currency") or ""),
        "issued_at": str(proforma.get("created_at") or "")[:10],
        "period_from": dates[0] if dates else "",
        "period_to": dates[-1] if dates else "",
        "settlement_count": len(included),
        "total": f"{total:.2f}",
        "organization": _organization(proforma),
        "logos": logos,
        "rows": [{
            "number": str(row.get("number") or ""),
            "trip_number": str(row.get("trip_number") or ""),
            "date": str(row.get("settlement_date") or "")[:10],
            "amount": f"{(_decimal(row.get('amount')) or Decimal(0)):.2f}",
        } for row in included],
        "houses": house_rows,
        "exclusions": [{
            "number": str(row.get("number") or ""),
            "reason": str(row.get("exclusion_reason") or "").strip() or "—",
        } for row in excluded],
        "language": "en" if language == "en" else "es",
    }


def _table_top(show_summary: bool, house_count: int) -> int:
    if not show_summary:
        return 756
    top = 646
    if house_count:
        top -= 20 + ((house_count + 1) // 2) * 22 + 8
    return top


def _row_capacity(show_summary: bool, house_count: int, reserve_total: bool) -> int:
    available = _table_top(show_summary, house_count) - 24 - BOTTOM - (45 if reserve_total else 0)
    return max(1, available // ROW_HEIGHT)


def _page_bottom(page: dict, model: dict) -> int:
    house_count = len(model["houses"]) if page["show_summary"] else 0
    bottom = _table_top(page["show_summary"], house_count) - 24 - len(page["rows"]) * ROW_HEIGHT
    if page["show_total"]:
        bottom -= 46
    return bottom


def paginate(model: dict) -> list[dict]:
    pages: list[dict] = []
    remaining = list(model["rows"])
    while remaining or not pages:
        show_summary = not pages
        house_count = len(model["houses"]) if show_summary else 0
        full_capacity = _row_capacity(show_summary, house_count, False)
        final_capacity = _row_capacity(show_summary, house_count, True)
        if len(remaining) <= final_capacity:
            take = len(remaining)
        elif len(remaining) <= full_capacity:
            take = final_capacity
        else:
            take = full_capacity
        pages.append({
            "rows": remaining[:take], "exclusions": [], "show_summary": show_summary, "show_total": False,
        })
        remaining = remaining[take:]

    pages[-1]["show_total"] = True
    exclusions = list(model["exclusions"])
    if not exclusions:
        return pages

    needed = 30 + 20 * len(exclusions)
    if _page_bottom(pages[-1], model) - needed >= BOTTOM:
        pages[-1]["exclusions"] = exclusions
        return pages

    capacity = max(1, (756 - 24 - BOTTOM - 30) // 20)
    while exclusions:
        pages.append({
            "rows": [], "exclusions": exclusions[:capacity], "show_summary": False, "show_total": False,
        })
        exclusions = exclusions[capacity:]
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
    for brand in ["ologistics", *model["logos"]]:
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
    return _image_at(LOGO_RESOURCES[image["brand"]], x, y, image["width"] * scale, image["height"] * scale)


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
    output.extend(_rect(x, 664, width, 52, SOFT))
    output.extend(_text_at(label.upper(), x + 10, 702, 8, "F1", MUTED))
    output.extend(_text_at(_clip(value, max(8, width // 6)), x + 10, 682, value_size, "F2", INK))


def _draw_first_header(output: bytearray, model: dict, labels: dict, images: dict) -> None:
    organization = model["organization"] or {}
    name = organization.get("name") or "O Logistics"
    output.extend(_text_at(f"{labels['title']} {model['number']}", 36, 816, 17, "F2", TEAL))
    output.extend(_text_at(f"{labels['date']}: {model['issued_at']}", 420, 816, 10, "F1", MUTED))
    if "ologistics" in images:
        output.extend(_fit_logo({**images["ologistics"], "brand": "ologistics"}, 36, 770, 90, 42))
    else:
        output.extend(_text_at("O LOGISTICS", 36, 790, 18, "F2", TEAL))
    output.extend(_text_at(_clip(name, 29), 140, 790, 14, "F2", INK))
    contact = [organization.get("address"), organization.get("phone"), organization.get("email")]
    for index, value in enumerate(value for value in contact if value):
        output.extend(_text_at(_clip(value, 46), 140, 774 - index * 14, 9, "F1", MUTED))

    output.extend(_stroke(36, 728, 559, 728, TEAL, 2))

    period = model["period_from"] if model["period_from"] == model["period_to"] else (
        f"{model['period_from']} – {model['period_to']}"
    )
    _summary_card(output, 36, 210, labels["carrier"], model["carrier_name"])
    _summary_card(output, 254, 130, labels["period"], period or "—", 9)
    _summary_card(output, 392, 70, labels["currency"], model["currency"])
    _summary_card(output, 470, 89, labels["count"], str(model["settlement_count"]))


def _draw_compact_header(output: bytearray, model: dict, labels: dict, images: dict) -> None:
    if "ologistics" in images:
        output.extend(_fit_logo({**images["ologistics"], "brand": "ologistics"}, 36, 786, 56, 26))
    else:
        output.extend(_text_at("O LOGISTICS", 36, 800, 11, "F2", TEAL))
    output.extend(_text_at(f"{labels['title']} {model['number']}", 104, 800, 12, "F2", INK))
    output.extend(_text_at(_clip(model["carrier_name"], 34), 382, 800, 9, "F1", MUTED))
    output.extend(_stroke(36, 772, 559, 772, TEAL, 2))


def _draw_house_totals(output: bytearray, model: dict, labels: dict, images: dict) -> None:
    if not model["houses"]:
        return
    output.extend(_text_at(labels["houses"].upper(), 36, 646, 9, "F2", MUTED))
    cursor = 559.0
    for brand in reversed(model["logos"]):
        if brand not in images:
            continue
        image = {**images[brand], "brand": brand}
        scale = min(100 / image["width"], 24 / image["height"])
        width = image["width"] * scale
        cursor -= width
        output.extend(_fit_logo(image, cursor, 638, 100, 24))
        cursor -= 10
    for index, house in enumerate(model["houses"]):
        column = index % 2
        row = index // 2
        x = 36 + column * 265
        y = 626 - row * 22
        output.extend(_stroke(x, y - 4, x + 250, y - 4, LINE, 0.5))
        output.extend(_text_at(_clip(house["name"], 24), x, y, 10, "F1", INK))
        output.extend(_text_at(_amount(house["amount"], model["currency"]), x + 135, y, 10, "F2", INK))


def _draw_table(output: bytearray, model: dict, page: dict, labels: dict) -> None:
    house_count = len(model["houses"]) if page["show_summary"] else 0
    top = _table_top(page["show_summary"], house_count)
    output.extend(_rect(36, top - 24, 523, 24, SOFT))
    columns = (44, 194, 314, 450)
    for x, label in zip(columns, (labels["settlement"], labels["trip"], labels["date"], labels["amount"])):
        output.extend(_text_at(label, x, top - 17, 9, "F2", MUTED))
    for index, row in enumerate(page["rows"]):
        bottom = top - 24 - (index + 1) * ROW_HEIGHT
        if index % 2:
            output.extend(_rect(36, bottom, 523, ROW_HEIGHT, (0.985, 0.99, 0.995)))
        output.extend(_stroke(36, bottom, 559, bottom, LINE, 0.5))
        output.extend(_text_at(_clip(row["number"], 27), 44, bottom + 7, 9, "F1", INK))
        output.extend(_text_at(_clip(row["trip_number"] or "—", 23), 194, bottom + 7, 9, "F1", INK))
        output.extend(_text_at(row["date"] or "—", 314, bottom + 7, 9, "F1", INK))
        output.extend(_text_at(_amount(row["amount"], model["currency"]), 440, bottom + 7, 9, "F1", INK))


def _draw_total(output: bytearray, model: dict, page: dict, labels: dict) -> None:
    house_count = len(model["houses"]) if page["show_summary"] else 0
    bottom = _table_top(page["show_summary"], house_count) - 24 - len(page["rows"]) * ROW_HEIGHT
    output.extend(_stroke(320, bottom - 8, 559, bottom - 8, INK, 1.5))
    output.extend(_text_at(labels["total"], 340, bottom - 26, 12, "F2", INK))
    output.extend(_text_at(_amount(model["total"], model["currency"]), 430, bottom - 26, 14, "F2", INK))


def _draw_exclusions(output: bytearray, page: dict, model: dict, labels: dict) -> None:
    if not page["exclusions"]:
        return
    if page["show_summary"] or page["rows"]:
        top = _page_bottom({**page, "show_total": page["show_total"]}, model)
    else:
        top = 756
    output.extend(_text_at(labels["excluded"].upper(), 36, top - 16, 8, "F2", MUTED))
    box_top = top - 22
    output.extend(_rect(36, box_top - 20 * len(page["exclusions"]), 523, 20 * len(page["exclusions"]), SOFT))
    for index, exclusion in enumerate(page["exclusions"]):
        y = box_top - 14 - index * 20
        output.extend(_text_at(_clip(exclusion["number"], 24), 44, y, 9, "F1", INK))
        output.extend(_text_at(_clip(exclusion["reason"], 76), 190, y, 9, "F1", MUTED))


def _draw_footer(output: bytearray, model: dict, labels: dict, page_number: int, total: int) -> None:
    output.extend(_stroke(36, 42, 559, 42, LINE, 0.5))
    output.extend(_text_at(f"O Logistics · {model['number']}", 36, 28, 8, "F1", MUTED))
    output.extend(_text_at(labels["page"].format(page=page_number, total=total), 475, 28, 8, "F1", MUTED))


def _draw_page(page: dict, model: dict, labels: dict, images: dict, page_number: int, total: int) -> bytes:
    output = bytearray()
    if page["show_summary"]:
        _draw_first_header(output, model, labels, images)
        _draw_house_totals(output, model, labels, images)
    else:
        _draw_compact_header(output, model, labels, images)
    if page["show_summary"] or page["rows"]:
        _draw_table(output, model, page, labels)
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
