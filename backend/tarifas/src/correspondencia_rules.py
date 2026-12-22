"""Validación y resolución de reglas de Correspondencia de Proformas."""
import html
import os
import re
from html.parser import HTMLParser
from uuid import UUID

from tms_common.errors import HttpError

ADMIN = "admin@ologistics.com"
VARIABLES = ("number", "carrier", "total", "currency", "country")
PLACEHOLDER = re.compile(r"\{([^{}]+)\}")
ATOM = r"[A-Za-z0-9!#$%&'*+/=?^_`{|}~-]+"
LABEL = r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
ADDRESS = re.compile(rf"{ATOM}(?:\.{ATOM})*@{LABEL}(?:\.{LABEL})+")
DEFAULT_SUBJECT = {"es": "Proforma {number} – {carrier}", "en": "Pro forma {number} – {carrier}"}
DEFAULT_BODY = {
    "es": "Estimados {carrier}:\n\nAdjuntamos la proforma {number} por {total}.",
    "en": "Dear {carrier},\n\nPlease find attached pro forma {number} for {total}.",
}
SAMPLE = {"number": "QA-0001", "carrier": "Transportista de prueba", "currency": "CRC",
          "total": "CRC 117,614.33", "country": "CR"}


def enabled() -> bool:
    return os.environ.get("ENVIRONMENT") == "dev" and os.environ.get("TMS_GLOBAL_MAIL") == "on"


def recipients(values, field: str, required: bool = False) -> list:
    if not isinstance(values, list) or len(values) > 20:
        raise HttpError(400, f"{field}: se permiten hasta 20 direcciones.")
    result = {}
    for value in values:
        address = value.strip() if isinstance(value, str) else ""
        if len(address) > 254 or len(address.partition("@")[0]) > 64 or not ADDRESS.fullmatch(address):
            raise HttpError(400, f"{field}: hay una dirección inválida.")
        result.setdefault(address.lower(), address)
    if required and not result:
        raise HttpError(400, f"{field}: indica un destinatario.")
    return list(result.values())


def dedupe(to: list, cc: list, bcc: list) -> dict:
    output = {}
    seen = set()
    for key, values in (("to", to), ("cc", cc), ("bcc", bcc)):
        output[key] = []
        for address in values:
            if address.lower() not in seen:
                output[key].append(address)
                seen.add(address.lower())
    return output


class SafeHtml(HTMLParser):
    tags = {"p", "br", "strong", "b", "em", "i", "ul", "ol", "li", "blockquote"}

    def handle_starttag(self, tag, attrs):
        if tag not in self.tags or attrs:
            raise HttpError(400, "El formato HTML contiene etiquetas o atributos no permitidos.")

    def handle_endtag(self, tag):
        self.handle_starttag(tag, [])

    def handle_comment(self, data):
        raise HttpError(400, "El formato HTML solo admite contenido visible.")

    def handle_decl(self, decl):
        raise HttpError(400, "El formato HTML solo admite contenido visible.")


def validate_html(body: str) -> None:
    parser = SafeHtml(convert_charrefs=True)
    parser.feed(body)
    parser.close()


def text(value, field: str, limit: int, *, required=False) -> str:
    if not isinstance(value, str) or len(value) > limit or (required and not value.strip()) or "\0" in value:
        raise HttpError(400, f"{field}: el contenido es obligatorio o excede {limit} caracteres.")
    return value.strip()


def template(value, field: str, limit: int, *, required=False) -> str:
    value = text(value, field, limit, required=required)
    if any(key not in VARIABLES for key in PLACEHOLDER.findall(value)):
        raise HttpError(400, f"{field}: usa únicamente las variables disponibles.")
    return value


def render(value: str, values: dict, escape: bool = False) -> str:
    return PLACEHOLDER.sub(lambda match: html.escape(str(values.get(match[1], ""))) if escape
                           else str(values.get(match[1], "")), value)


def _filter(rule: dict, key: str) -> str:
    value = text(rule.get(key, ""), key, 36)
    if value:
        try:
            return str(UUID(value))
        except ValueError as err:
            raise HttpError(400, f"{key}: el identificador no es válido.") from err
    return ""


def validate_content(content: dict, fallback: str) -> dict:
    language = content.get("language") or fallback
    if language not in ("es", "en"):
        raise HttpError(400, "Idioma de plantilla no válido.")
    format_type = content.get("format", "text")
    if format_type not in ("text", "html"):
        raise HttpError(400, "El formato debe ser texto o HTML.")
    body = template(content.get("body", DEFAULT_BODY[language]), "Mensaje", 16000, required=True)
    if format_type == "html":
        validate_html(body)
    file_name = template(content.get("fileName", "{number}.pdf"), "Archivo", 100, required=True)
    if not file_name.lower().endswith(".pdf"):
        raise HttpError(400, "El nombre de archivo debe terminar en .pdf.")
    return {
        "language": language, "format": format_type, "body": body, "fileName": file_name,
        "subject": template(content.get("subject", DEFAULT_SUBJECT[language]), "Asunto", 200, required=True),
        "signature": template(content.get("signature", ""), "Firma", 1000),
    }


