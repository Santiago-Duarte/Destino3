"""Puerto de salida: interpretador de frases en lenguaje natural.

Convierte texto libre en criterios de búsqueda estructurados y gestiona
el flujo conversacional de aclaración.
"""

from __future__ import annotations

from typing import Protocol

from src.aplicacion.dto.respuesta_conversacion import RespuestaConversacionDTO
from src.dominio.entidades.criterios_busqueda import CriteriosBusqueda


class InterpretadorFrase(Protocol):
    """Interpreta frases naturales y respuestas conversacionales."""

    def interpretar(
        self,
        frase: str,
        hoy: str | None = None,
    ) -> CriteriosBusqueda:
        """Convierte una frase inicial en criterios de búsqueda."""

    def responder(
        self,
        criterios: CriteriosBusqueda,
        respuesta: str,
        hoy: str | None = None,
        *,
        estado: str = "aclarando",
        campo_pendiente: str | None = None,
        resumen_actual: str = "",
    ) -> RespuestaConversacionDTO:
        """Interpreta una respuesta en el flujo conversacional."""
