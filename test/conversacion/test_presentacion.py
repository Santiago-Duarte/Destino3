"""Tests para la capa de presentación de la conversación."""

import unittest
from datetime import date
from decimal import Decimal

from src.aplicacion.dto.turno_conversacion import CampoPendiente
from src.aplicacion.presentacion.conversacion import (
    formatear_distancia,
    formatear_fechas,
    formatear_ocupacion,
    mensaje_pendiente,
    mensaje_presupuesto_sugerido,
    mensaje_reintento,
    resumen,
)
from src.dominio.entidades.criterios_busqueda import CriteriosBusqueda
from src.dominio.entidades.hospedaje import Hospedaje
from src.dominio.objetos_valor.moneda import Moneda
from src.dominio.objetos_valor.tipos import BasePresupuesto


def criterios(**cambios) -> CriteriosBusqueda:
    datos = {
        "ciudad": "Medellin",
        "pais": "Colombia",
        "fecha_entrada": date(2026, 12, 4),
        "fecha_salida": date(2026, 12, 6),
        "adultos": 2,
        "ninos": 0,
        "mascotas": False,
        "presupuesto_monto": Decimal("100"),
        "moneda": Moneda("USD"),
        "moneda_explicita": True,
        "base_presupuesto": BasePresupuesto.NOCHE,
        "preferencias": "cerca del metro",
        "max_distancia_km": None,
        "punto_referencia": None,
        "estrellas_minimas": None,
        "desayuno_incluido": None,
        "tipo_alojamiento": None,
        "rating_minimo": None,
        "avisos": [],
        "punto_referencia_usado": None,
    }
    datos.update(cambios)
    if isinstance(datos["moneda"], str):
        datos["moneda"] = Moneda(datos["moneda"])
    if isinstance(datos["base_presupuesto"], str):
        datos["base_presupuesto"] = BasePresupuesto(datos["base_presupuesto"])
    return CriteriosBusqueda(**datos)


class TestResumen(unittest.TestCase):

    def test_incluye_destino_fechas_ocupacion_y_presupuesto(self):
        texto = resumen(criterios())

        self.assertIn("Medellin, Colombia", texto)
        self.assertIn("vie 04/12 → dom 06/12 (2 noches)", texto)
        self.assertIn("2 adultos, 0 niños, sin mascotas", texto)
        self.assertIn("hasta US$100,00 por noche", texto)
        self.assertIn("Preferencias: cerca del metro", texto)

    def test_destino_sin_pais_no_muestra_coma_colgante(self):
        texto = resumen(criterios(pais=""))

        self.assertIn("Destino: Medellin\n", texto)
        self.assertNotIn("Medellin,", texto)

    def test_ocupacion_en_singular(self):
        texto = resumen(criterios(adultos=1, ninos=1))

        self.assertIn("1 adulto, 1 niño, sin mascotas", texto)

    def test_sin_presupuesto_ni_preferencias(self):
        texto = resumen(criterios(
            presupuesto_monto=None,
            preferencias="",
            mascotas=True,
        ))

        self.assertIn("sin límite", texto)
        self.assertIn("con mascotas", texto)
        self.assertNotIn("Preferencias:", texto)

    def test_fechas_sin_definir(self):
        texto = resumen(criterios(fecha_entrada=None, fecha_salida=None))

        self.assertIn("fechas sin definir", texto)

    def test_mascotas_desconocidas_no_se_afirman_como_negadas(self):
        texto = resumen(criterios(mascotas=None))

        self.assertIn("mascotas no especificadas", texto)
        self.assertNotIn("sin mascotas", texto)
        self.assertIn(
            "mascotas no especificadas",
            formatear_ocupacion(criterios(mascotas=None)),
        )

    def test_incluye_la_distancia_maxima_cuando_se_pide(self):
        texto = resumen(criterios(max_distancia_km=1.5))

        self.assertIn("Distancia máxima desde", texto)
        self.assertIn("1.5 km", texto)

    def test_sin_distancia_maxima_no_la_menciona(self):
        self.assertNotIn("Distancia máxima", resumen(criterios()))

    def test_presupuesto_total_se_muestra_por_estancia(self):
        texto = resumen(criterios(
            presupuesto_monto=200,
            base_presupuesto="total",
        ))

        self.assertIn("hasta US$200,00 por toda la estancia (2 noches)", texto)

    def test_punto_referencia_se_muestra_sin_distancia_maxima(self):
        texto = resumen(criterios(punto_referencia="Zona T"))

        self.assertIn("Punto de referencia: Zona T", texto)
        self.assertNotIn("centro de la ciudad", texto)

    def test_distancia_maxima_usa_punto_referencia_pedido(self):
        texto = resumen(criterios(
            punto_referencia="Ciudad Amurallada",
            max_distancia_km=2.0,
        ))

        self.assertIn("Distancia máxima desde Ciudad Amurallada: 2 km", texto)
        self.assertNotIn("centro de la ciudad", texto)

    def test_centro_sintetico_no_se_muestra_como_punto_pedido(self):
        texto = resumen(criterios(
            punto_referencia=None,
            punto_referencia_usado="centro de la ciudad",
        ))

        self.assertNotIn("Punto de referencia", texto)
        self.assertNotIn("centro de la ciudad", texto)

    def test_centro_pedido_explicitamente_si_se_muestra(self):
        texto = resumen(criterios(
            punto_referencia="centro de la ciudad",
            punto_referencia_usado="centro de la ciudad",
        ))

        self.assertIn("Punto de referencia: centro de la ciudad", texto)

    def test_punto_referencia_usado_limpio_prevalece(self):
        texto = resumen(criterios(
            punto_referencia="Zona T",
            punto_referencia_usado="Zona T",
            max_distancia_km=None,
        ))

        self.assertIn("Punto de referencia: Zona T", texto)
        self.assertNotIn("guardado", texto)

    def test_incluye_filtros_duros_y_avisos(self):
        texto = resumen(criterios(
            estrellas_minimas=4,
            desayuno_incluido=True,
            avisos=["Moneda no reconocida: dinero."],
        ))

        self.assertIn("Filtros: 4+ estrellas, desayuno incluido", texto)
        self.assertIn("Aviso: Moneda no reconocida", texto)


