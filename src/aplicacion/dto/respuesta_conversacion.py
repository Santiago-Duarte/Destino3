"""DTO de aplicación: respuesta cruda del interpretador conversacional.

Representa el delta que devuelve la IA: solo los campos presentes en la
respuesta de la persona. La aplicación decide cómo aplicarlo sobre
``CriteriosBusqueda``.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from src.aplicacion.dto.turno_conversacion import AccionConversacionDTO


@dataclass(frozen=True)
class RespuestaConversacionDTO:
    """Intención de la persona y campos que su respuesta aporta."""

    accion: AccionConversacionDTO
    campos_a_limpiar: list[str] = field(default_factory=list)

    ciudad: str | None = None
    pais: str | None = None
    fecha_entrada: str | None = None
    fecha_salida: str | None = None
    adultos: int | None = None
    ninos: int | None = None
    mascotas: bool | None = None
    presupuesto_monto: float | None = None
    presupuesto_sugerido: float | None = None
    moneda: str | None = None
    base_presupuesto: str | None = None
    preferencias: str | None = None
    max_distancia_km: float | None = None
    punto_referencia: str | None = None
    estrellas_minimas: int | None = None
    desayuno_incluido: bool | None = None
    tipo_alojamiento: str | None = None
    rating_minimo: float | None = None
    avisos: list[str] = field(default_factory=list)
