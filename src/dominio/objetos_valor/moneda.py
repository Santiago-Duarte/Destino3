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

from src.dominio.objetos_valor.tipos import MONEDAS_SOPORTADAS, moneda_valida


@dataclass(frozen=True)
class Moneda:
    """Código ISO 4217 de una moneda soportada por el dominio."""

    codigo: str

    _SOPORTADAS: ClassVar[frozenset[str]] = MONEDAS_SOPORTADAS

    def __post_init__(self) -> None:
        codigo = self.codigo.strip().upper()
        object.__setattr__(self, "codigo", codigo)
        if codigo not in self._SOPORTADAS:
            raise ValueError(f"Moneda no soportada: {self.codigo!r}")

    @classmethod
    def soportadas(cls) -> tuple[str, ...]:
        return tuple(sorted(cls._SOPORTADAS))

    @classmethod
    def desde_codigo(cls, valor: object) -> Moneda | None:
        """Construye una Moneda si el código es válido; ``None`` si no lo es."""
        codigo = moneda_valida(valor)
        return cls(codigo) if codigo is not None else None

    def __str__(self) -> str:
        return self.codigo
