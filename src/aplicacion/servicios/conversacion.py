"""Servicio de aplicación: motor conversacional hexagonal.

No usa ``input()`` ni ``print()``: recibe texto y devuelve ``TurnoConversacion``.
La CLI y una futura web solo tienen que mostrar ``TurnoConversacion.mensaje``
y enviar la respuesta.
"""

from __future__ import annotations

from datetime import date, timedelta

from src.aplicacion.dto.turno_conversacion import (
    AccionConversacionDTO,
    CampoPendiente,
    ConfiguracionConversacion,
    EstadoConversacion,
    TurnoConversacion,
)
from src.aplicacion.puertos.salida.interpretador_frase import InterpretadorFrase
from src.aplicacion.servicios.aplicar_respuesta import aplicar_respuesta
from src.dominio.constantes import CAMPOS_LIMPIABLES
from src.dominio.entidades.criterios_busqueda import CriteriosBusqueda
from src.dominio.objetos_valor.tipos import BasePresupuesto
from src.dominio.servicios.fechas import (
    error_de_fechas,
    proximo_fin_de_semana,
)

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


def _hay_cambios(antes: CriteriosBusqueda, despues: CriteriosBusqueda) -> bool:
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


class MotorConversacion:
    """Completa y confirma una búsqueda a partir de respuestas libres."""

    def __init__(
        self,
        interpretador: InterpretadorFrase,
        hoy: date | None = None,
        *,
        configuracion: ConfiguracionConversacion | None = None,
    ) -> None:
        self._interpretador = interpretador
        self._hoy = hoy or date.today()
        self._configuracion = configuracion or ConfiguracionConversacion()
        self._criterios: CriteriosBusqueda | None = None
        self._pendiente: CampoPendiente | None = None
        self._intentos = 0
        self._estado = EstadoConversacion.ESPERANDO_RESPUESTA

    def iniciar(self, frase: str) -> TurnoConversacion:
        """Interpreta la frase inicial y devuelve la primera pregunta o el resumen."""
        self._criterios = self._interpretador.interpretar(
            frase, self._hoy.isoformat()
        )
        self._intentos = 0
        self._estado = EstadoConversacion.ESPERANDO_RESPUESTA
        return self._siguiente_turno()

    def responder(self, texto: str) -> TurnoConversacion:
        """Procesa una respuesta libre y devuelve el siguiente turno."""
        if (
            self._criterios is None
            or self._estado != EstadoConversacion.ESPERANDO_RESPUESTA
        ):
            return self._turno_actual()

        pendiente = self._pendiente or CampoPendiente.RESUMEN
        decision = self._interpretador.responder(
            self._criterios,
            texto,
            self._hoy.isoformat(),
            estado=_estado_prompt(pendiente),
            campo_pendiente=(
                pendiente.value if pendiente != CampoPendiente.RESUMEN else None
            ),
            resumen_actual=(
                self._resumen_actual() if pendiente == CampoPendiente.RESUMEN else ""
            ),
        )

        if decision.accion == AccionConversacionDTO.CANCELAR:
            return self._cancelar()

        # Si el usuario CONFIRMA o RECHAZA pero NO estamos en RESUMEN ni PRESUPUESTO,
        # no aplicar los campos del DTO (pueden alucinar datos faltantes).
        # Tratar como intento de aclaración fallido.
        if decision.accion in (
            AccionConversacionDTO.CONFIRMAR,
            AccionConversacionDTO.RECHAZAR,
        ) and pendiente not in (
            CampoPendiente.RESUMEN,
            CampoPendiente.PRESUPUESTO,
        ):
            self._intentos += 1
            if self._intentos >= self._configuracion.max_intentos_aclaracion:
                return self._cancelar(mensaje=self._mensaje_demasiados_intentos())
            error = self._error_de_fechas() if pendiente == CampoPendiente.FECHAS else None
            return TurnoConversacion(
                mensaje=self._mensaje_reintento(pendiente, self._criterios, error),
                estado=EstadoConversacion.ESPERANDO_RESPUESTA,
                especificacion=self._criterios,
                campo_pendiente=pendiente,
            )

        # CONFIRMAR en RESUMEN: confirmación explícita, va a LISTO si datos completos
        if (
            decision.accion == AccionConversacionDTO.CONFIRMAR
            and pendiente == CampoPendiente.RESUMEN
        ):
            # Verificar si faltan datos obligatorios antes de confirmar
            pendiente_tras_aplicar = self._pendiente_actual()
            if pendiente_tras_aplicar is not None:
                # Aún faltan datos: no confirmar, preguntar lo que falte
                self._intentos = 0
                return self._siguiente_turno()
            return self._listo()

        # CONFIRMAR en PRESUPUESTO: aceptar monto sugerido
        if (
            decision.accion == AccionConversacionDTO.CONFIRMAR
            and pendiente == CampoPendiente.PRESUPUESTO
            and self._criterios.presupuesto_sugerido is not None
        ):
            self._criterios = self._criterios.copiar(
                presupuesto_monto=self._criterios.presupuesto_sugerido,
                presupuesto_sugerido=None,
                base_presupuesto=BasePresupuesto.NOCHE,
                moneda_explicita=True,
            )
            self._intentos = 0
            return self._siguiente_turno()

        # RECHAZAR en PRESUPUESTO: repetir la pregunta del presupuesto (ANTES de _hay_cambios)
        if (
            decision.accion == AccionConversacionDTO.RECHAZAR
            and pendiente == CampoPendiente.PRESUPUESTO
        ):
            self._intentos += 1
            if self._intentos >= self._configuracion.max_intentos_aclaracion:
                return self._cancelar(mensaje=self._mensaje_demasiados_intentos())
            return TurnoConversacion(
                mensaje=self._mensaje_reintento(pendiente, self._criterios, None),
                estado=EstadoConversacion.ESPERANDO_RESPUESTA,
                especificacion=self._criterios,
                campo_pendiente=pendiente,
            )

        antes = self._criterios
        despues = aplicar_respuesta(antes, decision)
        if decision.accion == AccionConversacionDTO.SIN_LIMITE:
            despues = despues.copiar(
                presupuesto_monto=None,
                presupuesto_sugerido=None,
            )
        self._criterios = despues

        if decision.accion == AccionConversacionDTO.SIN_LIMITE:
            self._intentos = 0
            return self._siguiente_turno()

        limpiezas = set(decision.campos_a_limpiar) & CAMPOS_LIMPIABLES
        if _hay_cambios(antes, despues) or limpiezas:
            self._intentos = 0
            return self._siguiente_turno()

        self._intentos += 1
        if self._intentos >= self._configuracion.max_intentos_aclaracion:
            return self._cancelar(mensaje=self._mensaje_demasiados_intentos())

        error = self._error_de_fechas() if pendiente == CampoPendiente.FECHAS else None
        return TurnoConversacion(
            mensaje=self._mensaje_reintento(pendiente, self._criterios, error),
            estado=EstadoConversacion.ESPERANDO_RESPUESTA,
            especificacion=self._criterios,
            campo_pendiente=pendiente,
        )

    def _error_de_fechas(self) -> str | None:
        assert self._criterios is not None
        return error_de_fechas(
            self._criterios.fecha_entrada,
            self._criterios.fecha_salida,
            self._hoy,
            self._configuracion.politica_fechas,
        )

    def _siguiente_turno(self) -> TurnoConversacion:
        assert self._criterios is not None
        self._criterios = self._con_defaults(self._criterios)
        pendiente = self._pendiente_actual()
        self._pendiente = pendiente

        if pendiente is None:
            self._pendiente = CampoPendiente.RESUMEN
            return TurnoConversacion(
                mensaje=self._mensaje_resumen(self._criterios),
                estado=EstadoConversacion.ESPERANDO_RESPUESTA,
                especificacion=self._criterios,
                campo_pendiente=CampoPendiente.RESUMEN,
            )

        error = self._error_de_fechas() if pendiente == CampoPendiente.FECHAS else None
        return TurnoConversacion(
            mensaje=self._mensaje_pendiente(pendiente, self._criterios, error),
            estado=EstadoConversacion.ESPERANDO_RESPUESTA,
            especificacion=self._criterios,
            campo_pendiente=pendiente,
        )

    def _pendiente_actual(self) -> CampoPendiente | None:
        assert self._criterios is not None
        if not self._criterios.ciudad.strip():
            return CampoPendiente.DESTINO
        if self._error_de_fechas() is not None:
            return CampoPendiente.FECHAS
        # Primero se propone/acepta el monto (con la moneda por defecto visible);
        # solo se pregunta la moneda cuando hay un monto explícito sin moneda.
        if (
            self._criterios.presupuesto_monto is None
            and self._criterios.presupuesto_sugerido is not None
        ):
            return CampoPendiente.PRESUPUESTO
        # Caso especial: había monto con moneda implícita, usuario especificó moneda
        # y el interpretador devolvió un sugerido -> preguntar por el monto
        if (
            self._criterios.presupuesto_monto is not None
            and self._criterios.moneda_explicita
            and self._criterios.presupuesto_sugerido is not None
        ):
            return CampoPendiente.PRESUPUESTO
        if (
            self._criterios.presupuesto_monto is not None
            and not self._criterios.moneda_explicita
        ):
            return CampoPendiente.MONEDA
        return None

    def _con_defaults(self, criterios: CriteriosBusqueda) -> CriteriosBusqueda:
        """Rellena defaults visibles; el resumen final siempre los confirma."""
        config = self._configuracion
        cambios: dict[str, object] = {}
        if criterios.adultos is None:
            cambios["adultos"] = config.adultos_por_defecto
        if criterios.ninos is None:
            cambios["ninos"] = config.ninos_por_defecto
        if criterios.mascotas is None:
            cambios["mascotas"] = config.mascotas_por_defecto

        if criterios.fecha_entrada is None and criterios.fecha_salida is None:
            entrada, salida = proximo_fin_de_semana(self._hoy)
            cambios["fecha_entrada"] = entrada
            cambios["fecha_salida"] = salida
        elif criterios.fecha_entrada is None and criterios.fecha_salida is not None:
            cambios["fecha_entrada"] = criterios.fecha_salida - timedelta(
                days=config.noches_por_defecto
            )
        elif criterios.fecha_salida is None and criterios.fecha_entrada is not None:
            cambios["fecha_salida"] = criterios.fecha_entrada + timedelta(
                days=config.noches_por_defecto
            )

        if cambios:
            return criterios.copiar(**cambios)
        return criterios

    def _listo(self) -> TurnoConversacion:
        self._estado = EstadoConversacion.LISTO
        return TurnoConversacion(
            mensaje=self._mensaje_listo(),
            estado=EstadoConversacion.LISTO,
            especificacion=self._criterios,
        )

    def _cancelar(self, mensaje: str | None = None) -> TurnoConversacion:
        self._estado = EstadoConversacion.CANCELADA
        return TurnoConversacion(
            mensaje=mensaje or self._mensaje_cancelado(),
            estado=EstadoConversacion.CANCELADA,
            especificacion=None,
        )

    def _turno_actual(self) -> TurnoConversacion:
        if self._estado == EstadoConversacion.LISTO:
            return TurnoConversacion(
                mensaje=self._mensaje_listo(),
                estado=self._estado,
                especificacion=self._criterios,
            )
        if self._estado == EstadoConversacion.CANCELADA:
            return TurnoConversacion(
                mensaje=self._mensaje_cancelado(), estado=self._estado
            )
        if self._criterios is None:
            return TurnoConversacion(
                mensaje=self._mensaje_no_iniciada(),
                estado=EstadoConversacion.CANCELADA,
            )
        return self._siguiente_turno()

    # ---- Mensajes de presentación (delegados a presentacion_conversacion) ----

    def _mensaje_pendiente(
        self,
        campo: CampoPendiente,
        criterios: CriteriosBusqueda,
        error: str | None,
    ) -> str:
        from src.aplicacion.presentacion.conversacion import mensaje_pendiente

        return mensaje_pendiente(campo, criterios, error)

    def _mensaje_resumen(self, criterios: CriteriosBusqueda) -> str:
        from src.aplicacion.presentacion.conversacion import mensaje_resumen

        return mensaje_resumen(criterios)

    def _mensaje_reintento(
        self,
        campo: CampoPendiente,
        criterios: CriteriosBusqueda,
        error: str | None,
    ) -> str:
        from src.aplicacion.presentacion.conversacion import mensaje_reintento

        return mensaje_reintento(campo, criterios, error)

    def _mensaje_cancelado(self) -> str:
        from src.aplicacion.presentacion.conversacion import mensaje_cancelado

        return mensaje_cancelado()

    def _mensaje_listo(self) -> str:
        from src.aplicacion.presentacion.conversacion import mensaje_listo

        return mensaje_listo()

    def _mensaje_demasiados_intentos(self) -> str:
        from src.aplicacion.presentacion.conversacion import (
            mensaje_demasiados_intentos,
        )

        return mensaje_demasiados_intentos()

    def _mensaje_no_iniciada(self) -> str:
        from src.aplicacion.presentacion.conversacion import mensaje_no_iniciada

        return mensaje_no_iniciada()

    def _resumen_actual(self) -> str:
        from src.aplicacion.presentacion.conversacion import resumen

        assert self._criterios is not None
        return resumen(self._criterios)
