"""Adaptador PostgreSQL del puerto RepositorioDestinos."""

from __future__ import annotations

from src.dominio.entidades.destino import Destino
from src.infraestructura.persistencia.postgres.mapeadores import (
    destino_a_legacy,
    destino_desde_legacy,
)
from src.repositories.destino_repository import DestinoRepository


class RepositorioDestinosPostgres:
    """Implementa el puerto de salida delegando en el repositorio legacy."""

    def __init__(self, repositorio: DestinoRepository | None = None) -> None:
        self._repositorio = repositorio or DestinoRepository()

    def guardar(self, destino: Destino) -> int:
        return self._repositorio.guardar(destino_a_legacy(destino))

    def obtener_por_ciudad_pais(self, ciudad: str, pais: str) -> Destino | None:
        encontrado = self._repositorio.obtener_por_ciudad_pais(ciudad, pais)
        return destino_desde_legacy(encontrado) if encontrado is not None else None

    def obtener_o_crear(self, destino: Destino) -> int:
        return self._repositorio.obtener_o_crear(destino_a_legacy(destino))

    def actualizar_coordenadas(self, destino_id: int, latitud: float, longitud: float) -> None:
        self._repositorio.actualizar_coordenadas(destino_id, latitud, longitud)

    def actualizar_coordenadas_referencia(
        self, destino_id: int, latitud: float, longitud: float, punto_referencia: str
    ) -> None:
        self._repositorio.actualizar_coordenadas_referencia(
            destino_id, latitud, longitud, punto_referencia
        )
