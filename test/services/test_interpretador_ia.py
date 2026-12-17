import json
import unittest
from datetime import date
from decimal import Decimal
from unittest.mock import Mock, patch

from src.config import settings
from src.models.busqueda import EspecificacionBusqueda
from src.models.interpretacion import (
    AccionConversacion,
    InterpretacionFrase,
    RespuestaConversacion,
)
from src.models.tipos import BasePresupuesto
from src.services.interpretador_ia import InterpretadorIA, aplicar_respuesta

FRASE = "quiero hoteles en Medellin, Colombia hasta 100 USD cerca del metro"


def respuesta_con(**campos) -> Mock:
    datos = {
        "ciudad": "Medellin",
        "pais": "Colombia",
        "fecha_entrada": "2026-12-04",
        "fecha_salida": "2026-12-06",
        "adultos": 2,
        "ninos": 1,
        "mascotas": True,
        "presupuesto_monto": 100,
        "presupuesto_sugerido": None,
        "moneda": "USD",
        "base_presupuesto": "noche",
        "preferencias": "cerca del metro",
        "max_distancia_km": None,
    }
    datos.update(campos)
    return Mock(text=json.dumps(datos))


def respuesta_conversacion(**campos) -> Mock:
    datos = {
        "ciudad": None,
        "pais": None,
        "fecha_entrada": None,
        "fecha_salida": None,
        "adultos": None,
        "ninos": None,
        "mascotas": None,
        "presupuesto_monto": None,
        "presupuesto_sugerido": None,
        "moneda": None,
        "base_presupuesto": None,
        "preferencias": "",
        "max_distancia_km": None,
        "punto_referencia": None,
        "estrellas_minimas": None,
        "desayuno_incluido": None,
        "tipo_alojamiento": None,
        "rating_minimo": None,
        "accion": "cambiar",
        "campos_a_limpiar": [],
    }
    datos.update(campos)
    return Mock(text=json.dumps(datos))


