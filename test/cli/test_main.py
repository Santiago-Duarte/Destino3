import io
import unittest
from contextlib import redirect_stdout
from datetime import date, timedelta
from unittest.mock import patch

from src.exceptions import CuotaIAError, SerpApiError
from src.main import main
from src.models.analisis import Analisis
from src.models.busqueda import EspecificacionBusqueda
from src.models.hospedaje import Hospedaje
from src.orchestrator.orquestador_integracion import (
    Candidato,
    ResultadoBusqueda,
    rankear_candidatos,
)

FRASE = "quiero hoteles en Medellin hasta 100 USD cerca del metro"


def espec_completa(**cambios) -> EspecificacionBusqueda:
    entrada = date.today() + timedelta(days=10)
    datos = {
        "ciudad": "Medellin",
        "pais": "Colombia",
        "fecha_entrada": entrada,
        "fecha_salida": entrada + timedelta(days=2),
        "adultos": 2,
        "ninos": 0,
        "mascotas": False,
        "presupuesto_monto": 100,
        "moneda": "USD",
        "moneda_explicita": True,
        "preferencias": "cerca del metro",
    }
    datos.update(cambios)
    return EspecificacionBusqueda(**datos)


def resultado_de_prueba(
        espec: EspecificacionBusqueda | None = None,
) -> ResultadoBusqueda:
    espec = espec or espec_completa()
    candidatos = [
        Candidato(
            hospedaje=Hospedaje(
                id=posicion,
                nombre=nombre,
                tipo="hotel",
                precio_noche=precio,
                calificacion=4.5,
                direccion="Calle 1",
                url_reserva="https://hotel.example",
                destino_id=1,
            ),
            analisis=Analisis(
                resumen_ejecutivo=f"Resumen de {nombre}",
                puntos_fuertes="Cerca del metro",
                puntos_debiles="Pocas amenidades",
                hospedaje_id=posicion,
            ),
            score_calidad=8,
            score_cumplimiento=cumplimiento,
            requisitos_cumplidos=["presupuesto hasta 100 USD", "cerca del metro"],
            requisitos_faltantes=[],
        )
        for posicion, (nombre, precio, cumplimiento) in enumerate(
            [("Hotel A", 50, 10), ("Hotel B", 60, 8), ("Hotel C", 70, 6)], start=1
        )
    ]
    return ResultadoBusqueda(espec, rankear_candidatos(candidatos))


def resultado_sin_puntajes() -> ResultadoBusqueda:
    resultado = resultado_de_prueba()
    for candidato in resultado.candidatos:
        candidato.score_calidad = None
        candidato.score_cumplimiento = None
    return resultado


def resultado_sin_requisitos_cumplidos() -> ResultadoBusqueda:
    resultado = resultado_de_prueba()
    for candidato in resultado.candidatos:
        candidato.score_calidad = 5
        candidato.score_cumplimiento = 5
        candidato.requisitos_cumplidos = []
        candidato.requisitos_faltantes = ["cerca del metro"]
    return resultado


