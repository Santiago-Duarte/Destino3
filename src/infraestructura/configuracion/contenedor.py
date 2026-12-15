"""Composition root: construye los adaptadores y ensambla los casos de uso.

Es el único lugar que conoce implementaciones concretas. El resto del sistema
depende solo de puertos.
"""

from __future__ import annotations

from dataclasses import dataclass

from src.aplicacion.casos_uso.buscar_hospedajes import BuscarHospedajes
from src.config import settings
from src.infraestructura.persistencia.postgres.repositorio_analisis import (
    RepositorioAnalisisPostgres,
)
from src.infraestructura.persistencia.postgres.repositorio_destinos import (
    RepositorioDestinosPostgres,
)
from src.infraestructura.persistencia.postgres.repositorio_hospedajes import (
    RepositorioHospedajesPostgres,
)
from src.infraestructura.proveedores.gemini.adaptador_evaluador import EvaluadorGemini
from src.infraestructura.proveedores.nominatim.adaptador_geocodificador import (
    GeocodificadorNominatim,
)
from src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles import (
    ProveedorSerpApi,
)


@dataclass(frozen=True)
class Contenedor:
    """Dependencias ya ensambladas para la capa de presentación."""

    buscar_hospedajes: BuscarHospedajes


def construir_contenedor() -> Contenedor:
    """Ensambla los adaptadores concretos y devuelve el contenedor."""
    evaluador = EvaluadorGemini()
    caso_de_uso = BuscarHospedajes(
        proveedor_hoteles=ProveedorSerpApi(),
        repositorio_hospedajes=RepositorioHospedajesPostgres(),
        repositorio_destinos=RepositorioDestinosPostgres(),
        repositorio_analisis=RepositorioAnalisisPostgres(),
        analizador=evaluador,
        puntuador=evaluador,
        geocodificador=GeocodificadorNominatim(),
        max_candidatos_ia=settings.MAX_CANDIDATOS_IA,
        max_sin_precio=settings.MAX_SIN_PRECIO,
        top_resultados=settings.TOP_RESULTADOS,
        score_cumplimiento_minimo=settings.SCORE_CUMPLIMIENTO_MINIMO,
        velocidad_auto=settings.VELOCIDAD_AUTO_KMH,
        velocidad_transit=settings.VELOCIDAD_TRANSIT_KMH,
        velocidad_walking=settings.VELOCIDAD_CAMINANDO_KMH,
    )
    return Contenedor(buscar_hospedajes=caso_de_uso)
