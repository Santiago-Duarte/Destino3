"""Adaptadores Gemini de los puertos AnalizadorHospedajes y PuntuadorHospedajes."""

from __future__ import annotations

from src.aplicacion.puertos.salida.analizador_hospedajes import AnalisisHospedajeDTO
from src.aplicacion.puertos.salida.puntuador_hospedajes import PuntuacionHospedajeDTO
from src.dominio.entidades.criterios_busqueda import CriteriosBusqueda
from src.dominio.entidades.hospedaje import Hospedaje
from src.infraestructura.persistencia.postgres.mapeadores import (
    criterios_a_especificacion,
    hospedaje_a_legacy,
)
from src.models.analisis import Analisis
from src.services.evaluador_ia import EvaluadorIA


class EvaluadorGemini:
    """Implementa ambos puertos de IA (analizador y puntuador) delegando en ``EvaluadorIA``."""

    def __init__(self, evaluador: EvaluadorIA | None = None) -> None:
        self._evaluador = evaluador or EvaluadorIA()

    def analizar(self, hospedajes: list[Hospedaje]) -> list[AnalisisHospedajeDTO]:
        lote = self._evaluador.analizar([hospedaje_a_legacy(h) for h in hospedajes])
        return [
            AnalisisHospedajeDTO(
                hospedaje_id=item.hospedaje_id,
                resumen=item.resumen_ejecutivo,
                fuertes=item.puntos_fuertes,
                debiles=item.puntos_debiles,
            )
            for item in lote.analisis
        ]

    def puntuar(
        self,
        hospedajes: list[Hospedaje],
        analisis: dict[int, AnalisisHospedajeDTO],
        criterios: CriteriosBusqueda,
    ) -> list[PuntuacionHospedajeDTO]:
        analisis_legacy = {
            hospedaje_id: Analisis(
                resumen_ejecutivo=dto.resumen_ejecutivo,
                puntos_fuertes=dto.puntos_fuertes,
                puntos_debiles=dto.puntos_debiles,
                hospedaje_id=dto.hospedaje_id,
            )
            for hospedaje_id, dto in analisis.items()
        }
        lote = self._evaluador.puntuar(
            [hospedaje_a_legacy(h) for h in hospedajes],
            analisis_legacy,
            criterios_a_especificacion(criterios),
        )
        return [
            PuntuacionHospedajeDTO(
                hospedaje_id=item.hospedaje_id,
                score_calidad=item.score_calidad,
                score_cumplimiento=item.score_cumplimiento,
                requisitos_cumplidos=list(item.requisitos_cumplidos),
                requisitos_faltantes=list(item.requisitos_faltantes),
            )
            for item in lote.puntuaciones
        ]
