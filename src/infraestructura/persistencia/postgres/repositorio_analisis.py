"""Adaptador PostgreSQL del puerto RepositorioAnalisis."""

from __future__ import annotations

from src.dominio.entidades.analisis_hospedaje import AnalisisHospedaje
from src.infraestructura.persistencia.postgres.mapeadores import (
    analisis_a_legacy,
    analisis_desde_legacy,
)
from src.repositories.analisis_ia_repository import AnalisisIARepository


class RepositorioAnalisisPostgres:
    """Implementa el puerto de salida delegando en el repositorio legacy."""

    def __init__(self, repositorio: AnalisisIARepository | None = None) -> None:
        self._repositorio = repositorio or AnalisisIARepository()

    def guardar_lote(self, analisis: list[AnalisisHospedaje]) -> list[int]:
        return self._repositorio.guardar_lote(
            [analisis_a_legacy(a) for a in analisis]
        )

    def obtener_por_hospedajes(
        self, hospedaje_ids: list[int]
    ) -> dict[int, AnalisisHospedaje]:
        guardados = self._repositorio.obtener_por_hospedajes(hospedaje_ids)
        return {
            hospedaje_id: analisis_desde_legacy(analisis)
            for hospedaje_id, analisis in guardados.items()
        }
