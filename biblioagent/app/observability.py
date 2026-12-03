"""Observabilidad: metricas por flujo y una cache opcional para comparar
rendimiento antes/despues con las mismas entradas (ampliacion).
"""
from __future__ import annotations
import threading
import time
from collections import defaultdict
from typing import Any

_lock = threading.Lock()

_metrics: dict[str, Any] = {
    "total_requests": 0,
    "por_flujo": defaultdict(int),
    "por_resultado": defaultdict(int),
    "latencia_ms": [],          # ultimas latencias
    "errores": 0,
    "cache_hits": 0,
    "cache_misses": 0,
    "costo_estimado_tokens": 0,
}

# Cache simple memoria->respuesta para el flujo de normativa (RAG), usada en la
# demostracion de rendimiento (ampliacion observabilidad).
_cache: dict[str, Any] = {}
CACHE_ENABLED = True


def record(flujo: str, resultado: str, latencia_ms: float, error: bool = False,
           tokens: int = 0) -> None:
    with _lock:
        _metrics["total_requests"] += 1
        _metrics["por_flujo"][flujo] += 1
        _metrics["por_resultado"][resultado] += 1
        _metrics["latencia_ms"].append(round(latencia_ms, 1))
        _metrics["latencia_ms"] = _metrics["latencia_ms"][-200:]
        _metrics["costo_estimado_tokens"] += tokens
        if error:
            _metrics["errores"] += 1


def cache_get(key: str):
    if not CACHE_ENABLED:
        return None
    with _lock:
        if key in _cache:
            _metrics["cache_hits"] += 1
            return _cache[key]
        _metrics["cache_misses"] += 1
    return None


def cache_put(key: str, value: Any) -> None:
    if not CACHE_ENABLED:
        return
    with _lock:
        _cache[key] = value


def snapshot() -> dict[str, Any]:
    with _lock:
        lat = _metrics["latencia_ms"]
        prom = round(sum(lat) / len(lat), 1) if lat else 0.0
        p95 = round(sorted(lat)[int(len(lat) * 0.95)], 1) if len(lat) >= 20 else (max(lat) if lat else 0.0)
        return {
            "total_requests": _metrics["total_requests"],
            "por_flujo": dict(_metrics["por_flujo"]),
            "por_resultado": dict(_metrics["por_resultado"]),
            "latencia_prom_ms": prom,
            "latencia_p95_ms": p95,
            "errores": _metrics["errores"],
            "cache_hits": _metrics["cache_hits"],
            "cache_misses": _metrics["cache_misses"],
            "costo_estimado_tokens": _metrics["costo_estimado_tokens"],
        }


class Timer:
    def __enter__(self):
        self.t0 = time.perf_counter()
        return self

    def __exit__(self, *a):
        self.ms = (time.perf_counter() - self.t0) * 1000
