"""Modelos del motor conversacional.

Son serializables y no dependen de la terminal: una web puede recibir un
``Turno``, mostrar ``mensaje`` y devolver la respuesta con ``responder()``.
"""

from dataclasses import dataclass
from enum import StrEnum

from src.models.busqueda import EspecificacionBusqueda


class CampoPendiente(StrEnum):
    """Dato que el motor está esperando (o el resumen a confirmar)."""

    DESTINO = "destino"
    FECHAS = "fechas"
    MONEDA = "moneda"
    PRESUPUESTO = "presupuesto"
    RESUMEN = "resumen"


class EstadoConversacion(StrEnum):
    ESPERANDO_RESPUESTA = "esperando_respuesta"
    LISTO = "listo"
    CANCELADA = "cancelada"


@dataclass(frozen=True)
class Turno:
    """Mensaje del asistente y estado resultante."""

    mensaje: str
    estado: EstadoConversacion
    especificacion: EspecificacionBusqueda | None = None
    campo_pendiente: CampoPendiente | None = None
