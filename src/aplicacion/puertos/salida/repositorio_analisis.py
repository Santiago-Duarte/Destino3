"""Puerto de salida: repositorio de análisis de IA."""

from __future__ import annotations

from typing import Protocol

from src.dominio.entidades.analisis_hospedaje import AnalisisHospedaje


class RepositorioAnalisis(Protocol):
    def guardar_lote(self, analisis: list[AnalisisHospedaje]) -> list[int]: ...
    def obtener_por_hospedajes(self, hospedaje_ids: list[int]) -> dict[int, AnalisisHospedaje]: ...
