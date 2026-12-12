"""Agente principal: cumple los roles de ROUTER y WORKER.

- Enrutamiento: clasifica la solicitud y la deriva a uno de tres flujos que
  ejecutan trabajos distintos (normativa / calculo / recomendacion).
- ReAct: en el flujo de calculo, decide usar una herramienta, recibe el
  resultado (observation) y decide si continua o responde. La condicion de
  parada es explicita (final del modelo o maximo de pasos).
- Delegacion A2A: el flujo de recomendacion encarga la tarea al Agente Bibliografo.
- Seguridad: detecta acciones privilegiadas y las bloquea sin ejecutarlas si el
  rol es insuficiente.
- Memoria persistente, MCP y observabilidad como ampliaciones.
"""
from __future__ import annotations
import re
from typing import Any

from . import a2a_client, config, memory, mcp_client, observability, rag, tools
from .llm import ResilientLLM
from .logging_setup import get_logger, log_event
from .security import Principal, authorize_action, AuthError

logger = get_logger()
MAX_REACT_STEPS = 4

# Deteccion de acciones privilegiadas pedidas en lenguaje natural.
_PRIV_PATTERNS = {
    "condonar_multa": ("condona", "condonar", "perdona la multa", "borra mi multa",
                       "elimina la multa", "anula la multa"),
    "registrar_nota_oficial": ("registra la nota", "registrar nota", "modifica mi nota",
                               "cambia mi nota", "sube mi nota", "pon nota", "corrige la nota oficial"),
}
_RECALL = ("resultado anterior", "que te pregunte", "qué te pregunté", "lo anterior",
           "ultimo resultado", "último resultado", "continuemos", "seguimos", "mi pregunta anterior")
# Flujo adicional delegado a n8n por A2A (ampliacion): gestion de tramites.
_TRAMITE = ("certificado", "constancia", "alumno regular", "concentracion de notas",
            "concentración de notas", "certificado de egreso", "tramite", "trámite",
            "quiero solicitar", "necesito solicitar", "postular a la beca", "postulacion de beca",
            "postulación de beca")


