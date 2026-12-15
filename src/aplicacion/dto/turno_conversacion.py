"""DTO de aplicación: TurnoConversacion.

Mensaje del asistente + estado resultante. Sin reglas de presentación:
los textos viven en ``presentacion/cli/mensajes.py``.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from src.dominio.entidades.criterios_busqueda import CriteriosBusqueda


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


@dataclass(frozen=True)
class TurnoConversacion:
    """Mensaje del asistente y estado resultante."""

    mensaje: str
    estado: EstadoConversacion
    especificacion: CriteriosBusqueda | None = None
    campo_pendiente: CampoPendiente | None = None