class TestMain(unittest.TestCase):

    def setUp(self):
        self.espec = espec_completa()

        self.patch_input = patch("builtins.input", return_value=FRASE)
        self.input_mock = self.patch_input.start()
        self.addCleanup(self.patch_input.stop)

        self.patch_interpretador = patch(
            "src.services.interpretador_ia.InterpretadorIA"
        )
        self.interpretador = self.patch_interpretador.start()
        self.addCleanup(self.patch_interpretador.stop)

        self.patch_motor = patch("src.main.MotorConversacion")
        self.motor = self.patch_motor.start()
        self.addCleanup(self.patch_motor.stop)

        # El flujo conversacional tiene sus propias pruebas en test_prompts.
        # Aquí se aísla la salida y el manejo de errores de main().
        self.patch_ejecutar = patch("src.main.ejecutar_conversacion")
        self.ejecutar = self.patch_ejecutar.start()
        self.addCleanup(self.patch_ejecutar.stop)
        self.ejecutar.return_value = self.espec

    def _usar_especificacion(self, espec: EspecificacionBusqueda) -> None:
        self.espec = espec
        self.ejecutar.return_value = espec

    @patch("src.orchestrator.orquestador_integracion.OrquestadorIntegracion")
    def test_imprime_el_top_y_devuelve_cero(self, orquestador):
        orquestador.return_value.buscar.return_value = resultado_de_prueba(self.espec)
        salida = io.StringIO()

        with redirect_stdout(salida):
            codigo = main([])

        self.assertEqual(codigo, 0)
        texto = salida.getvalue()
        self.assertIn("Medellin, Colombia", texto)
        self.assertIn("TOP 3 de 3 candidatos", texto)
        self.assertIn("1. Hotel A", texto)
        self.assertIn("Cumplimiento 10/10", texto)
        self.assertIn("Fuertes: Cerca del metro", texto)
        self.assertIn("Reserva: https://hotel.example", texto)
        orquestador.return_value.buscar.assert_called_once_with(self.espec)

    @patch("src.orchestrator.orquestador_integracion.OrquestadorIntegracion")
    def test_pide_la_frase_y_conversa_antes_de_buscar(self, orquestador):
        orquestador.return_value.buscar.return_value = resultado_de_prueba(self.espec)

        with redirect_stdout(io.StringIO()):
            codigo = main([])

        self.assertEqual(codigo, 0)
        self.input_mock.assert_called_once()
        self.ejecutar.assert_called_once_with(self.motor.return_value, FRASE)
        orquestador.return_value.buscar.assert_called_once_with(self.espec)

    @patch("src.orchestrator.orquestador_integracion.OrquestadorIntegracion")
    def test_si_la_conversacion_devuelve_none_no_busca(self, orquestador):
        self.ejecutar.return_value = None

        with redirect_stdout(io.StringIO()):
            codigo = main([])

        self.assertEqual(codigo, 1)
        orquestador.return_value.buscar.assert_not_called()

    @patch("src.orchestrator.orquestador_integracion.OrquestadorIntegracion")
    def test_un_error_de_validacion_devuelve_uno(self, orquestador):
        self.ejecutar.side_effect = ValueError(
            "La ciudad del destino es obligatoria"
        )

        with redirect_stdout(io.StringIO()):
            codigo = main([])

        self.assertEqual(codigo, 1)
        orquestador.return_value.buscar.assert_not_called()

    @patch("src.orchestrator.orquestador_integracion.OrquestadorIntegracion")
    def test_cuota_de_ia_agotada_muestra_el_detalle_y_devuelve_uno(self, orquestador):
        self.ejecutar.side_effect = CuotaIAError(
            "interpretar_frase"
        )
        salida = io.StringIO()

        with redirect_stdout(salida):
            codigo = main([])

        self.assertEqual(codigo, 1)
        self.assertIn("límite de cuota", salida.getvalue())
        orquestador.return_value.buscar.assert_not_called()

    @patch("src.orchestrator.orquestador_integracion.OrquestadorIntegracion")
    def test_fallo_del_proveedor_devuelve_uno(self, orquestador):
        orquestador.return_value.buscar.side_effect = SerpApiError(
            "consulta", "sin conexión"
        )

        with redirect_stdout(io.StringIO()):
            codigo = main([])

        self.assertEqual(codigo, 1)

    @patch("src.orchestrator.orquestador_integracion.OrquestadorIntegracion")
    def test_fallo_inesperado_devuelve_uno(self, orquestador):
        orquestador.return_value.buscar.side_effect = RuntimeError("caos")

        with redirect_stdout(io.StringIO()):
            codigo = main([])

        self.assertEqual(codigo, 1)

    @patch("src.orchestrator.orquestador_integracion.OrquestadorIntegracion")
    def test_imprime_un_aviso_si_no_hay_hoteles(self, orquestador):
        orquestador.return_value.buscar.return_value = ResultadoBusqueda(
            self.espec, []
        )
        salida = io.StringIO()

        with redirect_stdout(salida):
            codigo = main([])

        self.assertEqual(codigo, 0)
        self.assertIn("No se encontraron hoteles", salida.getvalue())

    @patch("src.orchestrator.orquestador_integracion.OrquestadorIntegracion")
    def test_avisa_cuando_la_ia_no_pudo_puntuar(self, orquestador):
        orquestador.return_value.buscar.return_value = resultado_sin_puntajes()
        salida = io.StringIO()

        with redirect_stdout(salida):
            codigo = main([])

        texto = salida.getvalue()
        self.assertEqual(codigo, 0)
        self.assertIn("La IA no pudo puntuar", texto)
        self.assertIn("1. Hotel A", texto)
        self.assertIn("Sin puntaje", texto)
        self.assertNotIn("Ningún hotel cumple", texto)

    @patch("src.orchestrator.orquestador_integracion.OrquestadorIntegracion")
    def test_avisa_cuando_ninguno_cumple_los_requisitos(self, orquestador):
        orquestador.return_value.buscar.return_value = (
            resultado_sin_requisitos_cumplidos()
        )
        salida = io.StringIO()

        with redirect_stdout(salida):
            codigo = main([])

        texto = salida.getvalue()
        self.assertEqual(codigo, 0)
        self.assertIn("Ningún hotel cumple", texto)
        self.assertIn("Falta: cerca del metro", texto)

    def test_vuelve_a_preguntar_si_la_frase_esta_vacia(self):
        self.input_mock.side_effect = ["", "   ", FRASE]

        with patch(
            "src.orchestrator.orquestador_integracion.OrquestadorIntegracion"
        ) as orquestador:
            orquestador.return_value.buscar.return_value = resultado_de_prueba(
                self.espec
            )
            with redirect_stdout(io.StringIO()):
                codigo = main([])

        self.assertEqual(codigo, 0)
        self.assertEqual(self.input_mock.call_count, 3)

    def test_entrada_interrumpida_devuelve_uno(self):
        self.input_mock.side_effect = KeyboardInterrupt
        salida = io.StringIO()

        with redirect_stdout(salida):
            codigo = main([])

        self.assertEqual(codigo, 1)
        self.assertIn("No se recibió ninguna frase", salida.getvalue())

    def test_fin_de_entrada_sin_frase_devuelve_uno(self):
        self.input_mock.side_effect = EOFError

        with redirect_stdout(io.StringIO()):
            codigo = main([])

        self.assertEqual(codigo, 1)

    @patch("src.orchestrator.orquestador_integracion.OrquestadorIntegracion")
    def test_avisa_cuando_todos_quedaron_fuera_de_los_filtros(self, orquestador):
        orquestador.return_value.buscar.return_value = ResultadoBusqueda(
            self.espec, [], [], 0, descartados_por_filtros=3
        )
        salida = io.StringIO()

        with redirect_stdout(salida):
            codigo = main([])

        texto = salida.getvalue()
        self.assertEqual(codigo, 0)
        self.assertIn("Ninguno de los 3 hoteles encontrados cumple", texto)

    @patch("src.orchestrator.orquestador_integracion.OrquestadorIntegracion")
    def test_lista_sin_tarifa_con_su_conteo_de_omitidos(self, orquestador):
        espec = EspecificacionBusqueda(ciudad="Medellin", pais="Colombia")
        self._usar_especificacion(espec)
        sin_precio = [
            Hospedaje(
                id=indice,
                nombre=f"Sin tarifa {indice}",
                tipo="hotel",
                precio_noche=None,
                calificacion=4.0,
                direccion="Calle 1",
                url_reserva=None,
                destino_id=1,
            )
            for indice in range(1, 3)
        ]
        orquestador.return_value.buscar.return_value = ResultadoBusqueda(
            espec, [], sin_precio, 4
        )
        salida = io.StringIO()

        with redirect_stdout(salida):
            codigo = main([])

        texto = salida.getvalue()
        self.assertEqual(codigo, 0)
        self.assertIn("Ningún hotel con tarifa verificable", texto)
        self.assertIn("Sin tarifa disponible", texto)
        self.assertIn("Sin tarifa 1", texto)
        self.assertIn("y 4 más", texto)

    @patch("src.orchestrator.orquestador_integracion.OrquestadorIntegracion")
    def test_imprime_hotel_sin_precio_ni_calificacion_ni_fechas(self, orquestador):
        espec = EspecificacionBusqueda(ciudad="Medellin", pais="Colombia")
        self._usar_especificacion(espec)
        candidatos = [
            Candidato(
                hospedaje=Hospedaje(
                    id=1,
                    nombre="Hotel Sin Datos",
                    tipo="hotel",
                    precio_noche=None,
                    calificacion=None,
                    direccion="Calle 1",
                    url_reserva="https://hotel.example",
                    destino_id=1,
                ),
                analisis=Analisis(
                    resumen_ejecutivo="Resumen",
                    puntos_fuertes="F",
                    puntos_debiles="D",
                    hospedaje_id=1,
                ),
                score_calidad=5,
                score_cumplimiento=5,
                requisitos_cumplidos=[],
                requisitos_faltantes=[],
            )
        ]
        resultado = ResultadoBusqueda(espec, rankear_candidatos(candidatos))
        orquestador.return_value.buscar.return_value = resultado
        salida = io.StringIO()

        with redirect_stdout(salida):
            codigo = main([])

        self.assertEqual(codigo, 0)
        texto = salida.getvalue()
        self.assertIn("Hotel Sin Datos", texto)
        self.assertIn("precio no disponible", texto)
        self.assertIn("sin calificación", texto)
        self.assertIn("fechas sin definir", texto)
