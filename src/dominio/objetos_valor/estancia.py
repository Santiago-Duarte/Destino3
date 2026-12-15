"""Objeto de valor Estancia.

Fechas de entrada y salida, ocupación y noches. Inmutable.
Reemplaza la lógica de fechas de ``src/models/busqueda.py`` y la validación
de ``src/conversacion/fechas.py``.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from src.dominio.objetos_valor.tipos import BasePresupuesto  # noqa: F401  (re-export común)


@dataclass(frozen=True)
class Estancia:
    """Entrada, salida y ocupación de una búsqueda."""

    entrada: date
    salida: date
    adultos: int
    ninos: int
    mascotas: bool

    def __post_init__(self) -> None:
        if self.salida <= self.entrada:
            raise ValueError("La salida debe ser posterior a la entrada")
        if (self.salida - self.entrada).days > 365:
            raise ValueError("La estancia no puede superar 365 noches")
        if self.adultos is not None and self.adultos < 0:
            raise ValueError(f"adultos no puede ser negativo: {self.adultos}")
        if self.ninos is not None and self.ninos < 0:
            raise ValueError(f"ninos no puede ser negativo: {self.ninos}")

    def noches(self) -> int:
        return (self.salida - self.entrada).days

    def dias_hasta_entrada(self, hoy: date) -> int:
        return (self.entrada - hoy).days

    def es_pasada(self, hoy: date) -> bool:
        return self.entrada < hoy
