"""Tests de los servicios de dominio: distancias, filtros y ranking."""

from __future__ import annotations

from decimal import Decimal

from src.dominio.entidades.hospedaje import Hospedaje
from src.dominio.objetos_valor.moneda import Moneda
from src.dominio.servicios.calculo_distancias import (
    aplicar_distancias,
    distancia_haversine,
    estimar_tiempo_minutos,
)
from src.dominio.servicios.filtros_hospedaje import (
    preseleccionar_candidatos,
)
from src.dominio.servicios.politica_fechas import (
    PoliticaFechas,
    error_de_fechas,
    proximo_fin_de_semana,
)
from src.dominio.servicios.ranking import rankear_candidatos


class TestDistancias:
    def test_haversine_medellin_bogota(self) -> None:
        # Medellín (4.71, -75.07) -> Bogotá (4.71, -74.07): ~111 km por 1° lon
        d = distancia_haversine((4.71, -75.07), (4.71, -74.07))
        assert 100 < d < 120

    def test_haversine_mismo_punto_es_cero(self) -> None:
        assert distancia_haversine((4.5, -75.6), (4.5, -75.6)) == 0.0

    def test_estimar_tiempo_minutos_auto(self) -> None:
        assert estimar_tiempo_minutos(10.0, 30.0) == 20

    def test_estimar_tiempo_minutos_minimo_1(self) -> None:
        assert estimar_tiempo_minutos(0.1, 30.0) == 1

    def test_aplicar_distancias_completa_campos(self) -> None:
        h = Hospedaje(nombre="H", tipo="hotel", destino_id=1, latitud=4.5, longitud=-75.6)
        aplicar_distancias([h], (4.5, -75.6))
        assert h.distancia_km == 0.0
        assert h.tiempo_auto_min == 0

    def test_aplicar_distancias_sin_coordenadas_no_muta(self) -> None:
        h = Hospedaje(nombre="H", tipo="hotel", destino_id=1)
        aplicar_distancias([h], (4.5, -75.6))
        assert h.distancia_km is None


class TestPoliticaFechas:
    def test_proximo_fin_de_semana_desde_lunes(self) -> None:
        from datetime import date
        vie, dom = proximo_fin_de_semana(date(2025, 12, 15))  # lunes
        assert vie.weekday() == 4
        assert dom.weekday() == 6

    def test_error_de_fechas_none(self) -> None:
        from datetime import date
        polit = PoliticaFechas()
        assert error_de_fechas(None, None, date.today(), polit) is not None

    def test_error_de_fechas_pasada(self) -> None:
        from datetime import date
        polit = PoliticaFechas()
        assert error_de_fechas(date(2020, 1, 1), date(2020, 1, 3), date.today(), polit) is not None

    def test_error_de_fechas_valida(self) -> None:
        from datetime import date, timedelta
        polit = PoliticaFechas()
        entrada = date.today() + timedelta(days=10)
        salida = entrada + timedelta(days=3)
        assert error_de_fechas(entrada, salida, date.today(), polit) is None


class TestFiltros:
    def _h(self, precio_noche=None, distancia=None, estrellas=None, calificacion=None) -> Hospedaje:
        return Hospedaje(
            nombre="H", tipo="hotel", destino_id=1,
            precio_noche=precio_noche, distancia_km=distancia,
            estrellas=estrellas, calificacion=calificacion,
            moneda=Moneda("USD") if precio_noche else None,
        )

    def test_preseleccion_sin_presupuesto(self) -> None:
        h = self._h(precio_noche=Decimal("100"))
        criterios = type("C", (), {"max_distancia_km": None, "estrellas_minimas": None,
                                    "rating_minimo": None, "tipo_alojamiento": None,
                                    "desayuno_incluido": None})()
        candidatos, sin_precio, descartados = preseleccionar_candidatos(
            [h], criterios, presupuesto=None, noches=2,
        )
        assert len(candidatos) == 1
        assert descartados == 0

    def test_preseleccion_descarta_por_distancia(self) -> None:
        h = self._h(precio_noche=Decimal("100"), distancia=5.0)
        criterios = type("C", (), {"max_distancia_km": 1.0, "estrellas_minimas": None,
                                    "rating_minimo": None, "tipo_alojamiento": None,
                                    "desayuno_incluido": None})()
        candidatos, _, descartados = preseleccionar_candidatos(
            [h], criterios, presupuesto=None, noches=2,
        )
        assert candidatos == []
        assert descartados == 1


class TestRanking:
    def test_ranking_por_cumplimiento(self) -> None:

        class Candidato:
            def __init__(self, nombre, cumplimiento, calidad, precio):
                self.hospedaje = Hospedaje(
                    nombre=nombre, tipo="hotel", destino_id=1, precio_total=Decimal(precio)
                )
                self.score_cumplimiento = cumplimiento
                self.score_calidad = calidad

        candidatos = [
            Candidato("A", 6, 8, "70"),
            Candidato("B", 10, 8, "50"),
            Candidato("C", 8, 8, "60"),
        ]
        ordenados = rankear_candidatos(candidatos)
        assert [c.hospedaje.nombre for c in ordenados] == ["B", "C", "A"]
