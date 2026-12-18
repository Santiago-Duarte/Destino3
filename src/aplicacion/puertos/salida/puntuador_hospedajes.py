"""Puerto de salida: puntuador de hospedajes (IA).

Score por búsqueda: calidad y cumplimiento. No se persiste.
"""

from __future__ import annotations

from typing import Protocol

from src.dominio.entidades.analisis_hospedaje import AnalisisHospedaje
from src.dominio.entidades.criterios_busqueda import CriteriosBusqueda
from src.dominio.entidades.hospedaje import Hospedaje
from src.dominio.objetos_valor.puntuacion import Puntuacion


class PuntuadorHospedajes(Protocol):
    def puntuar(
        self,
        hospedajes: list[Hospedaje],
        analisis: dict[int, AnalisisHospedaje],
        criterios: CriteriosBusqueda,
    ) -> list[Puntuacion]: ...
