"""Tests del adaptador Gemini del puerto InterpretadorFrase."""

from __future__ import annotations

import unittest
from datetime import date
from decimal import Decimal

from src.aplicacion.dto.turno_conversacion import AccionConversacionDTO
from src.dominio.entidades.criterios_busqueda import CriteriosBusqueda
from src.dominio.objetos_valor.moneda import Moneda
from src.dominio.objetos_valor.tipos import BasePresupuesto, TipoAlojamiento
from src.infraestructura.proveedores.gemini.adaptador_interpretador import (
    InterpretadorGemini,
)
from src.infraestructura.proveedores.gemini.schemas import (
    InterpretacionFraseIA,
    RespuestaConversacionIA,
)

FRASE = "quiero hoteles en Medellin, Colombia hasta 100 USD cerca del metro"
HOY = date(2026, 12, 17)
HOY_ISO = HOY.isoformat()


class ClienteFalso:
    """Cliente Gemini falso que valida el esquema y registra las llamadas."""

    def __init__(self, datos: dict | None = None, error: Exception | None = None):
        self.datos = datos or {}
        self.error = error
        self.llamadas: list[dict] = []

    def generar(self, prompt, schema, operacion, hospedaje_ids=None):
        self.llamadas.append(
            {
                "prompt": prompt,
                "schema": schema,
                "operacion": operacion,
                "hospedaje_ids": hospedaje_ids,
            }
        )
        if self.error is not None:
            raise self.error
        return schema.model_validate(self.datos)

    @property
    def prompt(self) -> str:
        return self.llamadas[-1]["prompt"]


def respuesta_frase(**campos) -> dict:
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
    return datos


def respuesta_conversacion(**campos) -> dict:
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
        "preferencias": None,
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
    return datos


