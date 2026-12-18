"""Integración del adaptador SerpAPI (mapeo, parámetros, reintentos y paginación)."""

from __future__ import annotations

import threading
import time
import unittest
import uuid
from datetime import date
from unittest.mock import Mock, patch

import requests

from src.config import settings
from src.dominio.entidades.criterios_busqueda import CriteriosBusqueda
from src.dominio.entidades.destino import Destino
from src.dominio.excepciones import SerpApiError
from src.dominio.objetos_valor.coordenadas import Coordenadas
from src.dominio.objetos_valor.moneda import Moneda
from src.dominio.objetos_valor.tipos import BasePresupuesto, TipoAlojamiento
from src.infraestructura.proveedores.serpapi import adaptador_proveedor_hoteles as serpapi
from src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles import (
    ProveedorSerpApi,
    _parametros_de_busqueda,
    _recolectar_propiedades,
    _unir_paginas,
    construir_url_reserva,
)

ESPEC = CriteriosBusqueda(
    ciudad="Medellin",
    pais="Colombia",
    fecha_entrada=date(2026, 8, 14),
    fecha_salida=date(2026, 8, 16),
    adultos=2,
    ninos=0,
    mascotas=False,
    moneda=Moneda("USD"),
)


def espec_con(**cambios) -> CriteriosBusqueda:
    return ESPEC.copiar(**cambios)


def _buscar(espec: CriteriosBusqueda = ESPEC, destino_id: int = 42):
    return ProveedorSerpApi().buscar(espec, destino_id)


def _consultar(espec: CriteriosBusqueda = ESPEC) -> dict:
    parametros = _parametros_de_busqueda(espec)
    inicial, propiedades = _recolectar_propiedades(
        parametros,
        settings.SERPAPI_MAX_PAGES,
        settings.SERPAPI_MAX_RESULTS,
    )
    return _unir_paginas(inicial, propiedades)


class _BaseSerpApi(unittest.TestCase):
    def setUp(self):
        patcher_key = patch.object(settings, "SERPAPI_KEY", "clave-prueba")
        patcher_key.start()
        self.addCleanup(patcher_key.stop)
        patcher_rps = patch.object(settings, "SERPAPI_RATE_LIMIT_RPS", 0)
        patcher_rps.start()
        self.addCleanup(patcher_rps.stop)


def _respuesta_vacia():
    respuesta = Mock()
    respuesta.raise_for_status.return_value = None
    respuesta.json.return_value = {"properties": []}
    return respuesta


def respuesta_mock():    return {
        "search_parameters": {
            "engine": "google_hotels",
            "q": "hoteles en Medellin Colombia",
            "check_in_date": "2026-08-14",
            "check_out_date": "2026-08-16",
        },
        "properties": [
            {
                "name": "Hotel A",
                "property_token": "ChoTOKENA",
                "rate_per_night": {"lowest": "$64", "extracted_lowest": 64},
                "overall_rating": 4.5,
                "description": "Centro",
                "link": "https://hotela.com",
                "gps_coordinates": {"latitude": 6.2442, "longitude": -75.5812},
            },
            {
                "name": "Hotel B",
                "rate_per_night": {"lowest": "$83", "extracted_lowest": 83},
                "overall_rating": 4.0,
                "description": "Bocagrande",
                "link": "https://hotelb.com",
                "gps_coordinates": {"latitude": 6.2088, "longitude": -75.5671},
            },
        ],
    }


class TestConstruirUrlReserva(unittest.TestCase):

    def test_genera_url_de_entidad_con_fechas_y_query_codificado(self):
        url = construir_url_reserva(
            "ChoTOKENA", "2026-08-14", "2026-08-16", "hoteles en Medellin Colombia"
        )

        self.assertTrue(url.startswith("https://www.google.com/travel/hotels/entity/ChoTOKENA"))
        self.assertIn("check_in=2026-08-14", url)
        self.assertIn("check_out=2026-08-16", url)
        self.assertIn("q=hoteles%20en%20Medellin%20Colombia", url)
        self.assertIn("hl=es", url)


