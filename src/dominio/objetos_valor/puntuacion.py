"""Objeto de valor Puntuacion.

Scores de calidad y cumplimiento de un hospedaje para una búsqueda concreta.
Inmutable. No se persiste: depende de cada búsqueda.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Puntuacion:
    """Doble score de un hotel para una persona."""

    hospedaje_id: int
    score_calidad: int
    score_cumplimiento: int
    requisitos_cumplidos: list[str] = field(default_factory=list)
    requisitos_faltantes: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not isinstance(self.hospedaje_id, int) or isinstance(self.hospedaje_id, bool):
            raise ValueError(f"hospedaje_id debe ser entero: {self.hospedaje_id!r}")
        for campo in ("score_calidad", "score_cumplimiento"):
            valor = getattr(self, campo)
            if not isinstance(valor, int) or isinstance(valor, bool):
                raise ValueError(f"{campo} debe ser entero: {valor!r}")
            if not 1 <= valor <= 10:
                raise ValueError(f"{campo} fuera de rango (1-10): {valor!r}")
