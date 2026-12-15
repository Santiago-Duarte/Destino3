import unittest

from src.models.tipos import BasePresupuesto
from src.services.filtros import (
    clasificar_por_precio,
    filtrar_duros_y_precio,
    ordenar_hospedajes,
    ordenar_sin_precio,
    preseleccionar_candidatos,
)
from test.builders import crear_hospedaje, espec_completa


def hotel(nombre, precio=100, **campos):
    campos.setdefault("calificacion", 4.0)
    return crear_hospedaje(nombre=nombre, precio_noche=precio, **campos)


class TestClasificarPorPrecio(unittest.TestCase):

    def test_lista_vacia(self):
        resultado = clasificar_por_precio([], espec_completa())

        self.assertEqual(resultado.cumplen, [])
        self.assertEqual(resultado.sin_precio, [])
        self.assertEqual(resultado.descartados, [])

    def test_sin_presupuesto_separa_sin_tarifa(self):
        resultado = clasificar_por_precio(
            [hotel("a", 100), hotel("b", None)], espec_completa()
        )

        self.assertEqual([h.nombre for h in resultado.cumplen], ["a"])
        self.assertEqual([h.nombre for h in resultado.sin_precio], ["b"])
        self.assertEqual(resultado.descartados, [])

    def test_presupuesto_por_noche_dentro_y_fuera(self):
        espec = espec_completa(presupuesto_monto=100, moneda="USD")

        resultado = clasificar_por_precio(
            [hotel("dentro", 100), hotel("fuera", 101), hotel("sin", None)],
            espec,
        )

        self.assertEqual([h.nombre for h in resultado.cumplen], ["dentro"])
        self.assertEqual([h.nombre for h in resultado.sin_precio], ["sin"])
        self.assertEqual([h.nombre for h, _ in resultado.descartados], ["fuera"])

    def test_presupuesto_total_compara_contra_el_total(self):
        espec = espec_completa(
            presupuesto_monto=210,
            moneda="USD",
            base_presupuesto=BasePresupuesto.TOTAL,
            fecha_entrada=None,
            fecha_salida=None,
        )

        resultado = clasificar_por_precio(
            [
                hotel("total-ok", 105, precio_total=210),
                hotel("total-caro", 105, precio_total=211),
                hotel("solo-noche", 105),
            ],
            espec,
        )

        self.assertEqual([h.nombre for h in resultado.cumplen], ["total-ok"])
        self.assertEqual([h.nombre for h in resultado.sin_precio], ["solo-noche"])

    def test_hotel_sin_tarifa_que_falla_distancia_se_descarta(self):
        espec = espec_completa(max_distancia_km=1.0)

        resultado = filtrar_duros_y_precio(
            [hotel("sin-precio-lejos", None, distancia_km=5.0)],
            espec,
        )

        self.assertEqual(resultado.sin_precio, [])
        self.assertEqual(len(resultado.descartados), 1)
        self.assertIn("distancia", resultado.descartados[0][1])

    def test_hotel_sin_coordenadas_se_descarta_si_hay_distancia_maxima(self):
        espec = espec_completa(max_distancia_km=1.0)

        resultado = filtrar_duros_y_precio([hotel("sin-coords", 100)], espec)

        self.assertEqual(resultado.cumplen, [])
        self.assertEqual(len(resultado.descartados), 1)

    def test_hotel_sin_tarifa_que_pasa_distancia_va_a_sin_precio(self):
        espec = espec_completa(max_distancia_km=1.0)

        resultado = filtrar_duros_y_precio(
            [hotel("sin-precio-cerca", None, distancia_km=0.5)],
            espec,
        )

        self.assertEqual([h.nombre for h in resultado.sin_precio], ["sin-precio-cerca"])

    def test_no_muta_la_lista_original(self):
        hospedajes = [hotel("b", 200), hotel("a", 100)]
        copia = list(hospedajes)

        clasificar_por_precio(
            hospedajes, espec_completa(presupuesto_monto=100, moneda="USD")
        )

        self.assertEqual(hospedajes, copia)


