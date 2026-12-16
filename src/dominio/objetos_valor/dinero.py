"""Objeto de valor Dinero.

Monto positivo + moneda. Inmutable. Sin dependencias externas.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from src.dominio.objetos_valor.moneda import Moneda


def _a_decimal_positivo(valor: object) -> Decimal:
    """Convierte a ``Decimal`` rechazando booleanos, NaN, infinitos y <= 0.

    A diferencia de la versión legacy, lanza ``ValueError`` en vez de
    devolver ``None``: la ausencia se representa con ``None`` en el campo
    opcional, no con coerción silenciosa de un dato inválido.
    """
    if valor is None or isinstance(valor, bool):
        raise ValueError("Dinero requiere un número")
    try:
        numero = valor if isinstance(valor, Decimal) else Decimal(str(valor))
    except (InvalidOperation, TypeError, ValueError) as error:
        raise ValueError(f"Dinero inválido: {valor!r}") from error
    if not numero.is_finite() or numero <= 0:
        raise ValueError(f"Dinero debe ser positivo: {valor!r}")
    return numero


@dataclass(frozen=True)
class Dinero:
    """Monto positivo expresado en una moneda soportada."""

    monto: Decimal
    moneda: Moneda

    def __post_init__(self) -> None:
        object.__setattr__(self, "monto", _a_decimal_positivo(self.monto))
        if not isinstance(self.moneda, Moneda):
            raise ValueError("La moneda debe ser una instancia de Moneda")

    @classmethod
    def desde_crudo(cls, monto: object, moneda: object) -> Dinero | None:
        """Construye Dinero si el monto es válido y la moneda reconocida.

        Devuelve ``None`` si el monto es ``None`` (ausencia legítima).
        Lanza ``ValueError`` si el monto viene pero es inválido.
        """
        if monto is None:
            return None
        moneda_obj = moneda if isinstance(moneda, Moneda) else Moneda.desde_codigo(moneda)
        if moneda_obj is None:
            raise ValueError(f"Moneda no reconocida: {moneda!r}")
        return cls(_a_decimal_positivo(monto), moneda_obj)
