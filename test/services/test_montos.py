import unittest
from decimal import Decimal

from src.dominio.objetos_valor.montos import formatear_monto


class TestFormatearMonto(unittest.TestCase):

    def test_cop_sin_decimales_y_miles_con_punto(self):
        self.assertEqual(formatear_monto(Decimal("1234567"), "COP"), "COP $1.234.567")

    def test_usd_con_dos_decimales(self):
        self.assertEqual(formatear_monto(Decimal("1234.5"), "USD"), "US$1.234,50")

    def test_redondeo_half_up(self):
        self.assertEqual(formatear_monto(Decimal("1.005"), "USD"), "US$1,01")