class TestOrden(unittest.TestCase):

    def test_orden_por_rating_y_reviews(self):
        hospedajes = [
            hotel("bajo", 100, calificacion=4.0, reviews=500),
            hotel("alto-pocas", 100, calificacion=4.8, reviews=10),
            hotel("alto-muchas", 100, calificacion=4.8, reviews=900),
        ]

        self.assertEqual(
            [h.nombre for h in ordenar_hospedajes(hospedajes)],
            ["alto-muchas", "alto-pocas", "bajo"],
        )

    def test_orden_por_estrellas_cuando_empatan_rating_y_reviews(self):
        hospedajes = [
            hotel("tres", 100, calificacion=4.5, reviews=100, estrellas=3),
            hotel("cinco", 100, calificacion=4.5, reviews=100, estrellas=5),
        ]

        self.assertEqual(
            [h.nombre for h in ordenar_hospedajes(hospedajes)],
            ["cinco", "tres"],
        )

    def test_orden_por_precio_total_ascendente(self):
        hospedajes = [
            hotel("caro", 120, precio_total=240),
            hotel("barato", 120, precio_total=180),
        ]

        self.assertEqual(
            [h.nombre for h in ordenar_hospedajes(hospedajes)],
            ["barato", "caro"],
        )

    def test_orden_por_distancia_y_nombre(self):
        hospedajes = [
            hotel("b", 100, distancia_km=2.0),
            hotel("a", 100, distancia_km=1.0),
            hotel("c", 100, distancia_km=1.0),
        ]

        self.assertEqual(
            [h.nombre for h in ordenar_hospedajes(hospedajes)],
            ["a", "c", "b"],
        )

    def test_orden_no_falla_con_datos_ausentes(self):
        hospedajes = [
            hotel("sin-todo", None, calificacion=None, estrellas=None, reviews=None),
            hotel("con-datos", 100, calificacion=4.5, estrellas=4, reviews=10),
        ]

        ordenados = ordenar_hospedajes(hospedajes)

        self.assertEqual([h.nombre for h in ordenados], ["con-datos", "sin-todo"])

    def test_sin_precio_se_ordena_por_rating_y_reviews(self):
        hospedajes = [
            hotel("b", None, calificacion=4.0, reviews=10),
            hotel("a", None, calificacion=4.0, reviews=99),
            hotel("c", None, calificacion=4.6, reviews=1),
        ]

        self.assertEqual(
            [h.nombre for h in ordenar_sin_precio(hospedajes)],
            ["c", "a", "b"],
        )


class TestPreseleccion(unittest.TestCase):

    def test_devuelve_candidatos_sin_precio_y_descartados(self):
        espec = espec_completa(presupuesto_monto=100, moneda="USD")

        candidatos, sin_precio, descartados = preseleccionar_candidatos(
            [hotel("ok", 90), hotel("sin", None), hotel("caro", 150)],
            espec,
        )

        self.assertEqual([h.nombre for h in candidatos], ["ok"])
        self.assertEqual([h.nombre for h in sin_precio], ["sin"])
        self.assertEqual(descartados, 1)

    def test_corta_a_max_candidatos_ia(self):
        hospedajes = [
            hotel(f"h{i}", 10, calificacion=float(i)) for i in range(15)
        ]

        candidatos, _, _ = preseleccionar_candidatos(
            hospedajes, espec_completa(presupuesto_monto=100, moneda="USD")
        )

        self.assertEqual(len(candidatos), 10)
        self.assertEqual(candidatos[0].nombre, "h14")

    def test_todo_sin_precio_no_hay_candidatos(self):
        espec = espec_completa(presupuesto_monto=100, moneda="USD")

        candidatos, sin_precio, _ = preseleccionar_candidatos(
            [hotel("a", None), hotel("b", None)], espec
        )

        self.assertEqual(candidatos, [])
        self.assertEqual(len(sin_precio), 2)
