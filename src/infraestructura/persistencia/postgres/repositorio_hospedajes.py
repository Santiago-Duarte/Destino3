"""Adaptador PostgreSQL del puerto RepositorioHospedajes."""

from __future__ import annotations

from src.dominio.entidades.hospedaje import Hospedaje
from src.infraestructura.persistencia.postgres.mapeadores import (
    hospedaje_a_legacy,
    hospedaje_desde_legacy,
)
from src.repositories.hospedaje_repository import HospedajeRepository


class RepositorioHospedajesPostgres:
    """Implementa el puerto de salida delegando en el repositorio legacy."""

    def __init__(self, repositorio: HospedajeRepository | None = None) -> None:
        self._repositorio = repositorio or HospedajeRepository()

    def guardar_lote(self, hospedajes: list[Hospedaje]) -> list[int]:
        return self._repositorio.guardar_lote(
            [hospedaje_a_legacy(h) for h in hospedajes]
        )

    def obtener_por_destino(self, destino_id: int) -> list[Hospedaje]:
        return [
            hospedaje_desde_legacy(h)
            for h in self._repositorio.obtener_por_destino(destino_id)
        ]
