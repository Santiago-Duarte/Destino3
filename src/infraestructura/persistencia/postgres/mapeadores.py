"""Mapeadores entre el dominio puro y los modelos legacy (Pydantic/dataclass).

Toda la traducción entre capas vive aquí, en infraestructura. El dominio nunca
importa estos modelos; los adaptadores los usan en el borde.
"""

from __future__ import annotations

from src.dominio.entidades.analisis_hospedaje import AnalisisHospedaje
from src.dominio.entidades.criterios_busqueda import CriteriosBusqueda
from src.dominio.entidades.destino import Destino
from src.dominio.entidades.hospedaje import Hospedaje
from src.dominio.objetos_valor.coordenadas import Coordenadas
from src.dominio.objetos_valor.moneda import Moneda
from src.models.analisis import Analisis
from src.models.busqueda import EspecificacionBusqueda
from src.models.destino import Destino as DestinoLegacy
from src.models.hospedaje import Hospedaje as HospedajeLegacy


def criterios_a_especificacion(criterios: CriteriosBusqueda) -> EspecificacionBusqueda:
    """Convierte los criterios de dominio al modelo legacy que consumen SerpAPI/IA."""
    return EspecificacionBusqueda(
        ciudad=criterios.ciudad,
        pais=criterios.pais,
        fecha_entrada=criterios.fecha_entrada,
        fecha_salida=criterios.fecha_salida,
        adultos=criterios.adultos,
        ninos=criterios.ninos,
        mascotas=criterios.mascotas,
        presupuesto_monto=criterios.presupuesto_monto,
        presupuesto_sugerido=criterios.presupuesto_sugerido,
        moneda=str(criterios.moneda),
        moneda_explicita=criterios.moneda_explicita,
        base_presupuesto=criterios.base_presupuesto,
        avisos=list(criterios.avisos),
        preferencias=criterios.preferencias,
        max_distancia_km=criterios.max_distancia_km,
        punto_referencia=criterios.punto_referencia,
        estrellas_minimas=criterios.estrellas_minimas,
        desayuno_incluido=criterios.desayuno_incluido,
        tipo_alojamiento=criterios.tipo_alojamiento,
        rating_minimo=criterios.rating_minimo,
        punto_referencia_usado=criterios.punto_referencia_usado,
    )


def criterios_desde_especificacion(espec: EspecificacionBusqueda) -> CriteriosBusqueda:
    """Convierte el modelo legacy de la conversación a criterios de dominio."""
    return CriteriosBusqueda(
        ciudad=espec.ciudad,
        pais=espec.pais,
        fecha_entrada=espec.fecha_entrada,
        fecha_salida=espec.fecha_salida,
        adultos=espec.adultos,
        ninos=espec.ninos,
        mascotas=espec.mascotas,
        presupuesto_monto=espec.presupuesto_monto,
        presupuesto_sugerido=espec.presupuesto_sugerido,
        moneda=Moneda.desde_codigo(espec.moneda) or Moneda("COP"),
        moneda_explicita=espec.moneda_explicita,
        base_presupuesto=espec.base_presupuesto,
        avisos=list(espec.avisos),
        preferencias=espec.preferencias,
        max_distancia_km=espec.max_distancia_km,
        punto_referencia=espec.punto_referencia,
        estrellas_minimas=espec.estrellas_minimas,
        desayuno_incluido=espec.desayuno_incluido,
        tipo_alojamiento=espec.tipo_alojamiento,
        rating_minimo=espec.rating_minimo,
        punto_referencia_usado=espec.punto_referencia_usado,
    )


