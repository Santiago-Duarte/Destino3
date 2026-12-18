"""Servicio de aplicación: aplica un delta conversacional a los criterios.

La IA devuelve un ``RespuestaConversacionDTO`` crudo (solo los campos que la
persona mencionó). Este módulo normaliza esos valores y los aplica sobre
``CriteriosBusqueda`` sin conocer infraestructura ni configuración global.
"""

from __future__ import annotations

import logging
from dataclasses import replace
from datetime import date
from decimal import Decimal, InvalidOperation

from src.aplicacion.dto.respuesta_conversacion import RespuestaConversacionDTO
from src.dominio.constantes import (
    CAMPOS_LIMPIABLES,
    MAX_ADULTOS,
    MAX_NINOS,
)
from src.dominio.entidades.criterios_busqueda import CriteriosBusqueda
from src.dominio.objetos_valor.moneda import Moneda
from src.dominio.objetos_valor.tipos import (
    BasePresupuesto,
    tipo_alojamiento_valido,
)

logger = logging.getLogger(__name__)

_VALORES_VACIOS: dict[str, object] = {
    "pais": "",
    "fecha_entrada": None,
    "fecha_salida": None,
    "adultos": None,
    "ninos": None,
    "mascotas": None,
    "presupuesto_monto": None,
    "presupuesto_sugerido": None,
    "preferencias": "",
    "max_distancia_km": None,
    "punto_referencia": None,
    "estrellas_minimas": None,
    "desayuno_incluido": None,
    "tipo_alojamiento": None,
    "rating_minimo": None,
}


def _decimal_positivo(valor: object) -> Decimal | None:
    if valor is None or isinstance(valor, bool):
        return None
    try:
        numero = valor if isinstance(valor, Decimal) else Decimal(str(valor))
    except (InvalidOperation, TypeError, ValueError):
        return None
    if not numero.is_finite() or numero <= 0:
        return None
    return numero


def _fecha_iso(valor: str | None) -> date | None:
    if not valor:
        return None
    try:
        return date.fromisoformat(valor.strip())
    except ValueError:
        logger.warning("Fecha inválida en respuesta conversacional: %r", valor)
        return None


def _entero_en_rango(
    valor: object,
    minimo: int,
    maximo: int,
    nombre: str,
    avisos: list[str],
) -> int | None:
    if isinstance(valor, bool) or not isinstance(valor, int):
        return None
    if not minimo <= valor <= maximo:
        logger.warning("%s fuera de rango: %s", nombre, valor)
        avisos.append(
            f"{nombre} fuera de rango ({valor}); se usará el valor por defecto."
        )
        return None
    return valor


