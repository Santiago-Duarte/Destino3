"""Plantillas y formato de la conversación (capa de aplicación).

No lee ni escribe: el motor compone los mensajes y la interfaz los muestra.
"""

from __future__ import annotations

from datetime import date

from src.aplicacion.dto.turno_conversacion import CampoPendiente
from src.dominio.entidades.criterios_busqueda import CriteriosBusqueda
from src.dominio.entidades.hospedaje import Hospedaje
from src.dominio.objetos_valor.montos import formatear_monto
from src.dominio.objetos_valor.tipos import BasePresupuesto
from src.dominio.servicios.fechas import formatear_fecha

PREGUNTA_DESTINO = "¿A qué destino quieres viajar?"
PREGUNTA_FECHAS = (
    "¿Qué fechas prefieres? Dímelo como quieras "
    "(por ejemplo, 'del 10 al 12 de diciembre')."
)
PREGUNTA_MONEDA = (
    "¿En qué moneda está ese presupuesto? "
    "Dímelo como quieras (USD, euros, pesos...)."
)
PREGUNTA_PRESUPUESTO = (
    "¿Cuál es tu presupuesto máximo? "
    "Dímelo como quieras (por ejemplo, '200 USD' o '300 mil por noche')."
)
PREGUNTA_CONFIRMACION = (
    "¿Busco así? Dime qué quieres cambiar o escribe 'cancela' para salir."
)


def _moneda_codigo(criterios: CriteriosBusqueda) -> str:
    """Obtiene el código ISO de la moneda desde los criterios."""
    moneda = criterios.moneda
    if hasattr(moneda, "codigo"):
        return moneda.codigo
    return str(moneda)


def formatear_presupuesto(criterios: CriteriosBusqueda) -> str:
    if criterios.presupuesto_monto is None:
        return "sin límite"
    monto = formatear_monto(criterios.presupuesto_monto, _moneda_codigo(criterios))
    if criterios.base_presupuesto == BasePresupuesto.TOTAL:
        noches = criterios.noches()
        detalle = f"por toda la estancia ({noches} noches)" if noches else "total"
    else:
        detalle = "por noche"
    return f"hasta {monto} {detalle}"


def formatear_filtros(criterios: CriteriosBusqueda) -> str | None:
    filtros: list[str] = []
    if criterios.estrellas_minimas is not None:
        filtros.append(f"{criterios.estrellas_minimas}+ estrellas")
    if criterios.rating_minimo is not None:
        filtros.append(f"rating {criterios.rating_minimo}+")
    if criterios.tipo_alojamiento is not None:
        filtros.append(f"tipo {getattr(criterios.tipo_alojamiento, 'value', criterios.tipo_alojamiento)}")
    if criterios.desayuno_incluido is True:
        filtros.append("desayuno incluido")
    return ", ".join(filtros) or None


def lineas_avisos(criterios: CriteriosBusqueda) -> list[str]:
    return [f"Aviso: {aviso}" for aviso in criterios.avisos]


def formatear_ocupacion(criterios: CriteriosBusqueda) -> str:
    adultos = criterios.adultos if criterios.adultos is not None else "?"
    ninos = criterios.ninos if criterios.ninos is not None else "?"
    texto = (
        f"{adultos} {'adulto' if adultos == 1 else 'adultos'}, "
        f"{ninos} {'niño' if ninos == 1 else 'niños'}"
    )
    if criterios.mascotas is None:
        return texto + ", mascotas no especificadas"
    return texto + (", con mascotas" if criterios.mascotas else ", sin mascotas")


def formatear_fechas(criterios: CriteriosBusqueda) -> str:
    if criterios.fecha_entrada is None or criterios.fecha_salida is None:
        return "fechas sin definir"
    entrada = criterios.fecha_entrada
    salida = criterios.fecha_salida
    if isinstance(entrada, str):
        entrada = date.fromisoformat(entrada)
    if isinstance(salida, str):
        salida = date.fromisoformat(salida)
    noches = (salida - entrada).days
    return (
        f"{formatear_fecha(entrada)} → "
        f"{formatear_fecha(salida)} ({noches} noches)"
    )


def nombre_punto_referencia(criterios: CriteriosBusqueda) -> str | None:
    """Nombre visible del punto de referencia pedido o usado, sin etiquetas internas."""
    pedido = (criterios.punto_referencia or "").strip()
    punto = (criterios.punto_referencia_usado or pedido).strip()
    if not punto:
        return None
    if not pedido and punto.lower() == "centro de la ciudad":
        return None
    return punto


