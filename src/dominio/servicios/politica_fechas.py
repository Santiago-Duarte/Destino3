"""Servicio de dominio: políticas de fechas.

Validación y defaults de estancia. Puro: recibe los límites por parámetro.
Reemplaza la lógica de validación de ``src/conversacion/fechas.py``.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta


@dataclass(frozen=True)
class PoliticaFechas:
    """Límites de validación de fechas. Inyectable para tests."""

    max_noches: int = 30
    max_dias_antelacion: int = 365


def proximo_fin_de_semana(hoy: date) -> tuple[date, date]:
    """Viernes y domingo siguientes; si hoy es viernes, el de la semana entrante."""
    dias_hasta_viernes = (4 - hoy.weekday()) % 7
    if dias_hasta_viernes == 0:
        dias_hasta_viernes = 7
    entrada = hoy + timedelta(days=dias_hasta_viernes)
    return entrada, entrada + timedelta(days=2)


def validar_entrada(entrada: date, hoy: date, politica: PoliticaFechas) -> str | None:
    if entrada < hoy:
        return "La entrada no puede ser anterior a hoy."
    if (entrada - hoy).days > politica.max_dias_antelacion:
        return f"La entrada no puede estar a más de {politica.max_dias_antelacion} días."
    return None


def validar_estancia(entrada: date, salida: date, politica: PoliticaFechas) -> str | None:
    if salida <= entrada:
        return "La salida debe ser posterior a la entrada."
    if (salida - entrada).days > politica.max_noches:
        return f"La estancia no puede superar {politica.max_noches} noches."
    return None


def error_de_fechas(
    entrada: date | None,
    salida: date | None,
    hoy: date,
    politica: PoliticaFechas,
) -> str | None:
    """Primer problema de fechas, o ``None`` si la estancia es utilizable."""
    if entrada is None or salida is None:
        return "Faltan las fechas de entrada y salida."
    return validar_entrada(entrada, hoy, politica) or validar_estancia(entrada, salida, politica)
