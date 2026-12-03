"""Servidor MCP (Model Context Protocol) que expone el catalogo de la biblioteca.

Herramienta expuesta:
  consultar_catalogo(isbn) -> disponibilidad de ejemplares para un ISBN.

El agente principal actua como cliente MCP y llama esta herramienta cuando el
flujo lo necesita (ampliacion: Uso de MCP). Transporte: stdio.

Implementado con la API de bajo nivel de `mcp` para maxima compatibilidad.
"""
from __future__ import annotations
import asyncio
import json
import os
from pathlib import Path

import mcp.types as types
from mcp.server import Server
from mcp.server.stdio import stdio_server

BASE = Path(__file__).resolve().parent.parent
CATALOGO_PATH = os.getenv("CATALOGO_PATH", str(BASE / "data" / "grafo" / "catalogo.json"))

server = Server("catalogo-biblioteca")


def _cargar() -> dict:
    with open(CATALOGO_PATH, encoding="utf-8") as f:
        return json.load(f).get("ejemplares", {})


def _consultar(isbn: str) -> dict:
    item = _cargar().get(isbn.strip())
    if not item:
        return {"isbn": isbn, "encontrado": False,
                "mensaje": "ISBN no esta en el catalogo."}
    return {
        "isbn": isbn, "encontrado": True, "titulo": item["titulo"],
        "disponibles": item["disponibles"], "total": item["total"],
        "coleccion": item["coleccion"],
        "mensaje": (f"'{item['titulo']}': {item['disponibles']} de {item['total']} "
                    f"ejemplares disponibles (coleccion {item['coleccion']})."),
    }


@server.list_tools()
async def list_tools() -> list[types.Tool]:
    return [types.Tool(
        name="consultar_catalogo",
        description="Devuelve la disponibilidad de ejemplares para un ISBN dado.",
        inputSchema={
            "type": "object",
            "properties": {"isbn": {"type": "string", "description": "ISBN del libro"}},
            "required": ["isbn"],
        },
    )]


@server.call_tool()
async def call_tool(name: str, arguments: dict) -> list[types.TextContent]:
    if name != "consultar_catalogo":
        return [types.TextContent(type="text",
                text=json.dumps({"error": f"Herramienta desconocida: {name}"}))]
    resultado = _consultar(arguments.get("isbn", ""))
    return [types.TextContent(type="text", text=json.dumps(resultado, ensure_ascii=False))]


async def _main():
    async with stdio_server() as (read, write):
        await server.run(read, write, server.create_initialization_options())


if __name__ == "__main__":
    asyncio.run(_main())
