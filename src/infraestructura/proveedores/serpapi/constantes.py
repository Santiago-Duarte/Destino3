"""Constantes específicas del proveedor SerpAPI (Google Hotels)."""

from src.dominio.objetos_valor.tipos import TipoAlojamiento, TipoDetallado

# Google Hotels no ofrece la clase de 1 estrella y su escala llega a 5.
ESTRELLAS_MIN_SERPAPI = 2
ESTRELLAS_MAX_SERPAPI = 5

# Códigos del parámetro `rating` de Google Hotels.
RATING_SERPAPI_MINIMO = "3.5"
RATING_SERPAPI_40 = "4.0"
RATING_SERPAPI_45 = "4.5"
RATING_SERPAPI_CODIGO_35 = 7
RATING_SERPAPI_CODIGO_40 = 8
RATING_SERPAPI_CODIGO_45 = 9

# Marcas textuales en las amenidades; el prefiltro server-side es amenities=9.
MARCAS_DESAYUNO_INCLUIDO = (
    "free",
    "gratis",
    "incluido",
    "included",
    "complimentary",
)
MARCAS_DESAYUNO_PAGO = (
    "$",
    "\u20ac",
    "\u00a3",
    "de pago",
    "not included",
    "no incluido",
    "extra",
)

# Mapeo de TipoAlojamiento a property_types de SerpAPI.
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
