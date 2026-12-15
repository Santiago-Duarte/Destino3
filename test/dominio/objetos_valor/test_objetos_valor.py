"""Tests de los objetos de valor del dominio."""

from __future__ import annotations

from dataclasses import FrozenInstanceError
from datetime import date
from decimal import Decimal

import pytest

from src.dominio.objetos_valor.coordenadas import Coordenadas
from src.dominio.objetos_valor.dinero import Dinero
from src.dominio.objetos_valor.estancia import Estancia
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


class TestDinero:
    def test_valido(self) -> None:
        d = Dinero(Decimal("100"), Moneda("USD"))
        assert d.monto == Decimal("100")

    def test_rechaza_bool(self) -> None:
        with pytest.raises(ValueError):
            Dinero(True, Moneda("USD"))  # type: ignore[arg-type]

    def test_rechaza_negativo(self) -> None:
        with pytest.raises(ValueError, match="positivo"):
            Dinero(Decimal("-1"), Moneda("USD"))

    def test_desde_crudo_none_devuelve_none(self) -> None:
        assert Dinero.desde_crudo(None, "USD") is None

    def test_desde_crudo_moneda_invalida_lanza(self) -> None:
        with pytest.raises(ValueError, match="Moneda"):
            Dinero.desde_crudo(100, "XYZ")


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


class TestEstancia:
    def test_valida(self) -> None:
        e = Estancia(date(2025, 12, 12), date(2025, 12, 15), 2, 0, False)
        assert e.noches() == 3

    def test_salida_anterior_lanza(self) -> None:
        with pytest.raises(ValueError, match="posterior"):
            Estancia(date(2025, 12, 15), date(2025, 12, 12), 2, 0, False)

    def test_es_pasada(self) -> None:
        e = Estancia(date(2020, 1, 1), date(2020, 1, 3), 2, 0, False)
        assert e.es_pasada(date.today())