@patch("time.sleep")
@patch("src.services.gemini.settings.GEMINI_API_KEY", "clave-prueba")
@patch("src.services.gemini.genai.Client")
class TestInterpretadorIA(unittest.TestCase):

    def _interpretar(self, cliente_mock, respuesta: Mock) -> EspecificacionBusqueda:
        cliente_mock.return_value.models.generate_content.return_value = respuesta
        return InterpretadorIA().interpretar(FRASE)

    def test_extrae_normaliza_y_manda_la_frase_al_prompt(self, cliente_mock, _sleep):
        espec = self._interpretar(cliente_mock, respuesta_con(
            ciudad="  Medellin ",
            pais=" Colombia",
            preferencias="  cerca del metro  ",
        ))

        self.assertEqual(espec.ciudad, "Medellin")
        self.assertEqual(espec.pais, "Colombia")
        self.assertEqual(espec.presupuesto_monto, Decimal("100"))
        self.assertTrue(espec.moneda_explicita)
        self.assertEqual(espec.moneda, "USD")
        self.assertEqual(espec.base_presupuesto, BasePresupuesto.NOCHE)
        self.assertEqual(espec.preferencias, "cerca del metro")

        llamada = cliente_mock.return_value.models.generate_content.call_args
        self.assertIn(FRASE, llamada.kwargs["contents"])
        self.assertIs(llamada.kwargs["config"].response_schema, InterpretacionFrase)

    def test_extrae_fechas_y_ocupacion(self, cliente_mock, _sleep):
        espec = self._interpretar(cliente_mock, respuesta_con())

        self.assertEqual(espec.fecha_entrada, date(2026, 12, 4))
        self.assertEqual(espec.fecha_salida, date(2026, 12, 6))
        self.assertEqual(espec.adultos, 2)
        self.assertEqual(espec.ninos, 1)
        self.assertTrue(espec.mascotas)
        self.assertEqual(espec.noches(), 2)

    def test_el_prompt_incluye_la_fecha_de_hoy_y_pide_resolver_relativas(
            self, cliente_mock, _sleep
    ):
        self._interpretar(cliente_mock, respuesta_con())

        prompt = cliente_mock.return_value.models.generate_content.call_args.kwargs["contents"]
        self.assertIn(date.today().isoformat(), prompt)
        self.assertIn("este finde", prompt)
        self.assertIn("en dos semanas", prompt)

    def test_el_prompt_pide_no_inferir_la_moneda_del_pais(self, cliente_mock, _sleep):
        self._interpretar(cliente_mock, respuesta_con())

        prompt = cliente_mock.return_value.models.generate_content.call_args.kwargs["contents"]
        self.assertIn("No deduzcas la moneda del país", prompt)

    def test_mascotas_false_se_conserva(self, cliente_mock, _sleep):
        self.assertFalse(
            self._interpretar(cliente_mock, respuesta_con(mascotas=False)).mascotas
        )

    def test_datos_ausentes_quedan_en_none(self, cliente_mock, _sleep):
        espec = self._interpretar(cliente_mock, respuesta_con(
            fecha_entrada=None,
            fecha_salida=None,
            adultos=None,
            ninos=None,
            mascotas=None,
        ))

        self.assertIsNone(espec.fecha_entrada)
        self.assertIsNone(espec.fecha_salida)
        self.assertIsNone(espec.adultos)
        self.assertIsNone(espec.ninos)
        self.assertIsNone(espec.mascotas)

    def test_fecha_invalida_queda_en_none(self, cliente_mock, _sleep):
        espec = self._interpretar(cliente_mock, respuesta_con(
            fecha_entrada="04/12/2026",
        ))

        self.assertIsNone(espec.fecha_entrada)
        self.assertEqual(espec.fecha_salida, date(2026, 12, 6))

    def test_ocupacion_invalida_queda_en_none(self, cliente_mock, _sleep):
        espec = self._interpretar(cliente_mock, respuesta_con(adultos=0, ninos=-1))

        self.assertIsNone(espec.adultos)
        self.assertIsNone(espec.ninos)

    def test_sin_ciudad_la_deja_vacia_para_que_el_cli_pregunte(
            self, cliente_mock, _sleep
    ):
        espec = self._interpretar(cliente_mock, respuesta_con(ciudad="   "))

        self.assertEqual(espec.ciudad, "")

    def test_sin_pais_lo_deja_vacio(self, cliente_mock, _sleep):
        espec = self._interpretar(cliente_mock, respuesta_con(pais=None))

        self.assertEqual(espec.pais, "")
        self.assertEqual(espec.destino_completo(), "Medellin")

    def test_presupuesto_cero_o_negativo_queda_en_none(self, cliente_mock, _sleep):
        self.assertIsNone(
            self._interpretar(
                cliente_mock, respuesta_con(presupuesto_monto=0)
            ).presupuesto_monto
        )
        self.assertIsNone(
            self._interpretar(
                cliente_mock, respuesta_con(presupuesto_monto=-10)
            ).presupuesto_monto
        )

    def test_sin_presupuesto_ni_preferencias_queda_sin_requisitos(
            self, cliente_mock, _sleep
    ):
        espec = self._interpretar(cliente_mock, respuesta_con(
            presupuesto_monto=None,
            presupuesto_sugerido=None,
            moneda=None,
            preferencias="   ",
        ))

        self.assertIsNone(espec.presupuesto_monto)
        self.assertEqual(espec.preferencias, "")
        self.assertFalse(espec.tiene_requisitos())
        self.assertEqual(espec.moneda, settings.MONEDA_POR_DEFECTO)
        self.assertFalse(espec.moneda_explicita)

    def test_extrae_la_distancia_maxima(self, cliente_mock, _sleep):
        espec = self._interpretar(cliente_mock, respuesta_con(max_distancia_km=1.5))

        self.assertEqual(espec.max_distancia_km, 1.5)
        self.assertTrue(espec.tiene_requisitos())

    def test_distancia_maxima_cero_o_negativa_queda_en_none(self, cliente_mock, _sleep):
        self.assertIsNone(
            self._interpretar(
                cliente_mock, respuesta_con(max_distancia_km=0)
            ).max_distancia_km
        )
        self.assertIsNone(
            self._interpretar(
                cliente_mock, respuesta_con(max_distancia_km=-2)
            ).max_distancia_km
        )


