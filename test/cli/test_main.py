import io
import unittest
from contextlib import redirect_stdout
from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import Mock, patch

from src.aplicacion.dto.candidato import Candidato
from src.aplicacion.dto.resultado_busqueda import ResultadoBusqueda
from src.dominio.entidades.analisis_hospedaje import AnalisisHospedaje
from src.dominio.entidades.criterios_busqueda import CriteriosBusqueda
from src.dominio.entidades.hospedaje import Hospedaje
from src.dominio.objetos_valor.moneda import Moneda
from src.dominio.objetos_valor.tipos import BasePresupuesto
from src.dominio.servicios.ranking import rankear_candidatos
from src.main import main


def criterios_completos(**cambios) -> CriteriosBusqueda:
    entrada = date.today() + timedelta(days=10)
    datos = {
        "ciudad": "Medellin",
        "pais": "Colombia",
        "fecha_entrada": entrada,
        "fecha_salida": entrada + timedelta(days=2),
        "adultos": 2,
        "ninos": 0,
        "mascotas": False,
        "presupuesto_monto": Decimal("100"),
        "moneda": Moneda("USD"),
        "moneda_explicita": True,
        "base_presupuesto": BasePresupuesto.NOCHE,
        "preferencias": "cerca del metro",
    }
    datos.update(cambios)
    return CriteriosBusqueda(**datos)


def criterios_sin_fechas(**cambios) -> CriteriosBusqueda:
    datos = {
        "ciudad": "Medellin",
        "pais": "Colombia",
        "adultos": 2,
        "ninos": 0,
        "mascotas": False,
        "presupuesto_monto": Decimal("100"),
        "moneda": Moneda("USD"),
        "moneda_explicita": True,
        "base_presupuesto": BasePresupuesto.NOCHE,
        "preferencias": "",
    }
    datos.update(cambios)
    return CriteriosBusqueda(**datos)


def hospedaje_de_prueba(nombre: str, precio: Decimal | None, id: int = 1, calificacion: float = 4.5) -> Hospedaje:
    return Hospedaje(
        id=id,
        nombre=nombre,
        tipo="hotel",
        precio_noche=precio,
        precio_total=precio * 2 if precio else None,
        moneda=Moneda("USD"),
        precio_con_impuestos=True,
        precio_noches=2,
        calificacion=calificacion,
        direccion="Calle 1",
        url_reserva="https://hotel.example",
        destino_id=1,
    )


def analisis_dto(hospedaje_id: int, nombre: str) -> AnalisisHospedaje:
    return AnalisisHospedaje(
        hospedaje_id=hospedaje_id,
        resumen_ejecutivo=f"Resumen de {nombre}",
        puntos_fuertes="Cerca del metro",
        puntos_debiles="Pocas amenidades",
    )


