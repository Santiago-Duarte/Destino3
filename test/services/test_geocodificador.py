import unittest
from unittest.mock import Mock, patch

from src.services import geocodificador


class TestGeocodificar(unittest.TestCase):

    def setUp(self):
        geocodificador.limpiar_cache()

    def tearDown(self):
        geocodificador.limpiar_cache()

    @staticmethod
    def _respuesta(datos, status=200):
        respuesta = Mock()
        respuesta.json.return_value = datos
        respuesta.raise_for_status.return_value = None
        respuesta.status_code = status
        return respuesta

    @patch("src.services.geocodificador.requests.get")
    def test_devuelve_coordenadas_del_primer_resultado(self, get_mock):
        get_mock.return_value = self._respuesta([
            {"lat": "6.2442", "lon": "-75.5812"},
        ])

        coordenadas = geocodificador.geocodificar("Medellin", "Colombia")

        self.assertEqual(coordenadas, (6.2442, -75.5812))
        get_mock.assert_called_once()
        argumentos = get_mock.call_args.kwargs
        self.assertEqual(argumentos["params"]["q"], "Medellin, Colombia")
        self.assertIn("User-Agent", argumentos["headers"])

    @patch("src.services.geocodificador.requests.get")
    def test_usa_la_cache_en_consultas_repetidas(self, get_mock):
        get_mock.return_value = self._respuesta([{"lat": "6.2442", "lon": "-75.5812"}])

        primera = geocodificador.geocodificar("Medellin", "Colombia")
        segunda = geocodificador.geocodificar("  medellin ", " COLOMBIA ")

        self.assertEqual(primera, segunda)
        get_mock.assert_called_once()

    @patch("src.services.geocodificador.requests.get")
    def test_sin_resultados_devuelve_none(self, get_mock):
        get_mock.return_value = self._respuesta([])

        self.assertIsNone(geocodificador.geocodificar("Nada", "Ninguno"))

    @patch("src.services.geocodificador.requests.get")
    def test_respuesta_no_lista_devuelve_none(self, get_mock):
        get_mock.return_value = self._respuesta({"error": "raro"})

        self.assertIsNone(geocodificador.geocodificar("Medellin", "Colombia"))

    @patch("src.services.geocodificador.requests.get")
    def test_coordenadas_invalidas_devuelven_none(self, get_mock):
        get_mock.return_value = self._respuesta([{"lat": "N/A", "lon": None}])

        self.assertIsNone(geocodificador.geocodificar("Medellin", "Colombia"))

    @patch("src.services.geocodificador.requests.get")
    def test_coordenadas_fuera_de_rango_devuelven_none(self, get_mock):
        get_mock.return_value = self._respuesta([{"lat": "999", "lon": "-75.5"}])

        self.assertIsNone(geocodificador.geocodificar("Medellin", "Colombia"))

    @patch("src.services.geocodificador.requests.get")
    def test_error_de_red_devuelve_none_y_no_llena_la_cache(self, get_mock):
        get_mock.side_effect = geocodificador.requests.RequestException("sin red")

        self.assertIsNone(geocodificador.geocodificar("Medellin", "Colombia"))

        get_mock.side_effect = None
        get_mock.return_value = self._respuesta([{"lat": "6.2442", "lon": "-75.5812"}])
        self.assertEqual(
            geocodificador.geocodificar("Medellin", "Colombia"),
            (6.2442, -75.5812),
        )
        self.assertEqual(get_mock.call_count, 2)

    @patch("src.services.geocodificador.requests.get")
    def test_ciudad_vacia_no_consulta_la_api(self, get_mock):
        self.assertIsNone(geocodificador.geocodificar("", "Colombia"))
        get_mock.assert_not_called()

    @patch("src.services.geocodificador.requests.get")
    def test_pais_vacio_consulta_solo_con_la_ciudad(self, get_mock):
        get_mock.return_value = self._respuesta([{"lat": "6.2442", "lon": "-75.5812"}])

        self.assertEqual(
            geocodificador.geocodificar("Medellin", "   "),
            (6.2442, -75.5812),
        )
        self.assertEqual(get_mock.call_args.kwargs["params"]["q"], "Medellin")

    @patch("src.services.geocodificador.requests.get")
    def test_json_invalido_devuelve_none(self, get_mock):
        respuesta = Mock()
        respuesta.raise_for_status.return_value = None
        respuesta.json.side_effect = ValueError("no es json")
        get_mock.return_value = respuesta

        self.assertIsNone(geocodificador.geocodificar("Medellin", "Colombia"))

    @patch("src.services._rate_limit.time.sleep")
    @patch("src.services._rate_limit.time.monotonic")
    @patch("src.services.geocodificador.requests.get")
    def test_respeta_el_rate_limit_entre_llamadas(self, get_mock, monotonic_mock, sleep_mock):
        monotonic_mock.side_effect = [100.0, 100.0, 100.5, 101.0]
        get_mock.return_value = self._respuesta([{"lat": "6.2442", "lon": "-75.5812"}])

        geocodificador.geocodificar("Medellin", "Colombia")
        geocodificador.geocodificar("Cali", "Colombia")

        sleep_mock.assert_called_once()
        self.assertAlmostEqual(sleep_mock.call_args.args[0], 0.5)


