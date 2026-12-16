import unittest
from datetime import date
from decimal import Decimal

from src.models.busqueda import EspecificacionBusqueda
from src.models.tipos import BasePresupuesto, CumplePresupuesto
from src.services.precios import cumple_presupuesto, extraer_precio


def propiedad(noche=None, total=None, nivel="after_taxes_fees"):
    """Propiedad mínima de SerpAPI con el nivel de impuestos indicado."""
    datos = {}
    if noche is not None:
        datos["rate_per_night"] = {f"extracted_{nivel}": noche}
    if total is not None:
        datos["total_rate"] = {f"extracted_{nivel}": total}
    return datos


def espec(**campos):
    datos = {
        "fecha_entrada": date(2026, 12, 4),
        "fecha_salida": date(2026, 12, 6),
        "moneda": "USD",
    }
    datos.update(campos)
    return EspecificacionBusqueda(**datos)


class TestSeleccionDePrecio(unittest.TestCase):

    def test_after_taxes_con_noche_y_total_reales(self):
        precio = extraer_precio(
            propiedad(noche=105, total=210), 2, "USD"
        )

        self.assertEqual(precio.noche, Decimal("105"))
        self.assertEqual(precio.total, Decimal("210"))
        self.assertIs(precio.con_impuestos, True)
        self.assertFalse(precio.estimado)

    def test_after_taxes_solo_total_calcula_la_noche(self):
        precio = extraer_precio(propiedad(total=210), 2, "USD")

        self.assertEqual(precio.noche, Decimal("105"))
        self.assertEqual(precio.total, Decimal("210"))
        self.assertIs(precio.con_impuestos, True)
        self.assertTrue(precio.estimado)

    def test_after_taxes_solo_noche_calcula_el_total(self):
        precio = extraer_precio(propiedad(noche=105), 2, "USD")

        self.assertEqual(precio.noche, Decimal("105"))
        self.assertEqual(precio.total, Decimal("210"))
        self.assertTrue(precio.estimado)

    def test_sin_noches_no_divide_ni_multiplica(self):
        precio = extraer_precio(propiedad(noche=105), None, "USD")

        self.assertEqual(precio.noche, Decimal("105"))
        self.assertIsNone(precio.total)
        self.assertFalse(precio.estimado)

    def test_sin_noches_y_solo_total_no_inventa_la_noche(self):
        precio = extraer_precio(propiedad(total=210), None, "USD")

        self.assertIsNone(precio.noche)
        self.assertEqual(precio.total, Decimal("210"))

    def test_noches_cero_no_calcula(self):
        precio = extraer_precio(propiedad(noche=105), 0, "USD")

        self.assertEqual(precio.noche, Decimal("105"))
        self.assertIsNone(precio.total)

    def test_si_no_hay_after_usa_lowest(self):
        precio = extraer_precio(propiedad(noche=100, total=200, nivel="lowest"),
                                2, "USD")

        self.assertEqual(precio.noche, Decimal("100"))
        self.assertEqual(precio.total, Decimal("200"))
        self.assertIsNone(precio.con_impuestos)

    def test_si_no_hay_after_ni_lowest_usa_before(self):
        precio = extraer_precio(
            propiedad(noche=90, total=180, nivel="before_taxes_fees"), 2, "USD"
        )

        self.assertIs(precio.con_impuestos, False)

    def test_un_solo_nivel_es_coherente(self):
        # after solo trae noche; el total de lowest no debe mezclarse.
        datos = {
            "rate_per_night": {
                "extracted_after_taxes_fees": 105,
                "extracted_lowest": 100,
            },
            "total_rate": {
                "extracted_lowest": 200,
            },
        }

        precio = extraer_precio(datos, 2, "USD")

        self.assertEqual(precio.noche, Decimal("105"))
        self.assertEqual(precio.total, Decimal("210"))
        self.assertIs(precio.con_impuestos, True)
        self.assertTrue(precio.estimado)

    def test_total_real_distinto_del_calculado_se_respeta(self):
        precio = extraer_precio(propiedad(noche=105, total=215), 2, "USD")

        self.assertEqual(precio.noche, Decimal("105"))
        self.assertEqual(precio.total, Decimal("215"))
        self.assertFalse(precio.estimado)

    def test_valores_invalidos_se_descartan(self):
        for valor in ("N/A", "", "abc", None, float("nan"), float("inf"), -10, 0, True):
            with self.subTest(valor=valor):
                precio = extraer_precio(
                    {"rate_per_night": {"extracted_lowest": valor}}, 2, "USD"
                )
                self.assertIsNone(precio.noche)
                self.assertIsNone(precio.total)

    def test_todo_ausente_devuelve_precio_desconocido(self):
        precio = extraer_precio({}, 2, "USD")

        self.assertIsNone(precio.noche)
        self.assertIsNone(precio.total)
        self.assertIsNone(precio.con_impuestos)
        self.assertFalse(precio.estimado)

    def test_conserva_la_moneda_sin_convertir(self):
        precio = extraer_precio(propiedad(noche=200000, total=400000), 2, "COP")

        self.assertEqual(precio.moneda, "COP")
        self.assertEqual(precio.noche, Decimal("200000"))