class TestBuscarHospedajes(_BaseSerpApi):

    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles._pedir_pagina")
    def test_usar_link_de_entidad_con_fechas_de_search_parameters(self, raw_mock):
        raw_mock.return_value = respuesta_mock()

        hospedajes = _buscar(ESPEC)

        self.assertEqual(len(hospedajes), 2)
        self.assertTrue(hospedajes[0].url_reserva.startswith(
            "https://www.google.com/travel/hotels/entity/ChoTOKENA"))
        self.assertIn("check_in=2026-08-14", hospedajes[0].url_reserva)
        self.assertIn("check_out=2026-08-16", hospedajes[0].url_reserva)

    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles._pedir_pagina")
    def test_fallback_al_sitio_del_hotel_sin_property_token(self, raw_mock):
        raw_mock.return_value = respuesta_mock()

        hospedajes = _buscar(ESPEC)

        self.assertEqual(hospedajes[1].url_reserva, "https://hotelb.com")

    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles._pedir_pagina")
    def test_url_de_reserva_usa_las_fechas_de_la_especificacion(self, raw_mock):
        respuesta = respuesta_mock()
        respuesta.pop("search_parameters")
        raw_mock.return_value = respuesta

        hospedajes = _buscar(ESPEC)

        self.assertIn("check_in=2026-08-14", hospedajes[0].url_reserva)
        self.assertIn("check_out=2026-08-16", hospedajes[0].url_reserva)

    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles._pedir_pagina")
    def test_el_mapeador_no_filtra_por_presupuesto(self, raw_mock):
        raw_mock.return_value = respuesta_mock()

        hospedajes = _buscar(
            espec_con(presupuesto_monto=70, moneda="USD")
        )

        # El filtro de presupuesto vive en la capa de filtros, no en el mapeador.
        self.assertEqual(len(hospedajes), 2)

    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles._pedir_pagina")
    def test_sin_properties_devuelve_lista_vacia(self, raw_mock):
        for respuesta in ({"search_parameters": {}}, {"properties": []}):
            with self.subTest(respuesta=respuesta):
                raw_mock.return_value = respuesta

                resultado = _buscar(ESPEC)

                self.assertEqual(resultado, [])

    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles._pedir_pagina")
    def test_todos_los_hospedajes_llevan_el_destino_resuelto(self, raw_mock):
        raw_mock.return_value = respuesta_mock()

        hospedajes = _buscar(ESPEC)

        self.assertEqual(len(hospedajes), 2)
        for hospedaje in hospedajes:
            self.assertEqual(hospedaje.destino_id, 42)

    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles._pedir_pagina")
    def test_link_sin_esquema_se_normaliza(self, raw_mock):
        respuesta = respuesta_mock()
        respuesta["properties"][1]["link"] = "hotelb.com/reservas"
        raw_mock.return_value = respuesta

        hospedajes = _buscar(ESPEC)

        self.assertEqual(hospedajes[1].url_reserva, "https://hotelb.com/reservas")

    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles._pedir_pagina")
    def test_link_con_protocolo_relativo_se_prefija_https(self, raw_mock):
        respuesta = respuesta_mock()
        respuesta["properties"][1]["link"] = "//hotelb.com/reservas"
        raw_mock.return_value = respuesta

        hospedajes = _buscar(ESPEC)

        self.assertEqual(hospedajes[1].url_reserva, "https://hotelb.com/reservas")

    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles._pedir_pagina")
    def test_link_ausente_queda_como_url_vacia(self, raw_mock):
        respuesta = respuesta_mock()
        respuesta["properties"][1].pop("link")
        raw_mock.return_value = respuesta

        hospedajes = _buscar(ESPEC)

        self.assertEqual(hospedajes[1].url_reserva, "")

    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles._pedir_pagina")
    def test_tarifa_no_numerica_queda_sin_precio(self, raw_mock):
        respuesta = respuesta_mock()
        respuesta["properties"][0]["rate_per_night"] = {
            "lowest": "N/A",
            "extracted_lowest": "N/A",
        }
        raw_mock.return_value = respuesta

        hospedajes = _buscar(ESPEC)

        self.assertIsNone(hospedajes[0].precio_noche)

    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles._pedir_pagina")
    def test_sin_precio_se_conserva_aunque_haya_presupuesto(self, raw_mock):
        respuesta = respuesta_mock()
        respuesta["properties"][0].pop("rate_per_night")
        raw_mock.return_value = respuesta

        hospedajes = _buscar(
            espec_con(presupuesto_monto=70, moneda="USD")
        )

        self.assertEqual(len(hospedajes), 2)
        self.assertIsNone(hospedajes[0].precio_noche)

    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles._pedir_pagina")
    def test_calificacion_ausente_queda_none_y_vacation_rental_es_airbnb(self, raw_mock):
        respuesta = respuesta_mock()
        respuesta["properties"][0].pop("overall_rating")
        respuesta["properties"][0]["type"] = "vacation rental"
        raw_mock.return_value = respuesta

        hospedajes = _buscar(ESPEC)

        self.assertIsNone(hospedajes[0].calificacion)
        self.assertEqual(hospedajes[0].tipo, "airbnb")
        self.assertEqual(hospedajes[1].tipo, "hotel")

    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles._pedir_pagina")
    def test_descripcion_larga_no_se_recorta_a_doscientos(self, raw_mock):
        respuesta = respuesta_mock()
        respuesta["properties"][0]["description"] = "x" * 250
        raw_mock.return_value = respuesta

        hospedajes = _buscar(ESPEC)

        self.assertEqual(len(hospedajes[0].descripcion), 250)
        self.assertIsNone(hospedajes[0].direccion)

    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles._pedir_pagina")
    def test_direccion_y_descripcion_se_mapean_por_separado(self, raw_mock):
        respuesta = respuesta_mock()
        respuesta["properties"][0]["description"] = "Hotel con piscina"
        respuesta["properties"][0]["address"] = "Calle 10 #20-30"
        raw_mock.return_value = respuesta

        hospedajes = _buscar(ESPEC)

        self.assertEqual(hospedajes[0].descripcion, "Hotel con piscina")
        self.assertEqual(hospedajes[0].direccion, "Calle 10 #20-30")

    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles._pedir_pagina")
    def test_extrae_coordenadas_gps_de_cada_propiedad(self, raw_mock):
        raw_mock.return_value = respuesta_mock()

        hospedajes = _buscar(ESPEC)

        self.assertEqual(hospedajes[0].coordenadas(), Coordenadas(6.2442, -75.5812))
        self.assertEqual(hospedajes[1].coordenadas(), Coordenadas(6.2088, -75.5671))

    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles._pedir_pagina")
    def test_sin_gps_las_coordenadas_quedan_en_none(self, raw_mock):
        respuesta = respuesta_mock()
        respuesta["properties"][0].pop("gps_coordinates")
        raw_mock.return_value = respuesta

        hospedajes = _buscar(ESPEC)

        self.assertIsNone(hospedajes[0].coordenadas())

    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles._pedir_pagina")
    def test_gps_invalido_queda_en_none(self, raw_mock):
        respuesta = respuesta_mock()
        respuesta["properties"][0]["gps_coordinates"] = {
            "latitude": "N/A",
            "longitude": None,
        }
        raw_mock.return_value = respuesta

        hospedajes = _buscar(ESPEC)

        self.assertIsNone(hospedajes[0].coordenadas())

    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles._pedir_pagina")
    def test_sin_presupuesto_conserva_hotel_sin_tarifa(self, raw_mock):
        respuesta = respuesta_mock()
        respuesta["properties"][0].pop("rate_per_night")
        raw_mock.return_value = respuesta

        hospedajes = _buscar(ESPEC)

        self.assertEqual(len(hospedajes), 2)
        self.assertIsNone(hospedajes[0].precio_noche)

    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles._pedir_pagina")
    def test_si_el_proveedor_falla_propaga_el_error(self, raw_mock):
        raw_mock.side_effect = SerpApiError("consulta", "error de red")

        with self.assertRaises(SerpApiError):
            _buscar(ESPEC)
        raw_mock.assert_called_once()
        self.assertEqual(raw_mock.call_args.args[0]["q"], "hoteles en Medellin Colombia")


    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles._pedir_pagina")
    def test_precio_usa_after_taxes_y_guarda_el_grupo_completo(self, raw_mock):
        respuesta = respuesta_mock()
        respuesta["properties"][0]["rate_per_night"] = {
            "extracted_after_taxes_fees": 70,
            "extracted_lowest": 64,
        }
        respuesta["properties"][0]["total_rate"] = {
            "extracted_after_taxes_fees": 140,
        }
        raw_mock.return_value = respuesta

        hospedaje = _buscar(ESPEC)[0]

        self.assertEqual(hospedaje.precio_noche, 70)
        self.assertEqual(hospedaje.precio_total, 140)
        self.assertIs(hospedaje.precio_con_impuestos, True)
        self.assertFalse(hospedaje.precio_estimado)
        self.assertEqual(hospedaje.precio_noches, 2)
        self.assertIsNotNone(hospedaje.precio_consultado_en)
        self.assertEqual(hospedaje.moneda, Moneda("USD"))

    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles._pedir_pagina")
    def test_precio_solo_lowest_queda_sin_verificar_y_estima_total(self, raw_mock):
        raw_mock.return_value = respuesta_mock()

        hospedaje = _buscar(ESPEC)[0]

        self.assertEqual(hospedaje.precio_noche, 64)
        self.assertEqual(hospedaje.precio_total, 128)
        self.assertIsNone(hospedaje.precio_con_impuestos)
        self.assertTrue(hospedaje.precio_estimado)

    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles._pedir_pagina")
    def test_precio_before_taxes_se_marca_sin_impuestos(self, raw_mock):
        respuesta = respuesta_mock()
        respuesta["properties"][0]["rate_per_night"] = {
            "extracted_before_taxes_fees": 60,
        }
        raw_mock.return_value = respuesta

        hospedaje = _buscar(ESPEC)[0]

        self.assertEqual(hospedaje.precio_noche, 60)
        self.assertIs(hospedaje.precio_con_impuestos, False)

    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles._pedir_pagina")
    def test_mapea_estrellas_desayuno_reviews_y_tipo(self, raw_mock):
        respuesta = respuesta_mock()
        respuesta["properties"][0].update({
            "extracted_hotel_class": 4,
            "amenities": ["Free breakfast", "Free Wi-Fi"],
            "reviews": 3124,
            "type": "resort",
        })
        respuesta["properties"][1].update({
            "hotel_class": "3-star hotel",
            "amenities": ["Breakfast ($)"],
            "reviews": 12,
            "type": "vacation rental",
        })
        raw_mock.return_value = respuesta

        primero, segundo = _buscar(ESPEC)

        self.assertEqual(primero.estrellas, 4)
        self.assertIs(primero.desayuno_incluido, True)
        self.assertEqual(primero.reviews, 3124)
        self.assertEqual(primero.tipo_detallado.value, "resort")
        self.assertEqual(segundo.estrellas, 3)
        self.assertIs(segundo.desayuno_incluido, False)
        self.assertEqual(segundo.reviews, 12)
        self.assertEqual(segundo.tipo, "airbnb")

    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles._pedir_pagina")
    def test_amenities_en_espanol_tambien_se_detectan(self, raw_mock):
        respuesta = respuesta_mock()
        respuesta["properties"][0]["amenities"] = ["Desayuno incluido", "Wi-Fi gratis"]
        respuesta["properties"][1]["amenities"] = ["Desayuno", "Wi-Fi gratis"]
        raw_mock.return_value = respuesta

        primero, segundo = _buscar(ESPEC)

        self.assertIs(primero.desayuno_incluido, True)
        self.assertIsNone(segundo.desayuno_incluido)


