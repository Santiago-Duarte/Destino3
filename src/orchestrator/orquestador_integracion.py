import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, cast

from src.config import settings
from src.exceptions import LoteIAError
from src.models.analisis import Analisis
from src.models.busqueda import EspecificacionBusqueda
from src.models.destino import Destino
from src.models.hospedaje import Hospedaje
from src.repositories.analisis_ia_repository import AnalisisIARepository
from src.repositories.destino_repository import DestinoRepository
from src.repositories.hospedaje_repository import HospedajeRepository
from src.services.buscador_serpapi import buscar_hospedajes
from src.services.distancias import aplicar_distancias
from src.services.evaluador_ia import EvaluadorIA
from src.services.filtros import preseleccionar_candidatos_detallado
from src.services.geocodificador import geocodificar, geocodificar_punto

logger = logging.getLogger(__name__)


@dataclass
class Candidato:
    hospedaje: Hospedaje
    analisis: Analisis | None = None
    score_calidad: int | None = None
    score_cumplimiento: int | None = None
    requisitos_cumplidos: list[str] = field(default_factory=list)
    requisitos_faltantes: list[str] = field(default_factory=list)


@dataclass
class ResultadoBusqueda:
    especificacion: EspecificacionBusqueda
    candidatos: list[Candidato]  # ya rankeados
    sin_precio: list[Hospedaje] = field(default_factory=list)
    sin_precio_omitidos: int = 0
    descartados_por_filtros: int = 0
    descartes_por_motivo: dict[str, int] = field(default_factory=dict)
    hoteles_encontrados: int = 0

    def mejores(self, cantidad: int | None = None) -> list[Candidato]:
        """Devuelve el top de candidatos puntuados.

        Con preferencias blandas, un candidato entra si la IA reportó al menos
        un requisito cumplido o si su score es suficientemente alto. Los
        filtros duros ya se aplicaron antes de llamar a la IA.
        """
        cantidad = settings.TOP_RESULTADOS if cantidad is None else cantidad
        puntuados = [
            candidato for candidato in self.candidatos
            if candidato.score_cumplimiento is not None
        ]
        if self.especificacion.tiene_preferencias():
            filtrados = []
            for candidato in puntuados:
                score = candidato.score_cumplimiento
                if candidato.requisitos_cumplidos or (
                        score is not None
                        and score >= settings.SCORE_CUMPLIMIENTO_MINIMO
                ):
                    filtrados.append(candidato)
            puntuados = filtrados
        return puntuados[:cantidad]


def _id_de(candidato: Candidato) -> int:
    """Los candidatos ya persistidos deben tener id para analizarse."""
    if candidato.hospedaje.id is None:
        raise ValueError("El hospedaje del candidato no está persistido")
    return candidato.hospedaje.id


def rankear_candidatos(candidatos: list[Candidato]) -> list[Candidato]:
    """Cumplimiento, calidad y, como desempate, el precio total más bajo."""
    def clave(candidato: Candidato) -> tuple:
        precio = (
            candidato.hospedaje.precio_total
            if candidato.hospedaje.precio_total is not None
            else candidato.hospedaje.precio_noche
        )
        return (
            candidato.score_cumplimiento is not None,
            candidato.score_cumplimiento or 0,
            candidato.score_calidad or 0,
            # Con ``reverse=True`` los precios conocidos deben ir primero.
            precio is not None,
            -(precio if precio is not None else Decimal(0)),
        )

    return sorted(candidatos, key=clave, reverse=True)


