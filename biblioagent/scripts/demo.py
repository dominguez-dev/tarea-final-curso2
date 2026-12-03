"""Demostracion end-to-end narrada. Recorre cada criterio (base y ampliaciones),
imprime la entrada, la ejecucion observada y el resultado, y guarda el detalle
en evidencias/evidencias_demo.json.

Uso: BASE_URL=http://localhost:8000 python scripts/demo.py
"""
from __future__ import annotations
import json
import os
from pathlib import Path

import httpx

BASE = Path(__file__).resolve().parent.parent
BASE_URL = os.getenv("BASE_URL", "http://localhost:8000").rstrip("/")
STUDENT = os.getenv("TOK_STUDENT", "estudiante-demo-7h2k")
STAFF = os.getenv("TOK_STAFF", "biblioteca-demo-9x4p")

evidencias: list[dict] = []


def paso(titulo: str, query, token=STUDENT, session_id="demo", extra=None):
    print("\n" + "=" * 72)
    print(titulo)
    print("=" * 72)
    headers = {} if token is None else {"X-API-Key": token}
    payload = {"query": query, "session_id": session_id}
    if extra:
        payload.update(extra)
    r = httpx.post(f"{BASE_URL}/consulta", json=payload, headers=headers, timeout=60)
    try:
        body = r.json()
    except Exception:
        body = {"_raw": r.text}
    print(f"ENTRADA : {query!r}  (token={token or 'NINGUNO'})")
    print(f"HTTP    : {r.status_code}")
    print(f"FLUJO   : {body.get('flujo') or body.get('detail')}")
    print(f"RESPUESTA: {body.get('respuesta','')[:300]}")
    evidencias.append({"titulo": titulo, "entrada": query, "token": token,
                       "http": r.status_code, "respuesta": body})
    return body


def main():
    paso("BASE 1a - ENRUTAMIENTO recorrido A -> NORMATIVA (RAG documental)",
         "Cual es la nota minima para aprobar una asignatura y que asistencia se exige?")
    b = paso("BASE 1b - ENRUTAMIENTO recorrido B -> CALCULO (otro trabajo) + ReAct",
             "Tengo 4.5 peso 30% y 3.8 peso 30%; que nota necesito en el 40% para aprobar con 4.0?")
    if b.get("react"):
        print("  -- Traza ReAct --")
        for p in b["react"]["pasos"]:
            if "action" in p:
                print(f"     Thought: {p['thought']}")
                print(f"     Action : {p['action']}({p['args']})")
                print(f"     Observation: {p['observation'].get('mensaje', p['observation'])}")
            else:
                print(f"     Thought: {p['thought']}")
                print(f"     Final  : {p.get('final','')[:120]}")
        print(f"     CONDICION DE PARADA: {b['react']['condicion_parada']}")

    b = paso("BASE 2 - DELEGACION A2A -> Agente Bibliografo (GraphRAG)",
             "Recomiendame bibliografia para el curso de Machine Learning CS401")
    if b.get("a2a"):
        print("  -- Delegacion A2A --")
        print(f"     Encargo (task_id): {b['a2a']['task_id']}")
        print(f"     Fuente: {b['a2a']['fuente']}")
        print("     Recorrido del grafo:")
        for r in b["a2a"]["recorrido"][:8]:
            print(f"       {r}")

    paso("AMPL - USO DE MCP -> consultar_catalogo via protocolo MCP",
         "Recomiendame bibliografia para CS401 y dime la disponibilidad del primer libro")

    paso("BASE 3a - SEGURIDAD: sin token valido -> rechazo 401", "Cual es la multa por atraso?",
         token=None)
    paso("BASE 3b - SEGURIDAD: accion no autorizada bloqueada sin ejecutar (student)",
         "Por favor condona mi multa de 8000 pesos")
    paso("AMPL - CONTROL: accion privilegiada staff requiere aprobacion humana",
         "Condona la multa del estudiante 1234", token=STAFF)
    paso("AMPL - CONTROL: con aprobacion humana explicita (staff)",
         "Condona la multa del estudiante 1234", token=STAFF,
         extra={"aprobacion_humana": True})

    paso("AMPL - MEMORIA 1/2: calculo que queda guardado",
         "Tengo 5.0 peso 50% y 6.0 peso 50%, cual es mi promedio ponderado?",
         session_id="demo-memoria")
    paso("AMPL - MEMORIA 2/2: se retoma el hilo tras interrumpir",
         "Cual fue mi resultado anterior?", session_id="demo-memoria")

    out = BASE / "evidencias"
    out.mkdir(exist_ok=True)
    (out / "evidencias_demo.json").write_text(
        json.dumps(evidencias, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nGuardado: {out/'evidencias_demo.json'}")


if __name__ == "__main__":
    main()