class TestConsultarSerpapi(_BaseSerpApi):

    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.time.sleep")
    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.settings.SERPAPI_MAX_REINTENTOS", 0)
    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.requests.get")
    def test_error_de_red_lanza_serpapi_error(self, get_mock, _sleep):
        get_mock.side_effect = requests.exceptions.ConnectionError("sin red")

        with self.assertRaises(SerpApiError):
            _consultar(ESPEC)

    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.requests.get")
    def test_error_de_api_en_json_lanza_serpapi_error(self, get_mock):
        respuesta = Mock()
        respuesta.raise_for_status.return_value = None
        respuesta.json.return_value = {"error": "Invalid hl value"}
        get_mock.return_value = respuesta

        with self.assertRaises(SerpApiError):
            _consultar(ESPEC)

    def test_falta_serpapi_key_lanza_serpapi_error(self):
        with patch.object(settings, "SERPAPI_KEY", ""):
            with self.assertRaises(SerpApiError):
                _buscar(ESPEC)

    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.settings.SERPAPI_KEY", "clave-prueba")
    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.requests.get")
    def test_respuesta_ok_pasa_presupuesto_y_timeout_a_serpapi(self, get_mock):
        respuesta = Mock()
        respuesta.raise_for_status.return_value = None
        respuesta.json.return_value = {"properties": []}
        get_mock.return_value = respuesta

        resultado = _consultar(
            espec_con(presupuesto_monto=80, moneda="USD")
        )

        parametros = get_mock.call_args.kwargs["params"]
        self.assertEqual(parametros["max_price"], 80)
        self.assertEqual(parametros["check_in_date"], "2026-08-14")
        self.assertEqual(parametros["check_out_date"], "2026-08-16")
        self.assertEqual(parametros["adults"], 2)
        self.assertEqual(parametros["children"], 0)
        self.assertNotIn("children_ages", parametros)
        self.assertEqual(parametros["currency"], "USD")
        self.assertEqual(resultado, {"properties": []})
        self.assertEqual(get_mock.call_args.kwargs["timeout"], settings.SERPAPI_TIMEOUT)

    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.settings.SERPAPI_KEY", "clave-prueba")
    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.requests.get")
    def test_ninos_envia_children_ages_por_cada_nino(self, get_mock):
        get_mock.return_value = _respuesta_vacia()

        _consultar(espec_con(ninos=1))
        parametros = get_mock.call_args.kwargs["params"]
        self.assertEqual(parametros["children"], 1)
        self.assertEqual(parametros["children_ages"], str(settings.EDAD_NINO_POR_DEFECTO))

        _consultar(espec_con(ninos=3))
        parametros = get_mock.call_args.kwargs["params"]
        self.assertEqual(
            parametros["children_ages"],
            ",".join([str(settings.EDAD_NINO_POR_DEFECTO)] * 3),
        )

    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.settings.SERPAPI_KEY", "clave-prueba")
    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.requests.get")
    def test_mascotas_filtra_por_amenity_pet_friendly(self, get_mock):
        respuesta = Mock()
        respuesta.raise_for_status.return_value = None
        respuesta.json.return_value = {"properties": []}
        get_mock.return_value = respuesta

        _consultar(espec_con(mascotas=True))

        parametros = get_mock.call_args.kwargs["params"]
        self.assertEqual(parametros["amenities"], "19")

    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.settings.SERPAPI_KEY", "clave-prueba")
    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.requests.get")
    def test_desayuno_se_combina_con_mascotas_en_amenities(self, get_mock):
        get_mock.return_value = _respuesta_vacia()

        _consultar(espec_con(mascotas=True, desayuno_incluido=True))

        parametros = get_mock.call_args.kwargs["params"]
        self.assertEqual(set(parametros["amenities"].split(",")), {"19", "9"})

    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.settings.SERPAPI_KEY", "clave-prueba")
    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.requests.get")
    def test_tipo_de_alojamiento_se_traduce_a_property_types(self, get_mock):
        get_mock.return_value = _respuesta_vacia()

        _consultar(espec_con(tipo_alojamiento=TipoAlojamiento.HOSTAL))

        parametros = get_mock.call_args.kwargs["params"]
        self.assertEqual(parametros["property_types"], "14,15")

    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.settings.SERPAPI_KEY", "clave-prueba")
    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.requests.get")
    def test_hotel_generico_no_envia_property_types(self, get_mock):
        get_mock.return_value = _respuesta_vacia()

        _consultar(espec_con(tipo_alojamiento=TipoAlojamiento.HOTEL))

        parametros = get_mock.call_args.kwargs["params"]
        self.assertNotIn("property_types", parametros)

    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.settings.SERPAPI_KEY", "clave-prueba")
    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.requests.get")
    def test_una_estrella_no_envia_hotel_class(self, get_mock):
        get_mock.return_value = _respuesta_vacia()

        _consultar(espec_con(estrellas_minimas=1))

        parametros = get_mock.call_args.kwargs["params"]
        self.assertNotIn("hotel_class", parametros)

    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.settings.SERPAPI_KEY", "clave-prueba")
    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.requests.get")
    def test_estrellas_minimas_se_traducen_a_hotel_class(self, get_mock):
        get_mock.return_value = _respuesta_vacia()

        _consultar(espec_con(estrellas_minimas=4))

        parametros = get_mock.call_args.kwargs["params"]
        self.assertEqual(parametros["hotel_class"], "4,5")

    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.settings.SERPAPI_KEY", "clave-prueba")
    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.requests.get")
    def test_rating_minimo_se_traduce_al_codigo_de_serpapi(self, get_mock):
        get_mock.return_value = _respuesta_vacia()

        _consultar(espec_con(rating_minimo=4.2))

        parametros = get_mock.call_args.kwargs["params"]
        self.assertEqual(parametros["rating"], 8)

    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.settings.SERPAPI_KEY", "clave-prueba")
    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.requests.get")
    def test_rating_muy_alto_usa_la_opcion_mas_amplia(self, get_mock):
        get_mock.return_value = _respuesta_vacia()

        _consultar(espec_con(rating_minimo=4.8))

        parametros = get_mock.call_args.kwargs["params"]
        self.assertEqual(parametros["rating"], 9)

    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.settings.SERPAPI_KEY", "clave-prueba")
    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.requests.get")
    def test_rating_por_debajo_del_minimo_de_serpapi_no_se_envia(self, get_mock):
        get_mock.return_value = _respuesta_vacia()

        _consultar(espec_con(rating_minimo=3.0))

        parametros = get_mock.call_args.kwargs["params"]
        self.assertNotIn("rating", parametros)

    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.time.sleep")
    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.settings.SERPAPI_MAX_REINTENTOS", 2)
    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.settings.SERPAPI_RATE_LIMIT_RPS", 0)
    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.settings.SERPAPI_KEY", "clave-prueba")
    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.requests.get")
    def test_http_401_no_se_reintenta_y_lanza_error(self, get_mock, _sleep):
        respuesta = Mock()
        respuesta.status_code = 401
        respuesta.headers = {}
        respuesta.raise_for_status.side_effect = requests.exceptions.HTTPError(
            "no autorizado", response=respuesta
        )
        get_mock.return_value = respuesta

        with self.assertRaises(SerpApiError) as contexto:
            _consultar(ESPEC)

        self.assertIn("HTTP 401", str(contexto.exception))
        self.assertEqual(get_mock.call_count, 1)

    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.time.sleep")
    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.settings.SERPAPI_MAX_REINTENTOS", 2)
    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.settings.SERPAPI_RATE_LIMIT_RPS", 0)
    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.settings.SERPAPI_KEY", "clave-prueba")
    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.requests.get")
    def test_otro_error_de_requests_no_se_reintenta(self, get_mock, _sleep):
        get_mock.side_effect = requests.exceptions.RequestException("algo raro")

        with self.assertRaises(SerpApiError) as contexto:
            _consultar(ESPEC)

        self.assertIn("RequestException", str(contexto.exception))
        self.assertEqual(get_mock.call_count, 1)

    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.settings.SERPAPI_MAX_PAGES", 0)
    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.settings.SERPAPI_KEY", "clave-prueba")
    def test_max_pages_en_cero_es_configuracion_invalida(self):
        with self.assertRaises(ValueError):
            _consultar(ESPEC)

    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.settings.SERPAPI_KEY", "clave-prueba")
    def test_sin_fechas_falla_antes_de_llamar_a_serpapi(self):
        with self.assertRaises(ValueError):
            _consultar(espec_con(fecha_entrada=None))


    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.settings.SERPAPI_KEY", "clave-prueba")
    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.requests.get")
    def test_moneda_de_la_especificacion_se_envia_a_serpapi(self, get_mock):
        get_mock.return_value = _respuesta_vacia()

        _consultar(espec_con(moneda="COP"))

        self.assertEqual(get_mock.call_args.kwargs["params"]["currency"], "COP")

    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.settings.SERPAPI_KEY", "clave-prueba")
    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.requests.get")
    def test_max_price_con_base_total_usa_el_valor_por_noche(self, get_mock):
        get_mock.return_value = _respuesta_vacia()

        _consultar(espec_con(
            presupuesto_monto=200,
            moneda="USD",
            base_presupuesto=BasePresupuesto.TOTAL,
        ))

        self.assertEqual(get_mock.call_args.kwargs["params"]["max_price"], 100)

    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.settings.SERPAPI_KEY", "clave-prueba")
    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.requests.get")
    def test_max_price_se_envia_para_cop_validado(self, get_mock):
        get_mock.return_value = _respuesta_vacia()

        _consultar(espec_con(presupuesto_monto=200000, moneda="COP"))

        self.assertEqual(
            get_mock.call_args.kwargs["params"]["max_price"], 200000
        )

    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.settings.SERPAPI_KEY", "clave-prueba")
    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.requests.get")
    def test_max_price_se_envia_para_todas_las_monedas(self, get_mock):
        """Ahora max_price se envía para todas las monedas; el filtro local hace el corte exacto."""
        get_mock.return_value = _respuesta_vacia()

        _consultar(espec_con(presupuesto_monto=200, moneda="EUR"))

        self.assertIn("max_price", get_mock.call_args.kwargs["params"])
        self.assertEqual(get_mock.call_args.kwargs["params"]["max_price"], 200)

    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.settings.SERPAPI_KEY", "clave-prueba")
    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.requests.get")
    def test_max_price_con_base_total_sin_fechas_no_se_puede_calcular(self, get_mock):
        get_mock.return_value = _respuesta_vacia()

        with self.assertRaises(ValueError):
            _consultar(espec_con(
                presupuesto_monto=200,
                moneda="USD",
                base_presupuesto=BasePresupuesto.TOTAL,
                fecha_entrada=None,
                fecha_salida=None,
            ))


