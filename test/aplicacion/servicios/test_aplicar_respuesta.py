"""Tests del servicio aplicar_respuesta."""

from __future__ import annotations

import unittest
from datetime import date
from decimal import Decimal

from src.aplicacion.dto.respuesta_conversacion import RespuestaConversacionDTO
from src.aplicacion.dto.turno_conversacion import AccionConversacionDTO
from src.aplicacion.servicios.aplicar_respuesta import aplicar_respuesta
from src.dominio.entidades.criterios_busqueda import CriteriosBusqueda
from src.dominio.objetos_valor.moneda import Moneda
from src.dominio.objetos_valor.tipos import BasePresupuesto, TipoAlojamiento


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
        "presupuesto_sugerido": Decimal("80"),
        "moneda": Moneda("USD"),
        "moneda_explicita": True,
        "base_presupuesto": BasePresupuesto.NOCHE,
        "preferencias": "cerca del metro",
        "avisos": [],
    }
    datos.update(cambios)
    return CriteriosBusqueda(**datos)


def decision(accion: str = "cambiar", **campos) -> RespuestaConversacionDTO:
    return RespuestaConversacionDTO(
        accion=AccionConversacionDTO(accion), **campos
    )


class TestAplicarRespuesta(unittest.TestCase):

    def test_confirmar_sin_cambios_no_modifica_nada(self):
        actual = criterios()
        self.assertEqual(aplicar_respuesta(actual, decision("confirmar")), actual)

    def test_limpiar_el_presupuesto_borra_monto_y_sugerencia(self):
        resultado = aplicar_respuesta(
            criterios(),
            decision(campos_a_limpiar=["presupuesto_monto"]),
        )

        self.assertIsNone(resultado.presupuesto_monto)
        self.assertIsNone(resultado.presupuesto_sugerido)

    def test_limpiar_sugerencia_solo_borra_la_sugerencia(self):
        resultado = aplicar_respuesta(
            criterios(),
            decision(campos_a_limpiar=["presupuesto_sugerido"]),
        )
        self.assertEqual(resultado.presupuesto_monto, Decimal("100"))
        self.assertIsNone(resultado.presupuesto_sugerido)

    def test_limpiar_mascotas_y_preferencias(self):
        resultado = aplicar_respuesta(
            criterios(mascotas=True),
            decision(campos_a_limpiar=["mascotas", "preferencias"]),
        )

        self.assertIsNone(resultado.mascotas)
        self.assertEqual(resultado.preferencias, "")

    def test_limpiar_fechas_y_pais(self):
        resultado = aplicar_respuesta(
            criterios(),
            decision(campos_a_limpiar=["fecha_entrada", "fecha_salida", "pais"]),
        )
        self.assertIsNone(resultado.fecha_entrada)
        self.assertIsNone(resultado.fecha_salida)
        self.assertEqual(resultado.pais, "")

    def test_limpiar_todos_los_campos_limpiables(self):
        from src.dominio.constantes import CAMPOS_LIMPIABLES

        resultado = aplicar_respuesta(
            criterios(mascotas=True),
            decision(campos_a_limpiar=sorted(CAMPOS_LIMPIABLES)),
        )

        self.assertEqual(resultado.pais, "")
        self.assertIsNone(resultado.fecha_entrada)
        self.assertIsNone(resultado.fecha_salida)
        self.assertIsNone(resultado.adultos)
        self.assertIsNone(resultado.ninos)
        self.assertIsNone(resultado.mascotas)
        self.assertIsNone(resultado.presupuesto_monto)
        self.assertIsNone(resultado.presupuesto_sugerido)
        self.assertEqual(resultado.preferencias, "")
        self.assertIsNone(resultado.max_distancia_km)
        self.assertIsNone(resultado.punto_referencia)
        self.assertIsNone(resultado.estrellas_minimas)
        self.assertIsNone(resultado.desayuno_incluido)
        self.assertIsNone(resultado.tipo_alojamiento)
        self.assertIsNone(resultado.rating_minimo)

    def test_no_se_puede_limpiar_la_ciudad_ni_la_moneda(self):
        resultado = aplicar_respuesta(
            criterios(),
            decision(campos_a_limpiar=["ciudad", "moneda", "inventado"]),
        )
        self.assertEqual(resultado.ciudad, "Medellin")
        self.assertEqual(resultado.moneda, Moneda("USD"))

    def test_un_valor_nuevo_gana_sobre_la_limpieza(self):
        resultado = aplicar_respuesta(
            criterios(mascotas=False),
            decision(mascotas=True, campos_a_limpiar=["mascotas"]),
        )
        self.assertTrue(resultado.mascotas)

    def test_una_respuesta_parcial_no_borra_lo_ya_conocido(self):
        actual = criterios()
        resultado = aplicar_respuesta(actual, decision(ciudad="Cartagena"))

        self.assertEqual(resultado.ciudad, "Cartagena")
        self.assertEqual(resultado.pais, "Colombia")
        self.assertEqual(resultado.fecha_entrada, date(2026, 12, 4))
        self.assertEqual(resultado.adultos, 2)
        self.assertEqual(resultado.presupuesto_monto, Decimal("100"))

    def test_actualiza_todos_los_campos_validos(self):
        resultado = aplicar_respuesta(
            criterios(presupuesto_sugerido=None),
            decision(
                ciudad="  Cartagena  ",
                pais=" Colombia ",
                fecha_entrada="2027-01-08",
                fecha_salida="2027-01-10",
                adultos=4,
                ninos=2,
                mascotas=True,
                presupuesto_monto=200,
                moneda="eur",
                base_presupuesto="total",
                preferencias="  frente al mar  ",
                max_distancia_km=2.5,
                punto_referencia="  Bocagrande  ",
                estrellas_minimas=4,
                desayuno_incluido=True,
                tipo_alojamiento="Resort",
                rating_minimo=4.5,
            ),
        )

        self.assertEqual(resultado.ciudad, "Cartagena")
        self.assertEqual(resultado.pais, "Colombia")
        self.assertEqual(resultado.fecha_entrada, date(2027, 1, 8))
        self.assertEqual(resultado.fecha_salida, date(2027, 1, 10))
        self.assertEqual(resultado.adultos, 4)
        self.assertEqual(resultado.ninos, 2)
        self.assertTrue(resultado.mascotas)
        self.assertEqual(resultado.presupuesto_monto, Decimal("200"))
        self.assertEqual(resultado.moneda, Moneda("EUR"))
        self.assertTrue(resultado.moneda_explicita)
        self.assertEqual(resultado.base_presupuesto, BasePresupuesto.TOTAL)
        self.assertEqual(resultado.preferencias, "frente al mar")
        self.assertEqual(resultado.max_distancia_km, 2.5)
        self.assertEqual(resultado.punto_referencia, "Bocagrande")
        self.assertEqual(resultado.estrellas_minimas, 4)
        self.assertIs(resultado.desayuno_incluido, True)
        self.assertEqual(resultado.tipo_alojamiento, TipoAlojamiento.RESORT)
        self.assertEqual(resultado.rating_minimo, Decimal("4.5"))

    def test_monto_nuevo_sin_sugerido_limpia_la_sugerencia_anterior(self):
        resultado = aplicar_respuesta(
            criterios(presupuesto_sugerido=Decimal("80")),
            decision(presupuesto_monto=120, base_presupuesto="noche"),
        )

        self.assertEqual(resultado.presupuesto_monto, Decimal("120"))
        self.assertIsNone(resultado.presupuesto_sugerido)

    def test_monto_y_sugerido_explicitos_se_conservan(self):
        resultado = aplicar_respuesta(
            criterios(),
            decision(presupuesto_monto=120, presupuesto_sugerido=95),
        )
        self.assertEqual(resultado.presupuesto_monto, Decimal("120"))
        self.assertEqual(resultado.presupuesto_sugerido, Decimal("95"))

    def test_valores_invalidos_se_ignoran(self):
        actual = criterios(avisos=[])
        resultado = aplicar_respuesta(
            actual,
            decision(
                fecha_entrada="04/12/2026",
                fecha_salida="mañana",
                adultos=0,
                ninos=99,
                presupuesto_monto=-5,
                presupuesto_sugerido=0,
                max_distancia_km=0,
                estrellas_minimas=9,
                rating_minimo=7,
                moneda="dinero",
            ),
        )

        self.assertEqual(resultado.fecha_entrada, actual.fecha_entrada)
        self.assertEqual(resultado.fecha_salida, actual.fecha_salida)
        self.assertEqual(resultado.adultos, actual.adultos)
        self.assertEqual(resultado.ninos, actual.ninos)
        self.assertEqual(resultado.presupuesto_monto, actual.presupuesto_monto)
        self.assertEqual(resultado.presupuesto_sugerido, actual.presupuesto_sugerido)
        self.assertIsNone(resultado.max_distancia_km)
        self.assertIsNone(resultado.estrellas_minimas)
        self.assertIsNone(resultado.rating_minimo)
        self.assertEqual(resultado.moneda, actual.moneda)

    def test_textos_vacios_o_blancos_no_sobrescriben(self):
        actual = criterios(preferencias="cerca del metro", punto_referencia="Zona T")
        resultado = aplicar_respuesta(
            actual,
            decision(
                ciudad="   ",
                pais="  ",
                preferencias="   ",
                punto_referencia="  ",
                tipo_alojamiento="  ",
            ),
        )

        self.assertEqual(resultado.ciudad, "Medellin")
        self.assertEqual(resultado.pais, "Colombia")
        self.assertEqual(resultado.preferencias, "cerca del metro")
        self.assertEqual(resultado.punto_referencia, "Zona T")
        self.assertIsNone(resultado.tipo_alojamiento)

    def test_base_presupuesto_solo_acepta_noche_o_total(self):
        actual = criterios(base_presupuesto=BasePresupuesto.TOTAL)
        for valor in ("no_especificado", "mes", "  TOTAL "):
            with self.subTest(valor=valor):
                resultado = aplicar_respuesta(
                    actual, decision(base_presupuesto=valor)
                )
                esperado = (
                    BasePresupuesto.TOTAL
                    if valor.strip().lower() == "total"
                    else BasePresupuesto.TOTAL
                )
                self.assertEqual(resultado.base_presupuesto, esperado)

        resultado = aplicar_respuesta(
            actual, decision(base_presupuesto="noche")
        )
        self.assertEqual(resultado.base_presupuesto, BasePresupuesto.NOCHE)

    def test_desayuno_false_no_es_un_filtro_duro(self):
        resultado = aplicar_respuesta(
            criterios(desayuno_incluido=None),
            decision(desayuno_incluido=False),
        )
        self.assertIsNone(resultado.desayuno_incluido)

    def test_avisos_se_agregan_sin_duplicar(self):
        actual = criterios(avisos=["Moneda no reconocida: dinero."])
        resultado = aplicar_respuesta(
            actual,
            decision(
                moneda="dinero",
                tipo_alojamiento="airbnb",
                estrellas_minimas=9,
            ),
        )

        self.assertEqual(
            resultado.avisos,
            [
                "Moneda no reconocida: dinero.",
                "Categoría de estrellas fuera de rango; se ignora.",
                "Airbnb no soportado; se buscan hoteles.",
            ],
        )

    def test_tipo_no_reconocido_avisa(self):
        resultado = aplicar_respuesta(
            criterios(), decision(tipo_alojamiento="castillo")
        )
        self.assertIsNone(resultado.tipo_alojamiento)
        self.assertTrue(
            any("Tipo de alojamiento no reconocido" in a for a in resultado.avisos)
        )

    def test_ocupacion_fuera_de_rango_genera_aviso(self):
        actual = criterios()
        resultado = aplicar_respuesta(actual, decision(adultos=25, ninos=25))
        self.assertEqual(resultado.adultos, actual.adultos)
        self.assertEqual(resultado.ninos, actual.ninos)
        self.assertEqual(len(resultado.avisos), 2)


if __name__ == "__main__":
    unittest.main()