@patch("time.sleep")
@patch("src.services.gemini.settings.GEMINI_API_KEY", "clave-prueba")
@patch("src.services.gemini.genai.Client")
class TestMonedaYBase(unittest.TestCase):

    def _interpretar(self, cliente_mock, respuesta: Mock) -> EspecificacionBusqueda:
        cliente_mock.return_value.models.generate_content.return_value = respuesta
        return InterpretadorIA().interpretar(FRASE)

    def test_monedas_iso_explicitas_se_respetan(self, cliente_mock, _sleep):
        for codigo in ("EUR", "COP", "USD", "MXN", "BRL", "GBP", "ARS", "CLP", "PEN"):
            with self.subTest(codigo=codigo):
                espec = self._interpretar(
                    cliente_mock, respuesta_con(moneda=codigo)
                )
                self.assertEqual(espec.moneda, codigo)
                self.assertTrue(espec.moneda_explicita)
                self.assertEqual(espec.avisos, [])

    def test_moneda_en_minusculas_se_normaliza(self, cliente_mock, _sleep):
        espec = self._interpretar(cliente_mock, respuesta_con(moneda="eur"))

        self.assertEqual(espec.moneda, "EUR")
        self.assertTrue(espec.moneda_explicita)

    def test_sin_moneda_usa_el_default_sin_marcarla_como_explicita(
            self, cliente_mock, _sleep
    ):
        espec = self._interpretar(cliente_mock, respuesta_con(moneda=None))

        self.assertEqual(espec.moneda, settings.MONEDA_POR_DEFECTO)
        self.assertFalse(espec.moneda_explicita)

    def test_moneda_desconocida_usa_el_default_y_avisa(self, cliente_mock, _sleep):
        espec = self._interpretar(cliente_mock, respuesta_con(moneda="dinero"))

        self.assertEqual(espec.moneda, settings.MONEDA_POR_DEFECTO)
        self.assertFalse(espec.moneda_explicita)
        self.assertTrue(any("no reconocida" in a for a in espec.avisos))

    def test_dolar_solo_no_es_moneda_explicita(self, cliente_mock, _sleep):
        espec = self._interpretar(cliente_mock, respuesta_con(moneda="$"))

        self.assertEqual(espec.moneda, settings.MONEDA_POR_DEFECTO)
        self.assertFalse(espec.moneda_explicita)

    def test_base_total_se_respeta(self, cliente_mock, _sleep):
        espec = self._interpretar(
            cliente_mock, respuesta_con(base_presupuesto="total")
        )

        self.assertEqual(espec.base_presupuesto, BasePresupuesto.TOTAL)

    def test_base_ausente_se_asume_por_noche(self, cliente_mock, _sleep):
        espec = self._interpretar(
            cliente_mock, respuesta_con(base_presupuesto="no_especificado")
        )

        self.assertEqual(espec.base_presupuesto, BasePresupuesto.NOCHE)


@patch("time.sleep")
@patch("src.services.gemini.settings.GEMINI_API_KEY", "clave-prueba")
@patch("src.services.gemini.genai.Client")
class TestPresupuestoSugerido(unittest.TestCase):

    def _interpretar(self, cliente_mock, respuesta: Mock) -> EspecificacionBusqueda:
        cliente_mock.return_value.models.generate_content.return_value = respuesta
        return InterpretadorIA().interpretar(FRASE)

    def test_presupuesto_vago_se_convierte_en_sugerencia(self, cliente_mock, _sleep):
        espec = self._interpretar(
            cliente_mock,
            respuesta_con(presupuesto_monto=None, presupuesto_sugerido=75),
        )

        self.assertIsNone(espec.presupuesto_monto)
        self.assertEqual(espec.presupuesto_sugerido, Decimal("75"))

    def test_si_hay_monto_claro_se_ignora_la_sugerencia(self, cliente_mock, _sleep):
        espec = self._interpretar(
            cliente_mock,
            respuesta_con(presupuesto_monto=100, presupuesto_sugerido=75),
        )

        self.assertEqual(espec.presupuesto_monto, Decimal("100"))
        self.assertIsNone(espec.presupuesto_sugerido)

    def test_sugerencia_cero_o_negativa_se_ignora(self, cliente_mock, _sleep):
        espec = self._interpretar(
            cliente_mock,
            respuesta_con(presupuesto_monto=None, presupuesto_sugerido=0),
        )

        self.assertIsNone(espec.presupuesto_sugerido)


