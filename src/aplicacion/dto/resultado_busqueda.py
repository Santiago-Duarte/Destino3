"""DTO de aplicación: ResultadoBusqueda.

Salida del caso de uso ``BuscarHospedajes``. Sin reglas de negocio:
la selección de "mejores" se hace en dominio/servicios.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from src.aplicacion.dto.candidato import Candidato
from src.dominio.entidades.criterios_busqueda import CriteriosBusqueda
from src.dominio.entidades.hospedaje import Hospedaje


@dataclass
class ResultadoBusqueda:
    especificacion: CriteriosBusqueda
    candidatos: list[Candidato]
    sin_precio: list[Hospedaje] = field(default_factory=list)
    sin_precio_omitidos: int = 0
    descartados_por_filtros: int = 0
    descartes_por_motivo: dict[str, int] = field(default_factory=dict)
    hoteles_encontrados: int = 0
