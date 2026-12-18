"""Adaptador Gemini que implementa los puertos AnalizadorHospedajes y PuntuadorHospedajes.

Implementación directa usando tipos del dominio
y cliente de infraestructura propio.
"""

from __future__ import annotations

import json
import logging
from decimal import Decimal
from typing import Protocol

from src.dominio.entidades.analisis_hospedaje import AnalisisHospedaje
from src.dominio.entidades.criterios_busqueda import CriteriosBusqueda
from src.dominio.entidades.hospedaje import Hospedaje
from src.dominio.excepciones import LoteIAError
from src.dominio.objetos_valor.puntuacion import Puntuacion
from src.dominio.objetos_valor.tipos import BasePresupuesto
from src.infraestructura.proveedores.gemini.cliente import ClienteGemini
from src.infraestructura.proveedores.gemini.prompts import cargar_prompt
from src.infraestructura.proveedores.gemini.schemas import (
    LoteAnalisisIA,
    LotePuntuacionesIA,
)

logger = logging.getLogger(__name__)


class _Prompts(Protocol):
    analisis: str
    puntuacion: str


def _id_requerido(hospedaje: Hospedaje) -> int:
    if hospedaje.id is None:
        raise ValueError("El hospedaje debe estar persistido para evaluarse")
    return hospedaje.id


class EvaluadorGemini:
    """Implementa AnalizadorHospedajes y PuntuadorHospedajes usando Gemini."""

    def __init__(self, cliente: ClienteGemini | None = None) -> None:
        self._cliente = cliente or ClienteGemini()
        self._prompts = self._cargar_prompts()

    @staticmethod
    def _cargar_prompts() -> _Prompts:
        class _P:
            analisis = cargar_prompt("analisis")
            puntuacion = cargar_prompt("puntuacion")

        return _P()

    # --- AnalizadorHospedajes ---

    def analizar(self, hospedajes: list[Hospedaje]) -> list[AnalisisHospedaje]:
        """Descripción intrínseca de los candidatos; se persiste y se reutiliza."""
        if not hospedajes:
            return []

        for h in hospedajes:
            _id_requerido(h)

        resumenes = [_resumen_intrinseco(h) for h in hospedajes]
        prompt = self._prompts.analisis.replace("{{candidatos_json}}", _json(resumenes))

        ids_esperados: set[int] = {_id_requerido(h) for h in hospedajes}
        try:
            lote: LoteAnalisisIA = self._cliente.generar(
                prompt=prompt,
                schema=LoteAnalisisIA,
                operacion="analizar",
                hospedaje_ids=ids_esperados,
            )
        except LoteIAError as e:
            logger.warning("No se pudo analizar el lote de candidatos: %s", e)
            raise

        return [
            AnalisisHospedaje(
                hospedaje_id=item.hospedaje_id,
                resumen_ejecutivo=item.resumen_ejecutivo,
                puntos_fuertes=item.puntos_fuertes,
                puntos_debiles=item.puntos_debiles,
            )
            for item in lote.analisis
        ]

    # --- PuntuadorHospedajes ---

    def puntuar(
        self,
        hospedajes: list[Hospedaje],
        analisis: dict[int, AnalisisHospedaje],
        criterios: CriteriosBusqueda,
    ) -> list[Puntuacion]:
        """Doble score contra lo que pidió esta persona; no se persiste."""
        if not hospedajes:
            return []

        for h in hospedajes:
            _id_requerido(h)

        candidatos = []
        for hospedaje in hospedajes:
            resumen = _resumen_comercial(hospedaje)
            analisis_previo = analisis.get(_id_requerido(hospedaje))
            if analisis_previo is not None:
                resumen["analisis"] = {
                    "resumen_ejecutivo": analisis_previo.resumen_ejecutivo,
                    "puntos_fuertes": analisis_previo.puntos_fuertes,
                    "puntos_debiles": analisis_previo.puntos_debiles,
                }
            candidatos.append(resumen)

        especificaciones = _especificaciones_usuario(criterios)
        punto_ref = _punto_referencia_para_prompt(criterios)

        prompt = (
            self._prompts.puntuacion
            .replace("{{candidatos_json}}", _json(candidatos))
            .replace("{{especificaciones}}", "\n".join(especificaciones))
            .replace("{{punto_ref}}", punto_ref)
        )

        ids_esperados: set[int] = {_id_requerido(h) for h in hospedajes}
        try:
            lote: LotePuntuacionesIA = self._cliente.generar(
                prompt=prompt,
                schema=LotePuntuacionesIA,
                operacion="puntuar",
                hospedaje_ids=ids_esperados,
            )
        except LoteIAError as e:
            logger.warning("No se pudo puntuar el lote de candidatos: %s", e)
            raise

        return [
            Puntuacion(
                hospedaje_id=item.hospedaje_id,
                score_calidad=item.score_calidad,
                score_cumplimiento=item.score_cumplimiento,
                requisitos_cumplidos=list(item.requisitos_cumplidos),
                requisitos_faltantes=list(item.requisitos_faltantes),
            )
            for item in lote.puntuaciones
        ]