@patch("time.sleep")
@patch("src.services.gemini.settings.GEMINI_API_KEY", "clave-prueba")
@patch("src.services.gemini.genai.Client")
class TestFiltrosInterpretados(unittest.TestCase):

    def _interpretar(self, cliente_mock, respuesta: Mock) -> EspecificacionBusqueda:
        cliente_mock.return_value.models.generate_content.return_value = respuesta
        return InterpretadorIA().interpretar(FRASE)

    def test_estrellas_y_rating_no_se_confunden(self, cliente_mock, _sleep):
        espec = self._interpretar(
            cliente_mock,
            respuesta_con(estrellas_minimas=4, rating_minimo=4.5),
        )

        self.assertEqual(espec.estrellas_minimas, 4)
        self.assertEqual(espec.rating_minimo, Decimal("4.5"))

    def test_estrellas_fuera_de_rango_se_ignoran(self, cliente_mock, _sleep):
        self.assertIsNone(
            self._interpretar(
                cliente_mock, respuesta_con(estrellas_minimas=7)
            ).estrellas_minimas
        )

    def test_desayuno_incluido_solo_acepta_true(self, cliente_mock, _sleep):
        self.assertIs(
            self._interpretar(
                cliente_mock, respuesta_con(desayuno_incluido=True)
            ).desayuno_incluido,
            True,
        )

    def test_sin_desayuno_no_es_un_filtro_duro(self, cliente_mock, _sleep):
        espec = self._interpretar(
            cliente_mock, respuesta_con(desayuno_incluido=False)
        )

        self.assertIsNone(espec.desayuno_incluido)

    def test_airbnb_no_soportado_se_avisa_en_pantalla(self, cliente_mock, _sleep):
        espec = self._interpretar(
            cliente_mock, respuesta_con(tipo_alojamiento="airbnb")
        )

        self.assertIsNone(espec.tipo_alojamiento)
        self.assertTrue(any("Airbnb no soportado" in a for a in espec.avisos))

    def test_tipo_hotelero_se_normaliza(self, cliente_mock, _sleep):
        espec = self._interpretar(
            cliente_mock, respuesta_con(tipo_alojamiento="Resort")
        )

        self.assertEqual(espec.tipo_alojamiento.value, "resort")

    def test_tipo_no_canonico_se_ignora(self, cliente_mock, _sleep):
        espec = self._interpretar(
            cliente_mock, respuesta_con(tipo_alojamiento="hoteles")
        )

        self.assertIsNone(espec.tipo_alojamiento)
        self.assertTrue(any("no reconocido" in a for a in espec.avisos))