class TestCumplePresupuesto(unittest.TestCase):

    def _precio(self, noche=None, total=None):
        return extraer_precio(
            propiedad(noche=noche, total=total), 2, "USD"
        )

    def test_sin_presupuesto_siempre_cumple(self):
        self.assertEqual(
            cumple_presupuesto(self._precio(noche=500), espec()),
            CumplePresupuesto.CUMPLE,
        )

    def test_base_noche_compara_contra_la_noche(self):
        precio = self._precio(noche=100, total=210)

        self.assertEqual(
            cumple_presupuesto(precio, espec(presupuesto_monto=100)),
            CumplePresupuesto.CUMPLE,
        )
        self.assertEqual(
            cumple_presupuesto(precio, espec(presupuesto_monto=Decimal("99.99"))),
            CumplePresupuesto.NO_CUMPLE,
        )

    def test_base_total_compara_contra_el_total(self):
        precio = self._precio(noche=105, total=210)

        self.assertEqual(
            cumple_presupuesto(
                precio,
                espec(
                    presupuesto_monto=210,
                    base_presupuesto=BasePresupuesto.TOTAL,
                ),
            ),
            CumplePresupuesto.CUMPLE,
        )
        self.assertEqual(
            cumple_presupuesto(
                precio,
                espec(
                    presupuesto_monto=Decimal("209.99"),
                    base_presupuesto=BasePresupuesto.TOTAL,
                ),
            ),
            CumplePresupuesto.NO_CUMPLE,
        )

    def test_precio_desconocido_no_cumple_ni_falla(self):
        self.assertEqual(
            cumple_presupuesto(self._precio(), espec(presupuesto_monto=100)),
            CumplePresupuesto.DESCONOCIDO,
        )

    def test_base_total_sin_fechas_compara_contra_el_total(self):
        precio = self._precio(noche=105)
        sin_fechas = EspecificacionBusqueda(
            presupuesto_monto=300,
            base_presupuesto=BasePresupuesto.TOTAL,
        )

        self.assertEqual(
            cumple_presupuesto(precio, sin_fechas),
            CumplePresupuesto.CUMPLE,
        )

    def test_base_total_sin_total_pero_con_noche_es_desconocido(self):
        precio = extraer_precio(propiedad(noche=105), None, "USD")

        self.assertEqual(
            cumple_presupuesto(
                precio,
                espec(
                    presupuesto_monto=300,
                    base_presupuesto=BasePresupuesto.TOTAL,
                ),
            ),
            CumplePresupuesto.DESCONOCIDO,
        )
