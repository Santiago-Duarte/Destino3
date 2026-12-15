"""Objeto de valor Presupuesto.

Monto, moneda y base (noche/total). Permite comparar contra un precio.
Reemplaza la lógica de ``src/models/busqueda.py`` (presupuesto_noche/total)
y ``src/services/precios.py::cumple_presupuesto``.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from src.dominio.objetos_valor.dinero import _a_decimal_positivo
from src.dominio.objetos_valor.moneda import Moneda
from src.dominio.objetos_valor.precio_estancia import PrecioEstancia
from src.dominio.objetos_valor.tipos import BasePresupuesto, CumplePresupuesto

_CENTIMO = Decimal("0.01")


@dataclass(frozen=True)
class Presupuesto:
    """Monto máximo que la persona acepta gastar, con su base y moneda."""

    monto: Decimal
    moneda: Moneda
    base: BasePresupuesto

    def __post_init__(self) -> None:
        object.__setattr__(self, "monto", _a_decimal_positivo(self.monto))
        if not isinstance(self.moneda, Moneda):
            raise ValueError("moneda debe ser una instancia de Moneda")
        if not isinstance(self.base, BasePresupuesto):
            raise ValueError(f"base debe ser BasePresupuesto: {self.base!r}")

    def por_noche(self, noches: int | None) -> Decimal | None:
        """Presupuesto expresado por noche."""
        if self.base != BasePresupuesto.TOTAL:
            return self.monto
        if noches is None or noches <= 0:
            return None
        return (self.monto / noches).quantize(_CENTIMO, rounding=ROUND_HALF_UP)

    def total(self, noches: int | None) -> Decimal | None:
        """Presupuesto expresado como total de la estancia."""
        if self.base == BasePresupuesto.TOTAL:
            return self.monto
        if noches is None or noches <= 0:
            return None
        return (self.monto * noches).quantize(_CENTIMO, rounding=ROUND_HALF_UP)

    def cumple(self, precio: PrecioEstancia, noches: int | None) -> CumplePresupuesto:
        """Compara el precio con el presupuesto; desconocido no es "cumple"."""
        if self.base == BasePresupuesto.TOTAL:
            objetivo = self.total(noches)
            valor = precio.total
        else:
            objetivo = self.por_noche(noches)
            valor = precio.noche

        if objetivo is None:
            return CumplePresupuesto.DESCONOCIDO
        if valor is None:
            return CumplePresupuesto.DESCONOCIDO
        if valor <= objetivo:
            return CumplePresupuesto.CUMPLE
        return CumplePresupuesto.NO_CUMPLE
