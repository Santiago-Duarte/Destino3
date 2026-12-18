"""Integración del flujo completo con PostgreSQL real.

Ejercita ``BuscarHospedajes`` con repositorios PostgreSQL reales y dobles solo
en los puertos externos (proveedor, evaluador y geocodificador).
"""

from __future__ import annotations

import uuid
from datetime import date, timedelta
from decimal import Decimal

from src.aplicacion.casos_uso.buscar_hospedajes import BuscarHospedajes
from src.dominio.entidades.analisis_hospedaje import AnalisisHospedaje
from src.dominio.entidades.criterios_busqueda import CriteriosBusqueda
from src.dominio.entidades.hospedaje import Hospedaje
from src.dominio.objetos_valor.moneda import Moneda
from src.dominio.objetos_valor.puntuacion import Puntuacion
from src.infraestructura.persistencia.postgres.repositorio_analisis import (
    RepositorioAnalisisPostgres,
)
from src.infraestructura.persistencia.postgres.repositorio_destinos import (
    RepositorioDestinosPostgres,
)
from src.infraestructura.persistencia.postgres.repositorio_hospedajes import (
    RepositorioHospedajesPostgres,
)


class _ProveedorFalso:
    def __init__(self, tokens: list[str]) -> None:
        self.tokens = tokens

    def buscar(
        self, criterios: CriteriosBusqueda, destino_id: int
    ) -> list[Hospedaje]:
        return [
            Hospedaje(
                nombre=f"Hotel Simulado {indice}",
                tipo="hotel",
                precio_noche=80,
                moneda=Moneda("USD"),
                precio_con_impuestos=True,
                precio_noches=2,
                calificacion=4.5,
                direccion="Calle 1",
                url_reserva="https://hotel.example",
                destino_id=destino_id,
                google_place_id=token,
                latitud=6.2442 + indice * 0.001,
                longitud=-75.5812,
            )
            for indice, token in enumerate(self.tokens, start=1)
        ]


class _GeocodificadorFalso:
    def geocodificar(self, ciudad: str, pais: str = ""):
        return (6.2442, -75.5812)

    def geocodificar_punto(self, punto: str, ciudad: str, pais: str = ""):
        return (6.2500, -75.5700)


class _EvaluadorFalso:
    def __init__(self) -> None:
        self.llamadas_analizar = 0

    def analizar(self, hospedajes: list[Hospedaje]) -> list[AnalisisHospedaje]:
        self.llamadas_analizar += 1
        return [
            AnalisisHospedaje(
                hospedaje_id=hospedaje.id,
                resumen_ejecutivo=f"Análisis de {hospedaje.nombre}",
                puntos_fuertes="Ubicación; desayuno",
                puntos_debiles="Habitaciones pequeñas",
            )
            for hospedaje in hospedajes
        ]

    def puntuar(
        self,
        hospedajes: list[Hospedaje],
        analisis: dict[int, AnalisisHospedaje],
        criterios: CriteriosBusqueda,
    ) -> list[Puntuacion]:
        return [
            Puntuacion(
                hospedaje_id=hospedaje.id,
                score_calidad=8,
                score_cumplimiento=10 if indice == 1 else 4,
                requisitos_cumplidos=(
                    ["presupuesto hasta 100 USD", "cerca del metro"]
                    if indice == 1
                    else ["presupuesto hasta 100 USD"]
                ),
                requisitos_faltantes=(
                    [] if indice == 1 else ["cerca del metro"]
                ),
            )
            for indice, hospedaje in enumerate(hospedajes, start=1)
        ]


def _crear_escenario(db):
    ciudad = f"Medellin_{uuid.uuid4().hex}"
    destino = db.crear_destino(
        ciudad=ciudad,
        pais="Colombia",
        latitud=6.2442,
        longitud=-75.5812,
    )
    tokens = [f"ChIJ-{uuid.uuid4().hex}-A", f"ChIJ-{uuid.uuid4().hex}-B"]
    criterios = CriteriosBusqueda(
        ciudad=ciudad,
        pais="Colombia",
        fecha_entrada=date.today() + timedelta(days=10),
        fecha_salida=date.today() + timedelta(days=12),
        adultos=2,
        presupuesto_monto=Decimal("100"),
        moneda=Moneda("USD"),
        preferencias="cerca del metro",
    )
    evaluador = _EvaluadorFalso()
    caso = BuscarHospedajes(
        proveedor_hoteles=_ProveedorFalso(tokens),
        repositorio_hospedajes=RepositorioHospedajesPostgres(),
        repositorio_destinos=RepositorioDestinosPostgres(),
        repositorio_analisis=RepositorioAnalisisPostgres(),
        analizador=evaluador,
        puntuador=evaluador,
        geocodificador=_GeocodificadorFalso(),
    )
    return destino, criterios, evaluador, caso


def test_persiste_hospedajes_y_analisis_y_devuelve_el_top_ordenado(db):
    destino, criterios, _evaluador, caso = _crear_escenario(db)

    resultado = caso.buscar(criterios)

    persistidos = db.hospedaje_repo.obtener_por_destino(destino.id)
    assert len(persistidos) == 2

    guardados = db.analisis_repo.obtener_por_hospedajes(
        [hospedaje.id for hospedaje in persistidos]
    )
    assert len(guardados) == 2

    assert len(resultado.candidatos) == 2
    assert resultado.candidatos[0].score_cumplimiento == 10
    assert resultado.candidatos[1].score_cumplimiento == 4
    assert resultado.candidatos[0].analisis is not None
    assert (
        resultado.candidatos[0].analisis.resumen_ejecutivo
        == f"Análisis de {resultado.candidatos[0].hospedaje.nombre}"
    )
    assert all(
        candidato.hospedaje.distancia_km is not None
        for candidato in resultado.candidatos
    )


def test_filtro_de_distancia_usa_las_coordenadas_del_destino(db):
    _destino, criterios, _evaluador, caso = _crear_escenario(db)
    criterios = criterios.copiar(max_distancia_km=0.15)

    resultado = caso.buscar(criterios)

    assert len(resultado.candidatos) == 1
    assert resultado.candidatos[0].hospedaje.distancia_km <= 0.15


def test_repetir_la_busqueda_no_duplica_hospedajes_ni_vuelve_a_analizar(db):
    destino, criterios, evaluador, caso = _crear_escenario(db)

    primera = caso.buscar(criterios)
    assert evaluador.llamadas_analizar == 1
    evaluador.llamadas_analizar = 0
    segunda = caso.buscar(criterios)

    assert sorted(
        candidato.hospedaje.id for candidato in segunda.candidatos
    ) == sorted(candidato.hospedaje.id for candidato in primera.candidatos)
    assert len(db.hospedaje_repo.obtener_por_destino(destino.id)) == 2
    assert evaluador.llamadas_analizar == 0
    assert segunda.candidatos[0].analisis is not None
