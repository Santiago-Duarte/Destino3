"""Entidad CriteriosBusqueda.

Lo que la persona pidió, ya normalizado. Reemplaza a
``src/models/busqueda.py::EspecificacionBusqueda`` pero sin Pydantic ni settings.

Se mantiene compatible en campos y métodos públicos para que la fachada
``src/models/busqueda.py`` pueda reexportarlo sin romper los ~20 consumidores.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from src.dominio.objetos_valor.moneda import Moneda
from src.dominio.objetos_valor.presupuesto import Presupuesto
from src.dominio.objetos_valor.tipos import (
    BasePresupuesto,
    TipoAlojamiento,
    moneda_valida,
)

_CENTIMO = Decimal("0.01")


@dataclass
class CriteriosBusqueda:
    """Criterios normalizados de una búsqueda de alojamiento."""

    ciudad: str = ""
    pais: str = ""
    fecha_entrada: date | None = None
    fecha_salida: date | None = None
    adultos: int | None = None
    ninos: int | None = None
    mascotas: bool | None = None

    presupuesto_monto: Decimal | None = None
    presupuesto_sugerido: Decimal | None = None
    moneda: Moneda = field(default_factory=lambda: Moneda("COP"))
    moneda_explicita: bool = False
    base_presupuesto: BasePresupuesto = BasePresupuesto.NOCHE
    avisos: list[str] = field(default_factory=list)

    preferencias: str = ""
    max_distancia_km: float | None = None
    punto_referencia: str | None = None

    estrellas_minimas: int | None = None
    desayuno_incluido: bool | None = None
    tipo_alojamiento: TipoAlojamiento | None = None
    rating_minimo: Decimal | None = None

    # Campo interno: se rellena en el orquestador tras calcular distancias.
    # Se mantiene aquí temporalmente para compatibilidad con la fachada.
    punto_referencia_usado: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "ciudad", (self.ciudad or "").strip())
        object.__setattr__(self, "pais", (self.pais or "").strip())
        object.__setattr__(self, "preferencias", (self.preferencias or "").strip())

        # Moneda: aceptar string (código ISO) o Moneda.
        moneda = self.moneda
        if not isinstance(moneda, Moneda):
            codigo = moneda_valida(moneda)
            if codigo is None:
                codigo = "COP"
            moneda = Moneda(codigo)
        object.__setattr__(self, "moneda", moneda)

        # Presupuesto: Decimal positivo o None.
        for campo in ("presupuesto_monto", "presupuesto_sugerido", "rating_minimo"):
            valor = getattr(self, campo)
            if valor is not None:
                if isinstance(valor, bool):
                    valor = None
                else:
                    try:
                        valor = Decimal(str(valor))
                    except Exception:
                        valor = None
                    if not valor.is_finite() or valor <= 0:
                        valor = None
                    if campo == "rating_minimo" and valor is not None and valor > 5:
                        valor = None
            object.__setattr__(self, campo, valor)

        # Estrellas: 1-5 o None.
        estrellas = self.estrellas_minimas
        if estrellas is not None:
            if isinstance(estrellas, bool) or not isinstance(estrellas, int) or not 1 <= estrellas <= 5:
                estrellas = None
        object.__setattr__(self, "estrellas_minimas", estrellas)

    def destino_completo(self) -> str:
        if not self.pais:
            return self.ciudad
        return f"{self.ciudad}, {self.pais}"

    def noches(self) -> int | None:
        if self.fecha_entrada is None or self.fecha_salida is None:
            return None
        return (self.fecha_salida - self.fecha_entrada).days

    def presupuesto(self) -> Presupuesto | None:
        """Construye el VO Presupuesto si hay monto."""
        if self.presupuesto_monto is None:
            return None
        return Presupuesto(self.presupuesto_monto, self.moneda, self.base_presupuesto)

    def presupuesto_noche(self) -> Decimal | None:
        monto = self.presupuesto_monto
        if monto is None:
            return None
        if self.base_presupuesto != BasePresupuesto.TOTAL:
            return monto
        noches = self.noches()
        if noches is None or noches <= 0:
            return None
        return (monto / noches).quantize(_CENTIMO, rounding=ROUND_HALF_UP)

    def presupuesto_total(self) -> Decimal | None:
        monto = self.presupuesto_monto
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
        return bool(self.preferencias.strip()) or self.punto_referencia is not None

    def copiar(self, **cambios) -> CriteriosBusqueda:
        """Devuelve una copia con los cambios aplicados (como model_copy)."""
        return replace(self, **cambios)