class TestGeocodificarPuntoFallback(unittest.TestCase):

    def setUp(self):
        geocodificador.limpiar_cache()

    def tearDown(self):
        geocodificador.limpiar_cache()

    @staticmethod
    def _respuesta(datos):
        respuesta = Mock()
        respuesta.json.return_value = datos
        respuesta.raise_for_status.return_value = None
        respuesta.status_code = 200
        return respuesta

    @patch("src.services.geocodificador.requests.get")
    def test_quita_prefijo_de_metro_y_valida_cercania(self, get_mock):
        get_mock.side_effect = [
            self._respuesta([]),
            self._respuesta([]),
            self._respuesta([{"lat": "6.2006", "lon": "-75.5637"}]),
            self._respuesta([{"lat": "6.2442", "lon": "-75.5812"}]),
        ]

        coordenadas = geocodificador.geocodificar_punto(
            "estación de metro El Poblado", "Medellín", "Colombia"
        )

        self.assertEqual(coordenadas, (6.2006, -75.5637))
        consultas = [llamada.kwargs["params"]["q"] for llamada in get_mock.call_args_list]
        self.assertEqual(consultas[0], "estación de metro El Poblado, Medellín, Colombia")
        self.assertEqual(consultas[2], "El Poblado, Medellín, Colombia")

    @patch("src.services.geocodificador.requests.get")
    def test_aeropuerto_prueba_nombre_internacional(self, get_mock):
        get_mock.side_effect = [
            self._respuesta([]),
            self._respuesta([{"lat": "7.1266", "lon": "-73.1830"}]),
            self._respuesta([{"lat": "7.1193", "lon": "-73.1228"}]),
        ]

        coordenadas = geocodificador.geocodificar_punto(
            "Aeropuerto Palonegro", "Bucaramanga", "Colombia"
        )

        self.assertEqual(coordenadas, (7.1266, -73.1830))
        consultas = [llamada.kwargs["params"]["q"] for llamada in get_mock.call_args_list]
        self.assertIn("Aeropuerto Internacional Palonegro", consultas[1])

    @patch("src.services.geocodificador.requests.get")
    def test_descarta_fallback_que_queda_lejos_de_la_ciudad(self, get_mock):
        get_mock.side_effect = [
            self._respuesta([]),
            self._respuesta([]),
            self._respuesta([{"lat": "10.0", "lon": "-75.0"}]),
            self._respuesta([{"lat": "6.2442", "lon": "-75.5812"}]),
        ]

        resultado = geocodificador.geocodificar_punto(
            "estación de metro Remota", "Medellín", "Colombia"
        )

        self.assertIsNone(resultado)

    @patch("src.services.geocodificador.requests.get")
    def test_consulta_literal_exitosa_no_llama_al_centro(self, get_mock):
        get_mock.return_value = self._respuesta([{"lat": "6.25", "lon": "-75.57"}])

        coordenadas = geocodificador.geocodificar_punto("Parque Santander", "Bucaramanga", "Colombia")

        self.assertEqual(coordenadas, (6.25, -75.57))
        get_mock.assert_called_once()