def resultado_de_prueba(
        criterios: CriteriosBusqueda | None = None,
) -> ResultadoBusqueda:
    criterios = criterios or criterios_completos()
    candidatos = [
        Candidato(
            hospedaje=hospedaje_de_prueba(nombre, precio, posicion),
            analisis=analisis_dto(posicion, nombre),
            score_calidad=8,
            score_cumplimiento=cumplimiento,
            requisitos_cumplidos=["presupuesto hasta 100 USD", "cerca del metro"],
            requisitos_faltantes=[],
        )
        for posicion, (nombre, precio, cumplimiento) in enumerate(
            [("Hotel A", Decimal("50"), 10), ("Hotel B", Decimal("60"), 8), ("Hotel C", Decimal("70"), 6)], start=1
        )
    ]
    return ResultadoBusqueda(criterios, rankear_candidatos(candidatos))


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
        self.criterios = criterios_completos()

        self.patch_input = patch("builtins.input", return_value="quiero hoteles en Medellin hasta 100 USD")
        self.input_mock = self.patch_input.start()
        self.addCleanup(self.patch_input.stop)

        self.patch_motor = patch("src.main.crear_motor_conversacion")
        self.crear_motor = self.patch_motor.start()
        self.motor = self.crear_motor.return_value
        self.addCleanup(self.patch_motor.stop)

        self.patch_ejecutar = patch("src.main.ejecutar_conversacion")
        self.ejecutar = self.patch_ejecutar.start()
        self.addCleanup(self.patch_ejecutar.stop)
        self.ejecutar.return_value = None  # Se sobrescribe en cada test

        # Patch del contenedor donde se usa (en src.main)
        self.patch_contenedor = patch("src.main.construir_contenedor")
        self.construir_contenedor = self.patch_contenedor.start()
        self.addCleanup(self.patch_contenedor.stop)
        self.caso_de_uso_mock = Mock()
        self.contenedor_mock = Mock()
        self.contenedor_mock.buscar_hospedajes = self.caso_de_uso_mock
        self.construir_contenedor.return_value = self.contenedor_mock

    def _usar_criterios(self, criterios: CriteriosBusqueda) -> None:
        self.criterios = criterios
        self.ejecutar.return_value = criterios

    def test_imprime_el_top_y_devuelve_cero(self):
        self._usar_criterios(self.criterios)
        self.caso_de_uso_mock.buscar.return_value = resultado_de_prueba(self.criterios)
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

    def test_pide_la_frase_y_conversa_antes_de_buscar(self):
        self._usar_criterios(self.criterios)
        self.caso_de_uso_mock.buscar.return_value = resultado_de_prueba(self.criterios)

        with redirect_stdout(io.StringIO()):
            codigo = main([])

        self.assertEqual(codigo, 0)
        self.input_mock.assert_called_once()
        self.ejecutar.assert_called_once_with(self.motor, "quiero hoteles en Medellin hasta 100 USD")
        self.caso_de_uso_mock.buscar.assert_called_once()

    def test_si_la_conversacion_devuelve_none_no_busca(self):
        self.ejecutar.return_value = None

        with redirect_stdout(io.StringIO()):
            codigo = main([])

        self.assertEqual(codigo, 1)
        self.caso_de_uso_mock.buscar.assert_not_called()

    def test_un_error_de_validacion_devuelve_uno(self):
        self.ejecutar.side_effect = ValueError("La ciudad del destino es obligatoria")

        with redirect_stdout(io.StringIO()):
            codigo = main([])

        self.assertEqual(codigo, 1)
        self.caso_de_uso_mock.buscar.assert_not_called()

    def test_cuota_de_ia_agotada_muestra_el_detalle_y_devuelve_uno(self):
        from src.dominio.excepciones import CuotaIAError
        self.ejecutar.side_effect = CuotaIAError("interpretar_frase")
        salida = io.StringIO()

        with redirect_stdout(salida):
            codigo = main([])

        self.assertEqual(codigo, 1)
        self.assertIn("límite de cuota", salida.getvalue())
        self.caso_de_uso_mock.buscar.assert_not_called()

    def test_fallo_del_proveedor_devuelve_uno(self):
        from src.dominio.excepciones import SerpApiError
        self._usar_criterios(self.criterios)
        self.caso_de_uso_mock.buscar.side_effect = SerpApiError("consulta", "sin conexión")

        with redirect_stdout(io.StringIO()):
            codigo = main([])

        self.assertEqual(codigo, 1)

    def test_fallo_inesperado_devuelve_uno(self):
        self._usar_criterios(self.criterios)
        self.caso_de_uso_mock.buscar.side_effect = RuntimeError("caos")

        with redirect_stdout(io.StringIO()):
            codigo = main([])

        self.assertEqual(codigo, 1)

    def test_imprime_un_aviso_si_no_hay_hoteles(self):
        self._usar_criterios(self.criterios)
        self.caso_de_uso_mock.buscar.return_value = ResultadoBusqueda(self.criterios, [])
        salida = io.StringIO()

        with redirect_stdout(salida):
            codigo = main([])

        self.assertEqual(codigo, 0)
        self.assertIn("No se encontraron hoteles", salida.getvalue())

    def test_avisa_cuando_la_ia_no_pudo_puntuar(self):
        self._usar_criterios(self.criterios)
        self.caso_de_uso_mock.buscar.return_value = resultado_sin_puntajes()
        salida = io.StringIO()

        with redirect_stdout(salida):
            codigo = main([])

        texto = salida.getvalue()
        self.assertEqual(codigo, 0)
        self.assertIn("La IA no pudo puntuar", texto)
        self.assertIn("1. Hotel A", texto)
        self.assertIn("Sin puntaje", texto)
        self.assertNotIn("Ningún hotel cumple", texto)

    def test_avisa_cuando_ninguno_cumple_los_requisitos(self):
        self._usar_criterios(self.criterios)
        self.caso_de_uso_mock.buscar.return_value = resultado_sin_requisitos_cumplidos()
        salida = io.StringIO()

        with redirect_stdout(salida):
            codigo = main([])

        texto = salida.getvalue()
        self.assertEqual(codigo, 0)
        self.assertIn("Ningún hotel cumple", texto)
        self.assertIn("Falta: cerca del metro", texto)

    def test_vuelve_a_preguntar_si_la_frase_esta_vacia(self):
        self.input_mock.side_effect = ["", "   ", "quiero hoteles en Medellin"]
        self._usar_criterios(self.criterios)
        self.caso_de_uso_mock.buscar.return_value = resultado_de_prueba(self.criterios)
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

    def test_avisa_cuando_todos_quedaron_fuera_de_los_filtros(self):
        self._usar_criterios(self.criterios)
        self.caso_de_uso_mock.buscar.return_value = ResultadoBusqueda(
            self.criterios, [], [], 0, descartados_por_filtros=3
        )
        salida = io.StringIO()

        with redirect_stdout(salida):
            codigo = main([])

        texto = salida.getvalue()
        self.assertEqual(codigo, 0)
        self.assertIn("Ninguno de los 3 hoteles encontrados cumple", texto)

    def test_lista_sin_tarifa_con_su_conteo_de_omitidos(self):
        criterios = criterios_sin_fechas(ciudad="Medellin", pais="Colombia", preferencias="")
        self._usar_criterios(criterios)
        sin_precio = [
            hospedaje_de_prueba(f"Sin tarifa {indice}", None, indice)
            for indice in range(1, 3)
        ]
        self.caso_de_uso_mock.buscar.return_value = ResultadoBusqueda(
            criterios, [], sin_precio, 4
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

    def test_imprime_hotel_sin_precio_ni_calificacion_ni_fechas(self):
        criterios = criterios_sin_fechas(ciudad="Medellin", pais="Colombia", preferencias="")
        self._usar_criterios(criterios)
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
                score_calidad=5,
                score_cumplimiento=5,
                requisitos_cumplidos=[],
                requisitos_faltantes=[],
            )
        ]
        resultado = ResultadoBusqueda(criterios, rankear_candidatos(candidatos))
        self.caso_de_uso_mock.buscar.return_value = resultado
        salida = io.StringIO()

        with redirect_stdout(salida):
            codigo = main([])

        self.assertEqual(codigo, 0)
        texto = salida.getvalue()
        self.assertIn("Hotel Sin Datos", texto)
        self.assertIn("precio no disponible", texto)
        self.assertIn("sin calificación", texto)
        self.assertIn("fechas sin definir", texto)