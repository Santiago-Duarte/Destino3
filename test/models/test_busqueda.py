import unittest
from datetime import date
from decimal import Decimal

from pydantic import ValidationError

from src.models.busqueda import EspecificacionBusqueda
from src.models.tipos import BasePresupuesto, TipoAlojamiento


class TestTieneRequisitos(unittest.TestCase):

    def test_sin_campos_no_tiene_requisitos(self):
        espec = EspecificacionBusqueda()

        self.assertFalse(espec.tiene_requisitos())
        self.assertFalse(espec.tiene_preferencias())

    def test_con_presupuesto_o_preferencias_tiene_requisitos(self):
        self.assertTrue(
            EspecificacionBusqueda(presupuesto_monto=100).tiene_requisitos()
        )
        self.assertTrue(
            EspecificacionBusqueda(preferencias="cerca del metro").tiene_requisitos()
        )

    def test_con_distancia_maxima_tiene_requisitos(self):
        self.assertTrue(
            EspecificacionBusqueda(max_distancia_km=1.5).tiene_requisitos()
        )

    def test_preferencias_en_blanco_no_cuenta_como_requisito(self):
        self.assertFalse(
            EspecificacionBusqueda(preferencias="   ").tiene_requisitos()
        )

    def test_filtros_duros_cuentan_como_requisitos(self):
        for campos in (
            {"estrellas_minimas": 4},
            {"rating_minimo": Decimal("4.5")},
            {"desayuno_incluido": True},
            {"tipo_alojamiento": TipoAlojamiento.RESORT},
        ):
            with self.subTest(campos=campos):
                self.assertTrue(EspecificacionBusqueda(**campos).tiene_requisitos())

    def test_solo_filtros_duros_no_son_preferencias_blandas(self):
        espec = EspecificacionBusqueda(
            presupuesto_monto=100,
            estrellas_minimas=4,
        )

        self.assertTrue(espec.tiene_requisitos())
        self.assertFalse(espec.tiene_preferencias())

    def test_punto_de_referencia_es_preferencia_blanda(self):
        espec = EspecificacionBusqueda(punto_referencia="cerca del metro")

        self.assertTrue(espec.tiene_preferencias())


class TestNoches(unittest.TestCase):

    def test_sin_fechas_no_hay_noches(self):
        espec = EspecificacionBusqueda()

        self.assertIsNone(espec.noches())

    def test_cuenta_las_noches_entre_entrada_y_salida(self):
        espec = EspecificacionBusqueda(
            fecha_entrada=date(2026, 12, 4),
            fecha_salida=date(2026, 12, 6),
        )

        self.assertEqual(espec.noches(), 2)


class TestPresupuesto(unittest.TestCase):

    def _espec(self, **campos):
        datos = {
            "fecha_entrada": date(2026, 12, 4),
            "fecha_salida": date(2026, 12, 6),
        }
        datos.update(campos)
        return EspecificacionBusqueda(**datos)

    def test_sin_monto_no_hay_presupuesto(self):
        espec = self._espec()

        self.assertIsNone(espec.presupuesto_noche())
        self.assertIsNone(espec.presupuesto_total())

    def test_base_noche_calcula_total_con_las_noches(self):
        espec = self._espec(presupuesto_monto=100, moneda="USD")

        self.assertEqual(espec.presupuesto_noche(), Decimal("100"))
        self.assertEqual(espec.presupuesto_total(), Decimal("200"))

    def test_base_total_calcula_noche(self):
        espec = self._espec(
            presupuesto_monto=250,
            moneda="USD",
            base_presupuesto=BasePresupuesto.TOTAL,
        )

        self.assertEqual(espec.presupuesto_total(), Decimal("250"))
        self.assertEqual(espec.presupuesto_noche(), Decimal("125"))

    def test_base_total_sin_fechas_no_puede_calcular_noche(self):
        espec = EspecificacionBusqueda(
            presupuesto_monto=250,
            base_presupuesto=BasePresupuesto.TOTAL,
        )

        self.assertEqual(espec.presupuesto_total(), Decimal("250"))
        self.assertIsNone(espec.presupuesto_noche())

    def test_monto_cero_o_negativo_se_ignora(self):
        for valor in (0, -10, "0"):
            with self.subTest(valor=valor):
                self.assertIsNone(
                    EspecificacionBusqueda(presupuesto_monto=valor).presupuesto_monto
                )

    def test_booleano_no_es_un_monto(self):
        self.assertIsNone(
            EspecificacionBusqueda(presupuesto_monto=True).presupuesto_monto
        )

    def test_moneda_desconocida_cae_al_default(self):
        espec = EspecificacionBusqueda(presupuesto_monto=100, moneda="XXX")

        self.assertEqual(espec.moneda, "COP")

    def test_moneda_por_defecto_sigue_la_configuracion(self):
        from src.config import settings

        self.assertEqual(EspecificacionBusqueda().moneda, settings.MONEDA_POR_DEFECTO)

    def test_tipo_de_alojamiento_acepta_valores_canonicos(self):
        for texto, esperado in (
            ("hotel", TipoAlojamiento.HOTEL),
            ("apartamento", TipoAlojamiento.APARTAMENTO),
            ("hostal", TipoAlojamiento.HOSTAL),
            ("cualquiera", TipoAlojamiento.CUALQUIERA),
        ):
            with self.subTest(texto=texto):
                espec = EspecificacionBusqueda(tipo_alojamiento=texto)
                self.assertEqual(espec.tipo_alojamiento, esperado)

    def test_filtros_fuera_de_rango_se_ignoran(self):
        espec = EspecificacionBusqueda(
            estrellas_minimas=9,
            rating_minimo=Decimal("9"),
        )

        self.assertIsNone(espec.estrellas_minimas)
        self.assertIsNone(espec.rating_minimo)

    def test_tipo_de_alojamiento_desconocido_es_error_de_validacion(self):
        with self.assertRaises(ValidationError):
            EspecificacionBusqueda(tipo_alojamiento="castillo")
