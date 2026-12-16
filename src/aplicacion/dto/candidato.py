"""DTO de aplicación: Candidato.

Hospedaje + análisis + puntuación para una búsqueda concreta.
Sin reglas de negocio: solo datos.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from src.aplicacion.puertos.salida.analizador_hospedajes import AnalisisHospedajeDTO
from src.aplicacion.puertos.salida.puntuador_hospedajes import PuntuacionHospedajeDTO
from src.dominio.entidades.hospedaje import Hospedaje


@dataclass
class Candidato:
    hospedaje: Hospedaje
    analisis: AnalisisHospedajeDTO | None = None
    score_calidad: int | None = None
    score_cumplimiento: int | None = None
    requisitos_cumplidos: list[str] = field(default_factory=list)
    requisitos_faltantes: list[str] = field(default_factory=list)

    @classmethod
    def desde_puntuacion(
        cls, hospedaje: Hospedaje, puntuacion: PuntuacionHospedajeDTO
    ) -> Candidato:
        return cls(
            hospedaje=hospedaje,
            score_calidad=puntuacion.score_calidad,
            score_cumplimiento=puntuacion.score_cumplimiento,
            requisitos_cumplidos=puntuacion.requisitos_cumplidos,
            requisitos_faltantes=puntuacion.requisitos_faltantes,
        )
