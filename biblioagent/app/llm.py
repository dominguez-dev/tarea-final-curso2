"""Capa de LLM con resiliencia.

El agente usa el LLM como 'politica' para tres decisiones:
  - classify_intent: a que flujo enrutar.
  - react_decide: en el ciclo ReAct, decidir la proxima accion o la respuesta final.
  - compose: redactar una respuesta fundamentada en contexto recuperado.

Resiliencia (requisito de la base): se intenta el modelo PRIMARIO; ante fallo o
timeout se reintenta con el modelo de RESPALDO; si tambien falla, se usa el motor
OFFLINE deterministico. Nunca se inventan resultados: el fallback offline responde
con reglas sobre el contexto recuperado.
"""
from __future__ import annotations
import json
import re
from typing import Any

from . import config


# ------------------------------------------------------------------
# Utilidades comunes
# ------------------------------------------------------------------
INTENTS = ("normativa", "calculo", "recomendacion")


def _extract_json(text: str) -> dict[str, Any]:
    """Extrae el primer objeto JSON de un texto (tolerante a texto alrededor)."""
    start = text.find("{")
    if start == -1:
        raise ValueError("sin JSON")
    depth = 0
    for i in range(start, len(text)):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                return json.loads(text[start : i + 1])
    raise ValueError("JSON incompleto")


# ------------------------------------------------------------------
# Motor OFFLINE deterministico (sin clave; tambien es el ultimo fallback)
# ------------------------------------------------------------------
class OfflineProvider:
    name = "offline"

    def classify_intent(self, query: str) -> str:
        q = query.lower()
        rec = ("recomien", "que leer", "qué leer", "bibliograf", "ruta de estudio",
               "que cursar", "qué cursar", "prerrequisito", "para tomar", "para el curso",
               "que estudiar", "qué estudiar")
        cal = ("cuanto", "cuánto", "nota necesito", "necesito en", "promedio", "ponderado",
               "multa", "vence", "vencimiento", "atraso", "calcula", "cuando devuelvo",
               "cuándo vence", "dias de atraso", "días de atraso")
        if any(k in q for k in rec):
            return "recomendacion"
        if any(k in q for k in cal):
            return "calculo"
        return "normativa"

    def react_decide(self, query: str, tools: list[dict], history: list[dict]) -> dict:
        # Si ya hay una observacion exitosa, cerramos (condicion de parada).
        if history:
            last = history[-1]
            if not last.get("observation", {}).get("error"):
                return {
                    "thought": "Ya obtuve el resultado de la herramienta; puedo responder.",
                    "final": self._render_final(query, history),
                }
            return {
                "thought": "La herramienta devolvio un error; informo con claridad sin inventar.",
                "final": f"No pude completar el calculo: {last['observation']['error']}",
            }
        # Primer paso: elegir herramienta y extraer argumentos del texto.
        return self._pick_tool(query)

    def _pick_tool(self, query: str) -> dict:
        q = query.lower()
        if any(k in q for k in ("multa", "atraso")):
            dias = _first_int(q, default=None)
            coleccion = "reserva" if "reserva" in q else "general"
            if dias is None:
                return {"thought": "Falta el numero de dias de atraso.",
                        "final": "Para calcular la multa necesito cuantos dias de atraso hubo."}
            return {"thought": "Es un calculo de multa de biblioteca.",
                    "action": {"tool": "calcular_multa_biblioteca",
                               "args": {"dias_atraso": dias, "coleccion": coleccion}}}
        if any(k in q for k in ("vence", "vencimiento", "devuelvo", "devolver", "presté", "preste")):
            fecha = _first_date(q)
            tipo = "reserva" if "reserva" in q else ("dvd" if "dvd" in q else "general")
            if not fecha:
                return {"thought": "Falta la fecha de retiro.",
                        "final": "Para calcular el vencimiento necesito la fecha de retiro (AAAA-MM-DD)."}
            return {"thought": "Es un calculo de fecha de vencimiento.",
                    "action": {"tool": "fecha_vencimiento_prestamo",
                               "args": {"fecha_retiro": fecha, "tipo": tipo}}}
        if any(k in q for k in ("promedio", "ponderado")):
            notas, pesos, _ = _parse_notas_pesos(q)
            return {"thought": "Es un calculo de promedio ponderado.",
                    "action": {"tool": "calcular_promedio_ponderado",
                               "args": {"notas": notas, "pesos": pesos}}}
        # Por defecto: nota necesaria para aprobar.
        objetivo = _nota_objetivo(q)
        notas, pesos, peso_final = _parse_notas_pesos(q, objetivo=objetivo)
        return {"thought": "Calculo la nota necesaria en la evaluacion pendiente.",
                "action": {"tool": "calcular_nota_necesaria",
                           "args": {"notas": notas, "pesos": pesos,
                                    "peso_pendiente": peso_final, "objetivo": objetivo}}}

    def _render_final(self, query: str, history: list[dict]) -> str:
        obs = history[-1]["observation"]
        return obs.get("mensaje") or json.dumps(obs, ensure_ascii=False)

    def compose(self, query: str, contexto: str, instruccion: str) -> str:
        # Respuesta fundamentada: devolvemos el contexto recuperado con un encabezado.
        # No inventa: solo organiza lo recuperado.
        return (f"Segun la informacion recuperada:\n{contexto}\n\n"
                f"(Respuesta generada en modo offline a partir del contexto anterior.)")