def validate_rule(rule: dict, fallback: str, templates: dict | None = None) -> dict:
    if not isinstance(rule, dict):
        raise HttpError(400, "La regla no es válida.")
    priority = rule.get("priority", 100)
    if type(priority) is not int or not 0 <= priority <= 10000:
        raise HttpError(400, "Prioridad de regla no válida.")
    if type(rule.get("enabled", False)) is not bool or type(rule.get("includeCarrier", True)) is not bool:
        raise HttpError(400, "Los controles de activación no son válidos.")
    if "templateId" in rule:
        template_id = _filter(rule, "templateId")
        if templates is None or template_id not in templates:
            raise HttpError(400, "Selecciona una plantilla existente para la regla.")
        content = {"templateId": template_id}
    else:
        content = validate_content(rule, fallback)
    return {
        "name": text(rule.get("name"), "Nombre", 100, required=True),
        "enabled": rule.get("enabled", False), "priority": priority, "countryId": _filter(rule, "countryId"),
        "carrierId": _filter(rule, "carrierId"), "includeCarrier": rule.get("includeCarrier", True),
        **content,
        **{key: recipients(rule.get(key, []), key) for key in ("to", "cc", "bcc")},
    }


def validate_config(body: dict) -> tuple[dict, list]:
    rules = body.get("rules")
    fallback = body.get("fallbackLanguage")
    if type(body.get("paused")) is not bool or fallback not in ("es", "en") or not isinstance(rules, list) or len(rules) > 100:
        raise HttpError(400, "Configuración no válida. Se permiten hasta 100 reglas.")
    raw_templates = body.get("templates", [])
    if not isinstance(raw_templates, list) or len(raw_templates) > 100:
        raise HttpError(400, "Se permiten hasta 100 plantillas.")
    templates = {}
    names = set()
    for item in raw_templates:
        if not isinstance(item, dict):
            raise HttpError(400, "La plantilla no es válida.")
        template_id = _filter(item, "id")
        name = text(item.get("name"), "Nombre de plantilla", 100, required=True)
        if not template_id or template_id in templates or name.casefold() in names:
            raise HttpError(400, "Cada plantilla debe tener un identificador y un nombre únicos.")
        templates[template_id] = {"id": template_id, "name": name, **validate_content(item, fallback)}
        names.add(name.casefold())
    validated = [validate_rule(rule, fallback, templates) for rule in rules]
    if len({rule["name"].casefold() for rule in validated}) != len(validated):
        raise HttpError(400, "Los nombres de regla deben ser únicos.")
    warnings = []
    active = [rule for rule in validated if rule["enabled"]]
    for index, left in enumerate(active):
        for right in active[index + 1:]:
            if all(not left[key] or not right[key] or left[key] == right[key] for key in ("countryId", "carrierId")):
                overlap = f'Las reglas «{left["name"]}» y «{right["name"]}» coinciden en algunos casos.'
                if left["priority"] == right["priority"]:
                    raise HttpError(400, f"{overlap} Asigna prioridades distintas.")
                warnings.append(overlap)
    return {"paused": body["paused"], "fallbackLanguage": fallback, "rules": validated,
            "templates": list(templates.values())}, warnings[:50]


def select_rule(config: dict, proforma: dict, automatic: bool) -> dict | None:
    country, carrier = str(proforma["country_id"]), str(proforma["carrier_id"])
    matches = [rule for rule in config["rules"] if (rule["enabled"] or not automatic)
               and rule["countryId"] in ("", country) and rule["carrierId"] in ("", carrier)]
    matches.sort(key=lambda rule: (not rule["enabled"], rule["priority"]))
    if not matches:
        return None
    if automatic and len(matches) > 1 and matches[0]["priority"] == matches[1]["priority"]:
        raise HttpError(409, "Dos reglas activas coinciden con la misma prioridad.")
    selected = matches[0]
    if "templateId" not in selected:
        return selected
    content = next((item for item in config.get("templates", []) if item["id"] == selected["templateId"]), None)
    if content is None:
        raise HttpError(409, "La regla publicada no tiene una plantilla disponible.")
    return {**content, **selected}


def message(rule: dict, values: dict, to: list, cc: list, bcc: list) -> dict:
    is_html = rule["format"] == "html"
    rendered = render(rule["body"], values, escape=is_html)
    signature = render(rule["signature"], values)
    if signature:
        rendered += ("<p>" + html.escape(signature).replace("\n", "<br>") + "</p>") if is_html else "\n\n" + signature
    return {**dedupe(to, cc, bcc), "subject": render(rule["subject"], values),
            "body": rendered, "format": rule["format"], "fileName": render(rule["fileName"], values),
            "language": rule["language"]}