def test_integracion_buscar_y_guardar_persiste(db, monkeypatch):
    monkeypatch.setattr(settings, "SERPAPI_KEY", "clave-prueba")
    monkeypatch.setattr(
        serpapi, "_pedir_pagina", lambda parametros: respuesta_mock()
    )
    ciudad = f"Medellin_{uuid.uuid4().hex}"
    destino = db.destino_repo.obtener_o_crear(
        Destino(ciudad=ciudad, pais=ESPEC.pais)
    )
    hospedajes = ProveedorSerpApi().buscar(
        ESPEC.copiar(ciudad=ciudad), destino.id
    )
    assert len(hospedajes) == 2
    ids = db.hospedaje_repo.guardar_lote(hospedajes)
    assert all(isinstance(i, int) for i in ids)
    persistidos = db.hospedaje_repo.obtener_por_destino(hospedajes[0].destino_id)
    assert len(persistidos) == 2
    assert {p.nombre for p in persistidos} == {"Hotel A", "Hotel B"}


def _pagina(properties, next_page_token=None, search_parameters=None):
    """Construye una respuesta de SerpAPI de una sola página para los tests."""
    resultado = {
        "search_parameters": search_parameters or {
            "engine": "google_hotels",
            "q": "hoteles en Medellin Colombia",
            "check_in_date": "2026-08-14",
            "check_out_date": "2026-08-16",
        },
        "properties": properties,
    }
    if next_page_token is not None:
        resultado["serpapi_pagination"] = {"next_page_token": next_page_token}
    return resultado