# ------------------------------------------------------------------
# Proveedor ANTHROPIC (Claude)
# ------------------------------------------------------------------
class AnthropicProvider:
    name = "anthropic"

    def __init__(self, model: str):
        self.model = model
        import anthropic  # import local para no exigirlo en modo offline
        self._client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY,
                                            timeout=config.LLM_TIMEOUT)

    def _complete(self, system: str, user: str, max_tokens: int = 700) -> str:
        if config.FORCE_LLM_FAILURE:
            raise RuntimeError("FORCE_LLM_FAILURE activo: fallo simulado del LLM primario.")
        resp = self._client.messages.create(
            model=self.model,
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": user}],
        )
        return "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")

    def classify_intent(self, query: str) -> str:
        system = ("Eres el enrutador de un asistente academico. Clasifica la solicitud "
                  "del usuario en exactamente una categoria: 'normativa' (preguntas sobre "
                  "reglamentos, calendario o biblioteca), 'calculo' (notas, promedios, "
                  "multas, fechas de vencimiento) o 'recomendacion' (que cursar o leer, "
                  "bibliografia, ruta de estudio). Responde solo con JSON: "
                  '{"intent":"..."}')
        out = self._complete(system, query, max_tokens=50)
        intent = _extract_json(out).get("intent", "normativa").lower().strip()
        return intent if intent in INTENTS else "normativa"

    def react_decide(self, query: str, tools: list[dict], history: list[dict]) -> dict:
        tools_desc = "\n".join(
            f"- {t['name']}({', '.join(t['args'])}): {t['desc']}" for t in tools
        )
        hist = json.dumps(history, ensure_ascii=False) if history else "[]"
        system = (
            "Eres el ejecutor (worker) de un asistente academico que razona con el patron "
            "ReAct. Dispones de herramientas. En cada paso piensa y decide UNA de dos "
            "cosas: llamar una herramienta, o entregar la respuesta final.\n\n"
            f"Herramientas disponibles:\n{tools_desc}\n\n"
            "Responde SIEMPRE en JSON estricto, una de estas dos formas:\n"
            '  {"thought":"...","action":{"tool":"NOMBRE","args":{...}}}\n'
            '  {"thought":"...","final":"texto de respuesta al usuario"}\n'
            "Condicion de parada: cuando ya tengas en el historial el resultado de la "
            "herramienta necesario para responder, entrega 'final'. No inventes numeros: "
            "usa los valores que devolvieron las herramientas."
        )
        user = f"Solicitud: {query}\nHistorial de pasos (tool, args, observation): {hist}"
        out = self._complete(system, user, max_tokens=500)
        return _extract_json(out)

    def compose(self, query: str, contexto: str, instruccion: str) -> str:
        system = (
            "Eres un asistente academico. Responde la pregunta del usuario usando "
            "UNICAMENTE la informacion del contexto. Si el contexto no alcanza, dilo. "
            "No inventes datos. Cita entre parentesis la fuente cuando este indicada. "
            f"{instruccion}"
        )
        user = f"Pregunta: {query}\n\nContexto:\n{contexto}"
        return self._complete(system, user, max_tokens=600)


