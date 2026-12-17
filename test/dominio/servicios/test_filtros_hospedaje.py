"""Tests del desglose de descartes por motivo en filtros de dominio."""

from decimal import Decimal

from src.dominio.entidades.hospedaje import Hospedaje
from src.dominio.objetos_valor.moneda import Moneda
from src.dominio.objetos_valor.presupuesto import Presupuesto
from src.dominio.objetos_valor.tipos import BasePresupuesto
from src.dominio.servicios.filtros_hospedaje import (
    preseleccionar_candidatos_detallado,
)


def _hospedaje(nombre: str, precio: str, *, distancia_km: float | None = None) -> Hospedaje:
    return Hospedaje(
        nombre=nombre,
        tipo="hotel",
        destino_id=1,
        precio_noche=Decimal(precio),
        moneda=Moneda("USD"),
        distancia_km=distancia_km,
    )


def test_preseleccionar_detallado_agrupa_por_motivo() -> None:
    criterios = type(
        "Criterios",
        (),
        {
            "max_distancia_km": 1.0,
            "estrellas_minimas": None,
            "rating_minimo": None,
            "tipo_alojamiento": None,
            "desayuno_incluido": None,
        },
    )()
    hospedajes = [
        _hospedaje("sin-distancia", "50"),
        _hospedaje("lejos", "50", distancia_km=5.0),
        _hospedaje("caro", "150", distancia_km=0.5),
    ]
    presupuesto = Presupuesto(
        monto=Decimal("100"),
        moneda=Moneda("USD"),
        base=BasePresupuesto.NOCHE,
    )

    candidatos, sin_precio, motivos = preseleccionar_candidatos_detallado(
        hospedajes, criterios, presupuesto, 3
    )

    assert candidatos == []
    assert sin_precio == []
    assert motivos == {
        "distancia no verificable": 1,
        "fuera de la distancia máxima": 1,
        "fuera de presupuesto": 1,
    }
