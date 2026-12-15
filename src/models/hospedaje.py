from datetime import datetime
from decimal import Decimal, InvalidOperation

from src.config import settings
from src.models.tipos import TipoDetallado, moneda_valida


def _a_decimal(valor: object) -> Decimal | None:
    """Normaliza dinero en el borde; rechaza ``bool``, NaN, infinitos y <= 0."""
    if valor is None or isinstance(valor, bool):
        return None
    try:
        numero = valor if isinstance(valor, Decimal) else Decimal(str(valor))
    except (InvalidOperation, TypeError, ValueError):
        return None
    if not numero.is_finite() or numero <= 0:
        return None
    return numero


def _entero_no_negativo(valor: object) -> int | None:
    if valor is None or isinstance(valor, bool):
        return None
    if not isinstance(valor, (int, float, str, Decimal)):
        return None
    try:
        numero = int(valor)
    except (TypeError, ValueError):
        return None
    return numero if numero >= 0 else None


class Hospedaje:
    def __init__(
            self,
            nombre: str,
            tipo: str | None,
            precio_noche: float | Decimal | None,
            calificacion: float | Decimal | None,
            direccion: str | None,
            url_reserva: str | None,
            destino_id: int | None,
            id: int | None = None,
            google_place_id: str | None = None,
            descripcion: str | None = None,
            latitud: float | Decimal | None = None,
            longitud: float | Decimal | None = None,
            precio_total: float | Decimal | None = None,
            moneda: str | None = None,
            precio_con_impuestos: bool | None = None,
            precio_estimado: bool = False,
            precio_noches: int | None = None,
            precio_consultado_en: datetime | None = None,
            estrellas: int | None = None,
            desayuno_incluido: bool | None = None,
            tipo_detallado: TipoDetallado | str | None = None,
            reviews: int | None = None,
    ) -> None:
        self.nombre = nombre
        self.tipo = tipo
        self.precio_noche = _a_decimal(precio_noche)
        self.calificacion = calificacion
        self.direccion = direccion
        self.url_reserva = url_reserva
        self.destino_id = destino_id
        self.id = id
        self.google_place_id = google_place_id
        self.descripcion = descripcion
        self.latitud = latitud
        self.longitud = longitud

        self.precio_total = _a_decimal(precio_total)
        self.moneda = moneda_valida(moneda) or settings.MONEDA_POR_DEFECTO
        self.precio_con_impuestos = (
            precio_con_impuestos if isinstance(precio_con_impuestos, bool) else None
        )
        self.precio_estimado = precio_estimado if isinstance(precio_estimado, bool) else False
        self.precio_noches = (
            precio_noches
            if isinstance(precio_noches, int)
            and not isinstance(precio_noches, bool)
            and precio_noches > 0
            else None
        )
        self.precio_consultado_en = precio_consultado_en

        self.estrellas = (
            estrellas if isinstance(estrellas, int)
            and not isinstance(estrellas, bool)
            and 1 <= estrellas <= 5
            else None
        )
        self.desayuno_incluido = (
            desayuno_incluido if isinstance(desayuno_incluido, bool) else None
        )
        self.tipo_detallado = self._normalizar_tipo_detallado(tipo_detallado)
        self.reviews = _entero_no_negativo(reviews)

        # Datos calculados en cada búsqueda; no se persisten porque dependen
        # del punto de referencia elegido.
        self.distancia_km: float | None = None
        self.tiempo_auto_min: int | None = None
        self.tiempo_transit_min: int | None = None
        self.tiempo_walking_min: int | None = None

    @staticmethod
    def _normalizar_tipo_detallado(valor: TipoDetallado | str | None) -> TipoDetallado | None:
        if valor is None or isinstance(valor, TipoDetallado):
            return valor
        try:
            return TipoDetallado(str(valor).strip().lower())
        except ValueError:
            return TipoDetallado.OTRO

    def coordenadas(self) -> tuple[float, float] | None:
        """Devuelve ``(latitud, longitud)`` si ambas están presentes."""
        if self.latitud is None or self.longitud is None:
            return None
        return float(self.latitud), float(self.longitud)