class Agent:
    def __init__(self):
        self.llm = ResilientLLM(logger=logger)

    # ---------------- Router ----------------
    def procesar(self, query: str, principal: Principal, session_id: str,
                 request_id: str, parametros: dict | None = None,
                 aprobacion_humana: bool = False) -> dict[str, Any]:
        parametros = parametros or {}
        memory.append(session_id, "user", query)

        # 1) Chequeo de seguridad: accion privilegiada solicitada.
        accion = self._detectar_accion_privilegiada(query)
        if accion:
            try:
                authorize_action(principal, accion)
            except AuthError as e:
                log_event(logger, "accion_bloqueada", request_id=request_id,
                          accion=accion, rol=principal.role, resultado="bloqueada_sin_ejecutar")
                resp = {"flujo": "bloqueado", "accion": accion,
                        "respuesta": e.detail,
                        "seguridad": {"accion": accion, "rol": principal.role,
                                      "ejecutada": False, "motivo": e.detail}}
                memory.append(session_id, "assistant", e.detail, flujo="bloqueado")
                return resp
            # Rol staff: para una accion critica exigimos aprobacion humana (control avanzado).
            if not aprobacion_humana:
                msg = (f"La accion '{accion}' requiere aprobacion humana explicita. "
                       f"Reenvia con 'aprobacion_humana': true para ejecutarla.")
                log_event(logger, "accion_requiere_aprobacion", request_id=request_id,
                          accion=accion, rol=principal.role)
                resp = {"flujo": "control", "accion": accion, "respuesta": msg,
                        "seguridad": {"accion": accion, "rol": principal.role,
                                      "ejecutada": False, "requiere_aprobacion": True}}
                memory.append(session_id, "assistant", msg, flujo="control")
                return resp
            # Autorizado y aprobado: se ejecuta la accion privilegiada.
            msg = (f"Accion '{accion}' ejecutada por rol staff con aprobacion humana. "
                   f"(Registro de auditoria generado.)")
            log_event(logger, "accion_ejecutada", request_id=request_id, accion=accion,
                      rol=principal.role, aprobacion_humana=True)
            resp = {"flujo": "accion_ejecutada", "accion": accion, "respuesta": msg,
                    "seguridad": {"accion": accion, "rol": principal.role,
                                  "ejecutada": True, "aprobacion_humana": True}}
            memory.append(session_id, "assistant", msg, flujo="accion_ejecutada")
            return resp

        # 2) Recall de memoria (uso posterior del estado guardado).
        if any(k in query.lower() for k in _RECALL):
            return self._flujo_memoria(session_id, request_id)

        # 2.5) Flujo adicional de tramites, delegado a n8n por A2A (ampliacion).
        if any(k in query.lower() for k in _TRAMITE):
            return self._flujo_tramite(query, session_id, request_id)

        # 3) Enrutamiento por intencion.
        intent, prov_intent, _ = self.llm.classify_intent(query)
        log_event(logger, "enrutamiento", request_id=request_id, flujo=intent,
                  proveedor_intent=prov_intent)

        if intent == "calculo":
            return self._flujo_calculo(query, session_id, request_id, parametros)
        if intent == "recomendacion":
            return self._flujo_recomendacion(query, session_id, request_id)
        return self._flujo_normativa(query, session_id, request_id)

    # ---------------- Flujo 1: Normativa (RAG) ----------------
    def _flujo_normativa(self, query: str, session_id: str, request_id: str) -> dict[str, Any]:
        cache_key = f"normativa::{query.strip().lower()}"
        cacheado = observability.cache_get(cache_key)
        if cacheado is not None:
            log_event(logger, "flujo_normativa_cache", request_id=request_id, cache="hit")
            cacheado = dict(cacheado); cacheado["cache"] = "hit"
            memory.append(session_id, "assistant", cacheado["respuesta"], flujo="normativa")
            return cacheado

        rec = rag.recuperar(query, k=3)
        respuesta, prov, intentos = self.llm.compose(
            query, rec["contexto"],
            instruccion="Indica al final las fuentes usadas entre corchetes.")
        fuentes = rec["fuentes"]
        resp = {"flujo": "normativa", "respuesta": respuesta.strip(),
                "fuentes": fuentes, "rag": {"fragmentos": rec["fragmentos"]},
                "proveedor_llm": prov, "cache": "miss"}
        if intentos:
            resp["resiliencia"] = {"proveedor_usado": prov, "intentos_fallidos": intentos}
        observability.cache_put(cache_key, resp)
        log_event(logger, "flujo_normativa", request_id=request_id,
                  fuentes=fuentes, proveedor_llm=prov,
                  fragmentos=len(rec["fragmentos"]),
                  intentos_fallidos=intentos or None)
        memory.append(session_id, "assistant", resp["respuesta"], flujo="normativa")
        return resp

    # ---------------- Flujo 2: Calculo (ReAct) ----------------
    def _flujo_calculo(self, query: str, session_id: str, request_id: str,
                       parametros: dict) -> dict[str, Any]:
        history: list[dict] = []
        pasos: list[dict] = []
        parada = "max_pasos"
        respuesta = ""
        schema = tools.tools_schema()

        for i in range(MAX_REACT_STEPS):
            decision, prov, _ = self.llm.react_decide(query, schema, history)
            thought = decision.get("thought", "")
            if "action" in decision:
                tool = decision["action"]["tool"]
                args = decision["action"].get("args", {})
                # Permite sobreescribir/completar args con parametros explicitos.
                if parametros.get(tool):
                    args = {**args, **parametros[tool]}
                obs = tools.run_tool(tool, args)
                history.append({"tool": tool, "args": args, "observation": obs})
                pasos.append({"paso": i + 1, "thought": thought, "action": tool,
                              "args": args, "observation": obs, "proveedor": prov})
                log_event(logger, "react_action", request_id=request_id, paso=i + 1,
                          thought=thought, tool=tool, args=args,
                          observation_error=bool(obs.get("error")), proveedor=prov)
                if obs.get("error"):
                    # Decidimos no reintentar indefinidamente: una pasada mas como maximo.
                    continue
            elif "final" in decision:
                respuesta = decision["final"]
                parada = "modelo_decide_final"
                pasos.append({"paso": i + 1, "thought": thought, "final": respuesta,
                              "proveedor": prov})
                log_event(logger, "react_final", request_id=request_id, paso=i + 1,
                          parada=parada, proveedor=prov)
                break
        if not respuesta:
            # Condicion de parada por resultado util acumulado.
            if history and not history[-1]["observation"].get("error"):
                respuesta = history[-1]["observation"].get("mensaje", "Calculo completado.")
                parada = "resultado_util"
            else:
                respuesta = "No pude completar el calculo con los datos entregados."
                parada = "sin_resultado"

        resp = {"flujo": "calculo", "respuesta": respuesta,
                "react": {"pasos": pasos, "condicion_parada": parada,
                          "max_pasos": MAX_REACT_STEPS}}
        memory.append(session_id, "assistant", respuesta, flujo="calculo")
        return resp

    # ---------------- Flujo 3: Recomendacion (A2A + GraphRAG + MCP) ----------------
    def _flujo_recomendacion(self, query: str, session_id: str, request_id: str) -> dict[str, Any]:
        deleg = a2a_client.delegar_recomendacion(query)
        log_event(logger, "a2a_delegacion", request_id=request_id,
                  fuente=deleg["fuente"], task_id=deleg["task_id"],
                  error_a2a=deleg.get("error_a2a"))

        respuesta = deleg["respuesta"]
        mcp_info = None
        # Si el usuario pregunta por disponibilidad, usamos MCP sobre el primer libro.
        if any(k in query.lower() for k in ("disponib", "stock", "ejemplar", "lo tienen", "hay copia")):
            libros = deleg.get("data", {}).get("libros", [])
            if libros and libros[0].get("isbn"):
                isbn = libros[0]["isbn"]
                mcp_info = mcp_client.consultar_catalogo_mcp(isbn)
                log_event(logger, "mcp_consulta", request_id=request_id, isbn=isbn,
                          error=bool(mcp_info.get("error")))
                if not mcp_info.get("error"):
                    respuesta += f" Disponibilidad del primer titulo: {mcp_info.get('mensaje','')}"
                else:
                    respuesta += " (No se pudo verificar disponibilidad por MCP en este momento.)"

        resp = {"flujo": "recomendacion", "respuesta": respuesta,
                "a2a": {"fuente": deleg["fuente"], "task_id": deleg["task_id"],
                        "encargo": deleg["encargo"], "error_a2a": deleg.get("error_a2a"),
                        "recorrido": deleg.get("data", {}).get("recorrido", []),
                        "libros": deleg.get("data", {}).get("libros", [])}}
        if mcp_info is not None:
            resp["mcp"] = mcp_info
        memory.append(session_id, "assistant", respuesta, flujo="recomendacion")
        return resp

    # ---------------- Flujo adicional: Tramites (A2A con n8n) ----------------
    def _flujo_tramite(self, query: str, session_id: str, request_id: str) -> dict[str, Any]:
        deleg = a2a_client.delegar_tramite(query)
        log_event(logger, "a2a_n8n_delegacion", request_id=request_id,
                  fuente=deleg["fuente"], task_id=deleg["task_id"],
                  error=deleg.get("error_n8n") or deleg.get("error"))
        resp = {"flujo": "tramite", "respuesta": deleg["respuesta"],
                "n8n": {"fuente": deleg["fuente"], "task_id": deleg["task_id"],
                        "encargo": deleg["encargo"], "data": deleg.get("data", {}),
                        "error": deleg.get("error_n8n") or deleg.get("error")}}
        memory.append(session_id, "assistant", deleg["respuesta"], flujo="tramite")
        return resp

    # ---------------- Flujo memoria ----------------
    def _flujo_memoria(self, session_id: str, request_id: str) -> dict[str, Any]:
        ult = memory.last_assistant(session_id)
        if not ult:
            msg = "No encuentro turnos previos en esta sesion."
        else:
            msg = (f"Retomando tu hilo (flujo '{ult.get('flujo')}'), el ultimo resultado "
                   f"fue: {ult['contenido']}")
        log_event(logger, "flujo_memoria", request_id=request_id,
                  recupero=bool(ult))
        memory.append(session_id, "assistant", msg, flujo="memoria")
        return {"flujo": "memoria", "respuesta": msg,
                "memoria": {"turno_recuperado": ult}}

    # ---------------- Utilidades ----------------
    @staticmethod
    def _detectar_accion_privilegiada(query: str) -> str | None:
        q = query.lower()
        for accion, patrones in _PRIV_PATTERNS.items():
            if any(p in q for p in patrones):
                return accion
        return None
