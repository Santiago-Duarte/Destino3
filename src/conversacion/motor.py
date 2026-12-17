"""Motor conversacional de la búsqueda.

No usa ``input()`` ni ``print()``: recibe texto y devuelve ``Turno``. La CLI y
una futura web solo tienen que mostrar ``Turno.mensaje`` y enviar la respuesta.
"""

from datetime import date, timedelta
from typing import Protocol

from src.config import settings
from src.conversacion.fechas import error_de_fechas, proximo_fin_de_semana
from src.conversacion.modelos import CampoPendiente, EstadoConversacion, Turno
from src.conversacion.presentacion import (
    mensaje_cancelado,
    mensaje_demasiados_intentos,
    mensaje_listo,
    mensaje_no_iniciada,
    mensaje_pendiente,
    mensaje_reintento,
    mensaje_resumen,
    resumen,
)
from src.models.busqueda import EspecificacionBusqueda
from src.models.interpretacion import AccionConversacion, RespuestaConversacion
from src.models.tipos import BasePresupuesto
from src.services.interpretador_ia import aplicar_respuesta

_CAMPOS_COMPARABLES = (
    "ciudad",
    "pais",
    "fecha_entrada",
    "fecha_salida",
    "adultos",
    "ninos",
    "mascotas",
    "presupuesto_monto",
    "presupuesto_sugerido",
    "moneda",
    "moneda_explicita",
    "base_presupuesto",
    "preferencias",
    "max_distancia_km",
    "punto_referencia",
    "estrellas_minimas",
    "desayuno_incluido",
    "tipo_alojamiento",
    "rating_minimo",
)


def _hay_cambios(
        antes: EspecificacionBusqueda,
        despues: EspecificacionBusqueda,
) -> bool:
    return any(
        getattr(antes, campo) != getattr(despues, campo)
        for campo in _CAMPOS_COMPARABLES
    )


def _estado_prompt(pendiente: CampoPendiente) -> str:
    if pendiente == CampoPendiente.RESUMEN:
        return "resumen"
    if pendiente == CampoPendiente.PRESUPUESTO:
        return "presupuesto_sugerido"
    return "aclarando"


class Interpretador(Protocol):
    """Contrato mínimo que necesita el motor; la IA real lo implementa."""

    def interpretar(
            self,
            frase: str,
            hoy: date | None = None,
    ) -> EspecificacionBusqueda: ...

    def responder(
            self,
            espec: EspecificacionBusqueda,
            respuesta: str,
            hoy: date | None = None,
            *,
            estado: str = "aclarando",
            campo_pendiente: str | None = None,
            resumen_actual: str = "",
    ) -> RespuestaConversacion: ...


