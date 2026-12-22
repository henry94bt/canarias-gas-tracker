"""Logs estructurados (una línea JSON por evento) sin credenciales."""

from __future__ import annotations

import json
import logging
import os
import re
import sys
from datetime import UTC, datetime

_TOKEN = re.compile(r"\d{6,}:[A-Za-z0-9_-]{20,}")
_SECRETOS = ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID")


def ocultar(texto: str) -> str:
    """Tapa cualquier cosa con forma de token de Telegram y el valor de los secretos."""
    texto = _TOKEN.sub("***", texto)
    for nombre in _SECRETOS:
        valor = os.environ.get(nombre)
        if valor:
            texto = texto.replace(valor, "***")
    return texto


class _FormatoJSON(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        linea = {
            "ts": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="seconds"),
            "nivel": record.levelname,
            "evento": record.getMessage(),
            **getattr(record, "datos", {}),
        }
        if record.exc_info:
            linea["traza"] = self.formatException(record.exc_info)
        return ocultar(json.dumps(linea, ensure_ascii=False, default=str))


_log = logging.getLogger("gastracker")


def preparar() -> None:
    salida = logging.StreamHandler(sys.stderr)
    salida.setFormatter(_FormatoJSON())
    _log.handlers[:] = [salida]
    _log.setLevel(logging.INFO)
    _log.propagate = False


def info(evento: str, **datos) -> None:
    _log.info(evento, extra={"datos": datos})


def aviso(evento: str, **datos) -> None:
    _log.warning(evento, extra={"datos": datos})


def error(evento: str, **datos) -> None:
    _log.error(evento, extra={"datos": datos})