@patch("time.sleep")
@patch("src.services.gemini.settings.GEMINI_API_KEY", "clave-prueba")
@patch("src.services.gemini.genai.Client")
class TestResponder(unittest.TestCase):

    def _responder(
            self,
            cliente_mock,
            espec: EspecificacionBusqueda,
            respuesta: Mock,
            texto: str = "dale",
            **kwargs,
    ) -> RespuestaConversacion:
        cliente_mock.return_value.models.generate_content.return_value = respuesta
        return InterpretadorIA().responder(espec, texto, **kwargs)

    def test_una_respuesta_parcial_no_borra_lo_ya_conocido(
            self, cliente_mock, _sleep
    ):
        actual = EspecificacionBusqueda(
            ciudad="Medellin",
            pais="Colombia",
            fecha_entrada=date(2026, 12, 4),
            fecha_salida=date(2026, 12, 6),
            adultos=2,
            presupuesto_monto=100,
            moneda="USD",
            moneda_explicita=True,
        )

        decision = self._responder(
            cliente_mock,
            actual,
            respuesta_conversacion(ciudad="Cartagena"),
        )
        resultado = aplicar_respuesta(actual, decision)

        self.assertEqual(resultado.ciudad, "Cartagena")
        self.assertEqual(resultado.pais, "Colombia")
        self.assertEqual(resultado.fecha_entrada, date(2026, 12, 4))
        self.assertEqual(resultado.adultos, 2)
        self.assertEqual(resultado.presupuesto_monto, Decimal("100"))
        self.assertEqual(resultado.moneda, "USD")

    def test_la_respuesta_puede_cambiar_las_fechas(self, cliente_mock, _sleep):
        actual = EspecificacionBusqueda(ciudad="Medellin")

        decision = self._responder(
            cliente_mock,
            actual,
            respuesta_conversacion(
                fecha_entrada="2026-12-04",
                fecha_salida="2026-12-06",
            ),
        )
        resultado = aplicar_respuesta(actual, decision)

        self.assertEqual(resultado.fecha_entrada, date(2026, 12, 4))
        self.assertEqual(resultado.fecha_salida, date(2026, 12, 6))

    def test_solo_marca_la_moneda_cuando_la_respuesta_la_nombra(
            self, cliente_mock, _sleep
    ):
        actual = EspecificacionBusqueda(
            ciudad="Medellin",
            presupuesto_monto=100,
            moneda="COP",
            moneda_explicita=False,
        )

        decision = self._responder(
            cliente_mock,
            actual,
            respuesta_conversacion(moneda="EUR"),
            texto="en euros",
        )
        resultado = aplicar_respuesta(actual, decision)

        self.assertEqual(resultado.moneda, "EUR")
        self.assertTrue(resultado.moneda_explicita)

    def test_si_la_moneda_no_era_explicita_el_prompt_la_oculta(
            self, cliente_mock, _sleep
    ):
        actual = EspecificacionBusqueda(
            ciudad="Medellin",
            presupuesto_monto=100,
            moneda="COP",
            moneda_explicita=False,
        )

        self._responder(
            cliente_mock,
            actual,
            respuesta_conversacion(),
            texto="en euros",
        )

        prompt = cliente_mock.return_value.models.generate_content.call_args.kwargs[
            "contents"
        ]
        self.assertIn('"moneda": null', prompt)
        self.assertIn("vuelve a proponer", prompt)

    def test_monto_claro_reemplaza_la_sugerencia(self, cliente_mock, _sleep):
        actual = EspecificacionBusqueda(
            ciudad="Medellin",
            presupuesto_sugerido=Decimal("80"),
            moneda="USD",
            moneda_explicita=True,
        )

        decision = self._responder(
            cliente_mock,
            actual,
            respuesta_conversacion(
                presupuesto_monto=120,
                base_presupuesto="noche",
            ),
            texto="120 USD",
        )
        resultado = aplicar_respuesta(actual, decision)

        self.assertEqual(resultado.presupuesto_monto, Decimal("120"))
        self.assertIsNone(resultado.presupuesto_sugerido)

    def test_la_base_se_puede_cambiar_de_total_a_noche(self, cliente_mock, _sleep):
        actual = EspecificacionBusqueda(
            ciudad="Medellin",
            presupuesto_monto=300,
            base_presupuesto=BasePresupuesto.TOTAL,
            moneda="USD",
            moneda_explicita=True,
        )

        decision = self._responder(
            cliente_mock,
            actual,
            respuesta_conversacion(base_presupuesto="noche"),
        )
        resultado = aplicar_respuesta(actual, decision)

        self.assertEqual(resultado.base_presupuesto, BasePresupuesto.NOCHE)

    def test_el_prompt_del_resumen_no_convierte_un_no_en_cancelacion(
            self, cliente_mock, _sleep
    ):
        actual = EspecificacionBusqueda(ciudad="Medellin")

        self._responder(
            cliente_mock,
            actual,
            respuesta_conversacion(accion="rechazar"),
            texto="no",
            estado="resumen",
            resumen_actual="Destino: Medellin",
        )

        prompt = cliente_mock.return_value.models.generate_content.call_args.kwargs[
            "contents"
        ]
        self.assertIn('"no" o "no sé" -> rechazar', prompt)
        self.assertIn('"cancela"', prompt)
        self.assertIn("no cancela", prompt)
        self.assertIn("Destino: Medellin", prompt)

    def test_el_prompt_del_presupuesto_incluye_la_propuesta(
            self, cliente_mock, _sleep
    ):
        actual = EspecificacionBusqueda(
            ciudad="Medellin",
            presupuesto_sugerido=80,
            moneda="USD",
            moneda_explicita=True,
        )

        self._responder(
            cliente_mock,
            actual,
            respuesta_conversacion(),
            estado="presupuesto_sugerido",
        )

        prompt = cliente_mock.return_value.models.generate_content.call_args.kwargs[
            "contents"
        ]
        self.assertIn("propuesta de un máximo por noche", prompt)
        self.assertIn("sin_limite", prompt)
        self.assertIn("presupuesto_sugerido", prompt)


