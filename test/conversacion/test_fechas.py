import unittest
from datetime import date, timedelta

from src.config import settings
from src.conversacion.fechas import (
    error_de_fechas,
    formatear_fecha,
    proximo_fin_de_semana,
    validar_entrada,
    validar_estancia,
)
from src.models.busqueda import EspecificacionBusqueda

HOY = date(2026, 11, 25)  # miércoles


class TestProximoFinDeSemana(unittest.TestCase):

    def test_desde_un_miercoles_usa_el_viernes_de_esta_semana(self):
        entrada, salida = proximo_fin_de_semana(HOY)

        self.assertEqual(entrada, date(2026, 11, 27))
        self.assertEqual(salida, date(2026, 11, 29))

    def test_desde_un_sabado_usa_el_viernes_siguiente(self):
        sabado = date(2026, 11, 28)
        entrada, salida = proximo_fin_de_semana(sabado)

        self.assertEqual(entrada, date(2026, 12, 4))
        self.assertEqual(salida, date(2026, 12, 6))

    def test_desde_un_domingo_usa_el_viernes_siguiente(self):
        domingo = date(2026, 11, 29)
        entrada, salida = proximo_fin_de_semana(domingo)

        self.assertEqual(entrada, date(2026, 12, 4))
        self.assertEqual(salida, date(2026, 12, 6))

    def test_si_hoy_es_viernes_usa_el_viernes_siguiente(self):
        viernes = date(2026, 11, 27)

        entrada, salida = proximo_fin_de_semana(viernes)

        self.assertEqual(entrada, date(2026, 12, 4))
        self.assertEqual(salida, date(2026, 12, 6))


class TestValidaciones(unittest.TestCase):

    def test_entrada_en_el_pasado(self):
        self.assertIsNotNone(validar_entrada(HOY - timedelta(days=1), HOY))

    def test_entrada_demasiado_lejana(self):
        lejana = HOY + timedelta(days=settings.MAX_DIAS_ANTELACION + 1)

        self.assertIsNotNone(validar_entrada(lejana, HOY))

    def test_entrada_de_hoy_es_valida(self):
        self.assertIsNone(validar_entrada(HOY, HOY))

    def test_salida_anterior_o_igual_a_la_entrada(self):
        entrada = HOY + timedelta(days=10)

        self.assertIsNotNone(validar_estancia(entrada, entrada))
        self.assertIsNotNone(validar_estancia(entrada, entrada - timedelta(days=1)))

    def test_estancia_demasiado_larga(self):
        entrada = HOY + timedelta(days=10)

        self.assertIsNotNone(
            validar_estancia(
                entrada,
                entrada + timedelta(days=settings.MAX_NOCHES + 1),
            )
        )

    def test_estancia_valida(self):
        entrada = HOY + timedelta(days=10)

        self.assertIsNone(validar_estancia(entrada, entrada + timedelta(days=2)))

    def test_error_de_fechas_sin_datos(self):
        espec = EspecificacionBusqueda(ciudad="Medellin", pais="Colombia")

        self.assertIsNotNone(error_de_fechas(espec, HOY))

    def test_error_de_fechas_valido(self):
        entrada = HOY + timedelta(days=10)
        espec = EspecificacionBusqueda(
            ciudad="Medellin",
            pais="Colombia",
            fecha_entrada=entrada,
            fecha_salida=entrada + timedelta(days=2),
        )

        self.assertIsNone(error_de_fechas(espec, HOY))


class TestFormatearFecha(unittest.TestCase):

    def test_incluye_dia_semana_y_dia_mes(self):
        self.assertEqual(formatear_fecha(date(2026, 11, 27)), "vie 27/11")
