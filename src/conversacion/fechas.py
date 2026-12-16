"""Reglas de fechas: valores por defecto, validación y formato.

El lenguaje natural (incluidas fechas relativas) lo interpreta la IA; aquí
solo quedan las invariantes de negocio y la presentación.
"""

from datetime import date, timedelta

from src.config import settings
from src.models.busqueda import EspecificacionBusqueda

_DIAS = ("lun", "mar", "mié", "jue", "vie", "sáb", "dom")


def proximo_fin_de_semana(hoy: date) -> tuple[date, date]:
    """Viernes y domingo siguientes; si hoy es viernes, el de la semana entrante."""
    dias_hasta_viernes = (4 - hoy.weekday()) % 7
    if dias_hasta_viernes == 0:
        dias_hasta_viernes = 7
    entrada = hoy + timedelta(days=dias_hasta_viernes)
    return entrada, entrada + timedelta(days=2)


def formatear_fecha(fecha: date) -> str:
    return f"{_DIAS[fecha.weekday()]} {fecha:%d/%m}"


def validar_entrada(entrada: date, hoy: date) -> str | None:
    if entrada < hoy:
        return "La entrada no puede ser anterior a hoy."
    if (entrada - hoy).days > settings.MAX_DIAS_ANTELACION:
        return "La entrada no puede estar a más de un año."
    return None


def validar_estancia(entrada: date, salida: date) -> str | None:
    if salida <= entrada:
        return "La salida debe ser posterior a la entrada."
    if (salida - entrada).days > settings.MAX_NOCHES:
        return f"La estancia no puede superar {settings.MAX_NOCHES} noches."
    return None


def error_de_fechas(espec: EspecificacionBusqueda, hoy: date) -> str | None:
    """Primer problema de fechas, o ``None`` si la estancia es utilizable."""
    if espec.fecha_entrada is None or espec.fecha_salida is None:
        return "Faltan las fechas de entrada y salida."
    return (
        validar_entrada(espec.fecha_entrada, hoy)
        or validar_estancia(espec.fecha_entrada, espec.fecha_salida)
    )
