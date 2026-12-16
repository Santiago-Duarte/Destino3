"""Puerto de salida: repositorio de hospedajes.

Contrato que el caso de uso consume para persistir y recuperar hospedajes.
La implementación concreta (PostgreSQL) vive en infraestructura.
"""

from __future__ import annotations

from typing import Protocol

from src.dominio.entidades.hospedaje import Hospedaje


class RepositorioHospedajes(Protocol):
    def guardar_lote(self, hospedajes: list[Hospedaje]) -> list[int]: ...
    def obtener_por_destino(self, destino_id: int) -> list[Hospedaje]: ...
