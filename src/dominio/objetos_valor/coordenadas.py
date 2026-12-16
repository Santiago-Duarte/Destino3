"""Objeto de valor Coordenadas geográficas.

Latitud y longitud validadas. Inmutable. Sin dependencias externas.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Coordenadas:
    """Punto geográfico ``(latitud, longitud)`` validado."""

    latitud: float
    longitud: float

    def __post_init__(self) -> None:
        lat = float(self.latitud)
        lon = float(self.longitud)
        object.__setattr__(self, "latitud", lat)
        object.__setattr__(self, "longitud", lon)
        if not -90.0 <= lat <= 90.0:
            raise ValueError(f"Latitud fuera de rango: {lat}")
        if not -180.0 <= lon <= 180.0:
            raise ValueError(f"Longitud fuera de rango: {lon}")

    def as_tuple(self) -> tuple[float, float]:
        return (self.latitud, self.longitud)
