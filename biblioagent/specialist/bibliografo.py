"""Agente especialista 'Bibliografo' (servicio A2A independiente).

Recibe un encargo del agente principal por A2A y responde con una recomendacion
bibliografica sustentada en el recorrido del grafo academico (GraphRAG).

Contrato A2A (inspirado en el protocolo Agent-to-Agent):
  GET  /a2a/card         -> tarjeta del agente (capacidades/skills)
  POST /a2a/tasks        -> ejecuta una tarea y devuelve un 'artifact'
Autenticacion: Bearer con el token interno compartido (A2A_INTERNAL_TOKEN).
"""
from __future__ import annotations
import sys
import time
import uuid
from pathlib import Path

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel

# Permite ejecutar como 'python specialist/bibliografo.py' reutilizando el paquete app.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app import config, graphrag  # noqa: E402
from app.logging_setup import get_logger, log_event  # noqa: E402

logger = get_logger()
app = FastAPI(title="Agente Bibliografo (A2A)", version="1.0.0")


class Part(BaseModel):
    text: str


class Message(BaseModel):
    role: str = "user"
    parts: list[Part]


class TaskRequest(BaseModel):
    task_id: str | None = None
    skill: str = "recomendar_bibliografia"
    message: Message


def _auth(authorization: str | None) -> None:
    token = ""
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()
    if token != config.A2A_INTERNAL_TOKEN:
        raise HTTPException(status_code=401, detail="A2A: token interno invalido.")


@app.get("/a2a/card")
def agent_card():
    return {
        "name": "Agente Bibliografo",
        "description": "Especialista en recomendacion bibliografica y rutas de estudio "
                       "basadas en un grafo academico (GraphRAG).",
        "skills": [
            {"id": "recomendar_bibliografia",
             "description": "Dado un curso o tema, recomienda libros conectando "
                            "prerrequisitos y bibliografia del grafo."}
        ],
        "a2a_version": "0.1-demo",
    }


@app.get("/health")
def health():
    return {"status": "ok", "agente": "bibliografo"}


@app.post("/a2a/tasks")
def run_task(req: TaskRequest, authorization: str | None = Header(default=None)):
    _auth(authorization)
    task_id = req.task_id or str(uuid.uuid4())
    consulta = " ".join(p.text for p in req.message.parts).strip()
    t0 = time.perf_counter()
    try:
        resultado = graphrag.responder(consulta)
        ms = round((time.perf_counter() - t0) * 1000, 1)
        log_event(logger, "a2a_task_completada", task_id=task_id, skill=req.skill,
                  consulta=consulta, tipo=resultado.get("tipo"), latencia_ms=ms,
                  pasos_recorrido=len(resultado.get("recorrido", [])))
        return {
            "task_id": task_id,
            "status": "completed",
            "artifact": {
                "type": "recomendacion_bibliografica",
                "text": resultado.get("respuesta", ""),
                "data": resultado,
            },
        }
    except Exception as e:  # noqa: BLE001
        log_event(logger, "a2a_task_error", task_id=task_id, error=str(e))
        raise HTTPException(status_code=500, detail=f"A2A: fallo del especialista: {e}")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8001)
