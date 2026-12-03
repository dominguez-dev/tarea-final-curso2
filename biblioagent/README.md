# Asistente Académico — Sistema multiagente desplegado

Tarea final · Curso 2. Un sistema multiagente que **enruta** solicitudes, **ejecuta**
trabajo con herramientas (ciclo **ReAct**) y **delega** tareas a otro agente por **A2A**,
protegido con autenticación, resiliente a fallos, desplegable y con registro.

> **Caso:** asistente para estudiantes y personal académico de una universidad.
> Resuelve dudas de normativa, hace cálculos académicos y recomienda rutas de estudio.

---

## 1. Alcance y flujos

El **agente principal** cumple a la vez de *router* (decide el flujo) y de *worker*
(ejecuta el trabajo). Hay tres flujos que ejecutan trabajos distintos:

| Flujo | Qué resuelve | Cómo trabaja | Ejemplo de solicitud |
|-------|--------------|--------------|----------------------|
| **normativa** | Reglamento académico, calendario y biblioteca | **RAG documental** sobre `data/normativa/` | *"¿Cuál es la nota mínima para aprobar?"* |
| **calculo** | Notas, promedios, multas, fechas | **ReAct**: elige herramienta, observa el resultado y decide parar | *"¿Qué nota necesito en el 40% para aprobar?"* |
| **recomendacion** | Qué cursar / qué leer | **Delegación A2A** al *Agente Bibliógrafo*, que recorre un **grafo** (GraphRAG) | *"Recomiéndame bibliografía para Machine Learning CS401"* |

**Límites:** el sistema responde solo sobre el dominio académico cargado (normativa de
ejemplo y grafo de 6 cursos). No ejecuta acciones reales sobre sistemas externos; las
acciones privilegiadas (condonar multa, registrar nota) están simuladas y controladas.

**Resultados esperados por flujo:** cada respuesta incluye `_meta.flujo`, y además
`fuentes` (normativa), `react.pasos` + `react.condicion_parada` (cálculo) o
`a2a.recorrido` + `a2a.libros` (recomendación).

### Arquitectura (resumen)

```
                 ┌───────────────────────────────────────────┐
  Cliente  ─────▶│  Agente principal (FastAPI, :8000)         │
  (token)        │  • Seguridad (token + rol)                 │
                 │  • Router (clasifica intención)            │
                 │  • Worker ReAct + herramientas             │
                 │  • RAG documental · Memoria · Métricas      │
                 └───────┬───────────────┬─────────────┬──────┘
                         │ A2A (HTTP)    │ MCP (stdio) │ fallback LLM
                         ▼               ▼             ▼
            ┌────────────────────┐ ┌───────────────┐ (primario→respaldo→offline)
            │ Agente Bibliógrafo │ │ Servidor MCP  │
            │ (FastAPI, :8001)   │ │ catálogo      │
            │ GraphRAG (grafo)   │ └───────────────┘
            └────────────────────┘
```

Detalle en [`docs/ARQUITECTURA.md`](docs/ARQUITECTURA.md).

---

## 2. Entorno (dependencias e instrucciones)

Requisitos: Python 3.11+ (o Docker).

### Opción A — Docker Compose (recomendada, levanta todo)

```bash
cp .env.example .env         # edite los valores si quiere
docker compose up --build
# principal:    http://localhost:8000
# especialista: http://localhost:8001
```

### Opción B — Local con Python

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env

# Terminal 1 — agente especialista A2A
uvicorn specialist.bibliografo:app --host 0.0.0.0 --port 8001
# Terminal 2 — agente principal
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Sin clave de Anthropic el sistema funciona en **modo offline** (motor determinístico),
que también es el último eslabón de la resiliencia. Con `LLM_MODE=anthropic` y una
`ANTHROPIC_API_KEY`, Claude conduce el enrutamiento y el razonamiento ReAct.

---

## 3. Acceso al servicio

- **URL del despliegue:** se completa en la entrega (ver `docs/GUIA_ENTREGA.md`, sección
  despliegue en Render). En local: `http://localhost:8000`.
