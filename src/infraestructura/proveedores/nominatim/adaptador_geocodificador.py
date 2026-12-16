"""Adaptador Nominatim del puerto Geocodificador."""

from __future__ import annotations

from src.services.geocodificador import geocodificar, geocodificar_punto


class GeocodificadorNominatim:
    """Implementa el puerto de salida con las funciones de geocodificación."""

    def geocodificar(self, ciudad: str, pais: str = "") -> tuple[float, float] | None:
        return geocodificar(ciudad, pais)

    def geocodificar_punto(
        self, punto: str, ciudad: str, pais: str = ""
    ) -> tuple[float, float] | None:
        return geocodificar_punto(punto, ciudad, pais)
