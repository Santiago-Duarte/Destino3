"""Tests para el servicio de fechas (dominio)."""

import unittest
from datetime import date

from src.dominio.servicios.fechas import (
    error_de_fechas,
    formatear_fecha,
    proximo_fin_de_semana,
    validar_entrada,
    validar_estancia,
)


class TestProximoFinDeSemana(unittest.TestCase):

    def test_miercoles_devuelve_viernes_y_domingo(self):
        hoy = date(2026, 11, 25)  # miércoles
        entrada, salida = proximo_fin_de_semana(hoy)
        self.assertEqual(entrada, date(2026, 11, 27))  # viernes
        self.assertEqual(salida, date(2026, 11, 29))  # domingo

    def test_viernes_devuelve_semana_entrante(self):
        hoy = date(2026, 11, 27)  # viernes
        entrada, salida = proximo_fin_de_semana(hoy)
        self.assertEqual(entrada, date(2026, 12, 4))  # viernes siguiente
        self.assertEqual(salida, date(2026, 12, 6))  # domingo siguiente


class TestFormatearFecha(unittest.TestCase):

    def test_formato_espanol(self):
        self.assertEqual(formatear_fecha(date(2026, 12, 4)), "vie 04/12")
        self.assertEqual(formatear_fecha(date(2026, 12, 6)), "dom 06/12")


class TestValidarEntrada(unittest.TestCase):

    def test_entrada_pasada_rechazada(self):
        hoy = date(2026, 11, 25)
        error = validar_entrada(date(2026, 11, 20), hoy)
        self.assertIn("anterior a hoy", error)

    def test_entrada_muy_lejana_rechazada(self):
        hoy = date(2026, 11, 25)
        error = validar_entrada(date(2027, 12, 1), hoy)
        self.assertIn("más de un año", error)

    def test_entrada_valida(self):
        hoy = date(2026, 11, 25)
        self.assertIsNone(validar_entrada(date(2026, 12, 1), hoy))


class TestValidarEstancia(unittest.TestCase):

    def test_salida_anterior_rechazada(self):
        error = validar_estancia(date(2026, 12, 10), date(2026, 12, 5))
        self.assertIn("posterior a la entrada", error)

    def test_estancia_muy_larga_rechazada(self):
        error = validar_estancia(date(2026, 12, 1), date(2027, 2, 1))
        self.assertIn("noches", error)

    def test_estancia_valida(self):
        self.assertIsNone(validar_estancia(date(2026, 12, 1), date(2026, 12, 5)))


class TestErrorDeFechas(unittest.TestCase):

    def test_fechas_validas(self):
        hoy = date(2026, 11, 25)
        self.assertIsNone(
            error_de_fechas(date(2026, 12, 4), date(2026, 12, 6), hoy)
        )

    def test_falta_fecha_entrada(self):
        hoy = date(2026, 11, 25)
        error = error_de_fechas(None, date(2026, 12, 6), hoy)
        self.assertIn("Faltan las fechas", error)

    def test_entrada_pasada(self):
        hoy = date(2026, 11, 25)
        error = error_de_fechas(date(2026, 11, 20), date(2026, 12, 6), hoy)
        self.assertIn("anterior a hoy", error)

    def test_salida_anterior_a_entrada(self):
        hoy = date(2026, 11, 25)
        error = error_de_fechas(date(2026, 12, 10), date(2026, 12, 5), hoy)
        self.assertIn("posterior a la entrada", error)


if __name__ == "__main__":
    unittest.main()