def hospedaje_desde_legacy(hospedaje: HospedajeLegacy) -> Hospedaje:
    """Convierte un hospedaje legacy (borde) a la entidad de dominio."""
    return Hospedaje(
        nombre=hospedaje.nombre or "Alojamiento sin nombre",
        tipo=hospedaje.tipo,
        destino_id=hospedaje.destino_id,
        id=hospedaje.id,
        google_place_id=hospedaje.google_place_id,
        descripcion=hospedaje.descripcion,
        direccion=hospedaje.direccion,
        url_reserva=hospedaje.url_reserva,
        calificacion=hospedaje.calificacion,
        estrellas=hospedaje.estrellas,
        reviews=hospedaje.reviews,
        tipo_detallado=hospedaje.tipo_detallado,
        desayuno_incluido=hospedaje.desayuno_incluido,
        latitud=hospedaje.latitud,
        longitud=hospedaje.longitud,
        precio_noche=hospedaje.precio_noche,
        precio_total=hospedaje.precio_total,
        moneda=Moneda.desde_codigo(hospedaje.moneda),
        precio_con_impuestos=hospedaje.precio_con_impuestos,
        precio_estimado=hospedaje.precio_estimado,
        precio_noches=hospedaje.precio_noches,
        precio_consultado_en=hospedaje.precio_consultado_en,
        distancia_km=hospedaje.distancia_km,
        tiempo_auto_min=hospedaje.tiempo_auto_min,
        tiempo_transit_min=hospedaje.tiempo_transit_min,
        tiempo_walking_min=hospedaje.tiempo_walking_min,
    )


def hospedaje_a_legacy(hospedaje: Hospedaje) -> HospedajeLegacy:
    """Convierte una entidad de dominio al modelo legacy que usan repos e IA."""
    return HospedajeLegacy(
        nombre=hospedaje.nombre,
        tipo=hospedaje.tipo,
        precio_noche=hospedaje.precio_noche,
        calificacion=hospedaje.calificacion,
        direccion=hospedaje.direccion,
        url_reserva=hospedaje.url_reserva,
        destino_id=hospedaje.destino_id,
        id=hospedaje.id,
        google_place_id=hospedaje.google_place_id,
        descripcion=hospedaje.descripcion,
        latitud=hospedaje.latitud,
        longitud=hospedaje.longitud,
        precio_total=hospedaje.precio_total,
        moneda=str(hospedaje.moneda) if hospedaje.moneda is not None else None,
        precio_con_impuestos=hospedaje.precio_con_impuestos,
        precio_estimado=hospedaje.precio_estimado,
        precio_noches=hospedaje.precio_noches,
        precio_consultado_en=hospedaje.precio_consultado_en,
        estrellas=hospedaje.estrellas,
        desayuno_incluido=hospedaje.desayuno_incluido,
        tipo_detallado=hospedaje.tipo_detallado,
        reviews=hospedaje.reviews,
    )


def destino_desde_legacy(destino: DestinoLegacy) -> Destino:
    """Convierte un destino legacy a la entidad de dominio."""
    centro = None
    if destino.latitud is not None and destino.longitud is not None:
        centro = Coordenadas(float(destino.latitud), float(destino.longitud))
    referencia = None
    if destino.latitud_ref is not None and destino.longitud_ref is not None:
        referencia = Coordenadas(float(destino.latitud_ref), float(destino.longitud_ref))
    return Destino(
        ciudad=destino.ciudad or "",
        pais=destino.pais or "",
        id=destino.id,
        centro=centro,
        referencia=referencia,
        punto_referencia_usado=destino.punto_referencia_usado,
    )


def destino_a_legacy(destino: Destino) -> DestinoLegacy:
    """Convierte una entidad de dominio al modelo legacy de persistencia."""
    centro = destino.centro
    referencia = destino.referencia
    return DestinoLegacy(
        ciudad=destino.ciudad,
        pais=destino.pais,
        id=destino.id,
        latitud=centro.latitud if centro is not None else None,
        longitud=centro.longitud if centro is not None else None,
        latitud_ref=referencia.latitud if referencia is not None else None,
        longitud_ref=referencia.longitud if referencia is not None else None,
        punto_referencia_usado=destino.punto_referencia_usado,
    )


def analisis_desde_legacy(analisis: Analisis) -> AnalisisHospedaje:
    return AnalisisHospedaje(
        resumen_ejecutivo=analisis.resumen_ejecutivo,
        puntos_fuertes=analisis.puntos_fuertes,
        puntos_debiles=analisis.puntos_debiles,
        hospedaje_id=analisis.hospedaje_id,
        id=analisis.id,
    )


def analisis_a_legacy(analisis: AnalisisHospedaje) -> Analisis:
    return Analisis(
        resumen_ejecutivo=analisis.resumen_ejecutivo,
        puntos_fuertes=analisis.puntos_fuertes,
        puntos_debiles=analisis.puntos_debiles,
        hospedaje_id=analisis.hospedaje_id,
        id=analisis.id,
    )
