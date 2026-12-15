"""Tests del objeto de valor Moneda.

Establece el patrón de tests para los VOs del dominio:
- Construcción válida.
- Rechazo explícito de valores inválidos (sin coerción silenciosa).
- Inmutabilidad.
"""

from __future__ import annotations

import dataclasses

import pytest

from src.dominio.objetos_valor.moneda import Moneda


def test_moneda_valida_normaliza_a_mayusculas() -> None:
    assert str(Moneda("usd")) == "USD"
    assert str(Moneda("  cop ")) == "COP"


def test_moneda_no_soportada_lanza() -> None:
    with pytest.raises(ValueError, match="Moneda no soportada"):
        Moneda("XYZ")


def test_moneda_vacia_lanza() -> None:
    with pytest.raises(ValueError, match="Moneda no soportada"):
        Moneda("")


def test_moneda_es_inmutable() -> None:
    moneda = Moneda("EUR")
    with pytest.raises(dataclasses.FrozenInstanceError):
        moneda.codigo = "USD"  # type: ignore[misc]


def test_moneda_soportadas_devuelve_tupla_ordenada() -> None:
    soportadas = Moneda.soportadas()
    assert isinstance(soportadas, tuple)
    assert "USD" in soportadas
    assert soportadas == tuple(sorted(soportadas))
