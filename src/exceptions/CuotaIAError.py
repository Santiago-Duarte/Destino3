from src.exceptions.LoteIAError import LoteIAError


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
