"""Tests unitarios de ClienteGemini (reintentos, fallback y cuota)."""

from __future__ import annotations

import json
import unittest
from unittest.mock import MagicMock, Mock, patch

from google.genai import errors

from src.config import settings
from src.dominio.excepciones import CuotaIAError, LoteIAError
from src.infraestructura.proveedores.gemini.cliente import ClienteGemini
from src.infraestructura.proveedores.gemini.schemas import (
    InterpretacionFraseIA,
    LoteAnalisisIA,
)


def _error_cuota(retry_delay: str | None = "30s") -> errors.ClientError:
    detalles = []
    if retry_delay is not None:
        detalles.append(
            {
                "@type": "type.googleapis.com/google.rpc.RetryInfo",
                "retryDelay": retry_delay,
            }
        )
    return errors.ClientError(
        429,
        {
            "error": {
                "code": 429,
                "message": "You exceeded your current quota",
                "status": "RESOURCE_EXHAUSTED",
                "details": detalles,
            },
        },
    )


def _respuesta_valida() -> Mock:
    return Mock(text='{"ciudad": "Medellin", "pais": "Colombia"}')


class TestCrearCliente(unittest.TestCase):

    @patch("src.infraestructura.proveedores.gemini.cliente.settings.GEMINI_API_KEY", "")
    def test_sin_credencial_lanza_value_error(self):
        with self.assertRaises(ValueError):
            ClienteGemini()

    @patch("src.infraestructura.proveedores.gemini.cliente.settings.GEMINI_API_KEY", "clave-prueba")
    @patch("src.infraestructura.proveedores.gemini.cliente.genai.Client")
    def test_aplica_el_timeout_configurado_en_milisegundos(self, cliente_mock):
        ClienteGemini()

        opciones = cliente_mock.call_args.kwargs["http_options"]
        self.assertEqual(opciones.timeout, int(settings.GEMINI_TIMEOUT * 1000))


class TestEsperaSugerida(unittest.TestCase):

    def test_interpreta_segundos_y_milisegundos(self):
        self.assertEqual(ClienteGemini._segundos("31s"), 31.0)
        self.assertEqual(ClienteGemini._segundos("1.5s"), 1.5)
        self.assertEqual(ClienteGemini._segundos("500ms"), 0.5)
        self.assertEqual(ClienteGemini._segundos(12), 12.0)
        self.assertIsNone(ClienteGemini._segundos("raro"))
        self.assertIsNone(ClienteGemini._segundos(0))

    def test_lee_el_retry_delay_del_error_429(self):
        cliente = ClienteGemini.__new__(ClienteGemini)
        self.assertEqual(cliente._espera_sugerida(_error_cuota("12s")), 12.0)

    def test_sin_retry_delay_devuelve_none(self):
        cliente = ClienteGemini.__new__(ClienteGemini)
        self.assertIsNone(cliente._espera_sugerida(_error_cuota(None)))

    def test_cuerpo_error_plano_o_envuelto(self):
        self.assertEqual(
            ClienteGemini._cuerpo_error(_error_cuota("5s")).get("status"),
            "RESOURCE_EXHAUSTED",
        )
        self.assertEqual(ClienteGemini._cuerpo_error(RuntimeError("x")), {})


