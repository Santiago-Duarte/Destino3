"""Puerto de entrada: buscar hospedajes.

Contrato que consume la CLI (o una futura web/API) para ejecutar una búsqueda.
El caso de uso lo implementa; la presentación solo lo invoca.
"""

from __future__ import annotations

from typing import Protocol

from src.aplicacion.dto.resultado_busqueda import ResultadoBusqueda
from src.dominio.entidades.criterios_busqueda import CriteriosBusqueda


class PuertoBuscarHospedajes(Protocol):
    """Punto de entrada para ejecutar una búsqueda completa."""

    def buscar(self, criterios: CriteriosBusqueda) -> ResultadoBusqueda: ...
