"""Servicio de dominio: filtros duros y preselección de candidatos.

Filtros que no dependen de la IA: distancia, estrellas, rating, tipo, desayuno
y presupuesto. Puro: sin I/O ni settings.
Reemplaza a ``src/services/filtros.py``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

from src.dominio.objetos_valor.precio_estancia import PrecioEstancia
from src.dominio.objetos_valor.presupuesto import Presupuesto
from src.dominio.objetos_valor.tipos import CumplePresupuesto, TipoAlojamiento, TipoDetallado


@dataclass
class ResultadoFiltros:
    cumplen: list = field(default_factory=list)
    sin_precio: list = field(default_factory=list)
    descartados: list = field(default_factory=list)  # list[tuple[Hospedaje, str]]


def precio_de(hospedaje) -> PrecioEstancia:
    """Extrae el grupo de precio de un hospedaje como PrecioEstancia."""
    moneda = hospedaje.moneda
    return PrecioEstancia(
        noche=hospedaje.precio_noche,
        total=hospedaje.precio_total,
        moneda=moneda,
        con_impuestos=hospedaje.precio_con_impuestos,
        estimado=hospedaje.precio_estimado,
    )


def _motivo_filtro_duro(hospedaje, criterios) -> str | None:
    """Filtros que NO dependen del precio. Se aplican ANTES de clasificar por precio.

    Un hotel que incumpla cualquiera de estos se DESCARTA, aunque no tenga tarifa.
    ``criterios`` debe exponer: max_distancia_km, estrellas_minimas, rating_minimo,
    tipo_alojamiento, desayuno_incluido.
    """
    if criterios.max_distancia_km is not None:
        if hospedaje.distancia_km is None:
            return "distancia no verificable"
        if hospedaje.distancia_km > criterios.max_distancia_km:
            return "fuera de la distancia máxima"

    if criterios.estrellas_minimas is not None:
        if hospedaje.estrellas is None or hospedaje.estrellas < criterios.estrellas_minimas:
            return "estrellas insuficientes"

    if criterios.rating_minimo is not None:
        if hospedaje.calificacion is None or hospedaje.calificacion < criterios.rating_minimo:
            return "rating insuficiente"

    if criterios.tipo_alojamiento is not None:
        if hospedaje.tipo_detallado is None:
            return "tipo no disponible"
        if not _tipo_detallado_coincide(hospedaje.tipo_detallado, criterios.tipo_alojamiento):
            return "tipo de alojamiento no coincide"

    if criterios.desayuno_incluido is True:
        if hospedaje.desayuno_incluido is not True:
            return "desayuno no incluido"

    return None


def _tipo_detallado_coincide(detallado: TipoDetallado, pedido: TipoAlojamiento) -> bool:
    if pedido == TipoAlojamiento.CUALQUIERA:
        return True
    return detallado.value == pedido.value


def clasificar_por_precio(hospedajes: list, presupuesto: Presupuesto | None, noches: int | None) -> ResultadoFiltros:
    """Separa en cumplen / sin precio / descartados según el presupuesto."""
    resultado = ResultadoFiltros()
    for hospedaje in hospedajes:
        if presupuesto is None:
            if hospedaje.precio_noche is None and hospedaje.precio_total is None:
                resultado.sin_precio.append(hospedaje)
            else:
                resultado.cumplen.append(hospedaje)
            continue

        try:
            precio = precio_de(hospedaje)
        except ValueError:
            # Hay tarifa pero sin moneda: no es comparable con el presupuesto.
            resultado.sin_precio.append(hospedaje)
            continue

        estado = presupuesto.cumple(precio, noches)
        if estado == CumplePresupuesto.CUMPLE:
            resultado.cumplen.append(hospedaje)
        elif estado == CumplePresupuesto.DESCONOCIDO:
            resultado.sin_precio.append(hospedaje)
        else:
            resultado.descartados.append((hospedaje, "fuera de presupuesto"))
    return resultado


def filtrar_duros_y_precio(hospedajes: list, criterios, presupuesto: Presupuesto | None, noches: int | None) -> ResultadoFiltros:
    """Aplica primero filtros duros (sin precio), luego filtro de precio."""
    resultado = ResultadoFiltros()

    candidatos_duros: list = []
    for hospedaje in hospedajes:
        motivo = _motivo_filtro_duro(hospedaje, criterios)
        if motivo is not None:
            resultado.descartados.append((hospedaje, motivo))
        else:
            candidatos_duros.append(hospedaje)

    precio_resultado = clasificar_por_precio(candidatos_duros, presupuesto, noches)
    resultado.cumplen.extend(precio_resultado.cumplen)
    resultado.sin_precio.extend(precio_resultado.sin_precio)
    resultado.descartados.extend(precio_resultado.descartados)

    return resultado


def _rating(hospedaje) -> float:
    return float(hospedaje.calificacion or 0.0)


def _precio_para_orden(hospedaje) -> Decimal | None:
    if hospedaje.precio_total is not None:
        return hospedaje.precio_total
    return hospedaje.precio_noche


def clave_orden(hospedaje) -> tuple:
    """Orden: rating ↓, reviews ↓, estrellas ↓, precio ↑, distancia ↑, nombre ↑."""
    precio = _precio_para_orden(hospedaje)
    distancia = hospedaje.distancia_km
    return (
        -_rating(hospedaje),
        -(hospedaje.reviews or 0),
        -(hospedaje.estrellas or 0),
        precio is None,
        precio if precio is not None else Decimal(0),
        distancia is None,
        distancia if distancia is not None else 0.0,
        hospedaje.nombre.lower(),
    )


def ordenar_hospedajes(hospedajes: list) -> list:
    return sorted(hospedajes, key=clave_orden)


def ordenar_sin_precio(hospedajes: list) -> list:
    return sorted(
        hospedajes,
        key=lambda h: (
            -_rating(h),
            -(h.reviews or 0),
            h.nombre.lower(),
        ),
    )


def contar_motivos_descarte(descartados: list[tuple[object, str]]) -> dict[str, int]:
    """Agrupa los descartes por motivo legible, ordenados de mayor a menor."""
    conteo: dict[str, int] = {}
    for _, motivo in descartados:
        conteo[motivo] = conteo.get(motivo, 0) + 1
    return dict(sorted(conteo.items(), key=lambda item: (-item[1], item[0])))


def preseleccionar_candidatos_detallado(
    hospedajes: list,
    criterios,
    presupuesto: Presupuesto | None,
    noches: int | None,
    max_candidatos_ia: int = 10,
) -> tuple[list, list, dict[str, int]]:
    """Devuelve ``(candidatos, sin_precio_ordenados, descartes_por_motivo)``."""
    resultado = filtrar_duros_y_precio(hospedajes, criterios, presupuesto, noches)
    candidatos = ordenar_hospedajes(resultado.cumplen)[:max_candidatos_ia]
    sin_precio = ordenar_sin_precio(resultado.sin_precio)
    return candidatos, sin_precio, contar_motivos_descarte(resultado.descartados)


def preseleccionar_candidatos(
    hospedajes: list,
    criterios,
    presupuesto: Presupuesto | None,
    noches: int | None,
    max_candidatos_ia: int = 10,
) -> tuple[list, list, int]:
    """Devuelve ``(candidatos, sin_precio_ordenados, descartados_count)``."""
    candidatos, sin_precio, motivos = preseleccionar_candidatos_detallado(
        hospedajes, criterios, presupuesto, noches, max_candidatos_ia
    )
    return candidatos, sin_precio, sum(motivos.values())
