"""Capa de presentación (aplicación).

Expone la API pública para formatear mensajes de la conversación.
"""

from src.aplicacion.presentacion.conversacion import (
    formatear_distancia,
    formatear_fechas,
    formatear_filtros,
    formatear_ocupacion,
    formatear_precio,
    formatear_presupuesto,
    mensaje_cancelado,
    mensaje_demasiados_intentos,
    mensaje_listo,
    mensaje_no_iniciada,
    mensaje_pendiente,
    mensaje_presupuesto_sugerido,
    mensaje_reintento,
    mensaje_resumen,
    nombre_punto_referencia,
    resumen,
)

__all__ = [
    "mensaje_cancelado",
    "mensaje_listo",
    "mensaje_pendiente",
    "mensaje_presupuesto_sugerido",
    "mensaje_reintento",
    "mensaje_resumen",
    "mensaje_demasiados_intentos",
    "mensaje_no_iniciada",
    "resumen",
    "formatear_fechas",
    "formatear_ocupacion",
    "formatear_presupuesto",
    "formatear_filtros",
    "formatear_distancia",
    "formatear_precio",
    "nombre_punto_referencia",
]