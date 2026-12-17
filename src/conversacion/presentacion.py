"""Plantillas y formato de la conversación.

No lee ni escribe: el motor compone los mensajes y la interfaz los muestra.
"""

from src.conversacion.fechas import formatear_fecha
from src.conversacion.modelos import CampoPendiente
from src.models.busqueda import EspecificacionBusqueda
from src.models.hospedaje import Hospedaje
from src.models.tipos import BasePresupuesto
from src.services.montos import formatear_monto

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


def formatear_precio(hospedaje: Hospedaje, noches: int | None = None) -> str:
    """Precio total y por noche con su etiqueta de impuestos."""
    partes: list[str] = []
    if hospedaje.precio_total is not None:
        sufijo = f" ({noches} noches)" if noches else " (estancia)"
        partes.append(
            f"{formatear_monto(hospedaje.precio_total, hospedaje.moneda)} total{sufijo}"
        )
    if hospedaje.precio_noche is not None:
        partes.append(
            f"{formatear_monto(hospedaje.precio_noche, hospedaje.moneda)}/noche"
        )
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


def formatear_presupuesto(espec: EspecificacionBusqueda) -> str:
    if espec.presupuesto_monto is None:
        return "sin límite"
    monto = formatear_monto(espec.presupuesto_monto, espec.moneda)
    if espec.base_presupuesto == BasePresupuesto.TOTAL:
        noches = espec.noches()
        detalle = f"por toda la estancia ({noches} noches)" if noches else "total"
    else:
        detalle = "por noche"
    return f"hasta {monto} {detalle}"


def formatear_filtros(espec: EspecificacionBusqueda) -> str | None:
    filtros: list[str] = []
    if espec.estrellas_minimas is not None:
        filtros.append(f"{espec.estrellas_minimas}+ estrellas")
    if espec.rating_minimo is not None:
        filtros.append(f"rating {espec.rating_minimo}+")
    if espec.tipo_alojamiento is not None:
        filtros.append(f"tipo {espec.tipo_alojamiento.value}")
    if espec.desayuno_incluido is True:
        filtros.append("desayuno incluido")
    return ", ".join(filtros) or None


def lineas_avisos(espec: EspecificacionBusqueda) -> list[str]:
    return [f"Aviso: {aviso}" for aviso in espec.avisos]


def formatear_ocupacion(espec: EspecificacionBusqueda) -> str:
    adultos = espec.adultos if espec.adultos is not None else "?"
    ninos = espec.ninos if espec.ninos is not None else "?"
    texto = (
        f"{adultos} {'adulto' if adultos == 1 else 'adultos'}, "
        f"{ninos} {'niño' if ninos == 1 else 'niños'}"
    )
    if espec.mascotas is None:
        return texto + ", mascotas no especificadas"
    return texto + (", con mascotas" if espec.mascotas else ", sin mascotas")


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


def formatear_fechas(espec: EspecificacionBusqueda) -> str:
    if espec.fecha_entrada is None or espec.fecha_salida is None:
        return "fechas sin definir"
    return (
        f"{formatear_fecha(espec.fecha_entrada)} → "
        f"{formatear_fecha(espec.fecha_salida)} ({espec.noches()} noches)"
    )


def nombre_punto_referencia(espec: EspecificacionBusqueda) -> str | None:
    """Nombre visible del punto de referencia pedido o usado, sin etiquetas internas.

    ``centro de la ciudad`` es el origen sintético por defecto cuando la persona
    no pidió un punto: no se muestra como si fuera una preferencia del usuario.
    """
    pedido = (espec.punto_referencia or "").strip()
    punto = (espec.punto_referencia_usado or pedido).strip()
    if not punto:
        return None
    if not pedido and punto.lower() == "centro de la ciudad":
        return None
    return punto


def resumen(espec: EspecificacionBusqueda) -> str:
    lineas = [
        f"Destino: {espec.destino_completo()}",
        f"Fechas: {formatear_fechas(espec)}",
        f"Ocupación: {formatear_ocupacion(espec)}",
        f"Presupuesto: {formatear_presupuesto(espec)}",
    ]
    filtros = formatear_filtros(espec)
    if filtros:
        lineas.append(f"Filtros: {filtros}")
    punto = nombre_punto_referencia(espec)
    if espec.max_distancia_km is not None:
        lineas.append(
            f"Distancia máxima desde {punto or 'centro de la ciudad'}: "
            f"{espec.max_distancia_km:g} km"
        )
    elif punto:
        lineas.append(f"Punto de referencia: {punto}")
    if espec.preferencias:
        lineas.append(f"Preferencias: {espec.preferencias}")
    lineas.extend(lineas_avisos(espec))
    return "\n".join(lineas)


def mensaje_presupuesto_sugerido(espec: EspecificacionBusqueda) -> str:
    """Pregunta abierta para aceptar, cambiar o quitar el máximo propuesto."""
    sugerido = espec.presupuesto_sugerido
    if sugerido is None:
        return PREGUNTA_PRESUPUESTO
    monto = formatear_monto(sugerido, espec.moneda)
    return (
        "No me queda claro el monto. Según el destino, un máximo razonable "
        f"es {monto} por noche. "
        "¿Te sirve, prefieres otro monto o busco sin límite?"
    )


def mensaje_pendiente(
        campo: CampoPendiente,
        espec: EspecificacionBusqueda,
        error: str | None = None,
) -> str:
    if campo == CampoPendiente.DESTINO:
        return PREGUNTA_DESTINO
    if campo == CampoPendiente.FECHAS:
        return f"{error}\n{PREGUNTA_FECHAS}" if error else PREGUNTA_FECHAS
    if campo == CampoPendiente.MONEDA:
        return PREGUNTA_MONEDA
    if campo == CampoPendiente.PRESUPUESTO:
        return mensaje_presupuesto_sugerido(espec)
    return mensaje_resumen(espec)


def mensaje_resumen(espec: EspecificacionBusqueda) -> str:
    return f"{resumen(espec)}\n\n{PREGUNTA_CONFIRMACION}"


def mensaje_reintento(
        campo: CampoPendiente,
        espec: EspecificacionBusqueda,
        error: str | None = None,
) -> str:
    if campo == CampoPendiente.RESUMEN:
        return (
            "No me quedó claro. ¿Quieres cambiar algún dato o prefieres que "
            "cancele la búsqueda? Dímelo con tus palabras."
        )
    if campo == CampoPendiente.PRESUPUESTO:
        return f"No me quedó claro. {mensaje_presupuesto_sugerido(espec)}"
    return f"No entendí. {mensaje_pendiente(campo, espec, error)}"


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
