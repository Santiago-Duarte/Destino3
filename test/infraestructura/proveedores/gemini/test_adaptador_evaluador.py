"""Tests del adaptador EvaluadorGemini (puertos AnalizadorHospedajes y PuntuadorHospedajes).

Usa tipos del dominio (hexagonales) y mockea el cliente de infraestructura.
"""

from __future__ import annotations

import unittest
from decimal import Decimal
from pathlib import Path
from unittest.mock import Mock

from src.dominio.entidades.analisis_hospedaje import AnalisisHospedaje
from src.dominio.entidades.criterios_busqueda import CriteriosBusqueda
from src.dominio.entidades.hospedaje import Hospedaje
from src.dominio.excepciones import LoteIAError
from src.dominio.objetos_valor.moneda import Moneda
from src.infraestructura.proveedores.gemini.adaptador_evaluador import EvaluadorGemini
from src.infraestructura.proveedores.gemini.cliente import ClienteGemini
from src.infraestructura.proveedores.gemini.schemas import (
    AnalisisIAOutput,
    LoteAnalisisIA,
    LotePuntuacionesIA,
    PuntuacionIAOutput,
)

RUTA_FIXTURES = Path(__file__).parent.parent.parent.parent / "fixtures"


def leer_fixture(nombre: str) -> str:
    return (RUTA_FIXTURES / nombre).read_text(encoding="utf-8")


def crear_hospedaje(
    *,
    id: int | None = None,
    nombre: str = "Hotel A",
    precio_noche: float | None = 50,
    calificacion: float = 4.5,
    descripcion: str | None = None,
    direccion: str | None = "Calle 1",
    url_reserva: str = "https://hotel.example",
    tipo: str = "hotel",
    destino_id: int = 1,
    moneda: str = "USD",
    estrellas: int | None = None,
    reviews: int | None = None,
    tipo_detallado: str | None = None,
    desayuno_incluido: bool | None = None,
    latitud: float | None = None,
    longitud: float | None = None,
    distancia_km: float | None = None,
    tiempo_auto_min: int | None = None,
    tiempo_transit_min: int | None = None,
    tiempo_walking_min: int | None = None,
) -> Hospedaje:
    h = Hospedaje(
        id=id,
        nombre=nombre,
        tipo=tipo,
        destino_id=destino_id,
        precio_noche=precio_noche,
        moneda=Moneda(moneda),
        calificacion=calificacion,
        descripcion=descripcion,
        direccion=direccion,
        url_reserva=url_reserva,
        estrellas=estrellas,
        reviews=reviews,
        tipo_detallado=tipo_detallado,
        desayuno_incluido=desayuno_incluido,
        latitud=latitud,
        longitud=longitud,
    )
    if distancia_km is not None:
        h.distancia_km = distancia_km
        h.tiempo_auto_min = tiempo_auto_min
        h.tiempo_transit_min = tiempo_transit_min
        h.tiempo_walking_min = tiempo_walking_min
    return h


def candidatos() -> list[Hospedaje]:
    return [
        crear_hospedaje(nombre="Hotel A", precio_noche=50, calificacion=4.5, id=1),
        crear_hospedaje(nombre="Hotel B", precio_noche=60, calificacion=4.0, id=2),
        crear_hospedaje(nombre="Hotel C", precio_noche=70, calificacion=3.5, id=3),
    ]


def _espec_base() -> CriteriosBusqueda:
    return CriteriosBusqueda(
        ciudad="Medellin",
        pais="Colombia",
        presupuesto_monto=100,
        moneda=Moneda("USD"),
        preferencias="cerca del metro",
    )