class TestConsultarSerpapiPaginacion(_BaseSerpApi):
    """Paginación con corte por max_pages/max_results y acumulación."""

    def _mock_get_por_pagina(self, paginas):
        """Devuelve un side_effect que selecciona la página según next_page_token.

        ``paginas`` es una lista de dicts (página 1, 2, 3, ...). La primera
        llamada (sin token) devuelve paginas[0], la siguiente el siguiente, etc.
        """
        iterador = iter(paginas)

        def side_effect(url, params=None, timeout=None):
            respuesta = Mock()
            respuesta.raise_for_status.return_value = None
            respuesta.json.return_value = next(iterador)
            return respuesta

        return side_effect

    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.settings.SERPAPI_MAX_PAGES", 2)
    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.requests.get")
    def test_max_pages_corta_tras_dos_llamadas_y_conserva_acumulados(self, get_mock):
        paginas = [
            _pagina([{"name": "A"}, {"name": "B"}], next_page_token="tok1"),
            _pagina([{"name": "C"}, {"name": "D"}], next_page_token="tok2"),
            _pagina([{"name": "E"}, {"name": "F"}]),
        ]
        get_mock.side_effect = self._mock_get_por_pagina(paginas)

        resultado = _consultar(ESPEC)

        self.assertEqual(get_mock.call_count, 2)
        nombres = [p["name"] for p in resultado["properties"]]
        self.assertEqual(nombres, ["A", "B", "C", "D"])

    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.settings.SERPAPI_MAX_RESULTS", 3)
    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.settings.SERPAPI_MAX_PAGES", 5)
    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.requests.get")
    def test_max_results_trunca_acumulados_y_detiene_paginacion(self, get_mock):
        paginas = [
            _pagina([{"name": "A"}, {"name": "B"}], next_page_token="tok1"),
            _pagina([{"name": "C"}, {"name": "D"}], next_page_token="tok2"),
            _pagina([{"name": "E"}]),
        ]
        get_mock.side_effect = self._mock_get_por_pagina(paginas)

        resultado = _consultar(ESPEC)

        # Página 1 aporta 2 (total 2), página 2 aporta 2 (total 4) → trunca a 3 y detiene.
        self.assertEqual(get_mock.call_count, 2)
        nombres = [p["name"] for p in resultado["properties"]]
        self.assertEqual(nombres, ["A", "B", "C"])

    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.settings.SERPAPI_MAX_PAGES", 5)
    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.requests.get")
    def test_fin_natural_sin_token_detiene_iteracion(self, get_mock):
        paginas = [
            _pagina([{"name": "A"}], next_page_token="tok1"),
            _pagina([{"name": "B"}]),  # sin next_page_token → fin natural
            _pagina([{"name": "C"}]),
        ]
        get_mock.side_effect = self._mock_get_por_pagina(paginas)

        resultado = _consultar(ESPEC)

        self.assertEqual(get_mock.call_count, 2)
        self.assertEqual([p["name"] for p in resultado["properties"]], ["A", "B"])

    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.settings.SERPAPI_MAX_PAGES", 5)
    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.requests.get")
    def test_next_page_token_se_reenvia_como_parametro(self, get_mock):
        paginas = [
            _pagina([{"name": "A"}], next_page_token="tok1"),
            _pagina([{"name": "B"}]),
        ]
        get_mock.side_effect = self._mock_get_por_pagina(paginas)

        _consultar(ESPEC)

        # Primera llamada sin next_page_token
        primera_params = get_mock.call_args_list[0].kwargs["params"]
        self.assertNotIn("next_page_token", primera_params)
        # Segunda llamada con el token de la primera respuesta
        segunda_params = get_mock.call_args_list[1].kwargs["params"]
        self.assertEqual(segunda_params["next_page_token"], "tok1")

    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.settings.SERPAPI_MAX_PAGES", 5)
    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.requests.get")
    def test_search_parameters_se_conservan_de_la_primera_pagina(self, get_mock):
        paginas = [
            _pagina(
                [{"name": "A"}],
                next_page_token="tok1",
                search_parameters={"check_in_date": "2026-08-14", "check_out_date": "2026-08-16"},
            ),
            _pagina([{"name": "B"}]),
        ]
        get_mock.side_effect = self._mock_get_por_pagina(paginas)

        resultado = _consultar(ESPEC)

        self.assertEqual(resultado["search_parameters"]["check_in_date"], "2026-08-14")
        self.assertEqual(resultado["search_parameters"]["check_out_date"], "2026-08-16")

    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.settings.SERPAPI_MAX_PAGES", 5)
    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.requests.get")
    def test_respuesta_consolidada_no_expone_serpapi_pagination(self, get_mock):
        paginas = [
            _pagina([{"name": "A"}], next_page_token="tok1"),
            _pagina([{"name": "B"}]),
        ]
        get_mock.side_effect = self._mock_get_por_pagina(paginas)

        resultado = _consultar(ESPEC)

        self.assertNotIn("serpapi_pagination", resultado)


