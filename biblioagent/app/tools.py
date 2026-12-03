"""Herramientas deterministicas que el worker (ciclo ReAct) puede invocar.

Cada herramienta recibe argumentos simples y devuelve un dict con:
  - campos de resultado
  - 'mensaje': texto legible para el usuario
  - 'error': presente solo si algo fallo (el flujo lo maneja con resiliencia)
"""
from __future__ import annotations
from datetime import date, timedelta
from typing import Any

MULTA_POR_DIA = {"general": 200, "reserva": 1000}
TOPE_MULTA = 20000
PLAZO_DIAS = {"general": 14, "reserva": 1, "dvd": 7}


def calcular_multa_biblioteca(dias_atraso: int, coleccion: str = "general") -> dict[str, Any]:
    try:
        dias = int(dias_atraso)
        if dias < 0:
            return {"error": "Los dias de atraso no pueden ser negativos."}
        tarifa = MULTA_POR_DIA.get(coleccion, 200)
        bruto = dias * tarifa
        multa = min(bruto, TOPE_MULTA)
        bloqueado = multa > 5000
        msg = (f"Multa por {dias} dia(s) de atraso en coleccion '{coleccion}': "
               f"{multa} pesos (tarifa {tarifa}/dia; tope {TOPE_MULTA}).")
        if bloqueado:
            msg += " El usuario queda bloqueado para nuevos prestamos (>5000)."
        return {"dias_atraso": dias, "coleccion": coleccion, "tarifa_dia": tarifa,
                "multa": multa, "tope_aplicado": bruto > TOPE_MULTA,
                "bloqueado": bloqueado, "mensaje": msg}
    except Exception as e:  # noqa: BLE001
        return {"error": f"Entrada invalida para calcular_multa_biblioteca: {e}"}


def fecha_vencimiento_prestamo(fecha_retiro: str, tipo: str = "general") -> dict[str, Any]:
    try:
        f = date.fromisoformat(fecha_retiro)
        plazo = PLAZO_DIAS.get(tipo, 14)
        venc = f + timedelta(days=plazo)
        hoy = date.today()
        dias_atraso = max(0, (hoy - venc).days)
        msg = (f"Prestamo tipo '{tipo}' retirado el {fecha_retiro}: vence el {venc.isoformat()} "
               f"(plazo {plazo} dias).")
        if dias_atraso > 0:
            msg += f" A hoy ({hoy.isoformat()}) lleva {dias_atraso} dia(s) de atraso."
        return {"fecha_retiro": fecha_retiro, "tipo": tipo, "plazo_dias": plazo,
                "fecha_vencimiento": venc.isoformat(), "dias_atraso_hoy": dias_atraso,
                "mensaje": msg}
    except Exception as e:  # noqa: BLE001
        return {"error": f"Fecha invalida (use AAAA-MM-DD): {e}"}


def calcular_promedio_ponderado(notas: list[float], pesos: list[float]) -> dict[str, Any]:
    try:
        if not notas or not pesos or len(notas) != len(pesos):
            return {"error": "Se requieren listas 'notas' y 'pesos' del mismo largo y no vacias."}
        total_peso = sum(pesos)
        if total_peso <= 0:
            return {"error": "La suma de pesos debe ser positiva."}
        prom = sum(n * p for n, p in zip(notas, pesos)) / total_peso
        prom = round(prom, 2)
        aprobado = prom >= 4.0
        msg = (f"Promedio ponderado: {prom} "
               f"({'APROBADO' if aprobado else 'REPROBADO'}, minimo 4.0).")
        return {"notas": notas, "pesos": pesos, "promedio": prom,
                "aprobado": aprobado, "mensaje": msg}
    except Exception as e:  # noqa: BLE001
        return {"error": f"Entrada invalida para calcular_promedio_ponderado: {e}"}


def calcular_nota_necesaria(notas: list[float], pesos: list[float],
                            peso_pendiente: float, objetivo: float = 4.0) -> dict[str, Any]:
    """Nota requerida en la evaluacion pendiente para alcanzar 'objetivo'."""
    try:
        if len(notas) != len(pesos):
            return {"error": "notas y pesos deben tener el mismo largo."}
        if peso_pendiente <= 0:
            return {"error": "peso_pendiente debe ser > 0."}
        acumulado = sum(n * p for n, p in zip(notas, pesos))
        requerida = (objetivo - acumulado) / peso_pendiente
        requerida_r = round(requerida, 2)
        if requerida_r > 7.0:
            estado = "No alcanzable: incluso con 7.0 no se llega al objetivo."
        elif requerida_r < 1.0:
            estado = "Ya asegurado: con 1.0 en lo pendiente igual se alcanza el objetivo."
        else:
            estado = f"Necesitas al menos {requerida_r} en la evaluacion pendiente."
        msg = (f"Con las notas actuales (acumulado ponderado {round(acumulado,2)}) y un "
               f"peso pendiente de {peso_pendiente}, para lograr {objetivo}: {estado}")
        return {"acumulado": round(acumulado, 2), "peso_pendiente": peso_pendiente,
                "objetivo": objetivo, "nota_requerida": requerida_r,
                "alcanzable": 1.0 <= requerida_r <= 7.0, "mensaje": msg}
    except Exception as e:  # noqa: BLE001
        return {"error": f"Entrada invalida para calcular_nota_necesaria: {e}"}


# Registro de herramientas para el worker ReAct.
TOOLS = {
    "calcular_multa_biblioteca": {
        "func": calcular_multa_biblioteca,
        "args": ["dias_atraso", "coleccion"],
        "desc": "Calcula la multa por atraso en la devolucion de un ejemplar.",
    },
    "fecha_vencimiento_prestamo": {
        "func": fecha_vencimiento_prestamo,
        "args": ["fecha_retiro", "tipo"],
        "desc": "Calcula la fecha de vencimiento de un prestamo y el atraso a hoy.",
    },
    "calcular_promedio_ponderado": {
        "func": calcular_promedio_ponderado,
        "args": ["notas", "pesos"],
        "desc": "Calcula el promedio ponderado de un conjunto de notas y pesos.",
    },
    "calcular_nota_necesaria": {
        "func": calcular_nota_necesaria,
        "args": ["notas", "pesos", "peso_pendiente", "objetivo"],
        "desc": "Calcula la nota necesaria en una evaluacion pendiente para aprobar.",
    },
}


def tools_schema() -> list[dict]:
    return [{"name": k, "args": v["args"], "desc": v["desc"]} for k, v in TOOLS.items()]


def run_tool(name: str, args: dict) -> dict:
    if name not in TOOLS:
        return {"error": f"Herramienta desconocida: {name}"}
    try:
        return TOOLS[name]["func"](**args)
    except TypeError as e:
        return {"error": f"Argumentos invalidos para {name}: {e}"}