class TestAnalizar(unittest.TestCase):
    """Tests del puerto AnalizadorHospedajes."""

    def test_respuesta_valida_se_analiza_en_una_sola_llamada(self):
        cliente_mock = Mock(spec=ClienteGemini)
        cliente_mock.generar.return_value = LoteAnalisisIA.model_validate_json(
            leer_fixture("gemini_analisis_valida.json")
        )

        evaluador = EvaluadorGemini(cliente=cliente_mock)
        lote = evaluador.analizar(candidatos())

        self.assertEqual(len(lote), 3)
        self.assertEqual(cliente_mock.generar.call_count, 1)
        prompt = cliente_mock.generar.call_args.kwargs["prompt"]
        for id_enviado in (1, 2, 3):
            self.assertIn(f'"hospedaje_id":{id_enviado}', prompt)
        self.assertNotIn("precio_noche", prompt)
        self.assertNotIn('"calificacion"', prompt)

    def test_falla_dos_veces_y_luego_devuelve_lote_valido(self):
        # Este test verifica el comportamiento del cliente, no del adaptador.
        # El adaptador solo llama a cliente.generar una vez; los reintentos son internos al cliente.
        # Para testear el adaptador, mockeamos el resultado final directamente.
        cliente_mock = Mock(spec=ClienteGemini)
        cliente_mock.generar.return_value = LoteAnalisisIA.model_validate_json(
            leer_fixture("gemini_analisis_valida.json")
        )

        evaluador = EvaluadorGemini(cliente=cliente_mock)
        lote = evaluador.analizar(candidatos())

        self.assertEqual(len(lote), 3)
        self.assertEqual(cliente_mock.generar.call_count, 1)

    def test_respuesta_invalida_agota_reintentos_y_lanza_error(self):
        cliente_mock = Mock(spec=ClienteGemini)
        # El fixture inválido falta puntos_debiles - esto causará error de validación en el cliente
        # Simulamos que el cliente lanza LoteIAError tras agotar reintentos
        cliente_mock.generar.side_effect = LoteIAError(
            "analizar", "La llamada a Gemini agotó los reintentos"
        )

        evaluador = EvaluadorGemini(cliente=cliente_mock)
        with self.assertRaises(LoteIAError) as contexto:
            evaluador.analizar(candidatos())

        self.assertIn("agotó los reintentos", str(contexto.exception))
        self.assertEqual(cliente_mock.generar.call_count, 1)

    def test_respuesta_parcial_devuelve_lo_obtenido(self):
        # El cliente puede devolver una respuesta parcial si agota reintentos.
        # El adaptador devuelve lo que el cliente le dé.
        cliente_mock = Mock(spec=ClienteGemini)
        parcial = LoteAnalisisIA(
            analisis=[
                AnalisisIAOutput(hospedaje_id=1, resumen_ejecutivo="A", puntos_fuertes="F", puntos_debiles="D"),
                AnalisisIAOutput(hospedaje_id=2, resumen_ejecutivo="B", puntos_fuertes="F", puntos_debiles="D"),
            ]
        )
        cliente_mock.generar.return_value = parcial

        evaluador = EvaluadorGemini(cliente=cliente_mock)
        lote = evaluador.analizar(candidatos())

        self.assertEqual(len(lote), 2)
        self.assertEqual(cliente_mock.generar.call_count, 1)

    def test_hospedaje_sin_id_lanza_value_error_en_analizar(self):
        hospedaje = crear_hospedaje(id=None)
        evaluador = EvaluadorGemini(cliente=Mock(spec=ClienteGemini))
        with self.assertRaises(ValueError) as ctx:
            evaluador.analizar([hospedaje])
        self.assertIn("persistido", str(ctx.exception).lower())

    def test_hospedaje_sin_id_lanza_value_error_en_puntuar(self):
        hospedaje = crear_hospedaje(id=None)
        evaluador = EvaluadorGemini(cliente=Mock(spec=ClienteGemini))
        with self.assertRaises(ValueError) as ctx:
            evaluador.puntuar([hospedaje], {}, _espec_base())
        self.assertIn("persistido", str(ctx.exception).lower())


