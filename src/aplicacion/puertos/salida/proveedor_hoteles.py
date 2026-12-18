"""Puerto de salida: proveedor de hoteles.

Contrato para un proveedor externo de hoteles (SerpAPI u otro).
El adaptador concreto vive en infraestructura.
"""

from __future__ import annotations

from typing import Protocol

from src.dominio.entidades.criterios_busqueda import CriteriosBusqueda
from src.dominio.entidades.hospedaje import Hospedaje


class ProveedorHoteles(Protocol):
    def buscar(
        self, criterios: CriteriosBusqueda, destino_id: int
    ) -> list[Hospedaje]: ...
