"""Composition root: construye los adaptadores y ensambla los casos de uso.

Es el único lugar que conoce implementaciones concretas. El resto del sistema
depende solo de puertos.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from src.aplicacion.casos_uso.buscar_hospedajes import BuscarHospedajes
from src.aplicacion.dto.turno_conversacion import ConfiguracionConversacion
from src.aplicacion.puertos.salida.interpretador_frase import InterpretadorFrase
from src.aplicacion.servicios.conversacion import MotorConversacion
from src.config import settings
from src.dominio.servicios.fechas import PoliticaFechas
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
from src.infraestructura.proveedores.gemini.adaptador_interpretador import (
    InterpretadorGemini,
)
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


def configuracion_conversacion() -> ConfiguracionConversacion:
    """Arma la configuración del motor a partir de los settings."""
    return ConfiguracionConversacion(
        max_intentos_aclaracion=settings.MAX_INTENTOS_ACLARACION,
        politica_fechas=PoliticaFechas(
            max_noches=settings.MAX_NOCHES,
            max_dias_antelacion=settings.MAX_DIAS_ANTELACION,
        ),
        adultos_por_defecto=settings.ADULTOS_POR_DEFECTO,
        ninos_por_defecto=settings.NINOS_POR_DEFECTO,
        mascotas_por_defecto=settings.MASCOTAS_POR_DEFECTO,
        noches_por_defecto=settings.NOCHES_POR_DEFECTO,
        max_adultos=settings.MAX_ADULTOS,
        max_ninos=settings.MAX_NINOS,
    )


def crear_motor_conversacion(
    interpretador: InterpretadorFrase | None = None,
    *,
    hoy: date | None = None,
    configuracion: ConfiguracionConversacion | None = None,
) -> MotorConversacion:
    """Ensambla el interpretador Gemini y el motor con la configuración inyectada."""
    return MotorConversacion(
        interpretador or InterpretadorGemini(),
        hoy=hoy,
        configuracion=configuracion or configuracion_conversacion(),
    )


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
