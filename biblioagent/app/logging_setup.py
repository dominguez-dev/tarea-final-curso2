"""Registro estructurado en JSON (una linea por evento).

Permite al docente comprobar que flujo se ejecuto y como termino.
Cada peticion lleva un request_id y se registran los pasos ReAct.
"""
from __future__ import annotations
import json
import logging
import sys
import time
from typing import Any

from . import config


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(record.created)),
            "nivel": record.levelname,
            "evento": record.getMessage(),
        }
        if hasattr(record, "extra_data") and isinstance(record.extra_data, dict):
            payload.update(record.extra_data)
        return json.dumps(payload, ensure_ascii=False)


def get_logger() -> logging.Logger:
    logger = logging.getLogger("asistente_academico")
    if logger.handlers:
        return logger
    logger.setLevel(logging.INFO)

    fmt = JsonFormatter()
    sh = logging.StreamHandler(sys.stdout)
    sh.setFormatter(fmt)
    logger.addHandler(sh)

    try:
        fh = logging.FileHandler(config.LOG_PATH, encoding="utf-8")
        fh.setFormatter(fmt)
        logger.addHandler(fh)
    except Exception:
        pass
    logger.propagate = False
    return logger


def log_event(logger: logging.Logger, evento: str, **data: Any) -> None:
    logger.info(evento, extra={"extra_data": data})
