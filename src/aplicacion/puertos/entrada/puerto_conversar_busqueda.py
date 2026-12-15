"""Puerto de entrada: conversar sobre una búsqueda.

Contrato para el motor conversacional. La CLI/web inicia la conversación
y procesa respuestas libres; el caso de uso devuelve turnos.
"""

from __future__ import annotations

from typing import Protocol

from src.aplicacion.dto.turno_conversacion import TurnoConversacion


class PuertoConversarBusqueda(Protocol):
    """Punto de entrada para la conversación de aclaración."""

    def iniciar(self, frase: str) -> TurnoConversacion: ...

    def responder(self, texto: str) -> TurnoConversacion: ...