class TestAplicarRespuesta(unittest.TestCase):

    def _actual(self, **cambios) -> EspecificacionBusqueda:
        datos = {
            "ciudad": "Medellin",
            "pais": "Colombia",
            "fecha_entrada": date(2026, 12, 4),
            "fecha_salida": date(2026, 12, 6),
            "adultos": 2,
            "ninos": 0,
            "mascotas": False,
            "presupuesto_monto": 100,
            "presupuesto_sugerido": 80,
            "moneda": "USD",
            "moneda_explicita": True,
            "preferencias": "cerca del metro",
        }
        datos.update(cambios)
        return EspecificacionBusqueda(**datos)

    def test_confirmar_sin_cambios_no_modifica_nada(self):
        actual = self._actual()
        decision = RespuestaConversacion.model_validate({"accion": "confirmar"})

        self.assertEqual(aplicar_respuesta(actual, decision), actual)

    def test_limpiar_el_presupuesto_borra_monto_y_sugerencia(self):
        actual = self._actual()
        decision = RespuestaConversacion.model_validate({
            "accion": "cambiar",
            "campos_a_limpiar": ["presupuesto_monto"],
        })

        resultado = aplicar_respuesta(actual, decision)

        self.assertIsNone(resultado.presupuesto_monto)
        self.assertIsNone(resultado.presupuesto_sugerido)

    def test_limpiar_mascotas_y_preferencias(self):
        actual = self._actual()
        decision = RespuestaConversacion.model_validate({
            "accion": "cambiar",
            "campos_a_limpiar": ["mascotas", "preferencias"],
        })

        resultado = aplicar_respuesta(actual, decision)

        self.assertIsNone(resultado.mascotas)
        self.assertEqual(resultado.preferencias, "")

    def test_no_se_puede_limpiar_la_ciudad(self):
        actual = self._actual()
        decision = RespuestaConversacion.model_validate({
            "accion": "cambiar",
            "campos_a_limpiar": ["ciudad"],
        })

        resultado = aplicar_respuesta(actual, decision)

        self.assertEqual(decision.campos_a_limpiar, [])
        self.assertEqual(resultado.ciudad, "Medellin")

    def test_un_valor_nuevo_gana_sobre_la_limpieza(self):
        actual = self._actual()
        decision = RespuestaConversacion.model_validate({
            "accion": "cambiar",
            "mascotas": True,
            "campos_a_limpiar": ["mascotas"],
        })

        resultado = aplicar_respuesta(actual, decision)

        self.assertTrue(resultado.mascotas)

    def test_una_lista_de_limpieza_desconocida_se_ignora(self):
        decision = RespuestaConversacion.model_validate({
            "accion": "cambiar",
            "campos_a_limpiar": ["ciudad", "moneda", "inventado", "mascotas"],
        })

        self.assertEqual(decision.campos_a_limpiar, ["mascotas"])


class TestContratoDeFrontera(unittest.TestCase):

    def test_los_numeros_llegan_como_numeros_y_las_fechas_como_texto(self):
        datos = InterpretacionFrase.model_validate({
            "ciudad": "Cali",
            "presupuesto_monto": "200000",
            "presupuesto_sugerido": 80.5,
            "fecha_entrada": "2026-12-04",
        })

        self.assertEqual(datos.presupuesto_monto, 200000.0)
        self.assertEqual(datos.presupuesto_sugerido, 80.5)
        self.assertEqual(datos.fecha_entrada, "2026-12-04")

    def test_valores_invalidos_quedan_en_none(self):
        datos = InterpretacionFrase.model_validate({
            "adultos": "dos",
            "mascotas": "sí",
            "presupuesto_monto": "mucho",
        })

        self.assertIsNone(datos.adultos)
        self.assertIsNone(datos.mascotas)
        self.assertIsNone(datos.presupuesto_monto)

    def test_respuesta_conversacion_normaliza_accion_y_limpiezas(self):
        datos = RespuestaConversacion.model_validate({
            "accion": "CANCELAR",
            "campos_a_limpiar": ["mascotas", "ciudad", "mascotas", "inventado"],
        })

        self.assertEqual(datos.accion, "cancelar")
        self.assertEqual(datos.campos_a_limpiar, ["mascotas"])

    def test_accion_desconocida_queda_en_sin_entender(self):
        datos = RespuestaConversacion.model_validate({"accion": "quizá"})

        self.assertEqual(datos.accion, "sin_entender")

    def test_accion_confirmar_es_la_que_espera_el_motor(self):
        datos = RespuestaConversacion.model_validate({"accion": "confirmar"})

        self.assertTrue(datos.accion_es(AccionConversacion.CONFIRMAR))


