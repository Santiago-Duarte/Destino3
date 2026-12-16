"""Puerto de salida: puntuador de hospedajes (IA).

Score por búsqueda: calidad y cumplimiento. No se persiste.
"""

from __future__ import annotations

from typing import Protocol

from src.aplicacion.puertos.salida.analizador_hospedajes import AnalisisHospedajeDTO
from src.dominio.entidades.criterios_busqueda import CriteriosBusqueda
from src.dominio.entidades.hospedaje import Hospedaje


class PuntuacionHospedajeDTO:  # noqa: N801
    def __init__(
        self,
        hospedaje_id: int,
        score_calidad: int,
        score_cumplimiento: int,
        requisitos_cumplidos: list[str],
        requisitos_faltantes: list[str],
    ) -> None:
        self.hospedaje_id = hospedaje_id
        self.score_calidad = score_calidad
        self.score_cumplimiento = score_cumplimiento
        self.requisitos_cumplidos = requisitos_cumplidos
        self.requisitos_faltantes = requisitos_faltantes


class PuntuadorHospedajes(Protocol):
    def puntuar(
        self,
        hospedajes: list[Hospedaje],
        analisis: dict[int, AnalisisHospedajeDTO],
        criterios: CriteriosBusqueda,
    ) -> list[PuntuacionHospedajeDTO]: ...
