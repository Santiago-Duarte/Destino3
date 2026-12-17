import unittest
from pathlib import Path
from unittest.mock import patch

from src.exceptions import LoteIAError
from src.models.analisis import Analisis
from src.models.busqueda import EspecificacionBusqueda
from src.models.hospedaje import Hospedaje
from src.services.evaluador_ia import EvaluadorIA

RUTA_FIXTURES = Path(__file__).parent.parent / "fixtures"


def leer_fixture(nombre: str) -> str:
    return (RUTA_FIXTURES / nombre).read_text(encoding="utf-8")


def crear_hospedaje(nombre, precio_noche, calificacion, id=None):
    return Hospedaje(
        id=id,
        nombre=nombre,
        tipo="hotel",
        precio_noche=precio_noche,
        calificacion=calificacion,
        direccion="Calle 1",
        url_reserva="https://hotel.example",
        destino_id=1,
    )


def candidatos():
    return [
        crear_hospedaje("Hotel A", 50, 4.5, id=1),
        crear_hospedaje("Hotel B", 60, 4.0, id=2),
        crear_hospedaje("Hotel C", 70, 3.5, id=3),
    ]


class TestAnalizar(unittest.TestCase):

    @patch("time.sleep")
    @patch("src.services.gemini.settings.GEMINI_BACKOFF_BASE", 0.5)
    @patch("src.services.gemini.settings.GEMINI_MAX_REINTENTOS", 2)
    @patch("src.services.gemini.settings.GEMINI_API_KEY", "clave-prueba")
    @patch("src.services.gemini.genai.Client")
    def test_respuesta_valida_se_analiza_en_una_sola_llamada(self, cliente_mock, _sleep):
        generar = cliente_mock.return_value.models.generate_content
        generar.return_value = unittest.mock.Mock(text=leer_fixture("gemini_analisis_valida.json"))

        lote = EvaluadorIA().analizar(candidatos())

        self.assertEqual(len(lote), 3)
        self.assertEqual(generar.call_count, 1)
        prompt = generar.call_args.kwargs["contents"]
        for id_enviado in (1, 2, 3):
            self.assertIn(f'"hospedaje_id":{id_enviado}', prompt)
        self.assertNotIn("precio_noche", prompt)
        self.assertNotIn('"calificacion"', prompt)

    @patch("time.sleep")
    @patch("src.services.gemini.settings.GEMINI_BACKOFF_BASE", 0.5)
    @patch("src.services.gemini.settings.GEMINI_MAX_REINTENTOS", 2)
    @patch("src.services.gemini.settings.GEMINI_API_KEY", "clave-prueba")
    @patch("src.services.gemini.genai.Client")
    def test_falla_dos_veces_y_luego_devuelve_lote_valido(self, cliente_mock, sleep_mock):
        respuesta = unittest.mock.Mock(text=leer_fixture("gemini_analisis_valida.json"))
        generar = cliente_mock.return_value.models.generate_content
        generar.side_effect = [TimeoutError("timeout"), RuntimeError("temporal"), respuesta]

        lote = EvaluadorIA().analizar(candidatos())

        self.assertEqual(len(lote), 3)
        self.assertEqual(generar.call_count, 3)
        self.assertEqual(sleep_mock.call_args_list[0].args, (0.5,))
        self.assertEqual(sleep_mock.call_args_list[1].args, (1.0,))

    @patch("time.sleep")
    @patch("src.services.gemini.settings.GEMINI_MAX_REINTENTOS", 2)
    @patch("src.services.gemini.settings.GEMINI_API_KEY", "clave-prueba")
    @patch("src.services.gemini.genai.Client")
    def test_respuesta_invalida_agota_reintentos_y_lanza_error(self, cliente_mock, sleep_mock):
        respuesta_invalida = unittest.mock.Mock(
            text=leer_fixture("gemini_analisis_invalida.json")
        )
        generar = cliente_mock.return_value.models.generate_content
        generar.return_value = respuesta_invalida

        with self.assertRaises(LoteIAError) as contexto:
            EvaluadorIA().analizar(candidatos())

        self.assertIn("agotó los reintentos", str(contexto.exception))
        self.assertEqual(contexto.exception.proveedor, "Gemini")
        self.assertEqual(contexto.exception.operacion, "analizar")
        self.assertEqual(generar.call_count, 3)
        self.assertEqual(sleep_mock.call_count, 2)

    @patch("time.sleep")
    @patch("src.services.gemini.settings.GEMINI_MAX_REINTENTOS", 1)
    @patch("src.services.gemini.settings.GEMINI_API_KEY", "clave-prueba")
    @patch("src.services.gemini.genai.Client")
    def test_respuesta_parcial_devuelve_lo_obtenido(self, cliente_mock, _sleep):
        parcial = unittest.mock.Mock(text="""
            {"analisis": [
                {"hospedaje_id": 1, "resumen_ejecutivo": "A",
                 "puntos_fuertes": "F", "puntos_debiles": "D"},
                {"hospedaje_id": 2, "resumen_ejecutivo": "B",
                 "puntos_fuertes": "F", "puntos_debiles": "D"}
            ]}
        """)
        generar = cliente_mock.return_value.models.generate_content
        generar.return_value = parcial

        lote = EvaluadorIA().analizar(candidatos())

        self.assertEqual(len(lote), 2)
        self.assertEqual(generar.call_count, 2)


