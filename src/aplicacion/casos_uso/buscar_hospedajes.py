"""Caso de uso: BuscarHospedajes.

Orquesta el flujo completo de búsqueda:
proveedor → distancias → filtros → persistencia → análisis → puntuación → ranking.

Depende solo del dominio y de los puertos. No conoce implementaciones concretas.
"""

from __future__ import annotations

import logging

from src.aplicacion.dto.candidato import Candidato
from src.aplicacion.dto.resultado_busqueda import ResultadoBusqueda
from src.aplicacion.puertos.salida.analizador_hospedajes import (
    AnalisisHospedajeDTO,
    AnalizadorHospedajes,
)
from src.aplicacion.puertos.salida.geocodificador import Geocodificador
from src.aplicacion.puertos.salida.proveedor_hoteles import ProveedorHoteles
from src.aplicacion.puertos.salida.puntuador_hospedajes import (
    PuntuadorHospedajes,
)
from src.aplicacion.puertos.salida.repositorio_analisis import RepositorioAnalisis
from src.aplicacion.puertos.salida.repositorio_destinos import RepositorioDestinos
from src.aplicacion.puertos.salida.repositorio_hospedajes import RepositorioHospedajes
from src.dominio.entidades.analisis_hospedaje import AnalisisHospedaje
from src.dominio.entidades.criterios_busqueda import CriteriosBusqueda
from src.dominio.excepciones import LoteIAError, PuntoReferenciaNoResueltoError
from src.dominio.servicios.calculo_distancias import aplicar_distancias
from src.dominio.servicios.filtros_hospedaje import (
    preseleccionar_candidatos_detallado,
)
from src.dominio.servicios.ranking import rankear_candidatos

logger = logging.getLogger(__name__)


