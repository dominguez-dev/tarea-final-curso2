"""Memoria persistente por sesion (SQLite).

Permite retomar el mismo hilo despues de interrumpirlo: cada turno se guarda y
puede recuperarse en una peticion posterior para dar continuidad (ampliacion).
"""
from __future__ import annotations
import json
import sqlite3
import threading
import time
from typing import Any

from . import config

_lock = threading.Lock()


def _conn() -> sqlite3.Connection:
    c = sqlite3.connect(config.DB_PATH)
    c.execute(
        """CREATE TABLE IF NOT EXISTS turnos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT NOT NULL,
            rol TEXT NOT NULL,
            contenido TEXT NOT NULL,
            flujo TEXT,
            ts REAL NOT NULL
        )"""
    )
    return c


def append(session_id: str, rol: str, contenido: str, flujo: str | None = None) -> None:
    with _lock, _conn() as c:
        c.execute(
            "INSERT INTO turnos (session_id, rol, contenido, flujo, ts) VALUES (?,?,?,?,?)",
            (session_id, rol, contenido, flujo, time.time()),
        )


def history(session_id: str, limit: int = 20) -> list[dict[str, Any]]:
    with _lock, _conn() as c:
        rows = c.execute(
            "SELECT rol, contenido, flujo, ts FROM turnos WHERE session_id=? ORDER BY id DESC LIMIT ?",
            (session_id, limit),
        ).fetchall()
    rows.reverse()
    return [{"rol": r[0], "contenido": r[1], "flujo": r[2], "ts": r[3]} for r in rows]


def last_assistant(session_id: str) -> dict[str, Any] | None:
    for turno in reversed(history(session_id, limit=40)):
        if turno["rol"] == "assistant":
            return turno
    return None


def summary(session_id: str) -> str:
    h = history(session_id, limit=40)
    if not h:
        return ""
    partes = [f"{t['rol']}: {t['contenido'][:160]}" for t in h[-6:]]
    return " | ".join(partes)
