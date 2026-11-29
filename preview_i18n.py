"""Request-scoped localization for explicitly authored Paddock API messages."""

from contextvars import ContextVar
import json
import logging
from pathlib import Path
from string import Formatter

LANGUAGES = ("en", "es", "it")
request_language = ContextVar("paddock_language", default="en")
MESSAGES = json.loads(Path(__file__).with_name("preview_messages.json").read_text(encoding="utf-8"))
logger = logging.getLogger(__name__)


def translate(template: str, *, language: str | None = None, **values) -> str:
    language = request_language.get() if language is None else language
    if language not in LANGUAGES:
        raise ValueError("Unsupported Paddock language")
    translated = template
    if language != "en":
        entry = MESSAGES.get(template)
        if entry is None or language not in entry:
            logger.warning("Missing %s Paddock message: %s", language, template)
        else:
            translated = entry[language]
    parts = []
    for literal, name, spec, conversion in Formatter().parse(translated):
        parts.append(literal)
        if name is None:
            continue
        if conversion is not None:
            raise ValueError("Paddock messages do not support conversions")
        value = values[name]
        formatted = format(value, spec)
        if language != "en" and isinstance(value, (int, float)):
            formatted = formatted.replace(".", ",")
        parts.append(formatted)
    return "".join(parts)
