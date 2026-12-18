"""Entidad Destino.

Ciudad y país (opcional), con coordenadas del centro y de un punto de
referencia. Entidad mutable solo para asignar el ``id`` tras persistirse;
el resto es invariante.
"""

from __future__ import annotations

from dataclasses import dataclass

from src.dominio.objetos_valor.coordenadas import Coordenadas


@dataclass
class Destino:
    """Destino de búsqueda: ciudad, país y coordenadas caches."""

    ciudad: str
    pais: str = ""
    id: int | None = None
    centro: Coordenadas | None = None
    referencia: Coordenadas | None = None
    punto_referencia_usado: str | None = None

    def __post_init__(self) -> None:
        ciudad = (self.ciudad or "").strip()
        object.__setattr__(self, "ciudad", ciudad)
        object.__setattr__(self, "pais", (self.pais or "").strip())
        if not ciudad:
            raise ValueError("La ciudad del destino es obligatoria")
        punto = self.punto_referencia_usado
        if isinstance(punto, str):
            punto = punto.strip() or None
        object.__setattr__(self, "punto_referencia_usado", punto)

    def tiene_referencia(self) -> bool:
        return self.referencia is not None
