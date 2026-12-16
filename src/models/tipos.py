"""Fachada temporal. Reexporta desde ``src.dominio.objetos_valor.tipos``.

Mantiene los símbolos legacy que aún no se migran:
``MONEDAS_SIN_DECIMALES``, ``SIMBOLOS_MONEDA``, ``PROPERTY_TYPES_POR_TIPO``,
``tipo_detallado_desde_serpapi``. Estos se mueven a infraestructura en la Fase 3.
"""

from src.dominio.objetos_valor.tipos import (
    MONEDAS_SOPORTADAS,
    BasePresupuesto,
    CumplePresupuesto,
    TipoAlojamiento,
    TipoDetallado,
    moneda_valida,
    tipo_alojamiento_valido,
)

# Símbolos legacy que aún no se migran al dominio.
# ``Moneda`` como alias Literal se mantiene para compatibilidad con consumers
# que lo usan como tipo (``str``).
Moneda = str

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

# Mapeo de TipoAlojamiento a property_types de SerpAPI.
# Se mueve a infraestructura/proveedores/serpapi en la Fase 3.
PROPERTY_TYPES_POR_TIPO: dict[TipoAlojamiento, tuple[int, ...]] = {
    TipoAlojamiento.HOSTAL: (14, 15),
    TipoAlojamiento.HOTEL: (),
    TipoAlojamiento.RESORT: (17,),
    TipoAlojamiento.MOTEL: (16,),
    TipoAlojamiento.APARTAMENTO: (21,),
    TipoAlojamiento.BNB: (19,),
    TipoAlojamiento.CUALQUIERA: (),
}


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


__all__ = [
    "MONEDAS_SIN_DECIMALES",
    "MONEDAS_SOPORTADAS",
    "PROPERTY_TYPES_POR_TIPO",
    "SIMBOLOS_MONEDA",
    "BasePresupuesto",
    "CumplePresupuesto",
    "Moneda",
    "TipoAlojamiento",
    "TipoDetallado",
    "moneda_valida",
    "tipo_alojamiento_valido",
    "tipo_detallado_desde_serpapi",
]
