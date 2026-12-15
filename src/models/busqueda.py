from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import cast

from pydantic import BaseModel, Field, field_validator

from src.config import settings
from src.models.tipos import (
    BasePresupuesto,
    Moneda,
    TipoAlojamiento,
    moneda_valida,
)

_CENTIMO = Decimal("0.01")


def _a_decimal_positivo(valor: object) -> Decimal | None:
    """Convierte a ``Decimal`` rechazando booleanos, NaN, infinitos y <= 0."""
    if valor is None or isinstance(valor, bool):
        return None
    try:
        numero = valor if isinstance(valor, Decimal) else Decimal(str(valor))
    except (InvalidOperation, TypeError, ValueError):
        return None
    if not numero.is_finite() or numero <= 0:
        return None
    return numero


class EspecificacionBusqueda(BaseModel):
    """Lo que la persona pidió; el interpretador la extrae y el CLI la completa."""

    ciudad: str = ""
    pais: str = ""
    fecha_entrada: date | None = None
    fecha_salida: date | None = None
    adultos: int | None = None
    ninos: int | None = None
    mascotas: bool | None = None

    # Presupuesto: un monto, su moneda y la base sobre la que se aplica.
    presupuesto_monto: Decimal | None = None
    # Monto propuesto por la IA cuando la frase es vaga ("barato"); es
    # transitorio: se limpia cuando el CLI lo acepta o lo reemplaza.
    presupuesto_sugerido: Decimal | None = None
    moneda: Moneda = Field(
        default_factory=lambda: cast(Moneda, settings.MONEDA_POR_DEFECTO)
    )
    # False cuando la moneda vino del default y no de la frase.
    moneda_explicita: bool = False
    base_presupuesto: BasePresupuesto = BasePresupuesto.NOCHE
    avisos: list[str] = Field(default_factory=list)

    preferencias: str = ""
    max_distancia_km: float | None = None
    punto_referencia: str | None = None

    # Filtros duros (Entrega B).
    estrellas_minimas: int | None = None
    desayuno_incluido: bool | None = None
    tipo_alojamiento: TipoAlojamiento | None = None
    rating_minimo: Decimal | None = None

    # Campo interno: se rellena en el orquestador tras calcular distancias
    punto_referencia_usado: str | None = None

    @field_validator(
        "presupuesto_monto", "presupuesto_sugerido", "rating_minimo", mode="before"
    )
    @classmethod
    def _normalizar_decimal(cls, valor):
        return _a_decimal_positivo(valor)

    @field_validator("rating_minimo")
    @classmethod
    def _rating_en_rango(cls, valor: Decimal | None) -> Decimal | None:
        if valor is not None and valor > 5:
            return None
        return valor

    @field_validator("moneda", mode="before")
    @classmethod
    def _moneda_conocida(cls, valor) -> str:
        return moneda_valida(valor) or settings.MONEDA_POR_DEFECTO

    @field_validator("estrellas_minimas")
    @classmethod
    def _estrellas_en_rango(cls, valor: int | None) -> int | None:
        if valor is None or not 1 <= valor <= 5:
            return None
        return valor

    def destino_completo(self) -> str:
        """Destino legible; omite el país cuando no se conoce."""
        if not self.pais:
            return self.ciudad
        return f"{self.ciudad}, {self.pais}"

    def noches(self) -> int | None:
        if self.fecha_entrada is None or self.fecha_salida is None:
            return None
        return (self.fecha_salida - self.fecha_entrada).days

    def presupuesto_noche(self) -> Decimal | None:
        """Presupuesto expresado por noche; ``None`` si no se puede calcular."""
        monto = _a_decimal_positivo(self.presupuesto_monto)
        if monto is None:
            return None
        if self.base_presupuesto != BasePresupuesto.TOTAL:
            return monto
        noches = self.noches()
        if noches is None or noches <= 0:
            return None
        return (monto / noches).quantize(_CENTIMO, rounding=ROUND_HALF_UP)

    def presupuesto_total(self) -> Decimal | None:
        """Presupuesto expresado como total de la estancia."""
        monto = _a_decimal_positivo(self.presupuesto_monto)
        if monto is None:
            return None
        if self.base_presupuesto == BasePresupuesto.TOTAL:
            return monto
        noches = self.noches()
        if noches is None or noches <= 0:
            return None
        return (monto * noches).quantize(_CENTIMO, rounding=ROUND_HALF_UP)

    def tiene_requisitos(self) -> bool:
        return (
            self.presupuesto_monto is not None
            or bool(self.preferencias.strip())
            or self.max_distancia_km is not None
            or self.punto_referencia is not None
            or self.estrellas_minimas is not None
            or self.desayuno_incluido is not None
            or self.tipo_alojamiento is not None
            or self.rating_minimo is not None
        )

    def tiene_preferencias(self) -> bool:
        """Requisitos blandos: la IA los evalúa y no se pueden filtrar antes."""
        return bool(self.preferencias.strip()) or self.punto_referencia is not None