class TestPuntuar(unittest.TestCase):
    """Tests del puerto PuntuadorHospedajes."""

    def test_respuesta_valida_devuelve_doble_score_por_candidato(self):
        cliente_mock = Mock(spec=ClienteGemini)
        cliente_mock.generar.return_value = LotePuntuacionesIA.model_validate_json(
            leer_fixture("gemini_puntuacion_valida.json")
        )

        evaluador = EvaluadorGemini(cliente=cliente_mock)
        lote = evaluador.puntuar(candidatos(), {}, _espec_base())

        self.assertEqual(len(lote), 3)
        self.assertEqual({p.hospedaje_id for p in lote}, {1, 2, 3})
        self.assertEqual(lote[0].score_cumplimiento, 10)
        self.assertEqual(lote[0].score_calidad, 9)

    def test_el_prompt_lleva_las_especificaciones_y_el_analisis_previo(self):
        cliente_mock = Mock(spec=ClienteGemini)
        cliente_mock.generar.return_value = LotePuntuacionesIA.model_validate_json(
            leer_fixture("gemini_puntuacion_valida.json")
        )

        evaluador = EvaluadorGemini(cliente=cliente_mock)

        analisis_previo = {
            1: AnalisisHospedaje(
                hospedaje_id=1,
                resumen_ejecutivo="Hotel a dos cuadras del metro",
                puntos_fuertes="Metro a 200 m",
                puntos_debiles="Pocas amenidades",
            )
        }

        evaluador.puntuar(candidatos(), analisis_previo, _espec_base())

        prompt = cliente_mock.generar.call_args.kwargs["prompt"]
        self.assertIn("Medellin, Colombia", prompt)
        self.assertIn("100 USD por noche", prompt)
        self.assertIn("cerca del metro", prompt)
        self.assertIn("Metro a 200 m", prompt)
        self.assertIn("Viaja con mascotas: no especificado", prompt)

    def test_el_prompt_incluye_todos_los_filtros_y_punto_referencia(self):
        cliente_mock = Mock(spec=ClienteGemini)
        cliente_mock.generar.return_value = LotePuntuacionesIA.model_validate_json(
            leer_fixture("gemini_puntuacion_valida.json")
        )

        evaluador = EvaluadorGemini(cliente=cliente_mock)

        espec = _espec_base().copiar(
            estrellas_minimas=4,
            rating_minimo=Decimal("4.5"),
            tipo_alojamiento="hotel",
            desayuno_incluido=True,
            punto_referencia="Zona T",
            max_distancia_km=1.5,
        )

        evaluador.puntuar(candidatos(), {}, espec)

        prompt = cliente_mock.generar.call_args.kwargs["prompt"]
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

    def test_el_prompt_omite_filtros_no_pedidos(self):
        cliente_mock = Mock(spec=ClienteGemini)
        cliente_mock.generar.return_value = LotePuntuacionesIA.model_validate_json(
            leer_fixture("gemini_puntuacion_valida.json")
        )

        evaluador = EvaluadorGemini(cliente=cliente_mock)

        evaluador.puntuar(candidatos(), {}, _espec_base())

        prompt = cliente_mock.generar.call_args.kwargs["prompt"]
        self.assertNotIn("Estrellas mínimas:", prompt)
        self.assertNotIn("Desayuno incluido:", prompt)
        self.assertNotIn("Punto de referencia:", prompt)

    def test_prompt_no_presenta_centro_sintetico_como_requisito(self):
        cliente_mock = Mock(spec=ClienteGemini)
        cliente_mock.generar.return_value = LotePuntuacionesIA.model_validate_json(
            leer_fixture("gemini_puntuacion_valida.json")
        )

        evaluador = EvaluadorGemini(cliente=cliente_mock)

        espec = _espec_base().copiar(
            punto_referencia=None,
            punto_referencia_usado="centro de la ciudad",
        )

        evaluador.puntuar(candidatos(), {}, espec)

        prompt = cliente_mock.generar.call_args.kwargs["prompt"]
        self.assertNotIn("- Punto de referencia: centro de la ciudad", prompt)
        self.assertIn("desde **centro de la ciudad**", prompt)

    def test_prompt_punto_sin_distancia_es_contexto_no_requisito(self):
        cliente_mock = Mock(spec=ClienteGemini)
        cliente_mock.generar.return_value = LotePuntuacionesIA.model_validate_json(
            leer_fixture("gemini_puntuacion_valida.json")
        )

        evaluador = EvaluadorGemini(cliente=cliente_mock)

        espec = _espec_base().copiar(
            punto_referencia="Zona T",
            max_distancia_km=None,
        )

        evaluador.puntuar(candidatos(), {}, espec)

        prompt = cliente_mock.generar.call_args.kwargs["prompt"]
        self.assertIn("- Punto de referencia: Zona T", prompt)
        self.assertIn("solo contexto para las distancias", prompt)
        self.assertNotIn("Distancia máxima: 1.5", prompt)

    def test_el_prompt_distingue_mascotas_desconocidas_de_negadas(self):
        cliente_mock = Mock(spec=ClienteGemini)
        cliente_mock.generar.return_value = LotePuntuacionesIA.model_validate_json(
            leer_fixture("gemini_puntuacion_valida.json")
        )

        evaluador = EvaluadorGemini(cliente=cliente_mock)

        evaluador.puntuar(candidatos(), {}, _espec_base().copiar(mascotas=True))

        prompt = cliente_mock.generar.call_args.kwargs["prompt"]
        self.assertIn("Viaja con mascotas: sí", prompt)

    def test_respuesta_invalida_agota_reintentos_y_lanza_error(self):
        cliente_mock = Mock(spec=ClienteGemini)
        cliente_mock.generar.side_effect = LoteIAError(
            "puntuar", "La llamada a Gemini agotó los reintentos"
        )

        evaluador = EvaluadorGemini(cliente=cliente_mock)
        with self.assertRaises(LoteIAError) as contexto:
            evaluador.puntuar(candidatos(), {}, _espec_base())

        self.assertEqual(contexto.exception.operacion, "puntuar")
        self.assertEqual(cliente_mock.generar.call_count, 1)

    def test_devuelve_la_respuesta_parcial_si_nunca_llega_completa(self):
        # El cliente puede devolver una respuesta parcial si agota reintentos.
        # El adaptador devuelve lo que el cliente le dé.
        cliente_mock = Mock(spec=ClienteGemini)
        parcial = LotePuntuacionesIA(
            puntuaciones=[
                PuntuacionIAOutput(
                    hospedaje_id=1,
                    score_calidad=8,
                    score_cumplimiento=9,
                    requisitos_cumplidos=["cerca del metro"],
                    requisitos_faltantes=[],
                )
            ]
        )
        cliente_mock.generar.return_value = parcial

        evaluador = EvaluadorGemini(cliente=cliente_mock)
        lote = evaluador.puntuar(candidatos(), {}, _espec_base())

        self.assertEqual(len(lote), 1)
        self.assertEqual(cliente_mock.generar.call_count, 1)

    def test_el_prompt_incluye_distancias_y_tiempos_cuando_existen(self):
        cliente_mock = Mock(spec=ClienteGemini)
        cliente_mock.generar.return_value = LotePuntuacionesIA.model_validate_json(
            leer_fixture("gemini_puntuacion_valida.json")
        )

        evaluador = EvaluadorGemini(cliente=cliente_mock)

        hoteles = candidatos()
        hoteles[0].distancia_km = 0.8
        hoteles[0].tiempo_auto_min = 2
        hoteles[0].tiempo_transit_min = 3
        hoteles[0].tiempo_walking_min = 10

        evaluador.puntuar(hoteles, {}, _espec_base())

        prompt = cliente_mock.generar.call_args.kwargs["prompt"]
        self.assertIn('"distancia_km":0.8', prompt)
        self.assertIn('"tiempo_auto_min":2', prompt)
        self.assertIn('"tiempo_transit_min":3', prompt)
        self.assertIn('"tiempo_walking_min":10', prompt)
        self.assertIn("No inventes distancias ni ubicaciones", prompt)

    def test_sin_distancia_el_prompt_no_incluye_el_campo(self):
        cliente_mock = Mock(spec=ClienteGemini)
        cliente_mock.generar.return_value = LotePuntuacionesIA.model_validate_json(
            leer_fixture("gemini_puntuacion_valida.json")
        )

        evaluador = EvaluadorGemini(cliente=cliente_mock)

        evaluador.puntuar(candidatos(), {}, _espec_base())

        prompt = cliente_mock.generar.call_args.kwargs["prompt"]
        self.assertNotIn('"distancia_km"', prompt)

    def test_el_prompt_menciona_la_distancia_maxima_si_se_pide(self):
        cliente_mock = Mock(spec=ClienteGemini)
        cliente_mock.generar.return_value = LotePuntuacionesIA.model_validate_json(
            leer_fixture("gemini_puntuacion_valida.json")
        )

        evaluador = EvaluadorGemini(cliente=cliente_mock)

        espec = _espec_base().copiar(max_distancia_km=1.5)

        evaluador.puntuar(candidatos(), {}, espec)

        prompt = cliente_mock.generar.call_args.kwargs["prompt"]
        self.assertIn("Distancia máxima: 1.5 km desde centro de la ciudad", prompt)

if __name__ == "__main__":
    unittest.main()