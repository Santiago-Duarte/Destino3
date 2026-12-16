"""Tests de la entidad Hospedaje del dominio."""

from __future__ import annotations

from decimal import Decimal

import pytest

from src.dominio.entidades.hospedaje import Hospedaje
from src.dominio.objetos_valor.moneda import Moneda
from src.dominio.objetos_valor.tipos import TipoDetallado


def _hospedaje_basico(**cambios) -> Hospedaje:
    defaults = dict(
        nombre="Hotel Test",
        tipo="hotel",
        destino_id=1,
    )
    defaults.update(cambios)
    return Hospedaje(**defaults)


def test_hospedaje_minimo_valido() -> None:
    h = _hospedaje_basico()
    assert h.nombre == "Hotel Test"
    assert h.precio_noche is None
    assert h.moneda is None
    assert h.distancia_km is None


def test_hospedaje_nombre_vacio_lanza() -> None:
    with pytest.raises(ValueError, match="obligatorio"):
        Hospedaje(nombre="", tipo="hotel", destino_id=1)


def test_hospedaje_nombre_se_trunca_a_200() -> None:
    h = Hospedaje(nombre="A" * 300, tipo="hotel", destino_id=1)
    assert len(h.nombre) == 200


def test_hospedaje_precio_noche_negativo_lanza() -> None:
    with pytest.raises(ValueError, match="negativo"):
        Hospedaje(nombre="H", tipo="hotel", destino_id=1, precio_noche=Decimal("-10"))


def test_hospedaje_precio_noche_bool_lanza() -> None:
    with pytest.raises(ValueError, match="booleanos"):
        Hospedaje(nombre="H", tipo="hotel", destino_id=1, precio_noche=True)  # type: ignore[arg-type]


def test_hospedaje_moneda_string_se_normaliza() -> None:
    h = _hospedaje_basico(moneda="usd")
    assert h.moneda == Moneda("USD")


def test_hospedaje_moneda_invalida_lanza() -> None:
    with pytest.raises(ValueError, match="Moneda"):
        _hospedaje_basico(moneda="XYZ")


def test_hospedaje_estrellas_fuera_de_rango_lanza() -> None:
    with pytest.raises(ValueError, match="estrellas"):
        _hospedaje_basico(estrellas=6)


def test_hospedaje_estrellas_bool_lanza() -> None:
    with pytest.raises(ValueError, match="estrellas"):
        _hospedaje_basico(estrellas=True)  # type: ignore[arg-type]


def test_hospedaje_precio_noches_cero_lanza() -> None:
    with pytest.raises(ValueError, match="precio_noches"):
        _hospedaje_basico(precio_noches=0)


def test_hospedaje_reviews_negativo_lanza() -> None:
    with pytest.raises(ValueError, match="negativo"):
        _hospedaje_basico(reviews=-5)


def test_hospedaje_tipo_detallado_string_se_normaliza() -> None:
    h = _hospedaje_basico(tipo_detallado="RESORT")
    assert h.tipo_detallado == TipoDetallado.RESORT


def test_hospedaje_tipo_detallado_desconocido_a_otro() -> None:
    h = _hospedaje_basico(tipo_detallado="algo_raro")
    assert h.tipo_detallado == TipoDetallado.OTRO


def test_hospedaje_coordenadas_none_si_faltan() -> None:
    h = _hospedaje_basico()
    assert h.coordenadas() is None


def test_hospedaje_coordenadas_validas() -> None:
    h = _hospedaje_basico(latitud=4.5, longitud=-75.6)
    coords = h.coordenadas()
    assert coords is not None
    assert coords.as_tuple() == (4.5, -75.6)


def test_hospedaje_precio_con_impuestos_no_bool_a_none() -> None:
    h = _hospedaje_basico(precio_con_impuestos="yes")  # type: ignore[arg-type]
    assert h.precio_con_impuestos is None


def test_hospedaje_precio_estimado_default_false() -> None:
    h = _hospedaje_basico()
    assert h.precio_estimado is False
