"""Cliente MCP: el agente llama la herramienta consultar_catalogo del servidor MCP.

Lanza el servidor por stdio, invoca la herramienta y devuelve el resultado.
Si el SDK de MCP o el servidor no estan disponibles, degrada con un mensaje claro
(resiliencia), sin inventar disponibilidad.
"""
from __future__ import annotations
import asyncio
import json
import os
import sys
from pathlib import Path
from typing import Any

BASE = Path(__file__).resolve().parent.parent
SERVER = str(BASE / "mcp_server" / "catalogo_server.py")


async def _call_async(isbn: str) -> dict[str, Any]:
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    params = StdioServerParameters(
        command=sys.executable,
        args=[SERVER],
        env={**os.environ},
    )
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            result = await session.call_tool("consultar_catalogo", {"isbn": isbn})
            # Extrae el texto del primer bloque de contenido.
            for bloque in result.content:
                if getattr(bloque, "type", "") == "text":
                    return json.loads(bloque.text)
    return {"error": "El servidor MCP no devolvio contenido."}


def consultar_catalogo_mcp(isbn: str) -> dict[str, Any]:
    """Wrapper sincrono. Devuelve dict con la disponibilidad o un error controlado."""
    try:
        return asyncio.run(_call_async(isbn))
    except Exception as e:  # noqa: BLE001
        return {"error": f"No se pudo usar MCP: {type(e).__name__}: {e}",
                "isbn": isbn, "via": "mcp"}
