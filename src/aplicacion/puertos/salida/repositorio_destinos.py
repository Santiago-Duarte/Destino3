"""Puerto de salida: repositorio de destinos."""

from __future__ import annotations

from typing import Protocol

from src.dominio.entidades.destino import Destino


class RepositorioDestinos(Protocol):
    def guardar(self, destino: Destino) -> Destino: ...
    def obtener_por_ciudad_pais(self, ciudad: str, pais: str) -> Destino | None: ...
    def obtener_o_crear(self, destino: Destino) -> Destino: ...
    def actualizar_coordenadas(self, destino_id: int, latitud: float, longitud: float) -> None: ...
    def actualizar_coordenadas_referencia(
        self, destino_id: int, latitud: float, longitud: float, punto_referencia: str
    ) -> None: ...
