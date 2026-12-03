"""GraphRAG (ampliacion).

Carga un grafo academico (cursos, prerrequisitos, bibliografia, temas, autores)
en NetworkX y responde preguntas que requieren CONECTAR datos: por ejemplo, que
bibliografia conviene leer para un curso considerando sus prerrequisitos.

La respuesta se sustenta en el recorrido de relaciones realizado sobre el grafo.
"""
from __future__ import annotations
import json
import re
from typing import Any

import networkx as nx

from . import config

_G: nx.MultiDiGraph | None = None


def get_graph() -> nx.MultiDiGraph:
    global _G
    if _G is None:
        _G = _load(config.GRAFO_PATH)
    return _G


def _load(path: str) -> nx.MultiDiGraph:
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    g = nx.MultiDiGraph()
    for nodo in data["nodos"]:
        g.add_node(nodo["id"], **{k: v for k, v in nodo.items() if k != "id"})
    for ar in data["aristas"]:
        g.add_edge(ar["origen"], ar["destino"], relacion=ar["relacion"])
    return g


def _buscar_curso(texto: str) -> str | None:
    g = get_graph()
    t = texto.lower()
    # 1) por codigo exacto (CS401, MA201...)
    m = re.search(r"\b([a-z]{2}\d{3})\b", t)
    if m:
        cid = m.group(1).upper()
        if cid in g.nodes:
            return cid
    # 2) por nombre contenido
    mejor = None
    for nid, attrs in g.nodes(data=True):
        if attrs.get("tipo") == "curso":
            nombre = attrs.get("nombre", "").lower()
            if nombre and nombre in t:
                return nid
            # coincidencia por palabra clave del nombre
            claves = [w for w in nombre.split() if len(w) > 4]
            if any(w in t for w in claves):
                mejor = nid
    return mejor


def _buscar_tema(texto: str) -> str | None:
    g = get_graph()
    t = texto.lower()
    for nid, attrs in g.nodes(data=True):
        if attrs.get("tipo") == "tema":
            nombre = attrs.get("nombre", "").lower()
            claves = [w for w in nombre.split() if len(w) > 4]
            if nombre in t or any(w in t for w in claves):
                return nid
    return None


def prerrequisitos(curso_id: str) -> list[str]:
    """Prerrequisitos transitivos (recorrido por aristas REQUIERE)."""
    g = get_graph()
    vistos: list[str] = []
    pila = [curso_id]
    while pila:
        actual = pila.pop()
        for _, dst, data in g.out_edges(actual, data=True):
            if data.get("relacion") == "REQUIERE" and dst not in vistos:
                vistos.append(dst)
                pila.append(dst)
    return vistos


def _bibliografia(curso_id: str) -> list[str]:
    g = get_graph()
    return [dst for _, dst, data in g.out_edges(curso_id, data=True)
            if data.get("relacion") == "BIBLIOGRAFIA"]


def _nombre(nid: str) -> str:
    return get_graph().nodes[nid].get("nombre", nid)


def _autor_de(libro_id: str) -> str | None:
    g = get_graph()
    for _, dst, data in g.out_edges(libro_id, data=True):
        if data.get("relacion") == "ESCRITO_POR":
            return _nombre(dst)
    return None


def recomendar_para_curso(curso_id: str) -> dict[str, Any]:
    """Bibliografia del curso + la de sus prerrequisitos, con el recorrido usado."""
    g = get_graph()
    prereqs = prerrequisitos(curso_id)
    recorrido: list[str] = []

    propios = _bibliografia(curso_id)
    for l in propios:
        recorrido.append(f"{curso_id} -BIBLIOGRAFIA-> {l} (ESCRITO_POR {_autor_de(l)})")

    for p in prereqs:
        recorrido.append(f"{curso_id} -REQUIERE-> {p}")
        for l in _bibliografia(p):
            recorrido.append(f"{p} -BIBLIOGRAFIA-> {l} (ESCRITO_POR {_autor_de(l)})")

    libros_ids = list(dict.fromkeys(propios + [l for p in prereqs for l in _bibliografia(p)]))
    libros = [{"id": lid, "titulo": _nombre(lid), "autor": _autor_de(lid),
               "isbn": g.nodes[lid].get("isbn")} for lid in libros_ids]

    return {
        "curso": {"id": curso_id, "nombre": _nombre(curso_id)},
        "prerrequisitos": [{"id": p, "nombre": _nombre(p)} for p in prereqs],
        "libros": libros,
        "recorrido": recorrido,
    }


def recomendar_por_tema(tema_id: str) -> dict[str, Any]:
    g = get_graph()
    recorrido: list[str] = []
    libros_ids = [src for src, _, data in g.in_edges(tema_id, data=True)
                  if data.get("relacion") == "TRATA"]
    for lid in libros_ids:
        recorrido.append(f"{lid} -TRATA-> {tema_id}")
    libros = [{"id": lid, "titulo": _nombre(lid), "autor": _autor_de(lid),
               "isbn": g.nodes[lid].get("isbn")} for lid in libros_ids]
    return {"tema": {"id": tema_id, "nombre": _nombre(tema_id)},
            "libros": libros, "recorrido": recorrido}


def responder(query: str) -> dict[str, Any]:
    """Punto de entrada: interpreta la consulta y arma la recomendacion GraphRAG."""
    curso = _buscar_curso(query)
    if curso:
        data = recomendar_para_curso(curso)
        libros_txt = "; ".join(f"{b['titulo']} ({b['autor']})" for b in data["libros"])
        prereq_txt = ", ".join(p["nombre"] for p in data["prerrequisitos"]) or "ninguno"
        data["respuesta"] = (
            f"Para '{data['curso']['nombre']}' (prerrequisitos: {prereq_txt}), "
            f"se recomienda leer: {libros_txt}. "
            f"La recomendacion conecta el curso con sus prerrequisitos y su bibliografia."
        )
        data["tipo"] = "curso"
        return data

    tema = _buscar_tema(query)
    if tema:
        data = recomendar_por_tema(tema)
        libros_txt = "; ".join(f"{b['titulo']} ({b['autor']})" for b in data["libros"]) or "sin resultados"
        data["respuesta"] = f"Sobre el tema '{data['tema']['nombre']}' se recomienda: {libros_txt}."
        data["tipo"] = "tema"
        return data

    cursos_disp = [a.get("nombre") for _, a in get_graph().nodes(data=True) if a.get("tipo") == "curso"]
    return {"tipo": "sin_match", "respuesta":
            "No identifique un curso o tema en la consulta. Cursos disponibles: "
            + ", ".join(cursos_disp), "recorrido": [], "libros": []}
