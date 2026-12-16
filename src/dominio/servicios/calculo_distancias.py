"""Servicio de dominio: cálculo de distancias y tiempos.

Haversine + estimación por velocidad media urbana. Puro: sin I/O ni settings.
Reemplaza a ``src/services/distancias.py``.
"""

from __future__ import annotations

from math import atan2, cos, radians, sin, sqrt

RADIO_TIERRA_KM = 6371.0


def distancia_haversine(
    origen: tuple[float, float],
    destino: tuple[float, float],
) -> float:
    """Distancia en línea recta, en kilómetros, entre dos puntos (lat, lon)."""
    lat1, lon1 = (radians(v) for v in origen)
    lat2, lon2 = (radians(v) for v in destino)

    delta_lat = lat2 - lat1
    delta_lon = lon2 - lon1
    a = sin(delta_lat / 2) ** 2 + cos(lat1) * cos(lat2) * sin(delta_lon / 2) ** 2
    return RADIO_TIERRA_KM * 2 * atan2(sqrt(a), sqrt(1 - a))


def estimar_tiempo_minutos(
    distancia_km: float,
    velocidad_kmh: float,
) -> int:
    """Minutos estimados para recorrer ``distancia_km`` a ``velocidad_kmh``."""
    if distancia_km <= 0 or velocidad_kmh <= 0:
        return 0
    return max(1, round(distancia_km / velocidad_kmh * 60))


def aplicar_distancias(
    hospedajes: list,
    origen: tuple[float, float],
    *,
    velocidad_auto: float = 30.0,
    velocidad_transit: float = 20.0,
    velocidad_walking: float = 5.0,
) -> None:
    """Completa ``distancia_km`` y los tiempos de cada hospedaje con coordenadas.

    Muta los objetos para no romper las referencias del orquestador.
    Los hospedajes sin coordenadas se dejan intactos.
    """
    for hospedaje in hospedajes:
        coordenadas = hospedaje.coordenadas()
        if coordenadas is None:
            continue
        # Aceptar tanto Coordenadas (dominio) como tuple (legacy).
        if hasattr(coordenadas, "as_tuple"):
            destino = coordenadas.as_tuple()
        else:
            destino = coordenadas
        distancia = distancia_haversine(origen, destino)
        hospedaje.distancia_km = round(distancia, 2)
        hospedaje.tiempo_auto_min = estimar_tiempo_minutos(distancia, velocidad_auto)
        hospedaje.tiempo_transit_min = estimar_tiempo_minutos(distancia, velocidad_transit)
        hospedaje.tiempo_walking_min = estimar_tiempo_minutos(distancia, velocidad_walking)
