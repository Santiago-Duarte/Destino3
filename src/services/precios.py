"""Selección y comparación de precios de estancia.

Módulo puro: no lee el reloj, no escribe, no formatea texto.
"""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from src.models.busqueda import EspecificacionBusqueda
from src.models.tipos import BasePresupuesto, CumplePresupuesto

_CENTIMO = Decimal("0.01")

# Orden de preferencia del nivel de impuestos: gana el más explícito.
# El valor ``None`` significa "no se sabe si incluye impuestos".
_NIVELES: tuple[tuple[str, bool | None], ...] = (
    ("after_taxes_fees", True),
    ("lowest", None),
    ("before_taxes_fees", False),
)


@dataclass(frozen=True)
class PrecioEstancia:
    noche: Decimal | None
    total: Decimal | None
    moneda: str
    con_impuestos: bool | None
    estimado: bool


def _decimal(valor: object) -> Decimal | None:
    if valor is None or isinstance(valor, bool):
        return None
    try:
        numero = valor if isinstance(valor, Decimal) else Decimal(str(valor))
    except (InvalidOperation, TypeError, ValueError):
        return None
    if not numero.is_finite() or numero <= 0:
        return None
    return numero


def _nivel(bloque: object, nivel: str) -> Decimal | None:
    if not isinstance(bloque, dict):
        return None
    return _decimal(bloque.get(f"extracted_{nivel}"))


def extraer_precio(
        propiedad: dict,
        noches: int | None,
        moneda: str,
) -> PrecioEstancia:
    """Elige el nivel de impuestos y deriva noche/total desde ese mismo nivel.

    Dentro del nivel se prefiere el valor real de la API sobre el calculado.
    Noche y total SIEMPRE salen del mismo nivel para que con_impuestos sea coherente.
    """
    puede_dividir = noches is not None and noches > 0
    noches_val = noches if puede_dividir else None

    for nivel, con_impuestos in _NIVELES:
        noche_real = _nivel(propiedad.get("rate_per_night"), nivel)
        total_real = _nivel(propiedad.get("total_rate"), nivel)
        if noche_real is None and total_real is None:
            continue

        estimado = False
        total = total_real
        if total is None and noche_real is not None and noches_val is not None:
            total = (noche_real * noches_val).quantize(
                _CENTIMO, rounding=ROUND_HALF_UP
            )
            estimado = True

        noche = noche_real
        if noche is None and total_real is not None and noches_val is not None:
            noche = (total_real / noches_val).quantize(
                _CENTIMO, rounding=ROUND_HALF_UP
            )
            estimado = True

        return PrecioEstancia(
            noche=noche,
            total=total,
            moneda=moneda,
            con_impuestos=con_impuestos,
            estimado=estimado,
        )

    return PrecioEstancia(
        noche=None,
        total=None,
        moneda=moneda,
        con_impuestos=None,
        estimado=False,
    )


def presupuesto_objetivo(espec: EspecificacionBusqueda) -> Decimal | None:
    """Monto contra el que se compara, según la base del presupuesto."""
    if espec.base_presupuesto == BasePresupuesto.TOTAL:
        return espec.presupuesto_total()
    return espec.presupuesto_noche()


def cumple_presupuesto(
        precio: PrecioEstancia,
        espec: EspecificacionBusqueda,
) -> CumplePresupuesto:
    """Compara el precio con el presupuesto; desconocido no es "cumple"."""
    if espec.presupuesto_monto is None:
        return CumplePresupuesto.CUMPLE

    objetivo = presupuesto_objetivo(espec)
    if objetivo is None:
        return CumplePresupuesto.DESCONOCIDO

    if espec.base_presupuesto == BasePresupuesto.TOTAL:
        valor = precio.total
    else:
        valor = precio.noche

    if valor is None:
        return CumplePresupuesto.DESCONOCIDO
    if valor <= objetivo:
        return CumplePresupuesto.CUMPLE
    return CumplePresupuesto.NO_CUMPLE