def resumen(criterios: CriteriosBusqueda) -> str:
    lineas = [
        f"Destino: {criterios.destino_completo()}",
        f"Fechas: {formatear_fechas(criterios)}",
        f"Ocupación: {formatear_ocupacion(criterios)}",
        f"Presupuesto: {formatear_presupuesto(criterios)}",
    ]
    filtros = formatear_filtros(criterios)
    if filtros:
        lineas.append(f"Filtros: {filtros}")
    punto = nombre_punto_referencia(criterios)
    if criterios.max_distancia_km is not None:
        lineas.append(
            f"Distancia máxima desde {punto or 'centro de la ciudad'}: "
            f"{criterios.max_distancia_km:g} km"
        )
    elif punto:
        lineas.append(f"Punto de referencia: {punto}")
    if criterios.preferencias:
        lineas.append(f"Preferencias: {criterios.preferencias}")
    lineas.extend(lineas_avisos(criterios))
    return "\n".join(lineas)


def mensaje_presupuesto_sugerido(criterios: CriteriosBusqueda) -> str:
    """Pregunta abierta para aceptar, cambiar o quitar el máximo propuesto."""
    sugerido = criterios.presupuesto_sugerido
    if sugerido is None:
        return PREGUNTA_PRESUPUESTO
    monto = formatear_monto(sugerido, _moneda_codigo(criterios))
    return (
        "No me queda claro el monto. Según el destino, un máximo razonable "
        f"es {monto} por noche. "
        "¿Te sirve, prefieres otro monto o busco sin límite?"
    )


def mensaje_pendiente(
    campo: CampoPendiente,
    criterios: CriteriosBusqueda,
    error: str | None = None,
) -> str:
    if campo == CampoPendiente.DESTINO:
        return PREGUNTA_DESTINO
    if campo == CampoPendiente.FECHAS:
        return f"{error}\n{PREGUNTA_FECHAS}" if error else PREGUNTA_FECHAS
    if campo == CampoPendiente.MONEDA:
        return PREGUNTA_MONEDA
    if campo == CampoPendiente.PRESUPUESTO:
        return mensaje_presupuesto_sugerido(criterios)
    return mensaje_resumen(criterios)


def mensaje_resumen(criterios: CriteriosBusqueda) -> str:
    return f"{resumen(criterios)}\n\n{PREGUNTA_CONFIRMACION}"


def mensaje_reintento(
    campo: CampoPendiente,
    criterios: CriteriosBusqueda,
    error: str | None = None,
) -> str:
    if campo == CampoPendiente.RESUMEN:
        return (
            "No me quedó claro. ¿Quieres cambiar algún dato o prefieres que "
            "cancele la búsqueda? Dímelo con tus palabras."
        )
    if campo == CampoPendiente.PRESUPUESTO:
        return f"No me quedó claro. {mensaje_presupuesto_sugerido(criterios)}"
    return f"No entendí. {mensaje_pendiente(campo, criterios, error)}"


def mensaje_cancelado() -> str:
    return "Búsqueda cancelada."


def mensaje_listo() -> str:
    return "Perfecto, busco con estos datos."


def mensaje_demasiados_intentos() -> str:
    return (
        "No pude entender lo que querías después de varios intentos. "
        "La búsqueda se canceló."
    )


def mensaje_no_iniciada() -> str:
    return "La conversación no ha comenzado."


def formatear_precio(hospedaje: Hospedaje, noches: int | None = None) -> str:
    """Precio total y por noche con su etiqueta de impuestos."""
    partes: list[str] = []
    moneda = hospedaje.moneda.codigo if hospedaje.moneda is not None else "COP"
    if hospedaje.precio_total is not None:
        sufijo = f" ({noches} noches)" if noches else " (estancia)"
        partes.append(
            f"{formatear_monto(hospedaje.precio_total, moneda)} total{sufijo}"
        )
    if hospedaje.precio_noche is not None:
        partes.append(f"{formatear_monto(hospedaje.precio_noche, moneda)}/noche")
    if not partes:
        return "precio no disponible"

    if hospedaje.precio_con_impuestos is True:
        partes.append("impuestos incluidos")
    elif hospedaje.precio_con_impuestos is False:
        partes.append("impuestos no incluidos")
    else:
        partes.append("impuestos no verificados")
    if hospedaje.precio_estimado:
        partes.append("estimado")
    return " \u00b7 ".join(partes)


def formatear_distancia(
    hospedaje: Hospedaje,
    punto_referencia: str = "centro",
) -> str | None:
    """Resumen legible de la distancia y los tiempos de un hospedaje."""
    if hospedaje.distancia_km is None:
        return None

    partes = [f"{hospedaje.distancia_km:.2f} km de {punto_referencia}"]
    if hospedaje.tiempo_auto_min is not None:
        partes.append(f"auto {hospedaje.tiempo_auto_min} min")
    if hospedaje.tiempo_transit_min is not None:
        partes.append(f"bus {hospedaje.tiempo_transit_min} min")
    if hospedaje.tiempo_walking_min is not None:
        partes.append(f"a pie {hospedaje.tiempo_walking_min} min")
    return " | ".join(partes)
