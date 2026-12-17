"""Excepciones específicas del dominio de Destino3.

Fachada temporal: reexporta desde ``src.dominio.excepciones``.
Se elimina en la Fase 4 del refactor hexagonal.
"""

from src.dominio.excepciones import (
    CuotaIAError,
    Destino3Error,
    GeminiError,
    LoteIAError,
    PersistenciaError,
    PuntoReferenciaNoResueltoError,
    SerpApiError,
)

__all__ = [
    "CuotaIAError",
    "Destino3Error",
    "GeminiError",
    "LoteIAError",
    "PersistenciaError",
    "PuntoReferenciaNoResueltoError",
    "SerpApiError",
]
