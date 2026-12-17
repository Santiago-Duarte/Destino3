"""Dominio de Destino3.

Capa más interna de la arquitectura hexagonal: entidades, objetos de valor,
servicios de negocio puros y excepciones de dominio. No depende de frameworks,
SDKs, base de datos, lectura de entorno ni de capas externas.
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
