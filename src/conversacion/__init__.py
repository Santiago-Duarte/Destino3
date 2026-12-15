"""Conversación de búsqueda independiente de la interfaz (CLI, web, etc.)."""

from src.conversacion.modelos import CampoPendiente, EstadoConversacion, Turno
from src.conversacion.motor import Interpretador, MotorConversacion

__all__ = [
    "CampoPendiente",
    "EstadoConversacion",
    "Interpretador",
    "MotorConversacion",
    "Turno",
]
