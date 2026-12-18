"""Tipos cerrados del dominio.

Enums y funciones de validación puras. Sin dependencias externas.
Se completa en la Fase 1 migrando ``src/models/tipos.py``.
"""

from __future__ import annotations

from enum import StrEnum

# Subconjunto conservador de monedas soportadas. SerpAPI soporta más,
# pero el intérprete solo reconoce este subconjunto para no prometer de más.
MONEDAS_SOPORTADAS: frozenset[str] = frozenset(
    {"USD", "EUR", "COP", "MXN", "BRL", "GBP", "ARS", "CLP", "PEN"}
)

# Monedas que no usan decimales en su representación habitual (ej. COP, CLP).
MONEDAS_SIN_DECIMALES: frozenset[str] = frozenset({"COP", "CLP"})

# Símbolo visual para cada moneda (usado en formateo de consola).
SIMBOLOS_MONEDA: dict[str, str] = {
    "USD": "US$",
    "EUR": "€",
    "COP": "COP $",
    "MXN": "MX$",
    "BRL": "R$",
    "GBP": "£",
    "ARS": "ARS $",
    "CLP": "CLP $",
    "PEN": "S/",
}


class BasePresupuesto(StrEnum):
    """Sobre qué se aplica el monto que dijo la persona."""

    NOCHE = "noche"
    TOTAL = "total"
    NO_ESPECIFICADO = "no_especificado"


class CumplePresupuesto(StrEnum):
    """Resultado de comparar un precio con el presupuesto."""

    CUMPLE = "cumple"
    NO_CUMPLE = "no_cumple"
    DESCONOCIDO = "desconocido"


class TipoAlojamiento(StrEnum):
    """Categoría hotelera que la persona puede pedir explícitamente."""

    HOTEL = "hotel"
    RESORT = "resort"
    HOSTAL = "hostal"
    APARTAMENTO = "apartamento"
    BNB = "bnb"
    MOTEL = "motel"
    CUALQUIERA = "cualquiera"


class TipoDetallado(StrEnum):
    """Categoría observada en la respuesta de un proveedor de hoteles."""

    HOTEL = "hotel"
    RESORT = "resort"
    HOSTAL = "hostal"
    APARTAMENTO = "apartamento"
    BNB = "bnb"
    MOTEL = "motel"
    AIRBNB = "airbnb"
    OTRO = "otro"


def tipo_alojamiento_valido(valor: object) -> TipoAlojamiento | None:
    """Devuelve el tipo canónico o ``None`` si no es un valor del enum.

    No interpreta sinónimos: la IA ya devuelve el valor canónico.
    """
    if isinstance(valor, TipoAlojamiento):
        return valor
    if not isinstance(valor, str):
        return None
    try:
        return TipoAlojamiento(valor.strip().lower())
    except ValueError:
        return None


def moneda_valida(valor: object) -> str | None:
    """Devuelve el código ISO en mayúsculas o ``None`` si no se reconoce."""
    if not isinstance(valor, str):
        return None
    codigo = valor.strip().upper()
    return codigo if codigo in MONEDAS_SOPORTADAS else None
