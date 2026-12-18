"""Servicio de dominio: fechas de la estancia.

Consolida la política de fechas, la validación, el formato y el parsing
determinista de expresiones de fecha que no deben depender del modelo de IA.
Puro: sin I/O ni configuración externa.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from datetime import date, timedelta

_DIAS = ("lun", "mar", "mié", "jue", "vie", "sáb", "dom")

_MESES = {
    "enero": 1,
    "febrero": 2,
    "marzo": 3,
    "abril": 4,
    "mayo": 5,
    "junio": 6,
    "julio": 7,
    "agosto": 8,
    "septiembre": 9,
    "setiembre": 9,
    "octubre": 10,
    "noviembre": 11,
    "diciembre": 12,
}

_RE_FIN_DE_SEMANA = re.compile(r"\b(fin\s+de\s+semana|finde)\b")
_RE_MES = re.compile(
    r"\b(enero|febrero|marzo|abril|mayo|junio|julio|agosto|"
    r"septiembre|setiembre|octubre|noviembre|diciembre)\b"
)
_RE_RANGO_DIAS = re.compile(
    r"\bdel?\s+(\d{1,2})(?:\s+de\s+([a-z]+))?\s+al?\s+"
    r"(\d{1,2})\s+de\s+([a-z]+)\b"
)
_RE_FECHA_EXPLICITA = re.compile(
    r"\b\d{1,2}\s*(?:de\s+[a-z]+|[/.-]\d)|\b(?:del?|al?)\s+\d{1,2}\b"
)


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


def formatear_fecha(fecha: date) -> str:
    return f"{_DIAS[fecha.weekday()]} {fecha:%d/%m}"


def validar_entrada(
    entrada: date,
    hoy: date,
    politica: PoliticaFechas | None = None,
) -> str | None:
    politica = politica or PoliticaFechas()
    if entrada < hoy:
        return "La entrada no puede ser anterior a hoy."
    if (entrada - hoy).days > politica.max_dias_antelacion:
        return "La entrada no puede estar a más de un año."
    return None


def validar_estancia(
    entrada: date,
    salida: date,
    politica: PoliticaFechas | None = None,
) -> str | None:
    politica = politica or PoliticaFechas()
    if salida <= entrada:
        return "La salida debe ser posterior a la entrada."
    if (salida - entrada).days > politica.max_noches:
        return f"La estancia no puede superar {politica.max_noches} noches."
    return None


def error_de_fechas(
    entrada: date | None,
    salida: date | None,
    hoy: date,
    politica: PoliticaFechas | None = None,
) -> str | None:
    """Primer problema de fechas, o ``None`` si la estancia es utilizable."""
    if entrada is None or salida is None:
        return "Faltan las fechas de entrada y salida."
    return validar_entrada(entrada, hoy, politica) or validar_estancia(
        entrada, salida, politica
    )


def _normalizar_frase(texto: str) -> str:
    sin_tildes = "".join(
        caracter
        for caracter in unicodedata.normalize("NFKD", texto.lower())
        if not unicodedata.combining(caracter)
    )
    return " ".join(sin_tildes.split())


def _anio_para(fecha: date, hoy: date) -> date:
    return fecha.replace(year=fecha.year + 1) if fecha < hoy else fecha


def _rango_invertido_determinista(
    texto: str, hoy: date
) -> tuple[date, date] | None:
    """Detecta "del 10 al 8 de enero" y conserva las fechas literales."""
    normalizado = _normalizar_frase(texto)
    for coincidencia in _RE_RANGO_DIAS.finditer(normalizado):
        dia_entrada = int(coincidencia.group(1))
        mes_entrada_texto = coincidencia.group(2)
        dia_salida = int(coincidencia.group(3))
        mes_salida_texto = coincidencia.group(4)
        mes_salida = _MESES.get(mes_salida_texto)
        mes_entrada = _MESES.get(mes_entrada_texto) if mes_entrada_texto else mes_salida
        if (
            mes_entrada is None
            or mes_salida is None
            or mes_entrada != mes_salida
            or dia_entrada <= dia_salida
        ):
            continue
        try:
            entrada = _anio_para(date(hoy.year, mes_entrada, dia_entrada), hoy)
            salida = _anio_para(date(hoy.year, mes_salida, dia_salida), hoy)
        except ValueError:
            continue
        return entrada, salida
    return None


def fechas_deterministas(texto: str, hoy: date) -> tuple[date, date] | None:
    """Fechas que no deben depender de la interpretación del modelo."""
    normalizado = _normalizar_frase(texto)
    if _RE_FIN_DE_SEMANA.search(normalizado):
        tiene_fecha_explicita = bool(_RE_MES.search(normalizado)) or bool(
            _RE_FECHA_EXPLICITA.search(normalizado)
        )
        if not tiene_fecha_explicita:
            return proximo_fin_de_semana(hoy)
    return _rango_invertido_determinista(texto, hoy)
