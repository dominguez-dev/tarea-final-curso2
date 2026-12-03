"""Servicio HTTP del agente principal (FastAPI).

Endpoints:
  GET  /health            -> estado del servicio (publico)
  GET  /                  -> informacion y flujos (publico)
  POST /consulta          -> entrada principal del agente (protegido con token)
  GET  /metrics           -> metricas de observabilidad (protegido)
  GET  /memoria/{sid}     -> historial de una sesion (protegido)
  GET  /logs              -> ultimas lineas del registro (protegido)
"""
from __future__ import annotations
import time
import uuid
from pathlib import Path

from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from . import config, observability
from .logging_setup import get_logger, log_event
from .router_agent import Agent
from .security import authenticate, AuthError

logger = get_logger()
agent = Agent()
app = FastAPI(title="Asistente Academico (agente principal)", version="1.0.0")


class ConsultaIn(BaseModel):
    query: str
    session_id: str | None = None
    parametros: dict | None = None
    aprobacion_humana: bool = False


def _principal(authorization, x_api_key):
    try:
        return authenticate(authorization, x_api_key)
    except AuthError as e:
        raise HTTPException(status_code=e.status, detail=e.detail)


@app.get("/health")
def health():
    return {"status": "ok", "servicio": "asistente-academico",
            "llm_mode": config.LLM_MODE, "version": app.version}


@app.get("/")
def info():
    return {
        "servicio": "Asistente Academico - sistema multiagente",
        "flujos": {
            "normativa": "Preguntas sobre reglamento academico, calendario y biblioteca (RAG).",
            "calculo": "Notas, promedios, multas y fechas (worker ReAct con herramientas).",
            "recomendacion": "Que cursar/leer; se delega al Agente Bibliografo por A2A (GraphRAG).",
        },
        "autenticacion": "Header 'X-API-Key: <token>' o 'Authorization: Bearer <token>'.",
        "ejemplos": [
            {"query": "Cual es la nota minima para aprobar una asignatura?"},
            {"query": "Tengo 4.5 (30%) y 3.8 (30%); que nota necesito en el 40% para aprobar?"},
            {"query": "Recomiendame bibliografia para el curso de Machine Learning CS401 y dime disponibilidad"},
        ],
    }


@app.post("/consulta")
def consulta(body: ConsultaIn,
             authorization: str | None = Header(default=None),
             x_api_key: str | None = Header(default=None)):
    principal = _principal(authorization, x_api_key)
    request_id = str(uuid.uuid4())[:8]
    session_id = body.session_id or f"anon-{principal.role}"
    log_event(logger, "consulta_recibida", request_id=request_id, rol=principal.role,
              session_id=session_id, query=body.query)

    with observability.Timer() as t:
        error = False
        try:
            resultado = agent.procesar(
                body.query, principal, session_id, request_id,
                parametros=body.parametros, aprobacion_humana=body.aprobacion_humana)
        except Exception as e:  # noqa: BLE001
            error = True
            log_event(logger, "consulta_error", request_id=request_id, error=str(e))
            raise HTTPException(status_code=500, detail=f"Error interno: {e}")
    flujo = resultado.get("flujo", "desconocido")
    observability.record(flujo, resultado.get("respuesta", "")[:20] or "ok",
                         t.ms, error=error)
    log_event(logger, "consulta_terminada", request_id=request_id, flujo=flujo,
              latencia_ms=round(t.ms, 1))
    resultado["_meta"] = {"request_id": request_id, "flujo": flujo,
                          "latencia_ms": round(t.ms, 1), "rol": principal.role,
                          "session_id": session_id}
    return JSONResponse(resultado)


@app.get("/metrics")
def metrics(authorization: str | None = Header(default=None),
            x_api_key: str | None = Header(default=None)):
    _principal(authorization, x_api_key)
    return observability.snapshot()


@app.get("/memoria/{sid}")
def memoria(sid: str, authorization: str | None = Header(default=None),
            x_api_key: str | None = Header(default=None)):
    from . import memory
    _principal(authorization, x_api_key)
    return {"session_id": sid, "turnos": memory.history(sid, limit=40)}


@app.get("/logs")
def logs(n: int = 40, authorization: str | None = Header(default=None),
         x_api_key: str | None = Header(default=None)):
    _principal(authorization, x_api_key)
    p = Path(config.LOG_PATH)
    if not p.exists():
        return {"lineas": []}
    lineas = p.read_text(encoding="utf-8").splitlines()[-n:]
    return {"lineas": lineas}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