class MotorConversacion:
    """Completa y confirma una búsqueda a partir de respuestas libres."""

    def __init__(
            self,
            interpretador: Interpretador,
            hoy: date | None = None,
    ) -> None:
        self._interpretador = interpretador
        self._hoy = hoy or date.today()
        self._espec: EspecificacionBusqueda | None = None
        self._pendiente: CampoPendiente | None = None
        self._intentos = 0
        self._estado = EstadoConversacion.ESPERANDO_RESPUESTA

    def iniciar(self, frase: str) -> Turno:
        """Interpreta la frase inicial y devuelve la primera pregunta o el resumen."""
        self._espec = self._interpretador.interpretar(frase, self._hoy)
        self._intentos = 0
        self._estado = EstadoConversacion.ESPERANDO_RESPUESTA
        return self._siguiente_turno()

    def responder(self, texto: str) -> Turno:
        """Procesa una respuesta libre y devuelve el siguiente turno."""
        if self._espec is None or self._estado != EstadoConversacion.ESPERANDO_RESPUESTA:
            return self._turno_actual()

        pendiente = self._pendiente or CampoPendiente.RESUMEN
        decision = self._interpretador.responder(
            self._espec,
            texto,
            self._hoy,
            estado=_estado_prompt(pendiente),
            campo_pendiente=(
                pendiente.value if pendiente != CampoPendiente.RESUMEN else None
            ),
            resumen_actual=(
                resumen(self._espec) if pendiente == CampoPendiente.RESUMEN else ""
            ),
        )

        if decision.accion_es(AccionConversacion.CANCELAR):
            return self._cancelar()

        antes = self._espec
        despues = aplicar_respuesta(antes, decision)
        if decision.accion_es(AccionConversacion.SIN_LIMITE):
            despues = despues.model_copy(update={
                "presupuesto_monto": None,
                "presupuesto_sugerido": None,
            })
        self._espec = despues

        if decision.accion_es(AccionConversacion.SIN_LIMITE):
            self._intentos = 0
            return self._siguiente_turno()

        if _hay_cambios(antes, despues) or decision.campos_a_limpiar:
            self._intentos = 0
            return self._siguiente_turno()

        if (
                decision.accion_es(AccionConversacion.CONFIRMAR)
                and pendiente == CampoPendiente.PRESUPUESTO
                and self._espec.presupuesto_sugerido is not None
        ):
            self._espec = self._espec.model_copy(update={
                "presupuesto_monto": self._espec.presupuesto_sugerido,
                "presupuesto_sugerido": None,
                "base_presupuesto": BasePresupuesto.NOCHE,
                # El monto sugerido ya se mostró en la moneda por defecto;
                # aceptarlo confirma también esa moneda.
                "moneda_explicita": True,
            })
            self._intentos = 0
            return self._siguiente_turno()

        if (
                decision.accion_es(AccionConversacion.CONFIRMAR)
                and pendiente == CampoPendiente.RESUMEN
        ):
            return self._listo()

        self._intentos += 1
        if self._intentos >= settings.MAX_INTENTOS_ACLARACION:
            return self._cancelar(mensaje=mensaje_demasiados_intentos())

        error = (
            error_de_fechas(self._espec, self._hoy)
            if pendiente == CampoPendiente.FECHAS
            else None
        )
        return Turno(
            mensaje=mensaje_reintento(pendiente, self._espec, error),
            estado=EstadoConversacion.ESPERANDO_RESPUESTA,
            especificacion=self._espec,
            campo_pendiente=pendiente,
        )

    def _siguiente_turno(self) -> Turno:
        assert self._espec is not None
        self._espec = self._con_defaults(self._espec)
        pendiente = self._pendiente_actual()
        self._pendiente = pendiente

        if pendiente is None:
            self._pendiente = CampoPendiente.RESUMEN
            return Turno(
                mensaje=mensaje_resumen(self._espec),
                estado=EstadoConversacion.ESPERANDO_RESPUESTA,
                especificacion=self._espec,
                campo_pendiente=CampoPendiente.RESUMEN,
            )

        error = (
            error_de_fechas(self._espec, self._hoy)
            if pendiente == CampoPendiente.FECHAS
            else None
        )
        return Turno(
            mensaje=mensaje_pendiente(pendiente, self._espec, error),
            estado=EstadoConversacion.ESPERANDO_RESPUESTA,
            especificacion=self._espec,
            campo_pendiente=pendiente,
        )

    def _pendiente_actual(self) -> CampoPendiente | None:
        assert self._espec is not None
        if not self._espec.ciudad.strip():
            return CampoPendiente.DESTINO
        if error_de_fechas(self._espec, self._hoy) is not None:
            return CampoPendiente.FECHAS
        # Primero se propone/acepta el monto (con la moneda por defecto visible);
        # solo se pregunta la moneda cuando hay un monto explícito sin moneda.
        if (
                self._espec.presupuesto_monto is None
                and self._espec.presupuesto_sugerido is not None
        ):
            return CampoPendiente.PRESUPUESTO
        if (
                self._espec.presupuesto_monto is not None
                and not self._espec.moneda_explicita
        ):
            return CampoPendiente.MONEDA
        return None

    def _con_defaults(self, espec: EspecificacionBusqueda) -> EspecificacionBusqueda:
        """Rellena defaults visibles; el resumen final siempre los confirma."""
        cambios: dict[str, object] = {}
        if espec.adultos is None:
            cambios["adultos"] = settings.ADULTOS_POR_DEFECTO
        if espec.ninos is None:
            cambios["ninos"] = settings.NINOS_POR_DEFECTO
        if espec.mascotas is None:
            cambios["mascotas"] = settings.MASCOTAS_POR_DEFECTO

        if espec.fecha_entrada is None and espec.fecha_salida is None:
            entrada, salida = proximo_fin_de_semana(self._hoy)
            cambios["fecha_entrada"] = entrada
            cambios["fecha_salida"] = salida
        elif espec.fecha_entrada is None and espec.fecha_salida is not None:
            cambios["fecha_entrada"] = espec.fecha_salida - timedelta(
                days=settings.NOCHES_POR_DEFECTO
            )
        elif espec.fecha_salida is None and espec.fecha_entrada is not None:
            cambios["fecha_salida"] = espec.fecha_entrada + timedelta(
                days=settings.NOCHES_POR_DEFECTO
            )

        return espec.model_copy(update=cambios) if cambios else espec

    def _listo(self) -> Turno:
        self._estado = EstadoConversacion.LISTO
        return Turno(
            mensaje=mensaje_listo(),
            estado=EstadoConversacion.LISTO,
            especificacion=self._espec,
        )

    def _cancelar(self, mensaje: str | None = None) -> Turno:
        self._estado = EstadoConversacion.CANCELADA
        return Turno(
            mensaje=mensaje or mensaje_cancelado(),
            estado=EstadoConversacion.CANCELADA,
            especificacion=None,
        )

    def _turno_actual(self) -> Turno:
        if self._estado == EstadoConversacion.LISTO:
            return Turno(
                mensaje=mensaje_listo(),
                estado=self._estado,
                especificacion=self._espec,
            )
        if self._estado == EstadoConversacion.CANCELADA:
            return Turno(mensaje=mensaje_cancelado(), estado=self._estado)
        if self._espec is None:
            return Turno(
                mensaje=mensaje_no_iniciada(),
                estado=EstadoConversacion.CANCELADA,
            )
        return self._siguiente_turno()
