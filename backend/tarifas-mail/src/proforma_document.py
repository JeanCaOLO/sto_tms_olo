"""PDF multipágina de la proforma desde sus liquidaciones incluidas."""
from decimal import Decimal


def _text(value) -> bytes:
    safe = " ".join(str(value or "").split()).encode("cp1252", errors="replace")
    return safe.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")


def _line(value, x: int, y: int, size: int = 10) -> bytes:
    return f"BT /F1 {size} Tf {x} {y} Td (".encode() + _text(value) + b") Tj ET\n"


def _amount(value, currency) -> str:
    return f"{currency} {Decimal(str(value)):,.2f}"


def render(proforma: dict, items: list, language: str) -> bytes:
    currency = proforma["currency"]
    english = language == "en"
    captions = ("Settlement", "Trip", "Date", "Amount", "Total") if english else (
        "Liquidación", "Viaje", "Fecha", "Importe", "Total")
    chunks = [items[i:i + 32] for i in range(0, len(items), 32)] or [[]]
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
    ]
    page_refs = []
    for position, rows in enumerate(chunks, 1):
        stream = _line(f'{"Pro forma" if english else "Proforma"} {proforma["number"]}', 36, 792, 20)
        stream += _line(proforma["carrier_name"], 36, 770, 12)
        stream += _line(str(proforma["created_at"])[:10], 36, 752)
        stream += b"0.91 0.94 0.97 rg 32 708 530 24 re f 0 0 0 rg\n"
        columns = (38, 208, 372, 470)
        for x, caption in zip(columns, captions[:4]):
            stream += _line(caption, x, 716)
        for index, row in enumerate(rows):
            y = 692 - index * 18
            stream += _line(str(row["number"])[:29], columns[0], y)
            stream += _line(str(row.get("trip_number") or "")[:24], columns[1], y)
            stream += _line(str(row.get("settlement_date") or "")[:10], columns[2], y)
            stream += _line(_amount(row["amount"], currency), columns[3], y)
        if position == len(chunks):
            stream += _line(f'{captions[4]}  {_amount(proforma["total_amount"], currency)}', 372, 674 - len(rows) * 18, 13)
        stream += _line(f"{position} / {len(chunks)}", 510, 38)
        page = len(objects) + 1
        page_refs.append(f"{page} 0 R")
        objects.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
                       f"/Resources << /Font << /F1 3 0 R >> >> /Contents {page + 1} 0 R >>".encode())
        objects.append(f"<< /Length {len(stream)} >>\nstream\n".encode() + stream + b"endstream")
    objects[1] = f"<< /Type /Pages /Count {len(chunks)} /Kids [{' '.join(page_refs)}] >>".encode()
    document = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for index, payload in enumerate(objects, 1):
        offsets.append(len(document))
        document.extend(f"{index} 0 obj\n".encode() + payload + b"\nendobj\n")
    xref = len(document)
    document.extend(f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode())
    for offset in offsets[1:]:
        document.extend(f"{offset:010d} 00000 n \n".encode())
    document.extend(f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
    return bytes(document)
