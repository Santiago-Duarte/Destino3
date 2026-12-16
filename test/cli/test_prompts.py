import io
import unittest
from contextlib import redirect_stdout
from datetime import date
from unittest.mock import patch

from src.cli.prompts import ejecutar_conversacion, pedir_frase
from src.conversacion.modelos import CampoPendiente, EstadoConversacion, Turno
from src.models.busqueda import EspecificacionBusqueda


def espec(**cambios) -> EspecificacionBusqueda:
    datos = {
        "ciudad": "Medellin",
        "pais": "Colombia",
        "fecha_entrada": date(2026, 12, 4),
        "fecha_salida": date(2026, 12, 6),
        "adultos": 2,
        "ninos": 0,
        "mascotas": False,
        "presupuesto_monto": 100,
        "moneda": "USD",
        "moneda_explicita": True,
    }
    datos.update(cambios)
    return EspecificacionBusqueda(**datos)


class MotorFalso:
    def __init__(self, *turnos: Turno):
        self.turnos = list(turnos)
        self.frase: str | None = None
        self.respuestas: list[str] = []

    def iniciar(self, frase: str) -> Turno:
        self.frase = frase
        return self.turnos.pop(0)

    def responder(self, texto: str) -> Turno:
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
        actual = espec()
        motor = MotorFalso(
            Turno(
                "¿A qué destino quieres viajar?",
                EstadoConversacion.ESPERANDO_RESPUESTA,
                espec(ciudad=""),
                CampoPendiente.DESTINO,
            ),
            Turno("Perfecto, busco con estos datos.", EstadoConversacion.LISTO, actual),
        )
        salida = io.StringIO()

        with patch("builtins.input", return_value="Cartagena"):
            with redirect_stdout(salida):
                resultado = ejecutar_conversacion(motor, "hoteles en Cartagena")

        self.assertIs(resultado, actual)
        self.assertEqual(motor.frase, "hoteles en Cartagena")
        self.assertEqual(motor.respuestas, ["Cartagena"])
        self.assertIn("¿A qué destino", salida.getvalue())
        self.assertIn("Perfecto, busco", salida.getvalue())

    def test_una_respuesta_vacia_se_envia_al_motor(self):
        motor = MotorFalso(
            Turno(
                "¿Qué fechas prefieres?",
                EstadoConversacion.ESPERANDO_RESPUESTA,
                espec(),
                CampoPendiente.FECHAS,
            ),
            Turno("Perfecto, busco con estos datos.", EstadoConversacion.LISTO, espec()),
        )

        with patch("builtins.input", return_value=""):
            with redirect_stdout(io.StringIO()):
                resultado = ejecutar_conversacion(motor, "hoteles")

        self.assertIsNotNone(resultado)
        self.assertEqual(motor.respuestas, [""])

    def test_cancelacion_devuelve_none_y_muestra_el_mensaje(self):
        motor = MotorFalso(
            Turno(
                "¿Busco así?",
                EstadoConversacion.ESPERANDO_RESPUESTA,
                espec(),
                CampoPendiente.RESUMEN,
            ),
            Turno("Búsqueda cancelada.", EstadoConversacion.CANCELADA),
        )
        salida = io.StringIO()

        with patch("builtins.input", return_value="cancela"):
            with redirect_stdout(salida):
                resultado = ejecutar_conversacion(motor, "hoteles")

        self.assertIsNone(resultado)
        self.assertIn("Búsqueda cancelada.", salida.getvalue())

    def test_interrupcion_devuelve_none(self):
        motor = MotorFalso(
            Turno(
                "¿Busco así?",
                EstadoConversacion.ESPERANDO_RESPUESTA,
                espec(),
                CampoPendiente.RESUMEN,
            ),
        )

        with patch("builtins.input", side_effect=EOFError):
            with redirect_stdout(io.StringIO()):
                self.assertIsNone(ejecutar_conversacion(motor, "hoteles"))