@patch("time.sleep")
@patch("src.services.gemini.settings.GEMINI_API_KEY", "clave-prueba")
@patch("src.services.gemini.genai.Client")
class TestFechasDeterministas(unittest.TestCase):

    HOY = date(2026, 12, 17)

    def _interpretar(self, cliente_mock, frase: str, respuesta: Mock):
        cliente_mock.return_value.models.generate_content.return_value = respuesta
        return InterpretadorIA().interpretar(frase, hoy=self.HOY)

    def test_fin_de_semana_ignora_un_lunes_del_modelo(self, cliente_mock, _sleep):
        espec = self._interpretar(
            cliente_mock,
            "Quiero un apartamento en Medellín este fin de semana para 4 adultos.",
            respuesta_con(
                fecha_entrada="2026-12-18",
                fecha_salida="2026-12-21",
            ),
        )

        self.assertEqual(espec.fecha_entrada, date(2026, 12, 18))
        self.assertEqual(espec.fecha_salida, date(2026, 12, 20))

    def test_rango_invertido_se_conserva_para_que_la_validacion_lo_rechace(
            self, cliente_mock, _sleep
    ):
        espec = self._interpretar(
            cliente_mock,
            "Hoteles en Cartagena del 10 al 8 de enero para 2 adultos.",
            respuesta_con(
                fecha_entrada="2027-01-10",
                fecha_salida="2027-01-18",
            ),
        )

        self.assertEqual(espec.fecha_entrada, date(2027, 1, 10))
        self.assertEqual(espec.fecha_salida, date(2027, 1, 8))

    def test_rango_valido_no_se_toca(self, cliente_mock, _sleep):
        espec = self._interpretar(
            cliente_mock,
            "Hoteles en Cartagena del 8 al 10 de enero para 2 adultos.",
            respuesta_con(
                fecha_entrada="2027-01-08",
                fecha_salida="2027-01-10",
            ),
        )

        self.assertEqual(espec.fecha_entrada, date(2027, 1, 8))
        self.assertEqual(espec.fecha_salida, date(2027, 1, 10))

    def test_el_prompt_incluye_reglas_de_fin_de_semana_y_rangos(self, cliente_mock, _sleep):
        self._interpretar(
            cliente_mock,
            "Hoteles en Medellín este fin de semana",
            respuesta_con(fecha_entrada="2026-12-18", fecha_salida="2026-12-20"),
        )

        prompt = cliente_mock.return_value.models.generate_content.call_args.kwargs["contents"]
        self.assertIn("viernes a domingo", prompt)
        self.assertIn("no las corrijas", prompt)

    def test_respuesta_con_rango_invertido_tambien_se_corrige(self, cliente_mock, _sleep):
        cliente_mock.return_value.models.generate_content.return_value = respuesta_conversacion(
            fecha_entrada="2027-01-10",
            fecha_salida="2027-01-18",
            accion="cambiar",
        )
        actual = EspecificacionBusqueda(ciudad="Cartagena")

        decision = InterpretadorIA().responder(
            actual,
            "mejor del 10 al 8 de enero",
            hoy=self.HOY,
        )

        self.assertEqual(decision.fecha_entrada, "2027-01-10")
        self.assertEqual(decision.fecha_salida, "2027-01-08")

    def test_respuesta_con_fin_de_semana_usa_viernes_a_domingo(self, cliente_mock, _sleep):
        cliente_mock.return_value.models.generate_content.return_value = respuesta_conversacion(
            fecha_entrada="2026-12-18",
            fecha_salida="2026-12-21",
            accion="cambiar",
        )
        actual = EspecificacionBusqueda(ciudad="Medellín")

        decision = InterpretadorIA().responder(
            actual,
            "mejor este fin de semana",
            hoy=self.HOY,
        )

        self.assertEqual(decision.fecha_entrada, "2026-12-18")
        self.assertEqual(decision.fecha_salida, "2026-12-20")