class TestConsultarSerpapiRateLimit(_BaseSerpApi):
    """Recuperación ante 429 y límite global de llamadas."""

    def _respuesta_ok(self, properties=None, next_page_token=None):
        respuesta = Mock()
        respuesta.status_code = 200
        respuesta.headers = {}
        respuesta.raise_for_status.return_value = None
        respuesta.json.return_value = _pagina(properties or [], next_page_token)
        return respuesta

    def _respuesta_429(self, retry_after=None):
        respuesta = Mock()
        respuesta.status_code = 429
        respuesta.headers = {}
        if retry_after is not None:
            respuesta.headers["Retry-After"] = str(retry_after)
        error = requests.exceptions.HTTPError("too many requests", response=respuesta)
        respuesta.raise_for_status.side_effect = error
        return respuesta

    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.time.sleep")
    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.settings.SERPAPI_BACKOFF_BASE", 0.25)
    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.settings.SERPAPI_MAX_REINTENTOS", 2)
    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.settings.SERPAPI_RATE_LIMIT_RPS", 0)
    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.requests.get")
    def test_429_se_recupera_con_reintento_y_backoff(self, get_mock, sleep_mock):
        get_mock.side_effect = [self._respuesta_429(), self._respuesta_ok([{"name": "A"}])]

        resultado = _consultar(ESPEC)

        self.assertEqual(get_mock.call_count, 2)
        self.assertEqual([p["name"] for p in resultado["properties"]], ["A"])
        sleep_mock.assert_called_once_with(0.25)

    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.time.sleep")
    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.settings.SERPAPI_BACKOFF_BASE", 0.5)
    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.settings.SERPAPI_MAX_REINTENTOS", 1)
    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.settings.SERPAPI_RATE_LIMIT_RPS", 0)
    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.requests.get")
    def test_retry_after_usa_el_maximo_entre_header_y_backoff(self, get_mock, sleep_mock):
        get_mock.side_effect = [self._respuesta_429(retry_after=2), self._respuesta_ok([{"name": "A"}])]

        _consultar(ESPEC)

        sleep_mock.assert_called_once_with(2.0)

    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.time.sleep")
    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.settings.SERPAPI_BACKOFF_BASE", 0.25)
    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.settings.SERPAPI_MAX_REINTENTOS", 1)
    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.settings.SERPAPI_RATE_LIMIT_RPS", 0)
    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.requests.get")
    def test_retry_after_no_numerico_usa_el_backoff(self, get_mock, sleep_mock):
        get_mock.side_effect = [
            self._respuesta_429(retry_after="ahora"),
            self._respuesta_ok([{"name": "A"}]),
        ]

        _consultar(ESPEC)

        sleep_mock.assert_called_once_with(0.25)

    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.time.sleep")
    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.settings.SERPAPI_MAX_REINTENTOS", 1)
    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.settings.SERPAPI_RATE_LIMIT_RPS", 0)
    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.settings.SERPAPI_MAX_PAGES", 5)
    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.requests.get")
    def test_429_agotado_devuelve_resultados_acumulados(self, get_mock, sleep_mock):
        get_mock.side_effect = [
            self._respuesta_ok([{"name": "A"}], next_page_token="tok1"),
            self._respuesta_429(),
            self._respuesta_429(),
        ]

        resultado = _consultar(ESPEC)

        self.assertEqual(get_mock.call_count, 3)
        self.assertEqual([p["name"] for p in resultado["properties"]], ["A"])

    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.settings.SERPAPI_RATE_LIMIT_RPS", 20)
    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.settings.SERPAPI_MAX_PAGES", 1)
    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.requests.get")
    def test_rate_limit_global_no_excede_llamadas_por_segundo_en_dos_hilos(self, get_mock):
        # El estado global del módulo no debe arrastrarse de otras pruebas.
        serpapi._limiter.reiniciar()
        tiempos = []
        lock = threading.Lock()

        def respuesta_con_tiempo(*args, **kwargs):
            with lock:
                tiempos.append(time.monotonic())
            return self._respuesta_ok()

        get_mock.side_effect = respuesta_con_tiempo
        barrera = threading.Barrier(2)

        def ejecutar():
            barrera.wait()
            _consultar(ESPEC)

        hilos = [threading.Thread(target=ejecutar) for _ in range(2)]
        for hilo in hilos:
            hilo.start()
        for hilo in hilos:
            hilo.join()

        self.assertEqual(len(tiempos), 2)
        # El intervalo es 1/20 s = 0.05 s; se exige casi todo el intervalo.
        self.assertGreaterEqual(tiempos[1] - tiempos[0], 0.03)

    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.time.sleep")
    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.settings.SERPAPI_BACKOFF_BASE", 0.25)
    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.settings.SERPAPI_MAX_REINTENTOS", 2)
    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.settings.SERPAPI_RATE_LIMIT_RPS", 0)
    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.requests.get")
    def test_5xx_se_reintenta_y_recupera(self, get_mock, sleep_mock):
        respuesta_503 = Mock()
        respuesta_503.status_code = 503
        respuesta_503.headers = {}
        respuesta_503.raise_for_status.side_effect = requests.exceptions.HTTPError(
            "servicio no disponible", response=respuesta_503
        )
        get_mock.side_effect = [respuesta_503, self._respuesta_ok([{"name": "A"}])]

        resultado = _consultar(ESPEC)

        self.assertEqual(get_mock.call_count, 2)
        self.assertEqual([p["name"] for p in resultado["properties"]], ["A"])
        self.assertEqual(sleep_mock.call_args_list[0].args, (0.25,))

    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.time.sleep")
    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.settings.SERPAPI_BACKOFF_BASE", 0.25)
    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.settings.SERPAPI_MAX_REINTENTOS", 2)
    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.settings.SERPAPI_RATE_LIMIT_RPS", 0)
    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.requests.get")
    def test_timeout_se_reintenta_y_recupera(self, get_mock, sleep_mock):
        get_mock.side_effect = [
            requests.exceptions.Timeout("timeout"),
            self._respuesta_ok([{"name": "A"}]),
        ]

        resultado = _consultar(ESPEC)

        self.assertEqual(get_mock.call_count, 2)
        self.assertEqual([p["name"] for p in resultado["properties"]], ["A"])
        self.assertEqual(sleep_mock.call_args_list[0].args, (0.25,))

    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.time.sleep")
    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.settings.SERPAPI_MAX_REINTENTOS", 0)
    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.settings.SERPAPI_RATE_LIMIT_RPS", 0)
    @patch("src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.requests.get")
    def test_429_en_la_primera_pagina_lanza_error(self, get_mock, _sleep):
        get_mock.return_value = self._respuesta_429()

        with self.assertRaises(SerpApiError):
            _consultar(ESPEC)


