"""Objeto de valor Moneda.

Patrón de referencia para todos los objetos de valor del dominio:
- ``@dataclass(frozen=True)`` para inmutabilidad.
- Validación explícita en ``__post_init__``; sin coerción silenciosa a ``None``.
- Sin dependencias externas.

La implementación completa (símbolos, decimales, validación de códigos) se
completa en la Fase 1 al migrar ``src/models/tipos.py``.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import ClassVar

# Subconjunto conservador de monedas soportadas. Se completa en la Fase 1.
_MONEDAS_SOPORTADAS: frozenset[str] = frozenset(
    {"USD", "EUR", "COP", "MXN", "BRL", "GBP", "ARS", "CLP", "PEN"}
)


@dataclass(frozen=True)
class Moneda:
    """Código ISO 4217 de una moneda soportada por el dominio."""

    codigo: str

    _SOPORTADAS: ClassVar[frozenset[str]] = _MONEDAS_SOPORTADAS

    def __post_init__(self) -> None:
        codigo = self.codigo.strip().upper()
        # frozen=True impide asignar directamente; usamos object.__setattr__.
        object.__setattr__(self, "codigo", codigo)
        if codigo not in self._SOPORTADAS:
            raise ValueError(f"Moneda no soportada: {self.codigo!r}")

    @classmethod
    def soportadas(cls) -> tuple[str, ...]:
        return tuple(sorted(cls._SOPORTADAS))

    def __str__(self) -> str:
        return self.codigo
