"""DTOs de aplicación."""

from src.aplicacion.dto.candidato import Candidato
from src.aplicacion.dto.respuesta_conversacion import RespuestaConversacionDTO
from src.aplicacion.dto.resultado_busqueda import ResultadoBusqueda
from src.aplicacion.dto.turno_conversacion import (
    AccionConversacionDTO,
    CampoPendiente,
    ConfiguracionConversacion,
    EstadoConversacion,
    TurnoConversacion,
)

__all__ = [
    "Candidato",
    "ResultadoBusqueda",
    "AccionConversacionDTO",
    "CampoPendiente",
    "ConfiguracionConversacion",
    "EstadoConversacion",
    "RespuestaConversacionDTO",
    "TurnoConversacion",
]