# --- Funciones auxiliares privadas ---

def _json(datos: list[dict]) -> str:
    return json.dumps(
        datos,
        ensure_ascii=False,
        separators=(",", ":"),
        default=str,
    )


def _precio(valor: Decimal | None) -> float | None:
    if valor is None:
        return None
    return float(valor)


def _id(hospedaje: Hospedaje) -> int | None:
    return hospedaje.id


def _resumen_intrinseco(hospedaje: Hospedaje) -> dict:
    """Datos que no cambian con cada búsqueda ni con la tarifa."""
    return {
        "hospedaje_id": _id(hospedaje),
        "nombre": hospedaje.nombre,
        "tipo": hospedaje.tipo or "",
        "descripcion": hospedaje.descripcion or "",
        "direccion": hospedaje.direccion or "",
    }


def _resumen_comercial(hospedaje: Hospedaje) -> dict:
    resumen = _resumen_intrinseco(hospedaje)
    resumen["precio_noche"] = _precio(hospedaje.precio_noche)
    resumen["precio_total"] = _precio(hospedaje.precio_total)
    resumen["moneda"] = hospedaje.moneda.codigo if hospedaje.moneda else ""
    resumen["precio_con_impuestos"] = hospedaje.precio_con_impuestos
    resumen["precio_estimado"] = hospedaje.precio_estimado
    resumen["estrellas"] = hospedaje.estrellas
    resumen["desayuno_incluido"] = hospedaje.desayuno_incluido
    resumen["tipo_detallado"] = (
        hospedaje.tipo_detallado.value if hospedaje.tipo_detallado else None
    )
    resumen["reviews"] = hospedaje.reviews
    resumen["calificacion"] = float(hospedaje.calificacion) if hospedaje.calificacion is not None else None
    if hospedaje.distancia_km is not None:
        resumen["distancia_km"] = hospedaje.distancia_km
        resumen["tiempo_auto_min"] = hospedaje.tiempo_auto_min
        resumen["tiempo_transit_min"] = hospedaje.tiempo_transit_min
        resumen["tiempo_walking_min"] = hospedaje.tiempo_walking_min
    return resumen


def _especificaciones_usuario(espec: CriteriosBusqueda) -> list[str]:
    """Líneas de especificaciones activas que ve el modelo al puntuar."""
    if espec.presupuesto_monto is None:
        presupuesto = "Sin límite declarado"
    else:
        base = (
            "por noche"
            if espec.base_presupuesto != BasePresupuesto.TOTAL
            else "por toda la estancia"
        )
        presupuesto = f"{espec.presupuesto_monto} {espec.moneda.codigo} {base}"
    if espec.mascotas is None:
        mascotas = "no especificado"
    else:
        mascotas = "sí" if espec.mascotas else "no"
    adultos = espec.adultos if espec.adultos is not None else "?"
    ninos = espec.ninos if espec.ninos is not None else "?"

    punto_pedido = (espec.punto_referencia or "").strip()
    punto_usado = (espec.punto_referencia_usado or "").strip()
    if not punto_pedido and punto_usado.lower() == "centro de la ciudad":
        punto_usado = ""
    punto_ref = punto_usado or punto_pedido or "centro de la ciudad"

    lineas = [
        f"- Destino: {espec.destino_completo()}",
        f"- Ocupación: {adultos} adultos, {ninos} niños",
        f"- Presupuesto máximo: {presupuesto}",
        f"- Viaja con mascotas: {mascotas}",
    ]
    if espec.estrellas_minimas is not None:
        lineas.append(f"- Estrellas mínimas: {espec.estrellas_minimas}")
    if espec.rating_minimo is not None:
        lineas.append(f"- Calificación mínima: {espec.rating_minimo}")
    if espec.tipo_alojamiento is not None:
        tipo = getattr(espec.tipo_alojamiento, "value", espec.tipo_alojamiento)
        lineas.append(f"- Tipo de alojamiento: {tipo}")
    if espec.desayuno_incluido is True:
        lineas.append("- Desayuno incluido: sí")
    if punto_pedido or punto_usado:
        lineas.append(f"- Punto de referencia: {punto_ref}")
    if espec.max_distancia_km is not None:
        lineas.append(
            f"- Distancia máxima: {espec.max_distancia_km:g} km desde {punto_ref}"
        )
    else:
        lineas.append("- Distancia máxima: Sin límite declarado")
    lineas.append(f"- Preferencias: {espec.preferencias.strip() or 'Ninguna especificada'}")
    return lineas


def _punto_referencia_para_prompt(criterios: CriteriosBusqueda) -> str:
    """Punto de referencia usado en el prompt de puntuación."""
    punto_pedido = (criterios.punto_referencia or "").strip()
    punto_usado = (criterios.punto_referencia_usado or "").strip()
    if not punto_pedido and punto_usado.lower() == "centro de la ciudad":
        punto_usado = ""
    return punto_usado or punto_pedido or "centro de la ciudad"