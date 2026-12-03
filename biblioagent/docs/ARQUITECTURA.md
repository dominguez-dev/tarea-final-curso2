# Arquitectura

## Componentes

1. **Agente principal** (`app/`, FastAPI, puerto 8000). Es *router* y *worker*.
   - `security.py`: autenticación por token y autorización por rol.
   - `router_agent.py`: clasifica la intención (router) y ejecuta el flujo (worker).
   - `llm.py`: capa de LLM con resiliencia (Anthropic primario → respaldo → offline).
   - `tools.py`: herramientas deterministas del ciclo ReAct.
   - `rag.py`: RAG documental (TF-IDF + coseno, puro Python).
   - `memory.py`: memoria persistente por sesión (SQLite).
   - `observability.py`: métricas y caché para comparación de rendimiento.
   - `a2a_client.py`: cliente de delegación A2A con timeout y fallback.
   - `mcp_client.py`: cliente MCP (stdio) hacia el servidor de catálogo.
   - `logging_setup.py`: registro estructurado JSON.
   - `main.py`: endpoints HTTP.

2. **Agente especialista "Bibliógrafo"** (`specialist/bibliografo.py`, FastAPI, puerto 8001).
   Expone un contrato A2A (`/a2a/card`, `/a2a/tasks`) y responde recomendaciones
   bibliográficas recorriendo el grafo (`app/graphrag.py`).

3. **Servidor MCP** (`mcp_server/catalogo_server.py`). Expone la herramienta
   `consultar_catalogo(isbn)` por el protocolo MCP (transporte stdio). El agente
   principal lo invoca como cliente cuando el flujo necesita disponibilidad.

## Flujo de una solicitud

```
POST /consulta (con token)
  └─ authenticate() ───────────────── 401 si token inválido
  └─ ¿acción privilegiada? ────────── authorize_action() → 403 bloqueado sin ejecutar
  └─ classify_intent() [router]
       ├─ normativa    → rag.recuperar() → llm.compose() → fuentes
       ├─ calculo      → ciclo ReAct: react_decide() ↔ run_tool() → parada explícita
       └─ recomendacion→ a2a_client.delegar() → especialista → graphrag.responder()
                         (+ mcp_client si se pide disponibilidad)
  └─ memory.append() + observability.record() + log estructurado
```

## Patrón ReAct

El worker ejecuta un bucle: la política (LLM o motor offline) decide en cada paso
**pensar y actuar** (`thought` + `action`) o **responder** (`final`). Tras recibir la
`observation` de la herramienta, decide si continúa o se detiene. La **condición de
parada** es explícita: `modelo_decide_final` (la política entrega `final`),
`resultado_util` (hay observación válida acumulada) o `max_pasos` (tope de 4 pasos,
evita bucles infinitos).

## Resiliencia

- **LLM:** `ResilientLLM` intenta modelo primario → modelo de respaldo → motor offline.
  Cada intento fallido queda registrado; nunca se inventan resultados.
- **A2A:** si el especialista no responde dentro del timeout, el agente principal recurre
  a una recomendación local degradada con el mismo grafo y lo informa.
- **MCP:** si el servidor MCP no está disponible, el flujo lo indica sin inventar stock.
- **Herramientas:** los errores se devuelven como `observation.error` y el worker
  responde con claridad en vez de reintentar indefinidamente.

## Protocolo A2A (demostrativo)

Inspirado en el patrón Agent-to-Agent:

```
GET  /a2a/card    → { name, description, skills[], a2a_version }
POST /a2a/tasks   → { task_id, skill, message:{role, parts:[{text}]} }
                 ← { task_id, status:"completed", artifact:{type, text, data} }
```

Autenticación por Bearer con token interno compartido.