class TestInterpretar(unittest.TestCase):

    def _interpretar(self, datos: dict, frase: str = FRASE):
        cliente = ClienteFalso(datos)
        criterios = InterpretadorGemini(cliente=cliente).interpretar(
            frase, HOY_ISO
        )
        return criterios, cliente

    def test_extrae_normaliza_y_manda_la_frase_al_prompt(self):
        criterios, cliente = self._interpretar(
            respuesta_frase(
                ciudad="  Medellin ",
                pais=" Colombia",
                preferencias="  cerca del metro  ",
            )
        )

        self.assertEqual(criterios.ciudad, "Medellin")
        self.assertEqual(criterios.pais, "Colombia")
        self.assertEqual(criterios.presupuesto_monto, Decimal("100"))
        self.assertTrue(criterios.moneda_explicita)
        self.assertEqual(criterios.moneda, Moneda("USD"))
        self.assertEqual(criterios.base_presupuesto, BasePresupuesto.NOCHE)
        self.assertEqual(criterios.preferencias, "cerca del metro")
        self.assertEqual(cliente.llamadas[-1]["operacion"], "interpretar_frase")
        self.assertIs(cliente.llamadas[-1]["schema"], InterpretacionFraseIA)
        self.assertIn(FRASE, cliente.prompt)

    def test_extrae_fechas_y_ocupacion(self):
        criterios, _ = self._interpretar(respuesta_frase())

        self.assertEqual(criterios.fecha_entrada, date(2026, 12, 4))
        self.assertEqual(criterios.fecha_salida, date(2026, 12, 6))
        self.assertEqual(criterios.adultos, 2)
        self.assertEqual(criterios.ninos, 1)
        self.assertTrue(criterios.mascotas)
        self.assertEqual(criterios.noches(), 2)

    def test_el_prompt_incluye_la_fecha_de_hoy_y_pide_resolver_relativas(self):
        _, cliente = self._interpretar(respuesta_frase())

        self.assertIn(HOY_ISO, cliente.prompt)
        self.assertIn("este finde", cliente.prompt)
        self.assertIn("en dos semanas", cliente.prompt)
        self.assertIn("viernes a domingo", cliente.prompt)
        self.assertIn("No deduzcas la moneda del país", cliente.prompt)

    def test_mascotas_false_se_conserva(self):
        criterios, _ = self._interpretar(respuesta_frase(mascotas=False))
        self.assertFalse(criterios.mascotas)

    def test_datos_ausentes_quedan_en_none(self):
        criterios, _ = self._interpretar(
            respuesta_frase(
                fecha_entrada=None,
                fecha_salida=None,
                adultos=None,
                ninos=None,
                mascotas=None,
            )
        )

        self.assertIsNone(criterios.fecha_entrada)
        self.assertIsNone(criterios.fecha_salida)
        self.assertIsNone(criterios.adultos)
        self.assertIsNone(criterios.ninos)
        self.assertIsNone(criterios.mascotas)

    def test_fecha_invalida_queda_en_none(self):
        criterios, _ = self._interpretar(
            respuesta_frase(fecha_entrada="04/12/2026")
        )
        self.assertIsNone(criterios.fecha_entrada)
        self.assertEqual(criterios.fecha_salida, date(2026, 12, 6))

    def test_ocupacion_invalida_queda_en_none_y_avisa(self):
        criterios, _ = self._interpretar(respuesta_frase(adultos=0, ninos=-1))
        self.assertIsNone(criterios.adultos)
        self.assertIsNone(criterios.ninos)
        self.assertTrue(any("fuera de rango" in aviso for aviso in criterios.avisos))

    def test_sin_ciudad_la_deja_vacia(self):
        criterios, _ = self._interpretar(respuesta_frase(ciudad="   "))
        self.assertEqual(criterios.ciudad, "")

    def test_sin_pais_lo_deja_vacio(self):
        criterios, _ = self._interpretar(respuesta_frase(pais=None))
        self.assertEqual(criterios.pais, "")
        self.assertEqual(criterios.destino_completo(), "Medellin")

    def test_presupuesto_cero_o_negativo_queda_en_none(self):
        for monto in (0, -10):
            with self.subTest(monto=monto):
                criterios, _ = self._interpretar(
                    respuesta_frase(presupuesto_monto=monto)
                )
                self.assertIsNone(criterios.presupuesto_monto)

    def test_sin_presupuesto_ni_preferencias_queda_sin_requisitos(self):
        criterios, _ = self._interpretar(
            respuesta_frase(
                presupuesto_monto=None,
                presupuesto_sugerido=None,
                moneda=None,
                preferencias="   ",
            )
        )
        self.assertIsNone(criterios.presupuesto_monto)
        self.assertEqual(criterios.preferencias, "")
        self.assertFalse(criterios.tiene_requisitos())
        self.assertEqual(criterios.moneda, Moneda("COP"))
        self.assertFalse(criterios.moneda_explicita)

    def test_extrae_la_distancia_maxima(self):
        criterios, _ = self._interpretar(respuesta_frase(max_distancia_km=1.5))
        self.assertEqual(criterios.max_distancia_km, 1.5)
        self.assertTrue(criterios.tiene_requisitos())

    def test_distancia_maxima_cero_o_negativa_queda_en_none(self):
        for distancia in (0, -2):
            with self.subTest(distancia=distancia):
                criterios, _ = self._interpretar(
                    respuesta_frase(max_distancia_km=distancia)
                )
                self.assertIsNone(criterios.max_distancia_km)


