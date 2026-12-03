"""RAG documental (ampliacion).

Indexa los documentos de normativa en fragmentos y recupera los mas relevantes
con TF-IDF + similitud coseno (implementacion pura en Python, sin dependencias
pesadas ni llamadas externas; reproducible y deterministica).

El flujo de normativa usa estos fragmentos como contexto para fundamentar la
respuesta y devuelve las fuentes.
"""
from __future__ import annotations
import math
import os
import re
from dataclasses import dataclass

from . import config


@dataclass
class Fragmento:
    fuente: str          # nombre de archivo
    seccion: str         # encabezado ## mas cercano
    texto: str
    vector: dict[str, float]


_TOKEN_RE = re.compile(r"[a-záéíóúñü0-9]+", re.IGNORECASE)
_STOP = {"de", "la", "el", "en", "y", "a", "los", "las", "un", "una", "que", "se",
         "por", "para", "con", "del", "al", "su", "es", "o", "lo", "si", "no", "mas",
         "como", "the", "of"}


def _tokens(text: str) -> list[str]:
    return [t.lower() for t in _TOKEN_RE.findall(text) if t.lower() not in _STOP and len(t) > 1]


class RagIndex:
    def __init__(self, directorio: str):
        self.directorio = directorio
        self.fragmentos: list[Fragmento] = []
        self.idf: dict[str, float] = {}
        self._build()

    def _split(self, texto: str) -> list[tuple[str, str]]:
        """Divide por parrafos, arrastrando el encabezado de seccion ## vigente."""
        seccion = "(inicio)"
        out: list[tuple[str, str]] = []
        for bloque in texto.split("\n"):
            linea = bloque.strip()
            if linea.startswith("##"):
                seccion = linea.lstrip("# ").strip()
            elif linea:
                out.append((seccion, linea))
        return out

    def _build(self) -> None:
        docs_tokens: list[list[str]] = []
        raw: list[tuple[str, str, str]] = []  # (fuente, seccion, texto)
        if os.path.isdir(self.directorio):
            for fn in sorted(os.listdir(self.directorio)):
                if not fn.endswith(".md"):
                    continue
                path = os.path.join(self.directorio, fn)
                with open(path, encoding="utf-8") as f:
                    contenido = f.read()
                for seccion, parrafo in self._split(contenido):
                    raw.append((fn, seccion, parrafo))
                    docs_tokens.append(_tokens(parrafo))

        # IDF
        n = len(docs_tokens) or 1
        df: dict[str, int] = {}
        for toks in docs_tokens:
            for t in set(toks):
                df[t] = df.get(t, 0) + 1
        self.idf = {t: math.log((n + 1) / (c + 1)) + 1 for t, c in df.items()}

        # Vectores TF-IDF normalizados
        for (fuente, seccion, texto), toks in zip(raw, docs_tokens):
            tf: dict[str, float] = {}
            for t in toks:
                tf[t] = tf.get(t, 0) + 1
            vec = {t: (c / len(toks)) * self.idf.get(t, 0.0) for t, c in tf.items()}
            norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
            vec = {t: v / norm for t, v in vec.items()}
            self.fragmentos.append(Fragmento(fuente, seccion, texto, vec))

    def _vector_consulta(self, query: str) -> dict[str, float]:
        toks = _tokens(query)
        tf: dict[str, float] = {}
        for t in toks:
            tf[t] = tf.get(t, 0) + 1
        vec = {t: (c / (len(toks) or 1)) * self.idf.get(t, 0.0) for t, c in tf.items()}
        norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
        return {t: v / norm for t, v in vec.items()}

    def buscar(self, query: str, k: int = 3) -> list[tuple[Fragmento, float]]:
        qv = self._vector_consulta(query)
        puntajes: list[tuple[Fragmento, float]] = []
        for frag in self.fragmentos:
            score = sum(qv.get(t, 0.0) * w for t, w in frag.vector.items())
            if score > 0:
                puntajes.append((frag, round(score, 4)))
        puntajes.sort(key=lambda x: x[1], reverse=True)
        return puntajes[:k]


_index: RagIndex | None = None


def get_index() -> RagIndex:
    global _index
    if _index is None:
        _index = RagIndex(config.NORMATIVA_DIR)
    return _index


def recuperar(query: str, k: int = 3) -> dict:
    """Devuelve fragmentos, fuentes y un contexto armado para fundamentar la respuesta."""
    resultados = get_index().buscar(query, k=k)
    fragmentos = [
        {"fuente": f.fuente, "seccion": f.seccion, "texto": f.texto, "score": s}
        for f, s in resultados
    ]
    contexto = "\n".join(
        f"[{i+1}] ({fr['fuente']} > {fr['seccion']}) {fr['texto']}"
        for i, fr in enumerate(fragmentos)
    )
    fuentes = sorted({fr["fuente"] for fr in fragmentos})
    return {"fragmentos": fragmentos, "fuentes": fuentes, "contexto": contexto}
