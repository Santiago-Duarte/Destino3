"""DTO de aplicación: TurnoConversacion y configuración conversacional.

Mensaje del asistente + estado resultante. Sin reglas de presentación:
los textos viven en ``aplicacion/presentacion/conversacion.py``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum

from src.dominio.entidades.criterios_busqueda import CriteriosBusqueda
from src.dominio.servicios.fechas import PoliticaFechas


class EstadoConversacion(StrEnum):
    ESPERANDO_RESPUESTA = "esperando_respuesta"
    LISTO = "listo"
    CANCELADA = "cancelada"


class CampoPendiente(StrEnum):
    DESTINO = "destino"
    FECHAS = "fechas"
    MONEDA = "moneda"
    PRESUPUESTO = "presupuesto"
    RESUMEN = "resumen"


class AccionConversacionDTO(StrEnum):
    """Qué quiere hacer la persona con la propuesta actual."""

    CONFIRMAR = "confirmar"
    CAMBIAR = "cambiar"
    CANCELAR = "cancelar"
    SIN_LIMITE = "sin_limite"
    RECHAZAR = "rechazar"
    SIN_ENTENDER = "sin_entender"


@dataclass(frozen=True)
class TurnoConversacion:
    """Mensaje del asistente y estado resultante."""

    mensaje: str
    estado: EstadoConversacion
    especificacion: CriteriosBusqueda | None = None
    campo_pendiente: CampoPendiente | None = None


@dataclass(frozen=True)
class ConfiguracionConversacion:
    """Parámetros del motor conversacional inyectados desde la fábrica."""

    max_intentos_aclaracion: int = 3
    politica_fechas: PoliticaFechas = field(default_factory=PoliticaFechas)
    adultos_por_defecto: int = 2
    ninos_por_defecto: int = 0
    mascotas_por_defecto: bool = False
    noches_por_defecto: int = 2
    max_adultos: int = 20
    max_ninos: int = 20