# ------------------------------------------------------------------
# Envoltura resiliente: primario -> respaldo -> offline
# ------------------------------------------------------------------
class ResilientLLM:
    def __init__(self, logger=None):
        self.logger = logger
        self.offline = OfflineProvider()
        self.providers: list[Any] = []
        if config.LLM_MODE == "anthropic":
            try:
                self.providers.append(AnthropicProvider(config.MODEL_PRIMARY))
                self.providers.append(AnthropicProvider(config.MODEL_FALLBACK))
            except Exception:
                # Sin SDK o sin clave: se usara offline.
                pass
        self.providers.append(self.offline)

    def _run(self, method: str, *args) -> tuple[Any, str, list[str]]:
        intentos: list[str] = []
        last_err = None
        for prov in self.providers:
            try:
                result = getattr(prov, method)(*args)
                return result, prov.name + (f":{getattr(prov,'model','')}" if hasattr(prov, "model") else ""), intentos
            except Exception as e:  # noqa: BLE001
                etiqueta = prov.name + (f":{getattr(prov,'model','')}" if hasattr(prov, "model") else "")
                intentos.append(f"{etiqueta} -> {type(e).__name__}: {e}")
                last_err = e
                continue
        raise RuntimeError(f"Todos los proveedores fallaron: {last_err}")

    def classify_intent(self, query: str):
        return self._run("classify_intent", query)

    def react_decide(self, query: str, tools: list[dict], history: list[dict]):
        return self._run("react_decide", query, tools, history)

    def compose(self, query: str, contexto: str, instruccion: str = ""):
        return self._run("compose", query, contexto, instruccion)


# ------------------------------------------------------------------
# Helpers de extraccion deterministica (modo offline)
# ------------------------------------------------------------------
def _first_int(text: str, default=None):
    m = re.search(r"\b(\d{1,4})\b", text)
    return int(m.group(1)) if m else default


def _first_date(text: str):
    m = re.search(r"(\d{4}-\d{2}-\d{2})", text)
    return m.group(1) if m else None


def _nota_objetivo(text: str):
    m = re.search(r"(?:aprobar|objetivo|lograr|alcanzar)\s*(?:con|de|un)?\s*([1-7](?:[.,]\d)?)", text)
    if m:
        return float(m.group(1).replace(",", "."))
    return 4.0


def _parse_notas_pesos(text: str, objetivo: float | None = None):
    """Extrae notas, pesos y (si corresponde) el peso de la evaluacion pendiente.

    - Quita del texto la mencion del objetivo ('aprobar con 4.0') para no
      confundirlo con una nota.
    - Si hay un peso mas que notas (p.ej. '... en el 40%'), ese peso extra se
      interpreta como el de la evaluacion pendiente.
    Devuelve (notas, pesos_conocidos, peso_pendiente).
    """
    t = text
    if objetivo is not None:
        t = re.sub(r"(?:aprobar|objetivo|lograr|alcanzar)\s*(?:con|de|un)?\s*[1-7](?:[.,]\d)?",
                   " ", t)
    pesos = [float(x) / 100 for x in re.findall(r"(\d{1,3})\s*%", t)]
    # Notas: valores 1-7 que no sean porcentajes.
    sin_pct = re.sub(r"\d{1,3}\s*%", " ", t)
    notas = [float(x.replace(",", ".")) for x in re.findall(r"\b([1-7](?:[.,]\d)?)\b", sin_pct)]

    peso_pendiente = 0.4
    if pesos:
        if len(pesos) == len(notas) + 1:
            peso_pendiente = pesos[-1]
            pesos = pesos[:-1]
        elif len(pesos) == len(notas):
            peso_pendiente = round(max(0.0, 1.0 - sum(pesos)), 4)
        else:
            notas = notas[: len(pesos)]
            peso_pendiente = round(max(0.0, 1.0 - sum(pesos)), 4)
    return notas, pesos, peso_pendiente
