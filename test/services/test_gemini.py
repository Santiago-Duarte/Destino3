import unittest
from unittest.mock import MagicMock, Mock, patch

from google.genai import errors

from src.config import settings
from src.exceptions import CuotaIAError, LoteIAError
from src.models.interpretacion import InterpretacionFrase
from src.services import gemini
from src.services.gemini import crear_cliente


def _error_cuota(retry_delay: str | None = "30s") -> errors.ClientError:
    detalles = []
    if retry_delay is not None:
        detalles.append({
            "@type": "type.googleapis.com/google.rpc.RetryInfo",
            "retryDelay": retry_delay,
        })
    return errors.ClientError(429, {
        "error": {
            "code": 429,
            "message": "You exceeded your current quota",
            "status": "RESOURCE_EXHAUSTED",
            "details": detalles,
        },
    })


def _respuesta_valida() -> Mock:
    return Mock(text='{"ciudad": "Medellin", "pais": "Colombia"}')


class TestCrearCliente(unittest.TestCase):

    @patch("src.services.gemini.settings.GEMINI_API_KEY", "")
    def test_sin_credencial_lanza_value_error(self):
        with self.assertRaises(ValueError):
            crear_cliente()

    @patch("src.services.gemini.settings.GEMINI_API_KEY", "clave-prueba")
    @patch("src.services.gemini.genai.Client")
    def test_aplica_el_timeout_configurado_en_milisegundos(self, cliente_mock):
        crear_cliente()

        opciones = cliente_mock.call_args.kwargs["http_options"]
        self.assertEqual(opciones.timeout, int(settings.GEMINI_TIMEOUT * 1000))


class TestEsperaSugerida(unittest.TestCase):

    def test_interpreta_segundos_y_milisegundos(self):
        self.assertEqual(gemini._segundos("31s"), 31.0)
        self.assertEqual(gemini._segundos("1.5s"), 1.5)
        self.assertEqual(gemini._segundos("500ms"), 0.5)
        self.assertIsNone(gemini._segundos("raro"))

    def test_lee_el_retry_delay_del_error_429(self):
        self.assertEqual(gemini._espera_sugerida(_error_cuota("12s")), 12.0)

    def test_sin_retry_delay_devuelve_none(self):
        self.assertIsNone(gemini._espera_sugerida(_error_cuota(None)))


