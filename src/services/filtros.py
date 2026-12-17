"""Filtros duros y preselección local antes de la IA.

Entrega A: solo clasificación por precio y separación de sin tarifa.
Entrega B: filtros de estrellas, rating, tipo, desayuno, distancia (antes del precio).
"""

from dataclasses import dataclass, field
from decimal import Decimal

from src.config import settings
from src.models.busqueda import EspecificacionBusqueda
from src.models.hospedaje import Hospedaje
from src.models.tipos import CumplePresupuesto, TipoAlojamiento, TipoDetallado
from src.services.precios import PrecioEstancia, cumple_presupuesto

_CERO = Decimal(0)


@dataclass
class ResultadoFiltros:
    cumplen: list[Hospedaje] = field(default_factory=list)
    sin_precio: list[Hospedaje] = field(default_factory=list)
    descartados: list[tuple[Hospedaje, str]] = field(default_factory=list)


def precio_de(hospedaje: Hospedaje) -> PrecioEstancia:
    return PrecioEstancia(
        noche=hospedaje.precio_noche,
        total=hospedaje.precio_total,
        moneda=hospedaje.moneda,
        con_impuestos=hospedaje.precio_con_impuestos,
        estimado=hospedaje.precio_estimado,
    )


def _motivo_filtro_duro(
        hospedaje: Hospedaje,
        espec: EspecificacionBusqueda,
) -> str | None:
    """Filtros que NO dependen del precio. Se aplican ANTES de clasificar por precio.

    Un hotel que incumpla cualquiera de estos se DESCARTA, aunque no tenga tarifa.
    """
    # Distancia
    if espec.max_distancia_km is not None:
        if hospedaje.distancia_km is None:
            return "distancia no verificable"
        if hospedaje.distancia_km > espec.max_distancia_km:
            return "fuera de la distancia máxima"

    # Estrellas mínimas
    if espec.estrellas_minimas is not None:
        if hospedaje.estrellas is None or hospedaje.estrellas < espec.estrellas_minimas:
            return "estrellas insuficientes"

    # Rating mínimo
    if espec.rating_minimo is not None:
        if hospedaje.calificacion is None or hospedaje.calificacion < espec.rating_minimo:
            return "rating insuficiente"

    # Tipo de alojamiento
    if espec.tipo_alojamiento is not None:
        if hospedaje.tipo_detallado is None:
            return "tipo no disponible"
        # Mapeo: tipo_alojamiento pedido -> tipos_detallados aceptados
        if not _tipo_detallado_coincide(hospedaje.tipo_detallado, espec.tipo_alojamiento):
            return "tipo de alojamiento no coincide"

    # Desayuno incluido: SOLO True filtra; False/None no excluye nada
    if espec.desayuno_incluido is True:
        if hospedaje.desayuno_incluido is not True:
            return "desayuno no incluido"

    return None


def _tipo_detallado_coincide(
        detallado: TipoDetallado,
        pedido: TipoAlojamiento,
) -> bool:
    """Compara los dos enums por su valor canónico, sin mapa de equivalencias.

    ``CUALQUIERA`` acepta todo; ``AIRBNB`` y ``OTRO`` solo coinciden cuando
    la persona no pidió un tipo concreto.
    """
    if pedido == TipoAlojamiento.CUALQUIERA:
        return True
    return detallado.value == pedido.value


def clasificar_por_precio(
        hospedajes: list[Hospedaje],
        espec: EspecificacionBusqueda,
) -> ResultadoFiltros:
    """Separa en cumplen / sin precio / descartados según el presupuesto.

    Precondición: los filtros duros (distancia, estrellas, etc.) YA se aplicaron.
    """
    resultado = ResultadoFiltros()
    for hospedaje in hospedajes:
        if espec.presupuesto_monto is None:
            if hospedaje.precio_noche is None and hospedaje.precio_total is None:
                resultado.sin_precio.append(hospedaje)
            else:
                resultado.cumplen.append(hospedaje)
            continue

        estado = cumple_presupuesto(precio_de(hospedaje), espec)
        if estado == CumplePresupuesto.CUMPLE:
            resultado.cumplen.append(hospedaje)
        elif estado == CumplePresupuesto.DESCONOCIDO:
            resultado.sin_precio.append(hospedaje)
        else:
            resultado.descartados.append((hospedaje, "fuera de presupuesto"))
    return resultado