class TestPuntuar(unittest.TestCase):

    def _espec(self):
        return EspecificacionBusqueda(
            ciudad="Medellin",
            pais="Colombia",
            presupuesto_monto=100,
            moneda="USD",
            preferencias="cerca del metro",
        )

    @patch("time.sleep")
    @patch("src.services.gemini.settings.GEMINI_API_KEY", "clave-prueba")
    @patch("src.services.gemini.genai.Client")
    def test_respuesta_valida_devuelve_doble_score_por_candidato(self, cliente_mock, _sleep):
        generar = cliente_mock.return_value.models.generate_content
        generar.return_value = unittest.mock.Mock(
            text=leer_fixture("gemini_puntuacion_valida.json")
        )

        lote = EvaluadorIA().puntuar(candidatos(), {}, self._espec())

        self.assertEqual(len(lote), 3)
        self.assertEqual(lote.hospedaje_ids(), {1, 2, 3})
        self.assertEqual(lote.puntuaciones[0].score_cumplimiento, 10)
        self.assertEqual(lote.puntuaciones[0].score_calidad, 9)

    @patch("time.sleep")
    @patch("src.services.gemini.settings.GEMINI_API_KEY", "clave-prueba")
    @patch("src.services.gemini.genai.Client")
    def test_el_prompt_lleva_las_especificaciones_y_el_analisis_previo(self, cliente_mock, _sleep):
        generar = cliente_mock.return_value.models.generate_content
        generar.return_value = unittest.mock.Mock(
            text=leer_fixture("gemini_puntuacion_valida.json")
        )
        analisis_previo = {1: Analisis(
            resumen_ejecutivo="Hotel a dos cuadras del metro",
            puntos_fuertes="Metro a 200 m",
            puntos_debiles="Pocas amenidades",
            hospedaje_id=1,
        )}

        EvaluadorIA().puntuar(candidatos(), analisis_previo, self._espec())

        prompt = generar.call_args.kwargs["contents"]
        self.assertIn("Medellin, Colombia", prompt)
        self.assertIn("100 USD por noche", prompt)
        self.assertIn("cerca del metro", prompt)
        self.assertIn("Metro a 200 m", prompt)
        self.assertIn("Viaja con mascotas: no especificado", prompt)

    @patch("time.sleep")
    @patch("src.services.gemini.settings.GEMINI_API_KEY", "clave-prueba")
    @patch("src.services.gemini.genai.Client")
    def test_el_prompt_incluye_todos_los_filtros_y_punto_referencia(self, cliente_mock, _sleep):
        generar = cliente_mock.return_value.models.generate_content
        generar.return_value = unittest.mock.Mock(
            text=leer_fixture("gemini_puntuacion_valida.json")
        )
        espec = self._espec().model_copy(update={
            "estrellas_minimas": 4,
            "rating_minimo": 4.5,
            "tipo_alojamiento": "hotel",
            "desayuno_incluido": True,
            "punto_referencia": "Zona T",
            "max_distancia_km": 1.5,
        })

        EvaluadorIA().puntuar(candidatos(), {}, espec)

        prompt = generar.call_args.kwargs["contents"]
        self.assertIn("Estrellas mínimas: 4", prompt)
        self.assertIn("Calificación mínima: 4.5", prompt)
        self.assertIn("Tipo de alojamiento: hotel", prompt)
        self.assertIn("Desayuno incluido: sí", prompt)
        self.assertIn("Punto de referencia: Zona T", prompt)
        self.assertIn("Distancia máxima: 1.5 km desde Zona T", prompt)
        self.assertNotIn("centro de la ciudad", prompt)
        self.assertIn("Cubre cada filtro duro activo", prompt)
        self.assertIn("no lo marques como faltante", prompt)
        self.assertIn("por construcción cada filtro duro activo se cumple", prompt)
        self.assertIn("El punto de referencia sin distancia máxima es solo contexto", prompt)

    @patch("time.sleep")
    @patch("src.services.gemini.settings.GEMINI_API_KEY", "clave-prueba")
    @patch("src.services.gemini.genai.Client")
    def test_el_prompt_omite_filtros_no_pedidos(self, cliente_mock, _sleep):
        generar = cliente_mock.return_value.models.generate_content
        generar.return_value = unittest.mock.Mock(
            text=leer_fixture("gemini_puntuacion_valida.json")
        )

        EvaluadorIA().puntuar(candidatos(), {}, self._espec())

        prompt = generar.call_args.kwargs["contents"]
        self.assertNotIn("Estrellas mínimas:", prompt)
        self.assertNotIn("Desayuno incluido:", prompt)
        self.assertNotIn("Punto de referencia:", prompt)

    @patch("time.sleep")
    @patch("src.services.gemini.settings.GEMINI_API_KEY", "clave-prueba")
    @patch("src.services.gemini.genai.Client")
    def test_prompt_no_presenta_centro_sintetico_como_requisito(
            self, cliente_mock, _sleep
    ):
        generar = cliente_mock.return_value.models.generate_content
        generar.return_value = unittest.mock.Mock(
            text=leer_fixture("gemini_puntuacion_valida.json")
        )
        espec = self._espec().model_copy(update={
            "punto_referencia": None,
            "punto_referencia_usado": "centro de la ciudad",
        })

        EvaluadorIA().puntuar(candidatos(), {}, espec)

        prompt = generar.call_args.kwargs["contents"]
        self.assertNotIn("- Punto de referencia: centro de la ciudad", prompt)
        self.assertIn("desde **centro de la ciudad**", prompt)

    @patch("time.sleep")
    @patch("src.services.gemini.settings.GEMINI_API_KEY", "clave-prueba")
    @patch("src.services.gemini.genai.Client")
    def test_prompt_punto_sin_distancia_es_contexto_no_requisito(
            self, cliente_mock, _sleep
    ):
        generar = cliente_mock.return_value.models.generate_content
        generar.return_value = unittest.mock.Mock(
            text=leer_fixture("gemini_puntuacion_valida.json")
        )
        espec = self._espec().model_copy(update={
            "punto_referencia": "Zona T",
            "max_distancia_km": None,
        })

        EvaluadorIA().puntuar(candidatos(), {}, espec)

        prompt = generar.call_args.kwargs["contents"]
        self.assertIn("- Punto de referencia: Zona T", prompt)
        self.assertIn("solo contexto para las distancias", prompt)
        self.assertNotIn("Distancia máxima: 1.5", prompt)

    @patch("time.sleep")
    @patch("src.services.gemini.settings.GEMINI_API_KEY", "clave-prueba")
    @patch("src.services.gemini.genai.Client")
    def test_el_prompt_distingue_mascotas_desconocidas_de_negadas(self, cliente_mock, _sleep):
        generar = cliente_mock.return_value.models.generate_content
        generar.return_value = unittest.mock.Mock(
            text=leer_fixture("gemini_puntuacion_valida.json")
        )

        EvaluadorIA().puntuar(candidatos(), {}, self._espec().model_copy(
            update={"mascotas": True}
        ))

        self.assertIn(
            "Viaja con mascotas: sí",
            generar.call_args.kwargs["contents"],
        )

    @patch("time.sleep")
    @patch("src.services.gemini.settings.GEMINI_MAX_REINTENTOS", 2)
    @patch("src.services.gemini.settings.GEMINI_API_KEY", "clave-prueba")
    @patch("src.services.gemini.genai.Client")
    def test_respuesta_invalida_agota_reintentos_y_lanza_error(self, cliente_mock, sleep_mock):
        respuesta_invalida = unittest.mock.Mock(
            text=leer_fixture("gemini_puntuacion_invalida.json")
        )
        generar = cliente_mock.return_value.models.generate_content
        generar.return_value = respuesta_invalida

        with self.assertRaises(LoteIAError) as contexto:
            EvaluadorIA().puntuar(candidatos(), {}, self._espec())

        self.assertEqual(contexto.exception.operacion, "puntuar")
        self.assertEqual(generar.call_count, 3)
        self.assertEqual(sleep_mock.call_count, 2)

    @patch("time.sleep")
    @patch("src.services.gemini.settings.GEMINI_MAX_REINTENTOS", 1)
    @patch("src.services.gemini.settings.GEMINI_API_KEY", "clave-prueba")
    @patch("src.services.gemini.genai.Client")
    def test_devuelve_la_respuesta_parcial_si_nunca_llega_completa(self, cliente_mock, _sleep):
        parcial = unittest.mock.Mock(text="""
            {"puntuaciones": [
                {"hospedaje_id": 1, "score_calidad": 8, "score_cumplimiento": 9,
                 "requisitos_cumplidos": ["cerca del metro"], "requisitos_faltantes": []}
            ]}
        """)
        generar = cliente_mock.return_value.models.generate_content
        generar.return_value = parcial

        lote = EvaluadorIA().puntuar(candidatos(), {}, self._espec())

        self.assertEqual(len(lote), 1)
        self.assertEqual(generar.call_count, 2)

    @patch("time.sleep")
    @patch("src.services.gemini.settings.GEMINI_API_KEY", "clave-prueba")
    @patch("src.services.gemini.genai.Client")
    def test_el_prompt_incluye_distancias_y_tiempos_cuando_existen(self, cliente_mock, _sleep):
        generar = cliente_mock.return_value.models.generate_content
        generar.return_value = unittest.mock.Mock(
            text=leer_fixture("gemini_puntuacion_valida.json")
        )
        hoteles = candidatos()
        hoteles[0].distancia_km = 0.8
        hoteles[0].tiempo_auto_min = 2
        hoteles[0].tiempo_transit_min = 3
        hoteles[0].tiempo_walking_min = 10

        EvaluadorIA().puntuar(hoteles, {}, self._espec())

        prompt = generar.call_args.kwargs["contents"]
        self.assertIn('"distancia_km":0.8', prompt)
        self.assertIn('"tiempo_auto_min":2', prompt)
        self.assertIn('"tiempo_transit_min":3', prompt)
        self.assertIn('"tiempo_walking_min":10', prompt)
        self.assertIn("No inventes distancias ni ubicaciones", prompt)

    @patch("time.sleep")
    @patch("src.services.gemini.settings.GEMINI_API_KEY", "clave-prueba")
    @patch("src.services.gemini.genai.Client")
    def test_sin_distancia_el_prompt_no_incluye_el_campo(self, cliente_mock, _sleep):
        generar = cliente_mock.return_value.models.generate_content
        generar.return_value = unittest.mock.Mock(
            text=leer_fixture("gemini_puntuacion_valida.json")
        )

        EvaluadorIA().puntuar(candidatos(), {}, self._espec())

        prompt = generar.call_args.kwargs["contents"]
        self.assertNotIn('"distancia_km"', prompt)

    @patch("time.sleep")
    @patch("src.services.gemini.settings.GEMINI_API_KEY", "clave-prueba")
    @patch("src.services.gemini.genai.Client")
    def test_el_prompt_menciona_la_distancia_maxima_si_se_pide(self, cliente_mock, _sleep):
        generar = cliente_mock.return_value.models.generate_content
        generar.return_value = unittest.mock.Mock(
            text=leer_fixture("gemini_puntuacion_valida.json")
        )
        espec = self._espec().model_copy(update={"max_distancia_km": 1.5})

        EvaluadorIA().puntuar(candidatos(), {}, espec)

        prompt = generar.call_args.kwargs["contents"]
        self.assertIn("Distancia máxima: 1.5 km desde centro de la ciudad", prompt)

    def test_hospedaje_sin_id_lanza_value_error_en_analizar(self):
        hospedaje = Hospedaje(nombre="H", tipo="hotel", precio_noche=100, calificacion=4,
                             direccion="C", url_reserva="https://x", destino_id=1)
        # id es None por defecto
        with self.assertRaises(ValueError) as ctx:
            EvaluadorIA().analizar([hospedaje])
        self.assertIn("persistido", str(ctx.exception))

    def test_hospedaje_sin_id_lanza_value_error_en_puntuar(self):
        hospedaje = Hospedaje(nombre="H", tipo="hotel", precio_noche=100, calificacion=4,
                             direccion="C", url_reserva="https://x", destino_id=1)
        with self.assertRaises(ValueError) as ctx:
            EvaluadorIA().puntuar([hospedaje], {}, self._espec())
        self.assertIn("persistido", str(ctx.exception))


