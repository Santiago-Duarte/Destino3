import io
import unittest
from contextlib import redirect_stdout
from datetime import date
from unittest.mock import patch

from src.aplicacion.dto.turno_conversacion import (
    CampoPendiente,
    EstadoConversacion,
    TurnoConversacion,
)
from src.cli.prompts import ejecutar_conversacion, pedir_frase
from src.dominio.entidades.criterios_busqueda import CriteriosBusqueda
from src.dominio.objetos_valor.moneda import Moneda
from src.dominio.objetos_valor.tipos import BasePresupuesto


def criterios(**cambios) -> CriteriosBusqueda:
    datos = {
        "ciudad": "Medellin",
        "pais": "Colombia",
        "fecha_entrada": date(2026, 12, 4),
        "fecha_salida": date(2026, 12, 6),
        "adultos": 2,
        "ninos": 0,
        "mascotas": False,
        "presupuesto_monto": 100,
        "moneda": Moneda("USD"),
        "moneda_explicita": True,
        "base_presupuesto": BasePresupuesto.NOCHE,
    }
    datos.update(cambios)
    return CriteriosBusqueda(**datos)


class MotorFalso:
    def __init__(self, *turnos: TurnoConversacion):
        self.turnos = list(turnos)
        self.frase: str | None = None
        self.respuestas: list[str] = []

    def iniciar(self, frase: str) -> TurnoConversacion:
        self.frase = frase
        return self.turnos.pop(0)

    def responder(self, texto: str) -> TurnoConversacion:
        self.respuestas.append(texto)
        return self.turnos.pop(0)


class TestPedirFrase(unittest.TestCase):

    def test_repite_hasta_recibir_texto(self):
        with patch("builtins.input", side_effect=["", "   ", "hoteles en Cali"]):
            with redirect_stdout(io.StringIO()):
                self.assertEqual(pedir_frase(), "hoteles en Cali")

    def test_interrupcion_devuelve_none(self):
        with patch("builtins.input", side_effect=KeyboardInterrupt):
            with redirect_stdout(io.StringIO()):
                self.assertIsNone(pedir_frase())

    def test_fin_de_entrada_devuelve_none(self):
        with patch("builtins.input", side_effect=EOFError):
            with redirect_stdout(io.StringIO()):
                self.assertIsNone(pedir_frase())


class TestEjecutarConversacion(unittest.TestCase):

    def test_muestra_preguntas_y_devuelve_la_especificacion_confirmada(self):
        actual = criterios()
        motor = MotorFalso(
            TurnoConversacion(
                "¿A qué destino quieres viajar?",
                EstadoConversacion.ESPERANDO_RESPUESTA,
                especificacion=criterios(ciudad=""),
                campo_pendiente=CampoPendiente.DESTINO,
            ),
            TurnoConversacion(
                "Perfecto, busco con estos datos.",
                EstadoConversacion.LISTO,
                especificacion=actual,  # Ya es CriteriosBusqueda
            ),
        )
        salida = io.StringIO()

        with patch("builtins.input", return_value="Cartagena"):
            with redirect_stdout(salida):
                resultado = ejecutar_conversacion(motor, "hoteles en Cartagena")

        self.assertIsInstance(resultado, CriteriosBusqueda)
        self.assertEqual(motor.frase, "hoteles en Cartagena")
        self.assertEqual(motor.respuestas, ["Cartagena"])
        self.assertIn("¿A qué destino", salida.getvalue())
        self.assertIn("Perfecto, busco", salida.getvalue())

    def test_una_respuesta_vacia_se_envia_al_motor(self):
        motor = MotorFalso(
            TurnoConversacion(
                "¿Qué fechas prefieres?",
                EstadoConversacion.ESPERANDO_RESPUESTA,
                especificacion=criterios(),
                campo_pendiente=CampoPendiente.FECHAS,
            ),
            TurnoConversacion(
                "Perfecto, busco con estos datos.",
                EstadoConversacion.LISTO,
                especificacion=criterios(),
            ),
        )

        with patch("builtins.input", return_value=""):
            with redirect_stdout(io.StringIO()):
                resultado = ejecutar_conversacion(motor, "hoteles")

        self.assertIsNotNone(resultado)
        self.assertEqual(motor.respuestas, [""])

    def test_cancelacion_devuelve_none_y_muestra_el_mensaje(self):
        motor = MotorFalso(
            TurnoConversacion(
                "¿Busco así?",
                EstadoConversacion.ESPERANDO_RESPUESTA,
                especificacion=criterios(),
                campo_pendiente=CampoPendiente.RESUMEN,
            ),
            TurnoConversacion(
                "Búsqueda cancelada.",
                EstadoConversacion.CANCELADA,
                especificacion=None,
            ),
        )
        salida = io.StringIO()

        with patch("builtins.input", return_value="cancela"):
            with redirect_stdout(salida):
                resultado = ejecutar_conversacion(motor, "hoteles")

        self.assertIsNone(resultado)
        self.assertIn("Búsqueda cancelada.", salida.getvalue())

    def test_interrupcion_devuelve_none(self):
        motor = MotorFalso(
            TurnoConversacion(
                "¿Busco así?",
                EstadoConversacion.ESPERANDO_RESPUESTA,
                especificacion=criterios(),
                campo_pendiente=CampoPendiente.RESUMEN,
            ),
        )

        with patch("builtins.input", side_effect=EOFError):
            with redirect_stdout(io.StringIO()):
                self.assertIsNone(ejecutar_conversacion(motor, "hoteles"))