def filtrar_duros_y_precio(
        hospedajes: list[Hospedaje],
        espec: EspecificacionBusqueda,
) -> ResultadoFiltros:
    """Aplica primero filtros duros (sin precio), luego filtro de precio."""
    resultado = ResultadoFiltros()

    # 1. Filtros duros (distancia, estrellas, rating, tipo, desayuno)
    candidatos_duros: list[Hospedaje] = []
    for hospedaje in hospedajes:
        motivo = _motivo_filtro_duro(hospedaje, espec)
        if motivo is not None:
            resultado.descartados.append((hospedaje, motivo))
        else:
            candidatos_duros.append(hospedaje)

    # 2. Filtro de precio sobre los que pasaron los duros
    precio_resultado = clasificar_por_precio(candidatos_duros, espec)
    resultado.cumplen.extend(precio_resultado.cumplen)
    resultado.sin_precio.extend(precio_resultado.sin_precio)
    resultado.descartados.extend(precio_resultado.descartados)

    return resultado


def _rating(hospedaje: Hospedaje) -> float:
    return float(hospedaje.calificacion or 0.0)


def _precio_para_orden(hospedaje: Hospedaje) -> Decimal | None:
    if hospedaje.precio_total is not None:
        return hospedaje.precio_total
    return hospedaje.precio_noche


def clave_orden(hospedaje: Hospedaje) -> tuple:
    """Clave determinista y tolerante a datos ausentes.

    Orden: rating ↓, reviews ↓, estrellas ↓, precio ↑, distancia ↑, nombre ↑
    """
    precio = _precio_para_orden(hospedaje)
    distancia = hospedaje.distancia_km
    return (
        -_rating(hospedaje),
        -(hospedaje.reviews or 0),
        -(hospedaje.estrellas or 0),
        precio is None,
        precio if precio is not None else _CERO,
        distancia is None,
        distancia if distancia is not None else 0.0,
        hospedaje.nombre.lower(),
    )


def ordenar_hospedajes(hospedajes: list[Hospedaje]) -> list[Hospedaje]:
    """Ordena por calidad/precio/distancia (para candidatos CON precio)."""
    return sorted(hospedajes, key=clave_orden)


def ordenar_sin_precio(hospedajes: list[Hospedaje]) -> list[Hospedaje]:
    """Ordena solo por rating/reviews/nombre (para candidatos SIN precio)."""
    return sorted(
        hospedajes,
        key=lambda h: (
            -_rating(h),
            -(h.reviews or 0),
            h.nombre.lower(),
        ),
    )


def preseleccionar_candidatos(
        hospedajes: list[Hospedaje],
        espec: EspecificacionBusqueda,
) -> tuple[list[Hospedaje], list[Hospedaje], int]:
    """Devuelve ``(candidatos, sin_precio_ordenados, descartados)``.

    Flujo:
    1. Filtros duros + precio (filtrar_duros_y_precio)
    2. Ordena los que cumplen y recorta a MAX_CANDIDATOS_IA
    3. Ordena los sin precio
    """
    resultado = filtrar_duros_y_precio(hospedajes, espec)
    candidatos = ordenar_hospedajes(resultado.cumplen)[
        : settings.MAX_CANDIDATOS_IA
    ]
    sin_precio = ordenar_sin_precio(resultado.sin_precio)
    return candidatos, sin_precio, len(resultado.descartados)


def contar_descartes_por_motivo(descartados: list[tuple[Hospedaje, str]]) -> dict[str, int]:
    """Agrupa los descartes por motivo, de mayor a menor frecuencia."""
    conteo: dict[str, int] = {}
    for _, motivo in descartados:
        conteo[motivo] = conteo.get(motivo, 0) + 1
    return dict(sorted(conteo.items(), key=lambda item: (-item[1], item[0])))


def preseleccionar_candidatos_detallado(
        hospedajes: list[Hospedaje],
        espec: EspecificacionBusqueda,
) -> tuple[list[Hospedaje], list[Hospedaje], dict[str, int]]:
    """Como ``preseleccionar_candidatos`` pero con el desglose por motivo."""
    resultado = filtrar_duros_y_precio(hospedajes, espec)
    candidatos = ordenar_hospedajes(resultado.cumplen)[
        : settings.MAX_CANDIDATOS_IA
    ]
    sin_precio = ordenar_sin_precio(resultado.sin_precio)
    return candidatos, sin_precio, contar_descartes_por_motivo(resultado.descartados)