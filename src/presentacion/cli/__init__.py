"""Capa de presentación (CLI).

Expone la API pública que usa el composition root. La implementación de
formato, mensajes y salida vive en ``src.cli`` y ``src.conversacion.presentacion``;
este paquete es la frontera estable de presentación.
"""

from src.cli.salida import imprimir_resultado

__all__ = ["imprimir_resultado"]
