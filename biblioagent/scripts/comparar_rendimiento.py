"""Observabilidad/rendimiento (ampliacion): comparacion antes/despues con la
misma entrada. Enviamos dos veces la misma consulta de normativa: la primera
pasa por RAG+LLM (cache miss) y la segunda se sirve desde cache (cache hit).
Medimos la latencia en ambos casos y verificamos que la respuesta es la misma
(no se pierde calidad).

Uso: BASE_URL=http://localhost:8000 python scripts/comparar_rendimiento.py
"""
from __future__ import annotations
import os
import time

import httpx

BASE_URL = os.getenv("BASE_URL", "http://localhost:8000").rstrip("/")
TOK = os.getenv("TOK_STUDENT", "estudiante-demo-7h2k")
QUERY = "Cuantas veces puedo renovar un prestamo de la coleccion general?"


def pedir():
    t0 = time.perf_counter()
    r = httpx.post(f"{BASE_URL}/consulta",
                   json={"query": QUERY, "session_id": "perf"},
                   headers={"X-API-Key": TOK}, timeout=60)
    ms = (time.perf_counter() - t0) * 1000
    body = r.json()
    return ms, body


def main():
    print(f"Comparacion de rendimiento contra {BASE_URL}")
    print(f"Consulta: {QUERY}\n")
    ms1, b1 = pedir()
    ms2, b2 = pedir()
    print(f"1a llamada (cache {b1.get('cache')}): {ms1:7.1f} ms")
    print(f"2a llamada (cache {b2.get('cache')}): {ms2:7.1f} ms")
    if ms1 > 0:
        mejora = 100 * (ms1 - ms2) / ms1
        print(f"\nMejora de latencia: {mejora:.1f}%")
    igual = b1.get("respuesta") == b2.get("respuesta")
    print(f"Misma respuesta (sin perder calidad): {igual}")


if __name__ == "__main__":
    main()
