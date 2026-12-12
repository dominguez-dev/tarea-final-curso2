"""Cliente A2A: el agente principal encarga una tarea al Agente Bibliografo.

Incluye timeout y fallback (resiliencia): si el especialista no responde, el
agente principal recurre a una recomendacion local degradada usando el mismo
grafo, y lo deja registrado, sin inventar resultados.
"""
from __future__ import annotations
import uuid
from typing import Any

import httpx

from . import config, graphrag


def delegar_recomendacion(consulta: str) -> dict[str, Any]:
    """Devuelve dict con: fuente ('a2a'|'fallback_local'), encargo, respuesta, data."""
    task_id = str(uuid.uuid4())
    encargo = {
        "task_id": task_id,
        "skill": "recomendar_bibliografia",
        "message": {"role": "user", "parts": [{"text": consulta}]},
    }
    url = f"{config.SPECIALIST_URL}/a2a/tasks"
    headers = {"Authorization": f"Bearer {config.A2A_INTERNAL_TOKEN}"}
    try:
        with httpx.Client(timeout=config.A2A_TIMEOUT) as client:
            r = client.post(url, json=encargo, headers=headers)
            r.raise_for_status()
            data = r.json()
        artifact = data.get("artifact", {})
        return {
            "fuente": "a2a",
            "task_id": data.get("task_id", task_id),
            "encargo": encargo,
            "status": data.get("status"),
            "respuesta": artifact.get("text", ""),
            "data": artifact.get("data", {}),
        }
    except Exception as e:  # noqa: BLE001
        # Fallback local: usamos el grafo directamente y avisamos la degradacion.
        local = graphrag.responder(consulta)
        return {
            "fuente": "fallback_local",
            "task_id": task_id,
            "encargo": encargo,
            "error_a2a": f"{type(e).__name__}: {e}",
            "respuesta": local.get("respuesta", ""),
            "data": local,
        }


def delegar_tramite(consulta: str) -> dict[str, Any]:
    """Delega un tramite a un agente ejecutado en n8n mediante A2A (ampliacion).

    Envia el encargo al webhook de n8n y usa el resultado. Incluye timeout y un
    fallback con mensaje claro si n8n no esta configurado o no responde.
    """
    task_id = str(uuid.uuid4())
    encargo = {
        "task_id": task_id,
        "skill": "gestionar_tramite",
        "message": {"role": "user", "parts": [{"text": consulta}]},
    }
    if not config.N8N_A2A_URL:
        return {"fuente": "no_configurado", "task_id": task_id, "encargo": encargo,
                "error": "N8N_A2A_URL no configurada en el despliegue.",
                "respuesta": "El agente de tramites (n8n) no esta configurado en este despliegue.",
                "data": {}}
    headers = {"Authorization": f"Bearer {config.A2A_INTERNAL_TOKEN}"}
    try:
        with httpx.Client(timeout=config.N8N_TIMEOUT) as client:
            r = client.post(config.N8N_A2A_URL, json=encargo, headers=headers)
            r.raise_for_status()
            data = r.json()
        artifact = data.get("artifact", {})
        return {
            "fuente": "n8n",
            "task_id": data.get("task_id", task_id),
            "encargo": encargo,
            "status": data.get("status"),
            "respuesta": artifact.get("text", ""),
            "data": artifact.get("data", {}),
        }
    except Exception as e:  # noqa: BLE001
        return {
            "fuente": "fallback_local",
            "task_id": task_id,
            "encargo": encargo,
            "error_n8n": f"{type(e).__name__}: {e}",
            "respuesta": "No pude contactar al agente de tramites (n8n) en este momento; "
                         "intenta mas tarde.",
            "data": {},
        }
