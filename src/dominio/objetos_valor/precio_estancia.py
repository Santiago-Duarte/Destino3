"""Objeto de valor PrecioEstancia.

Noche/total, moneda, impuestos y si es estimado. Inmutable.
Reemplaza a ``src/services/precios.py::PrecioEstancia``.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from src.dominio.objetos_valor.moneda import Moneda


@dataclass(frozen=True)
class PrecioEstancia:
    """Grupo de precio de una estancia: noche, total, impuestos y estimación."""

    noche: Decimal | None
    total: Decimal | None
    moneda: Moneda
    con_impuestos: bool | None
    estimado: bool

    def __post_init__(self) -> None:
        if self.noche is not None and not isinstance(self.noche, Decimal):
            raise ValueError(f"noche debe ser Decimal o None: {self.noche!r}")
        if self.total is not None and not isinstance(self.total, Decimal):
            raise ValueError(f"total debe ser Decimal o None: {self.total!r}")
        if not isinstance(self.moneda, Moneda):
            raise ValueError("moneda debe ser una instancia de Moneda")
        object.__setattr__(self, "estimado", bool(self.estimado))