class TestMonedaYBase(unittest.TestCase):

    def _interpretar(self, datos: dict):
        cliente = ClienteFalso(datos)
        return InterpretadorGemini(cliente=cliente).interpretar(FRASE, HOY_ISO)

    def test_monedas_iso_explicitas_se_respetan(self):
        for codigo in ("EUR", "COP", "USD", "MXN", "BRL", "GBP", "ARS", "CLP", "PEN"):
            with self.subTest(codigo=codigo):
                criterios = self._interpretar(respuesta_frase(moneda=codigo))
                self.assertEqual(criterios.moneda, Moneda(codigo))
                self.assertTrue(criterios.moneda_explicita)
                self.assertEqual(criterios.avisos, [])

    def test_moneda_en_minusculas_se_normaliza(self):
        criterios = self._interpretar(respuesta_frase(moneda="eur"))
        self.assertEqual(criterios.moneda, Moneda("EUR"))
        self.assertTrue(criterios.moneda_explicita)

    def test_moneda_desconocida_usa_el_default_y_avisa(self):
        criterios = self._interpretar(respuesta_frase(moneda="dinero"))
        self.assertEqual(criterios.moneda, Moneda("COP"))
        self.assertFalse(criterios.moneda_explicita)
        self.assertTrue(any("no reconocida" in aviso for aviso in criterios.avisos))

    def test_dolar_solo_no_es_moneda_explicita(self):
        criterios = self._interpretar(respuesta_frase(moneda="$"))
        self.assertEqual(criterios.moneda, Moneda("COP"))
        self.assertFalse(criterios.moneda_explicita)

    def test_base_total_se_respeta(self):
        criterios = self._interpretar(respuesta_frase(base_presupuesto="total"))
        self.assertEqual(criterios.base_presupuesto, BasePresupuesto.TOTAL)

    def test_base_ausente_se_asume_por_noche(self):
        criterios = self._interpretar(
            respuesta_frase(base_presupuesto="no_especificado")
        )
        self.assertEqual(criterios.base_presupuesto, BasePresupuesto.NOCHE)


class TestPresupuestoSugeridoYFiltros(unittest.TestCase):

    def _interpretar(self, datos: dict):
        cliente = ClienteFalso(datos)
        return InterpretadorGemini(cliente=cliente).interpretar(FRASE, HOY_ISO)

    def test_presupuesto_vago_se_convierte_en_sugerencia(self):
        criterios = self._interpretar(
            respuesta_frase(presupuesto_monto=None, presupuesto_sugerido=75)
        )
        self.assertIsNone(criterios.presupuesto_monto)
        self.assertEqual(criterios.presupuesto_sugerido, Decimal("75"))

    def test_monto_y_sugerido_explicitos_se_conservan(self):
        criterios = self._interpretar(
            respuesta_frase(presupuesto_monto=100, presupuesto_sugerido=75)
        )
        self.assertEqual(criterios.presupuesto_monto, Decimal("100"))
        self.assertEqual(criterios.presupuesto_sugerido, Decimal("75"))

    def test_sugerencia_cero_o_negativa_se_ignora(self):
        criterios = self._interpretar(
            respuesta_frase(presupuesto_monto=None, presupuesto_sugerido=0)
        )
        self.assertIsNone(criterios.presupuesto_sugerido)

    def test_estrellas_y_rating_no_se_confunden(self):
        criterios = self._interpretar(
            respuesta_frase(estrellas_minimas=4, rating_minimo=4.5)
        )
        self.assertEqual(criterios.estrellas_minimas, 4)
        self.assertEqual(criterios.rating_minimo, Decimal("4.5"))

    def test_estrellas_fuera_de_rango_se_ignoran(self):
        criterios = self._interpretar(respuesta_frase(estrellas_minimas=7))
        self.assertIsNone(criterios.estrellas_minimas)
        self.assertTrue(any("estrellas" in aviso for aviso in criterios.avisos))

    def test_desayuno_incluido_solo_acepta_true(self):
        self.assertIs(
            self._interpretar(
                respuesta_frase(desayuno_incluido=True)
            ).desayuno_incluido,
            True,
        )
        self.assertIsNone(
            self._interpretar(
                respuesta_frase(desayuno_incluido=False)
            ).desayuno_incluido
        )

    def test_airbnb_no_soportado_se_avisa_en_pantalla(self):
        criterios = self._interpretar(respuesta_frase(tipo_alojamiento="airbnb"))
        self.assertIsNone(criterios.tipo_alojamiento)
        self.assertTrue(any("Airbnb no soportado" in a for a in criterios.avisos))

    def test_tipo_hotelero_se_normaliza(self):
        criterios = self._interpretar(respuesta_frase(tipo_alojamiento="Resort"))
        self.assertEqual(criterios.tipo_alojamiento, TipoAlojamiento.RESORT)

    def test_tipo_no_canonico_se_ignora(self):
        criterios = self._interpretar(respuesta_frase(tipo_alojamiento="hoteles"))
        self.assertIsNone(criterios.tipo_alojamiento)
        self.assertTrue(any("no reconocido" in aviso for aviso in criterios.avisos))