class TestFormatearFechas(unittest.TestCase):

    def test_resume_fechas_y_noches(self):
        self.assertEqual(
            formatear_fechas(criterios()),
            "vie 04/12 → dom 06/12 (2 noches)",
        )

    def test_sin_fechas(self):
        self.assertEqual(
            formatear_fechas(criterios(fecha_entrada=None, fecha_salida=None)),
            "fechas sin definir",
        )

    def test_tambien_funciona_con_textos_iso(self):
        class _FechasISO:
            fecha_entrada = "2026-12-04"
            fecha_salida = "2026-12-06"

        self.assertEqual(
            formatear_fechas(_FechasISO()),
            "vie 04/12 → dom 06/12 (2 noches)",
        )


class TestFormatearDistancia(unittest.TestCase):

    @staticmethod
    def _hospedaje(**campos) -> Hospedaje:
        hospedaje = Hospedaje(
            nombre="Hotel",
            tipo="hotel",
            precio_noche=100,
            calificacion=4.5,
            direccion="Calle 1",
            url_reserva="https://hotel.example",
            destino_id=1,
        )
        for campo, valor in campos.items():
            setattr(hospedaje, campo, valor)
        return hospedaje

    def test_sin_distancia_devuelve_none(self):
        self.assertIsNone(formatear_distancia(self._hospedaje()))

    def test_incluye_distancia_y_todos_los_tiempos(self):
        hospedaje = self._hospedaje(
            distancia_km=1.25,
            tiempo_auto_min=3,
            tiempo_transit_min=4,
            tiempo_walking_min=15,
        )

        texto = formatear_distancia(hospedaje, "centro")

        self.assertEqual(
            texto,
            "1.25 km de centro | auto 3 min | bus 4 min | a pie 15 min",
        )

    def test_omite_los_tiempos_no_disponibles(self):
        hospedaje = self._hospedaje(distancia_km=0.5, tiempo_auto_min=1)

        self.assertEqual(
            formatear_distancia(hospedaje, "centro"),
            "0.50 km de centro | auto 1 min",
        )


class TestMensajes(unittest.TestCase):

    def test_presupuesto_sugerido_pregunta_abierta(self):
        texto = mensaje_presupuesto_sugerido(criterios(
            presupuesto_monto=None,
            presupuesto_sugerido=80,
        ))

        self.assertIn("máximo razonable", texto)
        self.assertIn("US$80,00", texto)
        self.assertIn("sin límite", texto)
        self.assertNotIn("[S/n]", texto)

    def test_reintento_del_resumen_no_ofrece_opciones_cerradas(self):
        texto = mensaje_reintento(CampoPendiente.RESUMEN, criterios())

        self.assertIn("Dímelo con tus palabras", texto)
        self.assertNotIn("[S/n]", texto)

    def test_reintento_de_fechas_incluye_el_error(self):
        texto = mensaje_reintento(
            CampoPendiente.FECHAS,
            criterios(),
            "La salida debe ser posterior a la entrada.",
        )

        self.assertIn("La salida debe ser posterior", texto)
        self.assertIn("¿Qué fechas prefieres?", texto)

    def test_mensaje_pendiente_de_destino(self):
        self.assertIn("destino", mensaje_pendiente(
            CampoPendiente.DESTINO, criterios(ciudad="")
        ).lower())


if __name__ == "__main__":
    unittest.main()
