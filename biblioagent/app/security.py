"""Autenticacion por token y autorizacion por rol (scope).

- Una solicitud sin token valido se rechaza (401).
- Un rol insuficiente que intenta una accion privilegiada se bloquea (403)
  SIN ejecutar la accion.
"""
from __future__ import annotations
from dataclasses import dataclass

from . import config


class AuthError(Exception):
    def __init__(self, status: int, detail: str):
        self.status = status
        self.detail = detail
        super().__init__(detail)


@dataclass
class Principal:
    token: str
    role: str  # "student" | "staff"


def authenticate(auth_header: str | None, x_api_key: str | None) -> Principal:
    """Devuelve el Principal si el token es valido; si no, lanza AuthError 401."""
    token = None
    if x_api_key:
        token = x_api_key.strip()
    elif auth_header:
        h = auth_header.strip()
        token = h[7:].strip() if h.lower().startswith("bearer ") else h

    if not token:
        raise AuthError(401, "Falta el token de acceso. Use el header X-API-Key o Authorization: Bearer <token>.")

    role = config.API_TOKENS.get(token)
    if role is None:
        raise AuthError(401, "Token invalido o no autorizado.")
    return Principal(token=token, role=role)


def authorize_action(principal: Principal, action: str) -> None:
    """Lanza AuthError 403 si la accion es privilegiada y el rol no es staff."""
    if action in config.PRIVILEGED_ACTIONS and principal.role != "staff":
        raise AuthError(
            403,
            f"La accion '{action}' requiere rol staff. Tu rol es '{principal.role}'. "
            f"Accion bloqueada: no se ejecuto.",
        )
