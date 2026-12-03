"""Pruebas de humo en proceso (modo offline, sin servicio ni clave).

Verifican el enrutamiento, el ciclo ReAct, el bloqueo de seguridad y la memoria.
Ejecutar: pytest -q
"""
from __future__ import annotations
import os
import sys
from pathlib import Path

os.environ.setdefault("LLM_MODE", "offline")
os.environ.setdefault("DB_PATH", "test_memoria.db")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.router_agent import Agent          # noqa: E402
from app.security import Principal           # noqa: E402

agent = Agent()
STUDENT = Principal(token="t", role="student")
STAFF = Principal(token="t", role="staff")


def _run(query, principal=STUDENT, sid="test", **kw):
    return agent.procesar(query, principal, sid, "rid", **kw)


def test_enrutamiento_normativa():
    r = _run("Cual es la nota minima para aprobar?")
    assert r["flujo"] == "normativa"
    assert r["fuentes"]


def test_enrutamiento_y_react_calculo():
    r = _run("Calcula la multa por 7 dias de atraso en coleccion general")
    assert r["flujo"] == "calculo"
    assert r["react"]["pasos"]
    assert r["react"]["condicion_parada"]
    assert "1400" in r["respuesta"]  # 7 * 200


def test_recomendacion_a2a_o_fallback():
    r = _run("Recomiendame bibliografia para Machine Learning CS401")
    assert r["flujo"] == "recomendacion"
    assert r["a2a"]["recorrido"]  # hubo recorrido de grafo (A2A o fallback local)


def test_seguridad_bloquea_sin_ejecutar():
    r = _run("Condona mi multa", principal=STUDENT)
    assert r["flujo"] == "bloqueado"
    assert r["seguridad"]["ejecutada"] is False


def test_memoria_persistente():
    _run("Tengo 5.0 peso 50% y 6.0 peso 50%, cual es mi promedio?", sid="mem")
    r = _run("Cual fue mi resultado anterior?", sid="mem")
    assert r["flujo"] == "memoria"
    assert "5.5" in r["respuesta"]
