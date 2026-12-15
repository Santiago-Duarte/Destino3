"""Puerto de salida: analizador de hospedajes (IA).

Análisis intrínseco del hotel: descripción que no depende de la búsqueda.
Se persiste y se reutiliza.
"""

from __future__ import annotations

from typing import Protocol

from src.dominio.entidades.hospedaje import Hospedaje


class AnalisisHospedajeDTO:  # noqa: N801
    """Salida del analizador: resumen + ids."""

    def __init__(self, hospedaje_id: int, resumen: str, fuertes: str, debiles: str) -> None:
        self.hospedaje_id = hospedaje_id
        self.resumen_ejecutivo = resumen
        self.puntos_fuertes = fuertes
        self.puntos_debiles = debiles


class AnalizadorHospedajes(Protocol):
    def analizar(self, hospedajes: list[Hospedaje]) -> list[AnalisisHospedajeDTO]: ...
