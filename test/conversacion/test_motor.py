"""Tests para el motor conversacional hexagonal."""

import unittest
from datetime import date
from decimal import Decimal

from src.aplicacion.dto.respuesta_conversacion import RespuestaConversacionDTO
from src.aplicacion.dto.turno_conversacion import (
    AccionConversacionDTO,
    CampoPendiente,
    ConfiguracionConversacion,
    EstadoConversacion,
)
from src.aplicacion.servicios.conversacion import MotorConversacion
from src.dominio.entidades.criterios_busqueda import CriteriosBusqueda
from src.dominio.objetos_valor.moneda import Moneda
from src.dominio.objetos_valor.tipos import BasePresupuesto

HOY = date(2026, 11, 25)  # miércoles


def criterios(**cambios) -> CriteriosBusqueda:
    datos = {
        "ciudad": "Medellin",
        "pais": "Colombia",
        "fecha_entrada": date(2026, 12, 4),
        "fecha_salida": date(2026, 12, 6),
        "adultos": 2,
        "ninos": 0,
        "mascotas": False,
        "presupuesto_monto": Decimal("100"),
        "presupuesto_sugerido": None,
        "moneda": Moneda("USD"),
        "moneda_explicita": True,
        "base_presupuesto": BasePresupuesto.NOCHE,
        "preferencias": "cerca del metro",
        "max_distancia_km": None,
        "punto_referencia": None,
        "estrellas_minimas": None,
        "desayuno_incluido": None,
        "tipo_alojamiento": None,
        "rating_minimo": None,
        "avisos": [],
        "punto_referencia_usado": None,
    }
    datos.update(cambios)
    if isinstance(datos["moneda"], str):
        datos["moneda"] = Moneda(datos["moneda"])
    if isinstance(datos["base_presupuesto"], str):
        datos["base_presupuesto"] = BasePresupuesto(datos["base_presupuesto"])
    return CriteriosBusqueda(**datos)


def respuesta(accion: str = "cambiar", **cambios) -> RespuestaConversacionDTO:
    return RespuestaConversacionDTO(
        accion=AccionConversacionDTO(accion),
        **cambios,
    )


class InterpretadorFalso:
    """Devuelve decisiones preparadas y guarda el contexto de cada turno."""

    def __init__(self, inicial=None, *respuestas):
        self.inicial = inicial if inicial is not None else criterios()
        self.respuestas = list(respuestas)
        self.llamadas: list[tuple[str, str]] = []
        self.contextos: list[dict] = []

    def interpretar(self, frase: str, hoy: str) -> CriteriosBusqueda:
        self.llamadas.append(("interpretar", frase))
        return self.inicial

    def responder(
        self, criterios_actuales: CriteriosBusqueda, texto: str, hoy: str, **kwargs
    ) -> RespuestaConversacionDTO:
        self.llamadas.append(("responder", texto))
        self.contextos.append(kwargs)
        if self.respuestas:
            return self.respuestas.pop(0)
        return respuesta("sin_entender")