class TestResponder(unittest.TestCase):

    def _responder(self, actual, datos, texto="dale", **kwargs):
        cliente = ClienteFalso(datos)
        decision = InterpretadorGemini(cliente=cliente).responder(
            actual, texto, HOY_ISO, **kwargs
        )
        return decision, cliente

    def test_la_respuesta_devuelve_solo_el_delta_y_filtra_limpiezas(self):
        actual = CriteriosBusqueda(ciudad="Medellin", pais="Colombia")
        decision, cliente = self._responder(
            actual,
            respuesta_conversacion(
                ciudad="Cartagena",
                campos_a_limpiar=["mascotas", "ciudad", "inventado", "mascotas"],
            ),
        )

        self.assertEqual(decision.accion, AccionConversacionDTO.CAMBIAR)
        self.assertEqual(decision.ciudad, "Cartagena")
        self.assertIsNone(decision.pais)
        self.assertEqual(decision.campos_a_limpiar, ["mascotas"])
        self.assertIs(cliente.llamadas[-1]["schema"], RespuestaConversacionIA)
        self.assertEqual(cliente.llamadas[-1]["operacion"], "responder_conversacion")

    def test_la_respuesta_puede_cambiar_las_fechas(self):
        actual = CriteriosBusqueda(ciudad="Medellin")
        decision, _ = self._responder(
            actual,
            respuesta_conversacion(
                fecha_entrada="2026-12-04",
                fecha_salida="2026-12-06",
            ),
        )
        self.assertEqual(decision.fecha_entrada, "2026-12-04")
        self.assertEqual(decision.fecha_salida, "2026-12-06")

    def test_accion_desconocida_queda_en_sin_entender(self):
        actual = CriteriosBusqueda(ciudad="Medellin")
        decision, _ = self._responder(
            actual, respuesta_conversacion(accion="quizá")
        )
        self.assertEqual(decision.accion, AccionConversacionDTO.SIN_ENTENDER)

    def test_si_la_moneda_no_era_explicita_el_prompt_la_oculta(self):
        actual = CriteriosBusqueda(
            ciudad="Medellin",
            presupuesto_monto=100,
            moneda="COP",
            moneda_explicita=False,
        )
        _, cliente = self._responder(
            actual, respuesta_conversacion(), texto="en euros"
        )

        self.assertIn('"moneda": null', cliente.prompt)
        self.assertIn("vuelve a proponer", cliente.prompt)

    def test_el_prompt_del_resumen_no_convierte_un_no_en_cancelacion(self):
        actual = CriteriosBusqueda(ciudad="Medellin")
        _, cliente = self._responder(
            actual,
            respuesta_conversacion(accion="rechazar"),
            texto="no",
            estado="resumen",
            resumen_actual="Destino: Medellin",
        )

        self.assertIn('"no" o "no sé" -> rechazar', cliente.prompt)
        self.assertIn('"cancela"', cliente.prompt)
        self.assertIn("Destino: Medellin", cliente.prompt)

    def test_el_prompt_del_presupuesto_incluye_la_propuesta(self):
        actual = CriteriosBusqueda(
            ciudad="Medellin",
            presupuesto_sugerido=80,
            moneda="USD",
            moneda_explicita=True,
        )
        _, cliente = self._responder(
            actual,
            respuesta_conversacion(),
            estado="presupuesto_sugerido",
        )

        self.assertIn("propuesta de un máximo por noche", cliente.prompt)
        self.assertIn("sin_limite", cliente.prompt)
        self.assertIn("presupuesto_sugerido", cliente.prompt)

    def test_responder_incluye_campos_limpiables_y_estado_en_prompt(self):
        actual = CriteriosBusqueda(ciudad="Medellin")
        _, cliente = self._responder(
            actual,
            respuesta_conversacion(),
            texto="sin mascotas",
            campo_pendiente="fechas",
        )

        self.assertIn("campos_a_limpiar", cliente.prompt)
        self.assertIn("mascotas", cliente.prompt)
        self.assertIn("fechas", cliente.prompt)


