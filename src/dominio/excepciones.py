"""Excepciones de dominio de Destino3.

Jerarquía raíz de errores del negocio. Sin dependencias externas.
``src/exceptions/`` queda como fachada que reexporta estos símbolos.
"""

from __future__ import annotations


class Destino3Error(Exception):
    """Error de dominio con proveedor, operación y detalle identificables."""

    def __init__(self, proveedor: str, operacion: str, detalle: str) -> None:
        self.proveedor = proveedor
        self.operacion = operacion
        self.detalle = detalle
        super().__init__(
            f"Error en el proveedor [{proveedor}] en la operacion: {operacion}: {detalle}"
        )


class PersistenciaError(Destino3Error):
    """Error de persistencia contextualizado por proveedor y operación."""

    def __init__(self, proveedor: str, operacion: str, detalle: str):
        super().__init__(proveedor, operacion, detalle)


class SerpApiError(Destino3Error):
    """Error al consultar o configurar el proveedor SerpAPI."""

    def __init__(self, operacion: str, detalle: str):
        super().__init__("SerpAPI", operacion, detalle)


class GeminiError(Destino3Error):
    """Error al solicitar o validar una respuesta de Gemini."""

    def __init__(self, operacion: str, detalle: str):
        super().__init__("Gemini", operacion, detalle)


class LoteIAError(GeminiError):
    """Una respuesta por lotes de la IA falló tras agotar sus reintentos."""

    def __init__(self, operacion: str, detalle: str):
        super().__init__(operacion, detalle)


class CuotaIAError(LoteIAError):
    """La cuota del proveedor de IA (429) se agotó tras esperar el máximo."""

    def __init__(self, operacion: str, espera_sugerida: float | None = None) -> None:
        detalle = "Gemini alcanzó el límite de cuota (429)"
        if espera_sugerida is not None:
            detalle += f"; la API sugiere reintentar en ~{espera_sugerida:.0f} s"
        detalle += (
            ". Esperá unos minutos y volvé a intentar, "
            "o configurá GEMINI_MODELOS_FALLBACK en .env."
        )
        super().__init__(operacion, detalle)


class PuntoReferenciaNoResueltoError(Destino3Error):
    """El punto de referencia pedido no se pudo ubicar en el mapa."""

    def __init__(self, punto: str, ciudad: str = "") -> None:
        lugar = f"{punto}, {ciudad}" if ciudad else punto
        detalle = (
            f"No se pudo ubicar en el mapa el punto de referencia '{lugar}'. "
            "Revisa el nombre del lugar o pide la búsqueda solo por ciudad."
        )
        super().__init__("Geocodificación", "punto_referencia", detalle)