def aplicar_respuesta(
    actual: CriteriosBusqueda,
    datos: RespuestaConversacionDTO,
) -> CriteriosBusqueda:
    """Aplica cambios y limpiezas de una respuesta conversacional.

    Un ``None`` en el delta significa "no cambiar": solo ``campos_a_limpiar``
    borra datos ya conocidos. Las limpiezas se aplican primero y cualquier
    valor que venga en el mismo campo de la respuesta la reemplaza.
    """
    limpiados = {
        campo for campo in datos.campos_a_limpiar if campo in CAMPOS_LIMPIABLES
    }
    cambios: dict[str, object] = {}
    avisos: list[str] = []

    for campo in limpiados:
        if campo in _VALORES_VACIOS:
            cambios[campo] = _VALORES_VACIOS[campo]
    if "presupuesto_monto" in limpiados:
        cambios["presupuesto_sugerido"] = None

    if datos.ciudad is not None:
        ciudad = datos.ciudad.strip()
        if ciudad:
            cambios["ciudad"] = ciudad

    if datos.pais is not None:
        pais = datos.pais.strip()
        if pais:
            cambios["pais"] = pais

    if datos.fecha_entrada is not None:
        fecha_entrada = _fecha_iso(datos.fecha_entrada)
        if fecha_entrada is not None:
            cambios["fecha_entrada"] = fecha_entrada

    if datos.fecha_salida is not None:
        fecha_salida = _fecha_iso(datos.fecha_salida)
        if fecha_salida is not None:
            cambios["fecha_salida"] = fecha_salida

    if datos.adultos is not None:
        adultos = _entero_en_rango(
            datos.adultos, 1, MAX_ADULTOS, "Adultos", avisos
        )
        if adultos is not None:
            cambios["adultos"] = adultos

    if datos.ninos is not None:
        ninos = _entero_en_rango(datos.ninos, 0, MAX_NINOS, "Niños", avisos)
        if ninos is not None:
            cambios["ninos"] = ninos

    if datos.mascotas is not None:
        cambios["mascotas"] = bool(datos.mascotas)

    monto_aplicado = False
    if datos.presupuesto_monto is not None:
        monto = _decimal_positivo(datos.presupuesto_monto)
        if monto is not None:
            cambios["presupuesto_monto"] = monto
            monto_aplicado = True

    sugerido_aplicado = False
    if datos.presupuesto_sugerido is not None:
        sugerido = _decimal_positivo(datos.presupuesto_sugerido)
        if sugerido is not None:
            cambios["presupuesto_sugerido"] = sugerido
            sugerido_aplicado = True

    if datos.moneda is not None:
        moneda = Moneda.desde_codigo(datos.moneda)
        if moneda is not None:
            cambios["moneda"] = moneda
            cambios["moneda_explicita"] = True
        else:
            logger.warning("Moneda no reconocida: %r", datos.moneda)
            avisos.append(f"Moneda no reconocida: {datos.moneda}.")

    if datos.base_presupuesto is not None:
        texto_base = datos.base_presupuesto.strip().lower()
        if texto_base in (BasePresupuesto.NOCHE.value, BasePresupuesto.TOTAL.value):
            cambios["base_presupuesto"] = BasePresupuesto(texto_base)

    if datos.preferencias is not None:
        preferencias = datos.preferencias.strip()
        if preferencias:
            cambios["preferencias"] = preferencias

    if datos.max_distancia_km is not None:
        if datos.max_distancia_km > 0:
            cambios["max_distancia_km"] = float(datos.max_distancia_km)

    if datos.punto_referencia is not None:
        punto = datos.punto_referencia.strip()
        if punto:
            cambios["punto_referencia"] = punto

    if datos.estrellas_minimas is not None:
        estrellas = datos.estrellas_minimas
        if (
            isinstance(estrellas, bool)
            or not isinstance(estrellas, int)
            or not 1 <= estrellas <= 5
        ):
            logger.warning("Estrellas fuera de rango: %s", estrellas)
            avisos.append("Categoría de estrellas fuera de rango; se ignora.")
        else:
            cambios["estrellas_minimas"] = estrellas

    if datos.desayuno_incluido is not None:
        if datos.desayuno_incluido is True:
            cambios["desayuno_incluido"] = True

    if datos.tipo_alojamiento is not None:
        texto_tipo = datos.tipo_alojamiento.strip().lower()
        tipo = tipo_alojamiento_valido(texto_tipo)
        if tipo is not None:
            cambios["tipo_alojamiento"] = tipo
        elif texto_tipo == "airbnb":
            avisos.append("Airbnb no soportado; se buscan hoteles.")
        else:
            logger.warning(
                "Tipo de alojamiento no reconocido: %r", datos.tipo_alojamiento
            )
            avisos.append(
                f"Tipo de alojamiento no reconocido: {datos.tipo_alojamiento}; "
                "se ignora."
            )

    if datos.rating_minimo is not None:
        rating = _decimal_positivo(datos.rating_minimo)
        if rating is not None and Decimal("0") < rating <= Decimal("5"):
            cambios["rating_minimo"] = rating

    # Un monto nuevo sin sugerido explícito invalida la propuesta anterior.
    if monto_aplicado and not sugerido_aplicado:
        cambios["presupuesto_sugerido"] = None

    if avisos:
        cambios["avisos"] = list(dict.fromkeys([*actual.avisos, *avisos]))

    return replace(actual, **cambios)  # type: ignore[arg-type]