class TestFechasDeterministas(unittest.TestCase):

    HOY = date(2026, 12, 17)

    def _interpretar(self, frase: str, datos: dict):
        cliente = ClienteFalso(datos)
        return InterpretadorGemini(cliente=cliente).interpretar(
            frase, self.HOY.isoformat()
        )

    def test_fin_de_semana_ignora_un_lunes_del_modelo(self):
        criterios = self._interpretar(
            "Quiero un apartamento en Medellín este fin de semana para 4 adultos.",
            respuesta_frase(
                fecha_entrada="2026-12-18",
                fecha_salida="2026-12-21",
            ),
        )

        self.assertEqual(criterios.fecha_entrada, date(2026, 12, 18))
        self.assertEqual(criterios.fecha_salida, date(2026, 12, 20))

    def test_rango_invertido_se_conserva_para_que_la_validacion_lo_rechace(self):
        criterios = self._interpretar(
            "Hoteles en Cartagena del 10 al 8 de enero para 2 adultos.",
            respuesta_frase(
                fecha_entrada="2027-01-10",
                fecha_salida="2027-01-18",
            ),
        )

        self.assertEqual(criterios.fecha_entrada, date(2027, 1, 10))
        self.assertEqual(criterios.fecha_salida, date(2027, 1, 8))

    def test_rango_valido_no_se_toca(self):
        criterios = self._interpretar(
            "Hoteles en Cartagena del 8 al 10 de enero para 2 adultos.",
            respuesta_frase(
                fecha_entrada="2027-01-08",
                fecha_salida="2027-01-10",
            ),
        )

        self.assertEqual(criterios.fecha_entrada, date(2027, 1, 8))
        self.assertEqual(criterios.fecha_salida, date(2027, 1, 10))

    def test_respuesta_con_rango_invertido_tambien_se_corrige(self):
        cliente = ClienteFalso(
            respuesta_conversacion(
                fecha_entrada="2027-01-10",
                fecha_salida="2027-01-18",
                accion="cambiar",
            )
        )
        actual = CriteriosBusqueda(ciudad="Cartagena")

        decision = InterpretadorGemini(cliente=cliente).responder(
            actual,
            "mejor del 10 al 8 de enero",
            hoy=self.HOY.isoformat(),
        )

        self.assertEqual(decision.fecha_entrada, "2027-01-10")
        self.assertEqual(decision.fecha_salida, "2027-01-08")

    def test_respuesta_con_fin_de_semana_usa_viernes_a_domingo(self):
        cliente = ClienteFalso(
            respuesta_conversacion(
                fecha_entrada="2026-12-18",
                fecha_salida="2026-12-21",
                accion="cambiar",
            )
        )
        actual = CriteriosBusqueda(ciudad="Medellín")

        decision = InterpretadorGemini(cliente=cliente).responder(
            actual,
            "mejor este fin de semana",
            hoy=self.HOY.isoformat(),
        )

        self.assertEqual(decision.fecha_entrada, "2026-12-18")
        self.assertEqual(decision.fecha_salida, "2026-12-20")

    def test_cancelar_no_aplica_fechas_deterministas(self):
        cliente = ClienteFalso(
            respuesta_conversacion(accion="cancelar")
        )
        actual = CriteriosBusqueda(ciudad="Medellín")

        decision = InterpretadorGemini(cliente=cliente).responder(
            actual,
            "cancela este fin de semana",
            hoy=self.HOY.isoformat(),
        )

        self.assertEqual(decision.accion, AccionConversacionDTO.CANCELAR)
        self.assertIsNone(decision.fecha_entrada)


if __name__ == "__main__":
    unittest.main()
