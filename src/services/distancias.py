"""Fachada temporal. Reexporta desde ``src.dominio.servicios.calculo_distancias``.

Mantiene la API legacy de ``estimar_tiempo_minutos(distancia, modo)``
para no romper los tests y consumers existentes.
"""

from src.config import settings
from src.dominio.servicios.calculo_distancias import (
    RADIO_TIERRA_KM,
    distancia_haversine,
)
from src.dominio.servicios.calculo_distancias import (
    aplicar_distancias as _aplicar_distancias,
)
from src.dominio.servicios.calculo_distancias import (
    estimar_tiempo_minutos as _estimar_tiempo_minutos,
)

_VELOCIDADES_POR_MODO = {
    "auto": settings.VELOCIDAD_AUTO_KMH,
    "transit": settings.VELOCIDAD_TRANSIT_KMH,
    "walking": settings.VELOCIDAD_CAMINANDO_KMH,
}


def estimar_tiempo_minutos(distancia_km: float, modo: str = "auto") -> int:
    """Fachada legacy: acepta modo string ('auto', 'transit', 'walking')."""
    velocidad = _VELOCIDADES_POR_MODO.get(modo, settings.VELOCIDAD_AUTO_KMH)
    return _estimar_tiempo_minutos(distancia_km, velocidad)


def aplicar_distancias(hospedajes: list, origen: tuple[float, float]) -> None:
    """Fachada que inyecta las velocidades de settings."""
    _aplicar_distancias(
        hospedajes,
        origen,
        velocidad_auto=settings.VELOCIDAD_AUTO_KMH,
        velocidad_transit=settings.VELOCIDAD_TRANSIT_KMH,
        velocidad_walking=settings.VELOCIDAD_CAMINANDO_KMH,
    )


__all__ = [
    "RADIO_TIERRA_KM",
    "aplicar_distancias",
    "distancia_haversine",
    "estimar_tiempo_minutos",
]
