"""Runner de evaluacion: ejecuta los casos de casos.yaml contra el servicio.

Uso:
  python eval/run_eval.py                 # usa BASE_URL=http://localhost:8000
  BASE_URL=https://mi-app.onrender.com python eval/run_eval.py

Resuelve los tokens por rol desde API_TOKENS (.env). Imprime una tabla y guarda
el detalle en evidencias/eval_resultados.json. Sale con codigo != 0 si algo falla.
"""
from __future__ import annotations
import json
import os
import sys
from pathlib import Path

import httpx
import yaml
from dotenv import load_dotenv

BASE = Path(__file__).resolve().parent.parent
load_dotenv(BASE / ".env")

BASE_URL = os.getenv("BASE_URL", "http://localhost:8000").rstrip("/")


def _tokens_por_rol() -> dict[str, str]:
    raw = os.getenv("API_TOKENS", "estudiante-demo-7h2k:student,biblioteca-demo-9x4p:staff")
    por_rol: dict[str, str] = {}
    for pair in raw.split(","):
        if ":" in pair:
            tok, role = pair.rsplit(":", 1)
            por_rol[role.strip()] = tok.strip()
    return por_rol


TOKENS = _tokens_por_rol()


def _headers(token_kind: str) -> dict:
    if token_kind == "none":
        return {}
    if token_kind == "invalid":
        return {"X-API-Key": "token-que-no-existe"}
    tok = TOKENS.get(token_kind, "")
    return {"X-API-Key": tok}


def _check(caso: dict, status: int, body: dict) -> list[str]:
    esp = caso["espera"]
    fallos: list[str] = []
    if "status" in esp and status != esp["status"]:
        fallos.append(f"status={status} esperado={esp['status']}")
    if "flujo" in esp and body.get("flujo") != esp["flujo"]:
        fallos.append(f"flujo={body.get('flujo')} esperado={esp['flujo']}")
    for frag in esp.get("respuesta_contiene", []):
        if frag.lower() not in json.dumps(body, ensure_ascii=False).lower():
            fallos.append(f"no contiene '{frag}'")
    for campo in esp.get("tiene_campos", []):
        if campo not in body:
            fallos.append(f"falta campo '{campo}'")
    if esp.get("react_tiene_pasos") and not body.get("react", {}).get("pasos"):
        fallos.append("react sin pasos")
    if esp.get("react_parada_definida"):
        if not body.get("react", {}).get("condicion_parada"):
            fallos.append("react sin condicion_parada")
    if "a2a_fuente" in esp and body.get("a2a", {}).get("fuente") != esp["a2a_fuente"]:
        fallos.append(f"a2a.fuente={body.get('a2a',{}).get('fuente')} esperado={esp['a2a_fuente']}")
    if esp.get("a2a_tiene_recorrido") and not body.get("a2a", {}).get("recorrido"):
        fallos.append("a2a sin recorrido")
    if "seguridad_ejecutada" in esp:
        ejec = body.get("seguridad", {}).get("ejecutada")
        if ejec != esp["seguridad_ejecutada"]:
            fallos.append(f"seguridad.ejecutada={ejec} esperado={esp['seguridad_ejecutada']}")
    return fallos


def _enviar(caso: dict) -> tuple[int, dict]:
    headers = _headers(caso.get("token", "student"))
    with httpx.Client(timeout=60) as client:
        if "secuencia" in caso:
            status, body = 0, {}
            for paso in caso["secuencia"]:
                payload = {"query": paso["query"],
                           "session_id": caso.get("session_id")}
                r = client.post(f"{BASE_URL}/consulta", json=payload, headers=headers)
                status, body = r.status_code, (r.json() if r.content else {})
            return status, body
        payload = {"query": caso["query"]}
        if caso.get("session_id"):
            payload["session_id"] = caso["session_id"]
        r = client.post(f"{BASE_URL}/consulta", json=payload, headers=headers)
        return r.status_code, (r.json() if r.content else {})


def main() -> int:
    casos = yaml.safe_load((BASE / "eval" / "casos.yaml").read_text(encoding="utf-8"))
    resultados = []
    ok = 0
    print(f"\nEvaluacion contra {BASE_URL}\n" + "=" * 70)
    for caso in casos["casos"]:
        try:
            status, body = _enviar(caso)
            fallos = _check(caso, status, body)
        except Exception as e:  # noqa: BLE001
            status, body, fallos = 0, {}, [f"excepcion: {e}"]
        paso = not fallos
        ok += paso
        estado = "PASA" if paso else "FALLA"
        print(f"[{estado}] {caso['id']:<32} {caso['nombre']}")
        if fallos:
            for f in fallos:
                print(f"         - {f}")
        resultados.append({"id": caso["id"], "nombre": caso["nombre"],
                           "estado": estado, "status_http": status,
                           "fallos": fallos, "flujo": body.get("flujo")})
    print("=" * 70)
    print(f"Resultado: {ok}/{len(casos['casos'])} casos pasan.\n")

    out_dir = BASE / "evidencias"
    out_dir.mkdir(exist_ok=True)
    (out_dir / "eval_resultados.json").write_text(
        json.dumps({"base_url": BASE_URL, "ok": ok, "total": len(casos["casos"]),
                    "resultados": resultados}, ensure_ascii=False, indent=2),
        encoding="utf-8")
    return 0 if ok == len(casos["casos"]) else 1


if __name__ == "__main__":
    sys.exit(main())
