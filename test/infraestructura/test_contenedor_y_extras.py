"""Tests del contenedor de composición y adaptadores auxiliares."""

from __future__ import annotations

from datetime import date

from src.aplicacion.casos_uso.buscar_hospedajes import BuscarHospedajes
from src.infraestructura.configuracion.contenedor import construir_contenedor
from src.infraestructura.proveedores.nominatim.adaptador_geocodificador import (
    GeocodificadorNominatim,
)
from src.infraestructura.reloj.reloj_sistema import RelojSistema


class _EvaluadorVacio:
    def __init__(self) -> None:
        pass


def test_contenedor_ensambla_el_caso_de_uso(monkeypatch) -> None:
    monkeypatch.setattr(
        "src.infraestructura.proveedores.gemini.adaptador_evaluador.EvaluadorIA",
        _EvaluadorVacio,
    )
    contenedor = construir_contenedor()
    assert isinstance(contenedor.buscar_hospedajes, BuscarHospedajes)


def test_geocodificador_delega_en_las_funciones(monkeypatch) -> None:
    monkeypatch.setattr(
        "src.infraestructura.proveedores.nominatim.adaptador_geocodificador.geocodificar",
        lambda ciudad, pais="": (1.0, 2.0),
    )
    monkeypatch.setattr(
        "src.infraestructura.proveedores.nominatim.adaptador_geocodificador.geocodificar_punto",
        lambda punto, ciudad, pais="": (3.0, 4.0),
    )
    adaptador = GeocodificadorNominatim()
    assert adaptador.geocodificar("Medellin") == (1.0, 2.0)
    assert adaptador.geocodificar_punto("metro", "Medellin") == (3.0, 4.0)


def test_reloj_sistema_devuelve_hoy() -> None:
    assert RelojSistema().hoy() == date.today()