class TestReintentos(unittest.TestCase):

    def _generar(self, cliente):
        return gemini.generar(
            cliente, "prompt", InterpretacionFrase, "interpretar_frase"
        )

    @patch("time.sleep")
    @patch("src.services.gemini.random.uniform", return_value=0.0)
    @patch("src.services.gemini.settings.GEMINI_MODELOS_FALLBACK", ("modelo-respaldo",))
    @patch("src.services.gemini.settings.GEMINI_MODELO", "modelo-principal")
    @patch("src.services.gemini.settings.GEMINI_MAX_REINTENTOS", 2)
    def test_tras_un_429_cambia_al_modelo_de_respaldo(
            self, _uniform, sleep_mock,
    ):
        cliente = MagicMock()
        generar = cliente.models.generate_content
        generar.side_effect = [_error_cuota("5s"), _respuesta_valida()]

        lote = self._generar(cliente)

        self.assertEqual(lote.ciudad, "Medellin")
        modelos = [llamada.kwargs["model"] for llamada in generar.call_args_list]
        self.assertEqual(modelos, ["modelo-principal", "modelo-respaldo"])
        self.assertEqual(sleep_mock.call_count, 1)
        self.assertAlmostEqual(sleep_mock.call_args.args[0], 5.0)

    @patch("time.sleep")
    @patch("src.services.gemini.random.uniform", return_value=0.0)
    @patch("src.services.gemini.settings.GEMINI_BACKOFF_BASE", 1.0)
    @patch("src.services.gemini.settings.GEMINI_MODELOS_FALLBACK", ())
    @patch("src.services.gemini.settings.GEMINI_MODELO", "modelo-principal")
    @patch("src.services.gemini.settings.GEMINI_MAX_REINTENTOS", 1)
    def test_sin_retry_delay_usa_el_backoff_configurado(
            self, _uniform, sleep_mock,
    ):
        cliente = MagicMock()
        generar = cliente.models.generate_content
        generar.side_effect = [_error_cuota(None), _respuesta_valida()]

        self._generar(cliente)

        self.assertEqual(sleep_mock.call_count, 1)
        self.assertAlmostEqual(sleep_mock.call_args.args[0], 1.0)

    @patch("time.sleep")
    @patch("src.services.gemini.settings.GEMINI_ESPERA_MAXIMA", 10.0)
    @patch("src.services.gemini.settings.GEMINI_MODELOS_FALLBACK", ("modelo-respaldo",))
    @patch("src.services.gemini.settings.GEMINI_MODELO", "modelo-principal")
    @patch("src.services.gemini.settings.GEMINI_MAX_REINTENTOS", 3)
    def test_429_con_espera_larga_cambia_al_respaldo_sin_dormir(
            self, sleep_mock,
    ):
        cliente = MagicMock()
        generar = cliente.models.generate_content
        generar.side_effect = [_error_cuota("60s"), _respuesta_valida()]

        lote = self._generar(cliente)

        self.assertEqual(lote.ciudad, "Medellin")
        modelos = [llamada.kwargs["model"] for llamada in generar.call_args_list]
        self.assertEqual(modelos, ["modelo-principal", "modelo-respaldo"])
        sleep_mock.assert_not_called()

    @patch("time.sleep")
    @patch("src.services.gemini.settings.GEMINI_ESPERA_MAXIMA", 10.0)
    @patch("src.services.gemini.settings.GEMINI_MODELOS_FALLBACK", ("modelo-respaldo",))
    @patch("src.services.gemini.settings.GEMINI_MODELO", "modelo-principal")
    @patch("src.services.gemini.settings.GEMINI_MAX_REINTENTOS", 3)
    def test_espera_larga_agotada_en_todos_los_modelos_lanza_cuota(
            self, sleep_mock,
    ):
        cliente = MagicMock()
        generar = cliente.models.generate_content
        generar.side_effect = _error_cuota("60s")

        with self.assertRaises(CuotaIAError) as contexto:
            self._generar(cliente)

        self.assertEqual(generar.call_count, 2)
        sleep_mock.assert_not_called()
        self.assertIn("60 s", str(contexto.exception))

    @patch("time.sleep")
    @patch("src.services.gemini.random.uniform", return_value=0.0)
    @patch("src.services.gemini.settings.GEMINI_MODELOS_FALLBACK", ())
    @patch("src.services.gemini.settings.GEMINI_MODELO", "modelo-principal")
    @patch("src.services.gemini.settings.GEMINI_MAX_REINTENTOS", 1)
    def test_cuota_agotada_lanza_error_claro(
            self, _uniform, _sleep,
    ):
        cliente = MagicMock()
        generar = cliente.models.generate_content
        generar.side_effect = _error_cuota("5s")

        with self.assertRaises(CuotaIAError) as contexto:
            self._generar(cliente)

        self.assertEqual(generar.call_count, 2)
        self.assertIn("cuota", str(contexto.exception).lower())
        self.assertIn("429", str(contexto.exception))
        self.assertIn("GEMINI_MODELOS_FALLBACK", str(contexto.exception))

    @patch("time.sleep")
    @patch("src.services.gemini.settings.GEMINI_MODELOS_FALLBACK", ())
    @patch("src.services.gemini.settings.GEMINI_MODELO", "modelo-principal")
    @patch("src.services.gemini.settings.GEMINI_MAX_REINTENTOS", 1)
    def test_error_que_no_es_de_cuota_sigue_siendo_lote_ia_error(
            self, _sleep,
    ):
        cliente = MagicMock()
        generar = cliente.models.generate_content
        generar.side_effect = RuntimeError("fallo temporal")

        with self.assertRaises(LoteIAError) as contexto:
            self._generar(cliente)

        self.assertNotIsInstance(contexto.exception, CuotaIAError)
        self.assertIn("agotó los reintentos", str(contexto.exception))