class BuscarHospedajes:
    """Caso de uso: ejecuta una búsqueda completa de hospedajes."""

    def __init__(
        self,
        proveedor_hoteles: ProveedorHoteles,
        repositorio_hospedajes: RepositorioHospedajes,
        repositorio_destinos: RepositorioDestinos,
        repositorio_analisis: RepositorioAnalisis,
        analizador: AnalizadorHospedajes,
        puntuador: PuntuadorHospedajes,
        geocodificador: Geocodificador,
        *,
        max_candidatos_ia: int = 10,
        max_sin_precio: int = 10,
        top_resultados: int = 3,
        score_cumplimiento_minimo: int = 7,
        velocidad_auto: float = 30.0,
        velocidad_transit: float = 20.0,
        velocidad_walking: float = 5.0,
    ) -> None:
        self._proveedor = proveedor_hoteles
        self._repo_hospedajes = repositorio_hospedajes
        self._repo_destinos = repositorio_destinos
        self._repo_analisis = repositorio_analisis
        self._analizador = analizador
        self._puntuador = puntuador
        self._geocodificador = geocodificador
        self._max_candidatos_ia = max_candidatos_ia
        self._max_sin_precio = max_sin_precio
        self._top_resultados = top_resultados
        self._score_minimo = score_cumplimiento_minimo
        self._velocidad_auto = velocidad_auto
        self._velocidad_transit = velocidad_transit
        self._velocidad_walking = velocidad_walking

    def buscar(self, criterios: CriteriosBusqueda) -> ResultadoBusqueda:
        # Resolver el punto de referencia antes de gastar una consulta al
        # proveedor: si no se puede ubicar, se aborta con un error claro.
        coordenadas, punto_usado = self._resolver_origen(criterios)

        hospedajes = self._proveedor.buscar(criterios)
        if not hospedajes:
            return ResultadoBusqueda(
                criterios, [], hoteles_encontrados=0,
            )

        if coordenadas is not None:
            aplicar_distancias(
                hospedajes, coordenadas,
                velocidad_auto=self._velocidad_auto,
                velocidad_transit=self._velocidad_transit,
                velocidad_walking=self._velocidad_walking,
            )
            criterios.punto_referencia_usado = punto_usado

        presupuesto = criterios.presupuesto()
        noches = criterios.noches()
        candidatos_hospedajes, sin_precio, descartes_por_motivo = (
            preseleccionar_candidatos_detallado(
                hospedajes, criterios, presupuesto, noches, self._max_candidatos_ia
            )
        )
        descartados = sum(descartes_por_motivo.values())
        encontrados = len(hospedajes)

        if descartados:
            logger.info(
                "Se descartaron %s hoteles por filtros duros: %s",
                descartados, descartes_por_motivo,
            )

        omitidos = max(0, len(sin_precio) - self._max_sin_precio)

        sobrevivientes = candidatos_hospedajes + sin_precio
        if sobrevivientes:
            ids = self._repo_hospedajes.guardar_lote(sobrevivientes)
            for hospedaje, id_generado in zip(sobrevivientes, ids, strict=True):
                hospedaje.id = id_generado

        sin_precio_mostrados = sin_precio[: self._max_sin_precio]

        if not candidatos_hospedajes:
            if sin_precio:
                logger.warning("Ningún hotel tiene tarifa verificable; se listan aparte.")
            else:
                logger.warning("Ningún hotel pasó los filtros duros de la búsqueda.")
            return ResultadoBusqueda(
                criterios, [], sin_precio_mostrados, omitidos, descartados,
                descartes_por_motivo, encontrados,
            )

        candidatos = [Candidato(hospedaje=h) for h in candidatos_hospedajes]
        self._completar_analisis(candidatos)
        self._puntuar(candidatos, criterios)

        return ResultadoBusqueda(
            criterios,
            rankear_candidatos(candidatos),
            sin_precio_mostrados,
            omitidos,
            descartados,
            descartes_por_motivo,
            encontrados,
        )

    def _resolver_origen(
        self, criterios: CriteriosBusqueda
    ) -> tuple[tuple[float, float] | None, str | None]:
        try:
            coordenadas, punto_usado = self._coordenadas_origen(criterios)
        except PuntoReferenciaNoResueltoError:
            raise
        except Exception as error:
            logger.warning(
                "No se pudieron resolver las coordenadas de origen: %s",
                type(error).__name__,
            )
            coordenadas, punto_usado = None, None

        if coordenadas is None and criterios.punto_referencia:
            raise PuntoReferenciaNoResueltoError(
                criterios.punto_referencia, criterios.ciudad
            )
        return coordenadas, punto_usado

    def _coordenadas_origen(
        self, criterios: CriteriosBusqueda
    ) -> tuple[tuple[float, float] | None, str | None]:
        destino = self._repo_destinos.obtener_por_ciudad_pais(criterios.ciudad, criterios.pais)
        if destino is None:
            return (None, None)

        if criterios.punto_referencia:
            if (
                destino.tiene_referencia()
                and destino.punto_referencia_usado
                and destino.punto_referencia_usado.lower() == criterios.punto_referencia.lower()
            ):
                ref = destino.referencia
                if ref is not None:
                    return (ref.as_tuple(), criterios.punto_referencia)

            coordenadas = self._geocodificador.geocodificar_punto(
                criterios.punto_referencia, criterios.ciudad, criterios.pais
            )
            if coordenadas is not None and destino.id is not None:
                self._repo_destinos.actualizar_coordenadas_referencia(
                    destino.id, coordenadas[0], coordenadas[1], criterios.punto_referencia
                )
            return (coordenadas, criterios.punto_referencia)

        centro_guardado = destino.centro
        if centro_guardado is not None:
            return (centro_guardado.as_tuple(), "centro de la ciudad")

        centro = self._geocodificador.geocodificar(criterios.ciudad, criterios.pais)
        if centro is not None and destino.id is not None:
            self._repo_destinos.actualizar_coordenadas(destino.id, centro[0], centro[1])
        return (centro, "centro de la ciudad")

    def _completar_analisis(self, candidatos: list[Candidato]) -> None:
        def id_de(c: Candidato) -> int:
            if c.hospedaje.id is None:
                raise ValueError("El hospedaje del candidato no está persistido")
            return c.hospedaje.id

        guardados = self._repo_analisis.obtener_por_hospedajes(
            [id_de(c) for c in candidatos]
        )
        for c in candidatos:
            analisis = guardados.get(id_de(c))
            if analisis is not None:
                c.analisis = AnalisisHospedajeDTO(
                    hospedaje_id=analisis.hospedaje_id,
                    resumen=analisis.resumen_ejecutivo,
                    fuertes=analisis.puntos_fuertes,
                    debiles=analisis.puntos_debiles,
                )

        sin_analisis = [c for c in candidatos if c.analisis is None]
        if not sin_analisis:
            return

        try:
            lote = self._analizador.analizar([c.hospedaje for c in sin_analisis])
        except LoteIAError as error:
            logger.warning("No se pudo analizar el lote de candidatos: %s", error)
            return

        por_hospedaje: dict[int, AnalisisHospedajeDTO] = {}
        for item in lote:
            por_hospedaje[item.hospedaje_id] = item

        nuevos = [
            AnalisisHospedaje(
                resumen_ejecutivo=item.resumen_ejecutivo,
                puntos_fuertes=item.puntos_fuertes,
                puntos_debiles=item.puntos_debiles,
                hospedaje_id=item.hospedaje_id,
            )
            for item in por_hospedaje.values()
        ]
        if not nuevos:
            return

        ids = self._repo_analisis.guardar_lote(nuevos)
        for analisis, id_generado in zip(nuevos, ids, strict=True):
            analisis.id = id_generado

        for c in sin_analisis:
            dto = por_hospedaje.get(id_de(c))
            if dto is not None:
                c.analisis = dto

    def _puntuar(self, candidatos: list[Candidato], criterios: CriteriosBusqueda) -> None:
        def id_de(c: Candidato) -> int:
            if c.hospedaje.id is None:
                raise ValueError("El hospedaje del candidato no está persistido")
            return c.hospedaje.id

        analisis_dict = {
            id_de(c): c.analisis for c in candidatos if c.analisis is not None
        }
        try:
            lote = self._puntuador.puntuar(
                [c.hospedaje for c in candidatos], analisis_dict, criterios
            )
        except LoteIAError as error:
            logger.warning("No se pudo puntuar el lote de candidatos: %s", error)
            return

        puntuaciones = {p.hospedaje_id: p for p in lote}
        for c in candidatos:
            p = puntuaciones.get(id_de(c))
            if p is None:
                logger.warning("Sin puntaje para %s; queda al final", c.hospedaje.nombre)
                continue
            c.score_calidad = p.score_calidad
            c.score_cumplimiento = p.score_cumplimiento
            c.requisitos_cumplidos = p.requisitos_cumplidos
            c.requisitos_faltantes = p.requisitos_faltantes
