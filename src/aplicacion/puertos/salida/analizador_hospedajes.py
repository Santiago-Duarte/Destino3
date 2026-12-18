"""Puerto de salida: analizador de hospedajes (IA).

Análisis intrínseco del hotel: descripción que no depende de la búsqueda.
Se persiste y se reutiliza.
"""

from __future__ import annotations

from typing import Protocol

from src.dominio.entidades.analisis_hospedaje import AnalisisHospedaje
from src.dominio.entidades.hospedaje import Hospedaje


class AnalizadorHospedajes(Protocol):
    def analizar(self, hospedajes: list[Hospedaje]) -> list[AnalisisHospedaje]: ...
