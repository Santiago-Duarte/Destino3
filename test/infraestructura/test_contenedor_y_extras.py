"""Tests del contenedor de composición y extras."""


from src.aplicacion.casos_uso.buscar_hospedajes import BuscarHospedajes
from src.infraestructura.configuracion.contenedor import construir_contenedor
from src.infraestructura.proveedores.nominatim.adaptador_geocodificador import (
    GeocodificadorNominatim,
)


class _EvaluadorVacio:
    def analizar(self, hospedajes):
        return []

    def puntuar(self, hospedajes, analisis, criterios):
        return []


def test_contenedor_ensambla_el_caso_de_uso(monkeypatch) -> None:
    monkeypatch.setattr(
        "src.infraestructura.proveedores.gemini.adaptador_evaluador.EvaluadorGemini",
        lambda: _EvaluadorVacio(),
    )
    contenedor = construir_contenedor()
    assert isinstance(contenedor.buscar_hospedajes, BuscarHospedajes)


def test_geocodificador_delega_en_las_funciones(monkeypatch) -> None:
    monkeypatch.setattr(
        GeocodificadorNominatim,
        "geocodificar",
        lambda self, ciudad, pais="": (1.0, 2.0),
    )
    monkeypatch.setattr(
        GeocodificadorNominatim,
        "geocodificar_punto",
        lambda self, punto, ciudad, pais="": (3.0, 4.0),
    )
    adaptador = GeocodificadorNominatim()
    assert adaptador.geocodificar("Medellin") == (1.0, 2.0)
    assert adaptador.geocodificar_punto("metro", "Medellin") == (3.0, 4.0)