- **Autenticación:** header `X-API-Key: <token>` o `Authorization: Bearer <token>`.
- **Endpoint principal:** `POST /consulta` con cuerpo JSON `{"query": "...", "session_id": "..."}`.
- Otros: `GET /health`, `GET /` (info y ejemplos), `GET /metrics`, `GET /memoria/{sid}`, `GET /logs`.

Ejemplo:

```bash
curl -X POST http://localhost:8000/consulta \
  -H "X-API-Key: estudiante-demo-7h2k" -H "Content-Type: application/json" \
  -d '{"query":"¿Qué nota necesito en el 40% si llevo 4.5 (30%) y 3.8 (30%)?","session_id":"s1"}'
```

Las **credenciales de prueba** se comparten por el canal de entrega (no van en el repo).
Valores de demostración por defecto (cámbielos en producción):
`estudiante-demo-7h2k` (rol *student*) y `biblioteca-demo-9x4p` (rol *staff*).

---

## 4. Configuración (variables de entorno)

Definidas en `.env` (ver `.env.example`). Ninguna lleva secretos en el repositorio.

| Variable | Función |
|----------|---------|
| `LLM_MODE` | `anthropic` (Claude) u `offline` (determinístico / fallback). |
| `ANTHROPIC_API_KEY` | Clave de Anthropic (solo modo anthropic). |
| `MODEL_PRIMARY` / `MODEL_FALLBACK` | Modelo primario y de respaldo (resiliencia). |
| `LLM_TIMEOUT` | Timeout por llamada antes del fallback. |
| `API_TOKENS` | Tokens de acceso en formato `token:rol` separados por coma. |
| `A2A_INTERNAL_TOKEN` | Token interno principal↔especialista. |
| `SPECIALIST_URL` | URL del agente especialista. |
| `A2A_TIMEOUT` | Timeout de la delegación A2A. |
| `FORCE_LLM_FAILURE` | `1` fuerza el fallo del LLM primario (para demostrar resiliencia). |
| `NORMATIVA_DIR`, `GRAFO_PATH`, `CATALOGO_PATH`, `DB_PATH`, `LOG_PATH` | Rutas de datos. |

---

## 5. Datos de ejemplo

- `data/normativa/*.md` — reglamento académico, calendario y biblioteca (corpus del RAG).
- `data/grafo/academico.json` — grafo de cursos, prerrequisitos, bibliografía, temas y autores (GraphRAG).
- `data/grafo/catalogo.json` — disponibilidad de ejemplares (herramienta MCP).

Cursos del grafo: CS101, CS201, CS301, CS401 (Machine Learning), MA201, MA301.

---

## 6. Evidencias y pruebas

```bash
# Pruebas de humo en proceso (sin servicio ni clave)
pytest -q

# Suite de evaluación versionada contra el servicio (9 casos: base + ampliaciones)
BASE_URL=http://localhost:8000 python eval/run_eval.py

# Demostración narrada end-to-end (guarda evidencias/evidencias_demo.json)
BASE_URL=http://localhost:8000 python scripts/demo.py

# Evidencias de la base vía curl
BASE_URL=http://localhost:8000 bash scripts/pruebas_base.sh

# Comparación de rendimiento antes/después (caché)
BASE_URL=http://localhost:8000 python scripts/comparar_rendimiento.py
```

Resultados ya capturados en [`docs/EVIDENCIAS.md`](docs/EVIDENCIAS.md) y en la carpeta
`evidencias/`. El mapeo criterio→evidencia→nota está en [`docs/GUIA_ENTREGA.md`](docs/GUIA_ENTREGA.md).

---

## 7. Estructura del repositorio

```
app/            Agente principal: API, router, worker ReAct, seguridad, RAG, memoria, observabilidad
specialist/     Agente especialista Bibliógrafo (servicio A2A)
mcp_server/     Servidor MCP (herramienta consultar_catalogo)
data/           Normativa (RAG), grafo (GraphRAG) y catálogo (MCP)
eval/           Conjunto de casos versionado + runner
scripts/        Pruebas base, demo y comparación de rendimiento
tests/          Pruebas de humo (pytest)
docs/           Arquitectura, guía de entrega y evidencias
Dockerfile, docker-compose.yml, render.yaml   Despliegue
```