class TestMotorConversacion(unittest.TestCase):

    def _motor(
        self,
        inicial=None,
        *respuestas,
        configuracion: ConfiguracionConversacion | None = None,
    ) -> MotorConversacion:
        self.interpretador = InterpretadorFalso(inicial, *respuestas)
        return MotorConversacion(
            self.interpretador, hoy=HOY, configuracion=configuracion
        )

    def test_iniciar_con_todo_completo_muestra_el_resumen_y_pide_confirmacion(self):
        motor = self._motor(criterios())

        turno = motor.iniciar("hoteles en Medellin")

        self.assertEqual(turno.estado, EstadoConversacion.ESPERANDO_RESPUESTA)
        self.assertEqual(turno.campo_pendiente, CampoPendiente.RESUMEN)
        self.assertIn("Destino: Medellin, Colombia", turno.mensaje)
        self.assertIn("¿Busco así?", turno.mensaje)
        self.assertEqual(self.interpretador.llamadas, [
            ("interpretar", "hoteles en Medellin")
        ])

    def test_falta_el_destino_y_lo_pregunta(self):
        motor = self._motor(criterios(ciudad=""))

        turno = motor.iniciar("hoteles")

        self.assertEqual(turno.campo_pendiente, CampoPendiente.DESTINO)
        self.assertIn("¿A qué destino", turno.mensaje)

    def test_aplica_los_defaults_y_los_muestra_en_el_resumen(self):
        motor = self._motor(criterios(
            fecha_entrada=None,
            fecha_salida=None,
            adultos=None,
            ninos=None,
            mascotas=None,
        ))

        turno = motor.iniciar("hoteles en Medellin")

        self.assertEqual(turno.especificacion.fecha_entrada, date(2026, 11, 27))
        self.assertEqual(turno.especificacion.fecha_salida, date(2026, 11, 29))
        self.assertIn("2 adultos, 0 niños, sin mascotas", turno.mensaje)

    def test_una_respuesta_puede_completar_varios_datos(self):
        motor = self._motor(
            criterios(ciudad=""),
            respuesta(ciudad="Cartagena", adultos=4),
        )

        motor.iniciar("hoteles")
        turno = motor.responder("en Cartagena para 4 adultos")

        self.assertEqual(turno.campo_pendiente, CampoPendiente.RESUMEN)
        self.assertEqual(turno.especificacion.ciudad, "Cartagena")
        self.assertEqual(turno.especificacion.adultos, 4)
        self.assertIn("Cartagena", turno.mensaje)
        self.assertIn("4 adultos", turno.mensaje)

    def test_confirmar_con_dale_termina_listo(self):
        motor = self._motor(criterios(), respuesta("confirmar"))

        motor.iniciar("hoteles en Medellin")
        turno = motor.responder("dale")

        self.assertEqual(turno.estado, EstadoConversacion.LISTO)
        self.assertEqual(turno.especificacion.ciudad, "Medellin")

    def test_un_no_no_cancela_y_vuelve_a_preguntar(self):
        motor = self._motor(
            criterios(),
            respuesta("rechazar"),
            respuesta("cancelar"),
        )

        motor.iniciar("hoteles en Medellin")
        turno = motor.responder("no")

        self.assertEqual(turno.estado, EstadoConversacion.ESPERANDO_RESPUESTA)
        self.assertEqual(turno.campo_pendiente, CampoPendiente.RESUMEN)
        self.assertIn("Dímelo con tus palabras", turno.mensaje)

        turno = motor.responder("cancela")

        self.assertEqual(turno.estado, EstadoConversacion.CANCELADA)
        self.assertIsNone(turno.especificacion)

    def test_cancelar_explicito_termina(self):
        motor = self._motor(criterios(), respuesta("cancelar"))

        motor.iniciar("hoteles en Medellin")
        turno = motor.responder("olvídalo")

        self.assertEqual(turno.estado, EstadoConversacion.CANCELADA)
        self.assertIn("cancelada", turno.mensaje.lower())

    def test_cambiar_en_el_resumen_muestra_el_resumen_actualizado(self):
        motor = self._motor(
            criterios(),
            respuesta(ciudad="Cartagena"),
            respuesta("confirmar"),
        )

        motor.iniciar("hoteles en Medellin")
        turno = motor.responder("mejor en Cartagena")

        self.assertEqual(turno.campo_pendiente, CampoPendiente.RESUMEN)
        self.assertIn("Cartagena", turno.mensaje)

        turno = motor.responder("sí")

        self.assertEqual(turno.estado, EstadoConversacion.LISTO)
        self.assertEqual(turno.especificacion.ciudad, "Cartagena")

    def test_presupuesto_vago_acepta_el_maximo_sugerido(self):
        motor = self._motor(
            criterios(presupuesto_monto=None, presupuesto_sugerido=80),
            respuesta("confirmar"),
        )

        turno = motor.iniciar("hoteles baratos en Medellin")

        self.assertEqual(turno.campo_pendiente, CampoPendiente.PRESUPUESTO)
        self.assertIn("máximo razonable", turno.mensaje)

        turno = motor.responder("dale, me sirve")

        self.assertEqual(turno.campo_pendiente, CampoPendiente.RESUMEN)
        self.assertEqual(turno.especificacion.presupuesto_monto, Decimal("80"))
        self.assertIsNone(turno.especificacion.presupuesto_sugerido)
        self.assertEqual(
            turno.especificacion.base_presupuesto,
            BasePresupuesto.NOCHE,
        )

    def test_presupuesto_vago_acepta_otro_monto(self):
        motor = self._motor(
            criterios(presupuesto_monto=None, presupuesto_sugerido=80),
            respuesta(presupuesto_monto=120),
        )

        motor.iniciar("hoteles baratos en Medellin")
        turno = motor.responder("mejor 120")

        self.assertEqual(turno.campo_pendiente, CampoPendiente.RESUMEN)
        self.assertEqual(turno.especificacion.presupuesto_monto, Decimal("120"))
        self.assertIsNone(turno.especificacion.presupuesto_sugerido)

    def test_presupuesto_vago_permite_buscar_sin_limite(self):
        motor = self._motor(
            criterios(presupuesto_monto=None, presupuesto_sugerido=80),
            respuesta("sin_limite"),
        )

        motor.iniciar("hoteles baratos en Medellin")
        turno = motor.responder("sin límite")

        self.assertEqual(turno.campo_pendiente, CampoPendiente.RESUMEN)
        self.assertIsNone(turno.especificacion.presupuesto_monto)
        self.assertIsNone(turno.especificacion.presupuesto_sugerido)
        self.assertIn("sin límite", turno.mensaje)

    def test_presupuesto_vago_rechazado_repite_la_pregunta(self):
        motor = self._motor(
            criterios(presupuesto_monto=None, presupuesto_sugerido=80),
            respuesta("rechazar"),
        )

        motor.iniciar("hoteles baratos en Medellin")
        turno = motor.responder("no")

        self.assertEqual(turno.campo_pendiente, CampoPendiente.PRESUPUESTO)
        self.assertIn("No me quedó claro", turno.mensaje)
        self.assertIn("máximo razonable", turno.mensaje)

    def test_limpiar_mascotas_desde_el_resumen(self):
        motor = self._motor(
            criterios(mascotas=True),
            respuesta(campos_a_limpiar=["mascotas"]),
        )

        motor.iniciar("hoteles en Medellin")
        turno = motor.responder("quita las mascotas")

        self.assertEqual(turno.campo_pendiente, CampoPendiente.RESUMEN)
        self.assertFalse(turno.especificacion.mascotas)
        self.assertIn("sin mascotas", turno.mensaje)

    def test_limpiar_preferencias_desde_el_resumen(self):
        motor = self._motor(
            criterios(),
            respuesta(campos_a_limpiar=["preferencias"]),
        )

        motor.iniciar("hoteles en Medellin")
        turno = motor.responder("sin preferencias")

        self.assertEqual(turno.campo_pendiente, CampoPendiente.RESUMEN)
        self.assertEqual(turno.especificacion.preferencias, "")
        self.assertNotIn("Preferencias:", turno.mensaje)

    def test_sin_limite_desde_el_resumen_limpia_el_presupuesto(self):
        motor = self._motor(criterios(), respuesta("sin_limite"))

        motor.iniciar("hoteles en Medellin")
        turno = motor.responder("sin límite")

        self.assertEqual(turno.campo_pendiente, CampoPendiente.RESUMEN)
        self.assertIsNone(turno.especificacion.presupuesto_monto)
        self.assertIn("sin límite", turno.mensaje)

    def test_confirmar_cuando_falta_un_dato_no_confirma(self):
        motor = self._motor(
            criterios(ciudad=""),
            respuesta("confirmar"),
        )

        motor.iniciar("hoteles")
        turno = motor.responder("dale")

        self.assertEqual(turno.estado, EstadoConversacion.ESPERANDO_RESPUESTA)
        self.assertEqual(turno.campo_pendiente, CampoPendiente.DESTINO)
        self.assertIn("No entendí", turno.mensaje)

    def test_un_sin_entender_reintenta_en_lenguaje_natural(self):
        motor = self._motor(criterios(), respuesta("sin_entender"))

        motor.iniciar("hoteles en Medellin")
        turno = motor.responder("ehhh")

        self.assertEqual(turno.estado, EstadoConversacion.ESPERANDO_RESPUESTA)
        self.assertEqual(turno.campo_pendiente, CampoPendiente.RESUMEN)
        self.assertIn("No me quedó claro", turno.mensaje)

    def test_se_cancela_tras_los_intentos_permitidos(self):
        motor = self._motor(
            criterios(),
            respuesta("rechazar"),
            respuesta("rechazar"),
            configuracion=ConfiguracionConversacion(max_intentos_aclaracion=2),
        )

        motor.iniciar("hoteles en Medellin")
        motor.responder("no")
        turno = motor.responder("no")

        self.assertEqual(turno.estado, EstadoConversacion.CANCELADA)
        self.assertIn("varios intentos", turno.mensaje)

    def test_el_contexto_del_prompt_cambia_segun_el_estado(self):
        motor = self._motor(
            criterios(presupuesto_monto=None, presupuesto_sugerido=80),
            respuesta("confirmar"),
            respuesta("confirmar"),
        )

        motor.iniciar("hoteles baratos")
        motor.responder("dale")
        self.assertEqual(
            self.interpretador.contextos[-1]["estado"],
            "presupuesto_sugerido",
        )

        motor.responder("dale")
        self.assertEqual(
            self.interpretador.contextos[-1]["estado"],
            "resumen",
        )
        self.assertIn("Destino: Medellin", self.interpretador.contextos[-1][
            "resumen_actual"
        ])

    def test_presupuesto_sin_moneda_pregunta_la_moneda_y_luego_el_monto(self):
        motor = self._motor(
            criterios(
                presupuesto_monto=100,
                presupuesto_sugerido=None,
                moneda="COP",
                moneda_explicita=False,
            ),
            respuesta(moneda="USD", presupuesto_sugerido=80),
            respuesta("confirmar"),
        )

        turno = motor.iniciar("hoteles en Medellin hasta 100")

        self.assertEqual(turno.campo_pendiente, CampoPendiente.MONEDA)
        self.assertIn("moneda", turno.mensaje.lower())

        turno = motor.responder("en dólares")

        self.assertEqual(turno.campo_pendiente, CampoPendiente.PRESUPUESTO)
        self.assertEqual(turno.especificacion.moneda, Moneda("USD"))
        self.assertEqual(turno.especificacion.presupuesto_sugerido, Decimal("80"))
        self.assertIn("US$80,00", turno.mensaje)

        turno = motor.responder("dale")

        self.assertEqual(turno.campo_pendiente, CampoPendiente.RESUMEN)
        self.assertEqual(turno.especificacion.presupuesto_monto, Decimal("80"))

    def test_fechas_invalidas_se_vuelven_a_preguntar(self):
        motor = self._motor(
            criterios(
                fecha_entrada=date(2026, 12, 10),
                fecha_salida=date(2026, 12, 9),
            ),
            respuesta(
                fecha_entrada="2026-12-12", fecha_salida="2026-12-14"
            ),
        )

        turno = motor.iniciar("hoteles en Medellin")

        self.assertEqual(turno.campo_pendiente, CampoPendiente.FECHAS)
        self.assertIn("posterior a la entrada", turno.mensaje)

        turno = motor.responder("mejor del 12 al 14")

        self.assertEqual(turno.campo_pendiente, CampoPendiente.RESUMEN)
        self.assertEqual(turno.especificacion.fecha_entrada, date(2026, 12, 12))
        self.assertEqual(turno.especificacion.fecha_salida, date(2026, 12, 14))

    def test_un_no_al_pedir_el_destino_no_cancela(self):
        motor = self._motor(
            criterios(ciudad=""),
            respuesta("rechazar"),
        )

        motor.iniciar("hoteles")
        turno = motor.responder("no")

        self.assertEqual(turno.estado, EstadoConversacion.ESPERANDO_RESPUESTA)
        self.assertEqual(turno.campo_pendiente, CampoPendiente.DESTINO)
        self.assertIn("¿A qué destino", turno.mensaje)

    def test_limpiar_las_fechas_vuelve_a_los_defaults_visibles(self):
        motor = self._motor(
            criterios(),
            respuesta(campos_a_limpiar=["fecha_entrada", "fecha_salida"]),
        )

        motor.iniciar("hoteles en Medellin")
        turno = motor.responder("quita las fechas")

        self.assertEqual(turno.campo_pendiente, CampoPendiente.RESUMEN)
        self.assertEqual(turno.especificacion.fecha_entrada, date(2026, 11, 27))
        self.assertEqual(turno.especificacion.fecha_salida, date(2026, 11, 29))
        self.assertIn("vie 27/11 → dom 29/11", turno.mensaje)

    def test_confirmar_cuando_ya_termino_no_rompe(self):
        motor = self._motor(criterios(), respuesta("confirmar"))

        motor.iniciar("hoteles en Medellin")
        motor.responder("dale")
        turno = motor.responder("otra vez")

        self.assertEqual(turno.estado, EstadoConversacion.LISTO)
        self.assertEqual(turno.especificacion.ciudad, "Medellin")

    def test_responder_antes_de_iniciar_no_rompe(self):
        motor = MotorConversacion(InterpretadorFalso(), hoy=HOY)

        turno = motor.responder("hola")

        self.assertEqual(turno.estado, EstadoConversacion.CANCELADA)
        self.assertIn("no ha comenzado", turno.mensaje)


if __name__ == "__main__":
    unittest.main()
