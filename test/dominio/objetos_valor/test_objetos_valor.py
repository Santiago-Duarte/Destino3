"""Tests de los objetos de valor del dominio."""

from __future__ import annotations

from dataclasses import FrozenInstanceError
from decimal import Decimal

import pytest

from src.dominio.objetos_valor.coordenadas import Coordenadas
from src.dominio.objetos_valor.moneda import Moneda
from src.dominio.objetos_valor.precio_estancia import PrecioEstancia
from src.dominio.objetos_valor.presupuesto import Presupuesto
from src.dominio.objetos_valor.tipos import BasePresupuesto, CumplePresupuesto


class TestCoordenadas:
    def test_validas(self) -> None:
        c = Coordenadas(4.5, -75.6)
        assert c.as_tuple() == (4.5, -75.6)

    def test_latitud_fuera_de_rango_lanza(self) -> None:
        with pytest.raises(ValueError, match="Latitud"):
            Coordenadas(91.0, 0.0)

    def test_longitud_fuera_de_rango_lanza(self) -> None:
        with pytest.raises(ValueError, match="Longitud"):
            Coordenadas(0.0, 181.0)

    def test_es_inmutable(self) -> None:
        c = Coordenadas(1.0, 2.0)
        with pytest.raises(FrozenInstanceError):
            c.latitud = 5.0  # type: ignore[misc]


class TestPrecioEstancia:
    def test_valido(self) -> None:
        p = PrecioEstancia(
            noche=Decimal("50"), total=Decimal("150"), moneda=Moneda("USD"),
            con_impuestos=True, estimado=False,
        )
        assert p.noche == Decimal("50")

    def test_noche_no_decimal_lanza(self) -> None:
        with pytest.raises(ValueError):
            PrecioEstancia(
                noche=50.0, total=None, moneda=Moneda("USD"),  # type: ignore[arg-type]
                con_impuestos=None, estimado=False,
            )

    def test_es_inmutable(self) -> None:
        p = PrecioEstancia(None, None, Moneda("USD"), None, False)
        with pytest.raises(FrozenInstanceError):
            p.noche = Decimal("10")  # type: ignore[misc]


class TestPresupuesto:
    def test_por_noche_base_noche(self) -> None:
        p = Presupuesto(Decimal("100"), Moneda("USD"), BasePresupuesto.NOCHE)
        assert p.por_noche(3) == Decimal("100")
        assert p.total(3) == Decimal("300.00")

    def test_por_noche_base_total(self) -> None:
        p = Presupuesto(Decimal("300"), Moneda("USD"), BasePresupuesto.TOTAL)
        assert p.por_noche(3) == Decimal("100.00")
        assert p.total(3) == Decimal("300")

    def test_cumple(self) -> None:
        p = Presupuesto(Decimal("100"), Moneda("USD"), BasePresupuesto.NOCHE)
        precio = PrecioEstancia(
            noche=Decimal("80"), total=Decimal("160"), moneda=Moneda("USD"),
            con_impuestos=True, estimado=False,
        )
        assert p.cumple(precio, 2) == CumplePresupuesto.CUMPLE

    def test_no_cumple(self) -> None:
        p = Presupuesto(Decimal("100"), Moneda("USD"), BasePresupuesto.NOCHE)
        precio = PrecioEstancia(
            noche=Decimal("120"), total=Decimal("240"), moneda=Moneda("USD"),
            con_impuestos=True, estimado=False,
        )
        assert p.cumple(precio, 2) == CumplePresupuesto.NO_CUMPLE

    def test_desconocido_sin_precio(self) -> None:
        p = Presupuesto(Decimal("100"), Moneda("USD"), BasePresupuesto.NOCHE)
        precio = PrecioEstancia(None, None, Moneda("USD"), None, False)
        assert p.cumple(precio, 2) == CumplePresupuesto.DESCONOCIDO

    @pytest.mark.parametrize("monto", [None, True, Decimal("0"), Decimal("-5"), "x"])
    def test_monto_invalido_lanza(self, monto) -> None:
        with pytest.raises(ValueError):
            Presupuesto(monto, Moneda("USD"), BasePresupuesto.NOCHE)
