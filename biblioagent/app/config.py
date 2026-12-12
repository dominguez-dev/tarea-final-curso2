"""Configuracion central leida desde variables de entorno (.env)."""
from __future__ import annotations
import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent


def _path(env_name: str, default: str) -> str:
    val = os.getenv(env_name, default)
    p = Path(val)
    if not p.is_absolute():
        p = BASE_DIR / p
    return str(p)


# --- LLM ---
LLM_MODE = os.getenv("LLM_MODE", "offline").lower()
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
MODEL_PRIMARY = os.getenv("MODEL_PRIMARY", "claude-sonnet-4-5")
MODEL_FALLBACK = os.getenv("MODEL_FALLBACK", "claude-3-5-haiku-latest")
LLM_TIMEOUT = float(os.getenv("LLM_TIMEOUT", "20"))
FORCE_LLM_FAILURE = os.getenv("FORCE_LLM_FAILURE", "0") == "1"

# Si se pidio anthropic pero no hay clave, caemos a offline de forma segura.
if LLM_MODE == "anthropic" and not ANTHROPIC_API_KEY:
    LLM_MODE = "offline"
    _AUTO_OFFLINE = True
else:
    _AUTO_OFFLINE = False

# --- Seguridad ---
def _parse_tokens(raw: str) -> dict[str, str]:
    tokens: dict[str, str] = {}
    for pair in raw.split(","):
        pair = pair.strip()
        if not pair:
            continue
        if ":" in pair:
            tok, role = pair.rsplit(":", 1)
            tokens[tok.strip()] = role.strip()
    return tokens


API_TOKENS = _parse_tokens(
    os.getenv("API_TOKENS", "estudiante-demo-7h2k:student,biblioteca-demo-9x4p:staff")
)

# --- A2A ---
SPECIALIST_URL = os.getenv("SPECIALIST_URL", "http://localhost:8001").rstrip("/")
A2A_INTERNAL_TOKEN = os.getenv("A2A_INTERNAL_TOKEN", "a2a-interno-demo-5m8q")
A2A_TIMEOUT = float(os.getenv("A2A_TIMEOUT", "10"))

# --- Flujo adicional A2A con n8n (ampliacion) ---
# URL del webhook de produccion del workflow de n8n que actua como agente de tramites.
N8N_A2A_URL = os.getenv("N8N_A2A_URL", "").rstrip("/")
N8N_TIMEOUT = float(os.getenv("N8N_TIMEOUT", "15"))

# --- Datos ---
NORMATIVA_DIR = _path("NORMATIVA_DIR", "data/normativa")
GRAFO_PATH = _path("GRAFO_PATH", "data/grafo/academico.json")
CATALOGO_PATH = _path("CATALOGO_PATH", "data/grafo/catalogo.json")
DB_PATH = _path("DB_PATH", "memoria.db")
LOG_PATH = _path("LOG_PATH", "registro.log")

# Acciones privilegiadas: requieren rol staff. Si un rol insuficiente las pide,
# el agente las bloquea SIN ejecutarlas (requisito de seguridad).
PRIVILEGED_ACTIONS = {"condonar_multa", "registrar_nota_oficial"}
