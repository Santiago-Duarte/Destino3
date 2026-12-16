"""Entidad Hospedaje.

Alojamiento con sus datos intrínsecos, comerciales y de ubicación.
Entidad mutable solo para asignar el ``id`` tras persistirse; el resto
de invariantes se validan en ``__post_init__``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal, InvalidOperation

from src.dominio.objetos_valor.coordenadas import Coordenadas
from src.dominio.objetos_valor.moneda import Moneda
from src.dominio.objetos_valor.tipos import TipoDetallado


def _a_decimal_opcional(valor: object) -> Decimal | None:
    """Convierte a ``Decimal`` positivo o ``None`` si es legítimamente ausente.

    Lanza ``ValueError`` si el valor viene pero es inválido (bool, NaN, <= 0).
    """
    if valor is None:
        return None
    if isinstance(valor, bool):
        raise ValueError(f"Decimal no acepta booleanos: {valor!r}")
    try:
        numero = valor if isinstance(valor, Decimal) else Decimal(str(valor))
    except (InvalidOperation, TypeError, ValueError) as error:
        raise ValueError(f"Decimal inválido: {valor!r}") from error
    if not numero.is_finite():
        raise ValueError(f"Decimal no finito: {valor!r}")
    if numero <= 0:
        raise ValueError(f"Decimal debe ser positivo: {valor!r}")
    return numero


def _a_decimal_o_cero(valor: object) -> Decimal | None:
    """Como ``_a_decimal_opcional`` pero permite cero (para precios)."""
    if valor is None:
        return None
    if isinstance(valor, bool):
        raise ValueError(f"Decimal no acepta booleanos: {valor!r}")
    try:
        numero = valor if isinstance(valor, Decimal) else Decimal(str(valor))
    except (InvalidOperation, TypeError, ValueError) as error:
        raise ValueError(f"Decimal inválido: {valor!r}") from error
    if not numero.is_finite():
        raise ValueError(f"Decimal no finito: {valor!r}")
    if numero < 0:
        raise ValueError(f"Decimal no puede ser negativo: {valor!r}")
    return numero


def _entero_no_negativo(valor: object) -> int | None:
    if valor is None:
        return None
    if isinstance(valor, bool):
        raise ValueError(f"Entero no acepta booleanos: {valor!r}")
    if not isinstance(valor, (int, float, str, Decimal)):
        raise ValueError(f"Entero inválido: {valor!r}")
    try:
        numero = int(valor)
    except (TypeError, ValueError) as error:
        raise ValueError(f"Entero inválido: {valor!r}") from error
    if numero < 0:
        raise ValueError(f"Entero no puede ser negativo: {valor!r}")
    return numero


@dataclass
class Hospedaje:
    """Alojamiento devuelto por un proveedor y persistido en la BD."""

    nombre: str
    tipo: str | None
    destino_id: int | None
    id: int | None = None

    # Identificación externa
    google_place_id: str | None = None

    # Datos intrínsecos
    descripcion: str | None = None
    direccion: str | None = None
    url_reserva: str | None = None
    calificacion: float | Decimal | None = None
    estrellas: int | None = None
    reviews: int | None = None
    tipo_detallado: TipoDetallado | None = None
    desayuno_incluido: bool | None = None

    # Ubicación
    latitud: float | Decimal | None = None
    longitud: float | Decimal | None = None

    # Grupo de precio
    precio_noche: Decimal | None = None
    precio_total: Decimal | None = None
    moneda: Moneda | None = None
    precio_con_impuestos: bool | None = None
    precio_estimado: bool = False
    precio_noches: int | None = None
    precio_consultado_en: datetime | None = None

    # Datos calculados por búsqueda; no se persisten
    distancia_km: float | None = field(default=None)
    tiempo_auto_min: int | None = field(default=None)
    tiempo_transit_min: int | None = field(default=None)
    tiempo_walking_min: int | None = field(default=None)

    def __post_init__(self) -> None:
        object.__setattr__(self, "nombre", (self.nombre or "")[:200])
        if not self.nombre.strip():
            raise ValueError("El nombre del hospedaje es obligatorio")

        object.__setattr__(self, "precio_noche", _a_decimal_o_cero(self.precio_noche))
        object.__setattr__(self, "precio_total", _a_decimal_o_cero(self.precio_total))

        moneda = self.moneda
        if moneda is not None and not isinstance(moneda, Moneda):
            moneda_obj = Moneda.desde_codigo(moneda)
            if moneda_obj is None:
                raise ValueError(f"Moneda no reconocida: {moneda!r}")
            moneda = moneda_obj
        object.__setattr__(self, "moneda", moneda)

        object.__setattr__(
            self,
            "precio_con_impuestos",
            self.precio_con_impuestos if isinstance(self.precio_con_impuestos, bool) else None,
        )
        object.__setattr__(
            self,
            "precio_estimado",
            self.precio_estimado if isinstance(self.precio_estimado, bool) else False,
        )

        noches = self.precio_noches
        if noches is not None:
            if isinstance(noches, bool) or not isinstance(noches, int) or noches <= 0:
                raise ValueError(f"precio_noches inválido: {noches!r}")
        object.__setattr__(self, "precio_noches", noches)

        estrellas = self.estrellas
        if estrellas is not None:
            if isinstance(estrellas, bool) or not isinstance(estrellas, int) or not 1 <= estrellas <= 5:
                raise ValueError(f"estrellas fuera de rango (1-5): {estrellas!r}")
        object.__setattr__(self, "estrellas", estrellas)

        object.__setattr__(
            self,
            "desayuno_incluido",
            self.desayuno_incluido if isinstance(self.desayuno_incluido, bool) else None,
        )

        td = self.tipo_detallado
        if td is not None and not isinstance(td, TipoDetallado):
            try:
                td = TipoDetallado(str(td).strip().lower())
            except ValueError:
                td = TipoDetallado.OTRO
        object.__setattr__(self, "tipo_detallado", td)

        object.__setattr__(self, "reviews", _entero_no_negativo(self.reviews))

    def coordenadas(self) -> Coordenadas | None:
        """Devuelve las coordenadas si ambas están presentes."""
        if self.latitud is None or self.longitud is None:
            return None
        return Coordenadas(float(self.latitud), float(self.longitud))
