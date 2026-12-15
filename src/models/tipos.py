"""Tipos cerrados del dominio: moneda, presupuesto y categorías de alojamiento."""

from enum import StrEnum
from typing import Literal

# Monedas que el dominio acepta hoy. SerpAPI soporta más, pero el intérprete
# solo reconoce este subconjunto conservador para no prometer de más.
Moneda = Literal["USD", "EUR", "COP", "MXN", "BRL", "GBP", "ARS", "CLP", "PEN"]

MONEDAS_SOPORTADAS: tuple[str, ...] = (
    "USD",
    "EUR",
    "COP",
    "MXN",
    "BRL",
    "GBP",
    "ARS",
    "CLP",
    "PEN",
)

# Monedas que se muestran sin decimales; el resto usa dos.
MONEDAS_SIN_DECIMALES: frozenset[str] = frozenset({"COP", "CLP"})

SIMBOLOS_MONEDA: dict[str, str] = {
    "USD": "US$",
    "EUR": "\u20ac",
    "COP": "COP $",
    "MXN": "MXN $",
    "BRL": "R$",
    "GBP": "\u00a3",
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
    """Categoría observada en la respuesta de SerpAPI."""

    HOTEL = "hotel"
    RESORT = "resort"
    HOSTAL = "hostal"
    APARTAMENTO = "apartamento"
    BNB = "bnb"
    MOTEL = "motel"
    AIRBNB = "airbnb"
    OTRO = "otro"


# Mapeo de TipoAlojamiento (lo que pide el usuario) a property_types de SerpAPI
# https://serpapi.com/google-hotels-api#api-params-property-types
PROPERTY_TYPES_POR_TIPO: dict[TipoAlojamiento, tuple[int, ...]] = {
    TipoAlojamiento.HOSTAL: (14, 15),      # Hostels, Inns
    TipoAlojamiento.HOTEL: (),             # Google Hotels ya busca hoteles por defecto
    TipoAlojamiento.RESORT: (17,),         # Resorts
    TipoAlojamiento.MOTEL: (16,),          # Motels
    TipoAlojamiento.APARTAMENTO: (21,),    # Apartment hotels
    TipoAlojamiento.BNB: (19,),            # Bed and breakfasts
    TipoAlojamiento.CUALQUIERA: (),        # Sin filtro
}


def moneda_valida(valor: object) -> str | None:
    """Devuelve el código ISO en mayúsculas o ``None`` si no se reconoce."""
    if not isinstance(valor, str):
        return None
    codigo = valor.strip().upper()
    return codigo if codigo in MONEDAS_SOPORTADAS else None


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


def tipo_detallado_desde_serpapi(texto: str) -> TipoDetallado:
    """Mapea el campo 'type' de SerpAPI a TipoDetallado."""
    if not isinstance(texto, str):
        return TipoDetallado.OTRO
    t = " ".join(texto.strip().lower().replace("_", " ").split())
    if not t or t == "hotel":
        return TipoDetallado.HOTEL
    if "resort" in t:
        return TipoDetallado.RESORT
    if "hostel" in t or "hostal" in t or t == "inn":
        return TipoDetallado.HOSTAL
    if "bed and breakfast" in t or t in ("b&b", "bnb"):
        return TipoDetallado.BNB
    if "motel" in t:
        return TipoDetallado.MOTEL
    if "vacation rental" in t or "airbnb" in t:
        return TipoDetallado.AIRBNB
    if "apartment" in t or "apartamento" in t:
        return TipoDetallado.APARTAMENTO
    return TipoDetallado.OTRO