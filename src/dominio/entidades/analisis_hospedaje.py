"""Entidad AnalisisHospedaje.

Análisis intrínseco de un hotel, persistible y reutilizable entre búsquedas.
Reemplaza a ``src/models/analisis.py::Analisis``.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class AnalisisHospedaje:
    """Descripción intrínseca de un hotel; no depende de quién busca."""

    resumen_ejecutivo: str
    puntos_fuertes: str
    puntos_debiles: str
    hospedaje_id: int
    id: int | None = None

    def __post_init__(self) -> None:
        if not self.resumen_ejecutivo.strip():
            raise ValueError("El resumen ejecutivo es obligatorio")
        if not self.puntos_fuertes.strip():
            raise ValueError("Los puntos fuertes son obligatorios")
        if not self.puntos_debiles.strip():
            raise ValueError("Los puntos débiles son obligatorios")
        if not isinstance(self.hospedaje_id, int) or isinstance(self.hospedaje_id, bool):
            raise ValueError(f"hospedaje_id debe ser entero: {self.hospedaje_id!r}")