class OrquestadorIntegracion:

    def __init__(
            self,
            buscar_hospedajes: Callable[
                [EspecificacionBusqueda], list[Hospedaje]
            ] = buscar_hospedajes,
            hospedajes_repo: HospedajeRepository | None = None,
            analisis_repo: AnalisisIARepository | None = None,
            evaluador: EvaluadorIA | None = None,
            destino_repo: DestinoRepository | None = None,
            geocodificar: Callable[
                [str, str], tuple[float, float] | None
            ] = geocodificar,
            geocodificar_punto: Callable[
                [str, str, str], tuple[float, float] | None
            ] = geocodificar_punto,
            caso_de_uso: object | None = None,
    ) -> None:
        self._buscar_hospedajes = buscar_hospedajes
        self._hospedajes_repo = hospedajes_repo
        self._analisis_repo = analisis_repo
        self._evaluador = evaluador
        self._destino_repo = destino_repo
        self._geocodificar = geocodificar
        self._geocodificar_punto = geocodificar_punto
        # Fachada transitoria: cuando se inyecta el caso de uso hexagonal,
        # ``buscar`` delega en él y no ejecuta el flujo legacy.
        self._caso_de_uso = caso_de_uso

    def buscar(self, espec: EspecificacionBusqueda) -> ResultadoBusqueda:
        if self._caso_de_uso is not None:
            from src.infraestructura.persistencia.postgres.mapeadores import (
                criterios_desde_especificacion,
            )

            caso_de_uso = cast(Any, self._caso_de_uso)
            return cast(
                "ResultadoBusqueda",
                caso_de_uso.buscar(criterios_desde_especificacion(espec)),
            )

        hospedajes = self._buscar_hospedajes(espec)
        if not hospedajes:
            return ResultadoBusqueda(espec, [])

        # Las distancias necesitan el punto de referencia, pero no la BD.
        self._calcular_distancias(hospedajes, espec)

        candidatos_hospedajes, sin_precio, descartes_por_motivo = (
            preseleccionar_candidatos_detallado(hospedajes, espec)
        )
        descartados = sum(descartes_por_motivo.values())
        encontrados = len(hospedajes)
        if descartados:
            logger.info(
                "Se descartaron %s hoteles por filtros duros: %s",
                descartados, descartes_por_motivo,
            )
        omitidos = max(0, len(sin_precio) - settings.MAX_SIN_PRECIO)

        # Solo se persiste lo que sobrevivió a los filtros; el recorte de
        # ``sin_precio`` es solo de presentación.
        sobrevivientes = candidatos_hospedajes + sin_precio
        if sobrevivientes:
            repositorio_hospedajes = self._hospedajes_repo or HospedajeRepository()
            for hospedaje, id_generado in zip(
                    sobrevivientes,
                    repositorio_hospedajes.guardar_lote(sobrevivientes),
                    strict=True,
            ):
                hospedaje.id = id_generado

        sin_precio_mostrados = sin_precio[: settings.MAX_SIN_PRECIO]

        if not candidatos_hospedajes:
            if sin_precio:
                logger.warning(
                    "Ningún hotel tiene tarifa verificable; se listan aparte."
                )
            else:
                logger.warning(
                    "Ningún hotel pasó los filtros duros de la búsqueda."
                )
            return ResultadoBusqueda(
                espec, [], sin_precio_mostrados, omitidos, descartados,
                descartes_por_motivo, encontrados,
            )

        candidatos = [
            Candidato(hospedaje=hospedaje)
            for hospedaje in candidatos_hospedajes
        ]

        self._completar_analisis(candidatos)
        self._puntuar(candidatos, espec)
        return ResultadoBusqueda(
            espec,
            rankear_candidatos(candidatos),
            sin_precio_mostrados,
            omitidos,
            descartados,
            descartes_por_motivo,
            encontrados,
        )

    def _calcular_distancias(
            self,
            hospedajes: list[Hospedaje],
            espec: EspecificacionBusqueda,
    ) -> None:
        """Completa distancia y tiempos desde el punto de referencia (o centro si no hay).

        Si la especificación tiene `punto_referencia`, se intenta geocodificar ese
        punto específico. Si falla o no se especifica, se usa el centro de la ciudad.
        La falta de coordenadas no rompe el flujo principal.
        """
        try:
            coordenadas_origen, punto_usado = self._coordenadas_origen(espec)
        except Exception as error:
            logger.warning(
                "No se pudieron resolver las coordenadas de origen: %s",
                type(error).__name__,
            )
            return

        if coordenadas_origen is None:
            return
        aplicar_distancias(hospedajes, coordenadas_origen)

        # Guardar en la especificación qué punto se usó para que el evaluador y CLI lo sepan
        espec.punto_referencia_usado = punto_usado

    def _coordenadas_origen(
            self,
            espec: EspecificacionBusqueda,
    ) -> tuple[tuple[float, float] | None, str | None]:
        """Devuelve ``(coordenadas, descripcion_punto_usado)``.

        Prioridad:
        1. Si espec.punto_referencia existe → geocodifica ese punto; guarda en BD.
        2. Si destino ya tiene referencia guardada y coincide → úsala.
        3. Si destino tiene centro guardado → úsalo.
        4. Geocodifica centro de la ciudad; guarda en BD.
        """
        repositorio = self._destino_repo or DestinoRepository()
        destino: Destino | None = repositorio.obtener_por_ciudad_pais(
            espec.ciudad, espec.pais
        )
        if destino is None:
            return (None, None)

        # 1. Usuario pidió un punto específico en esta búsqueda
        if espec.punto_referencia:
            # Si ya tenemos este punto guardado y coincide, úsalo
            if (destino.tiene_referencia()
                    and destino.punto_referencia_usado
                    and destino.punto_referencia_usado.lower() == espec.punto_referencia.lower()):
                ref = destino.coordenadas_referencia()
                if ref is not None:
                    return (ref, espec.punto_referencia)

            # Geocodificar el punto específico
            coordenadas = self._geocodificar_punto(
                espec.punto_referencia, espec.ciudad, espec.pais
            )
            if coordenadas is not None and destino.id is not None:
                repositorio.actualizar_coordenadas_referencia(
                    destino.id, coordenadas[0], coordenadas[1], espec.punto_referencia
                )
            return (coordenadas, espec.punto_referencia)

        # 2. No hay punto específico: si ya hay referencia guardada de búsquedas previas, NO la usamos
        #    (el usuario no la pidió ahora). Usamos el centro.
        #    Esto evita mezclar distancias de "cerca del metro" con búsquedas genéricas.

        # 3. Centro de la ciudad ya guardado
        centro = destino.coordenadas()
        if centro is not None:
            return (centro, "centro de la ciudad")

        # 4. Geocodificar centro
        centro = self._geocodificar(espec.ciudad, espec.pais)
        if centro is not None and destino.id is not None:
            repositorio.actualizar_coordenadas(
                destino.id, centro[0], centro[1]
            )
        return (centro, "centro de la ciudad")

    def _completar_analisis(self, candidatos: list[Candidato]) -> None:
        repositorio = self._analisis_repo or AnalisisIARepository()
        guardados = repositorio.obtener_por_hospedajes(
            [_id_de(candidato) for candidato in candidatos]
        )
        for candidato in candidatos:
            candidato.analisis = guardados.get(_id_de(candidato))

        sin_analisis = [
            candidato for candidato in candidatos
            if candidato.analisis is None
        ]
        if not sin_analisis:
            return

        try:
            lote = self._obtener_evaluador().analizar(
                [candidato.hospedaje for candidato in sin_analisis]
            )
        except LoteIAError as error:
            # Sin análisis la búsqueda sigue: esos candidatos se puntúan con sus datos crudos.
            logger.warning("No se pudo analizar el lote de candidatos: %s", error)
            return

        esperados = {_id_de(candidato) for candidato in sin_analisis}
        por_hospedaje: dict[int, Analisis] = {}
        for item in lote.analisis:
            if item.hospedaje_id in esperados:
                # Si el modelo repite un id, gana la última respuesta válida.
                por_hospedaje[item.hospedaje_id] = Analisis.desde_ia(item)

        nuevos = list(por_hospedaje.values())
        if not nuevos:
            return

        ids_generados = repositorio.guardar_lote(nuevos)
        for analisis, id_generado in zip(nuevos, ids_generados, strict=True):
            analisis.id = id_generado

        guardados.update(por_hospedaje)
        for candidato in sin_analisis:
            candidato.analisis = guardados.get(_id_de(candidato))

    def _puntuar(self, candidatos: list[Candidato], espec: EspecificacionBusqueda) -> None:
        try:
            lote = self._obtener_evaluador().puntuar(
                [candidato.hospedaje for candidato in candidatos],
                {_id_de(candidato): candidato.analisis
                 for candidato in candidatos if candidato.analisis is not None},
                espec,
            )
        except LoteIAError as error:
            # Sin puntaje la búsqueda sigue: queda el orden local por calificación.
            logger.warning("No se pudo puntuar el lote de candidatos: %s", error)
            return

        puntuaciones = {puntuacion.hospedaje_id: puntuacion
                        for puntuacion in lote.puntuaciones}

        for candidato in candidatos:
            puntuacion = puntuaciones.get(_id_de(candidato))
            if puntuacion is None:
                logger.warning(
                    "Sin puntaje para %s; queda al final del ranking",
                    candidato.hospedaje.nombre,
                )
                continue
            candidato.score_calidad = puntuacion.score_calidad
            candidato.score_cumplimiento = puntuacion.score_cumplimiento
            candidato.requisitos_cumplidos = puntuacion.requisitos_cumplidos
            candidato.requisitos_faltantes = puntuacion.requisitos_faltantes

    def _obtener_evaluador(self) -> EvaluadorIA:
        if self._evaluador is None:
            self._evaluador = EvaluadorIA()
        return self._evaluador