class TestReintentos(unittest.TestCase):

    def _cliente(self, mock_cliente: MagicMock) -> ClienteGemini:
        cliente = ClienteGemini.__new__(ClienteGemini)
        cliente._cliente = mock_cliente
        return cliente

    def _generar(self, mock_cliente: MagicMock) -> InterpretacionFraseIA:
        cliente = self._cliente(mock_cliente)
        return cliente.generar("prompt", InterpretacionFraseIA, "interpretar_frase")

    @patch("time.sleep")
    @patch("src.infraestructura.proveedores.gemini.cliente.random.uniform", return_value=0.0)
    @patch(
        "src.infraestructura.proveedores.gemini.cliente.settings.GEMINI_MODELOS_FALLBACK",
        ("modelo-respaldo",),
    )
    @patch("src.infraestructura.proveedores.gemini.cliente.settings.GEMINI_MODELO", "modelo-principal")
    @patch("src.infraestructura.proveedores.gemini.cliente.settings.GEMINI_MAX_REINTENTOS", 2)
    def test_tras_un_429_cambia_al_modelo_de_respaldo(self, _uniform, sleep_mock):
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
    @patch("src.infraestructura.proveedores.gemini.cliente.random.uniform", return_value=0.0)
    @patch("src.infraestructura.proveedores.gemini.cliente.settings.GEMINI_BACKOFF_BASE", 1.0)
    @patch(
        "src.infraestructura.proveedores.gemini.cliente.settings.GEMINI_MODELOS_FALLBACK",
        (),
    )
    @patch("src.infraestructura.proveedores.gemini.cliente.settings.GEMINI_MODELO", "modelo-principal")
    @patch("src.infraestructura.proveedores.gemini.cliente.settings.GEMINI_MAX_REINTENTOS", 1)
    def test_sin_retry_delay_usa_el_backoff_configurado(self, _uniform, sleep_mock):
        cliente = MagicMock()
        generar = cliente.models.generate_content
        generar.side_effect = [_error_cuota(None), _respuesta_valida()]

        self._generar(cliente)

        self.assertEqual(sleep_mock.call_count, 1)
        self.assertAlmostEqual(sleep_mock.call_args.args[0], 1.0)

    @patch("time.sleep")
    @patch("src.infraestructura.proveedores.gemini.cliente.settings.GEMINI_ESPERA_MAXIMA", 10.0)
    @patch(
        "src.infraestructura.proveedores.gemini.cliente.settings.GEMINI_MODELOS_FALLBACK",
        ("modelo-respaldo",),
    )
    @patch("src.infraestructura.proveedores.gemini.cliente.settings.GEMINI_MODELO", "modelo-principal")
    @patch("src.infraestructura.proveedores.gemini.cliente.settings.GEMINI_MAX_REINTENTOS", 3)
    def test_429_con_espera_larga_cambia_al_respaldo_sin_dormir(self, sleep_mock):
        cliente = MagicMock()
        generar = cliente.models.generate_content
        generar.side_effect = [_error_cuota("60s"), _respuesta_valida()]

        lote = self._generar(cliente)

        self.assertEqual(lote.ciudad, "Medellin")
        modelos = [llamada.kwargs["model"] for llamada in generar.call_args_list]
        self.assertEqual(modelos, ["modelo-principal", "modelo-respaldo"])
        sleep_mock.assert_not_called()

    @patch("time.sleep")
    @patch("src.infraestructura.proveedores.gemini.cliente.settings.GEMINI_ESPERA_MAXIMA", 10.0)
    @patch(
        "src.infraestructura.proveedores.gemini.cliente.settings.GEMINI_MODELOS_FALLBACK",
        ("modelo-respaldo",),
    )
    @patch("src.infraestructura.proveedores.gemini.cliente.settings.GEMINI_MODELO", "modelo-principal")
    @patch("src.infraestructura.proveedores.gemini.cliente.settings.GEMINI_MAX_REINTENTOS", 3)
    def test_espera_larga_agotada_en_todos_los_modelos_lanza_cuota(self, sleep_mock):
        cliente = MagicMock()
        generar = cliente.models.generate_content
        generar.side_effect = _error_cuota("60s")

        with self.assertRaises(CuotaIAError) as contexto:
            self._generar(cliente)

        self.assertEqual(generar.call_count, 2)
        sleep_mock.assert_not_called()
        self.assertIn("60 s", str(contexto.exception))

    @patch("time.sleep")
    @patch("src.infraestructura.proveedores.gemini.cliente.random.uniform", return_value=0.0)
    @patch(
        "src.infraestructura.proveedores.gemini.cliente.settings.GEMINI_MODELOS_FALLBACK",
        (),
    )
    @patch("src.infraestructura.proveedores.gemini.cliente.settings.GEMINI_MODELO", "modelo-principal")
    @patch("src.infraestructura.proveedores.gemini.cliente.settings.GEMINI_MAX_REINTENTOS", 1)
    def test_cuota_agotada_lanza_error_claro(self, _uniform, _sleep):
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
    @patch(
        "src.infraestructura.proveedores.gemini.cliente.settings.GEMINI_MODELOS_FALLBACK",
        (),
    )
    @patch("src.infraestructura.proveedores.gemini.cliente.settings.GEMINI_MODELO", "modelo-principal")
    @patch("src.infraestructura.proveedores.gemini.cliente.settings.GEMINI_MAX_REINTENTOS", 1)
    def test_error_que_no_es_de_cuota_sigue_siendo_lote_ia_error(self, _sleep):
        cliente = MagicMock()
        generar = cliente.models.generate_content
        generar.side_effect = RuntimeError("fallo temporal")

        with self.assertRaises(LoteIAError) as contexto:
            self._generar(cliente)

        self.assertNotIsInstance(contexto.exception, CuotaIAError)
        self.assertIn("agotó los reintentos", str(contexto.exception))

    @patch("time.sleep")
    @patch(
        "src.infraestructura.proveedores.gemini.cliente.settings.GEMINI_MODELOS_FALLBACK",
        (),
    )
    @patch("src.infraestructura.proveedores.gemini.cliente.settings.GEMINI_MODELO", "modelo-principal")
    @patch("src.infraestructura.proveedores.gemini.cliente.settings.GEMINI_MAX_REINTENTOS", 1)
    def test_respuesta_vacia_se_trata_como_error(self, _sleep):
        cliente = MagicMock()
        cliente.models.generate_content.return_value = Mock(text="")

        with self.assertRaises(LoteIAError):
            self._generar(cliente)

    @patch("time.sleep")
    @patch("src.infraestructura.proveedores.gemini.cliente.random.uniform", return_value=0.0)
    @patch(
        "src.infraestructura.proveedores.gemini.cliente.settings.GEMINI_MODELOS_FALLBACK",
        (),
    )
    @patch("src.infraestructura.proveedores.gemini.cliente.settings.GEMINI_MODELO", "modelo-principal")
    @patch("src.infraestructura.proveedores.gemini.cliente.settings.GEMINI_MAX_REINTENTOS", 1)
    def test_lote_parcial_se_devuelve_al_agotar_reintentos(self, _uniform, _sleep):
        parcial = {
            "analisis": [
                {
                    "hospedaje_id": 1,
                    "resumen_ejecutivo": "A",
                    "puntos_fuertes": "F",
                    "puntos_debiles": "D",
                }
            ]
        }
        cliente = MagicMock()
        generar = cliente.models.generate_content
        generar.return_value = Mock(text=json.dumps(parcial))

        resultado = self._cliente(cliente).generar(
            "prompt",
            LoteAnalisisIA,
            "analizar",
            hospedaje_ids={1, 2},
        )

        self.assertEqual(resultado.hospedaje_ids(), {1})
        self.assertEqual(generar.call_count, 2)

    @patch("time.sleep")
    @patch("src.infraestructura.proveedores.gemini.cliente.random.uniform", return_value=0.0)
    @patch(
        "src.infraestructura.proveedores.gemini.cliente.settings.GEMINI_MODELOS_FALLBACK",
        (),
    )
    @patch("src.infraestructura.proveedores.gemini.cliente.settings.GEMINI_MODELO", "modelo-principal")
    @patch("src.infraestructura.proveedores.gemini.cliente.settings.GEMINI_MAX_REINTENTOS", 1)
    def test_lote_completo_devuelve_todos(self, _uniform, _sleep):
        completo = {
            "analisis": [
                {
                    "hospedaje_id": 1,
                    "resumen_ejecutivo": "A",
                    "puntos_fuertes": "F",
                    "puntos_debiles": "D",
                },
                {
                    "hospedaje_id": 2,
                    "resumen_ejecutivo": "B",
                    "puntos_fuertes": "F",
                    "puntos_debiles": "D",
                },
            ]
        }
        cliente = MagicMock()
        generar = cliente.models.generate_content
        generar.return_value = Mock(text=json.dumps(completo))

        resultado = self._cliente(cliente).generar(
            "prompt",
            LoteAnalisisIA,
            "analizar",
            hospedaje_ids={1, 2},
        )

        self.assertEqual(resultado.hospedaje_ids(), {1, 2})
        self.assertEqual(generar.call_count, 1)


if __name__ == "__main__":
    unittest.main()
