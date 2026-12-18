"""Integración del adaptador PostgreSQL de análisis de IA."""

from __future__ import annotations

import uuid
from unittest.mock import patch

import psycopg2
import pytest

from src.dominio.entidades.analisis_hospedaje import AnalisisHospedaje


def _ciudad_unica() -> str:
    return f"Medellin_{uuid.uuid4().hex}"


def _analisis(
    hospedaje_id: int,
    resumen: str = "Excelente opción cerca al centro",
    fuertes: str = "Ubicación céntrica; desayuno incluido",
    debiles: str = "Ruido nocturno",
) -> AnalisisHospedaje:
    return AnalisisHospedaje(
        hospedaje_id=hospedaje_id,
        resumen_ejecutivo=resumen,
        puntos_fuertes=fuertes,
        puntos_debiles=debiles,
    )


def test_guardar_y_recuperar_analisis(db):
    destino = db.crear_destino(ciudad=_ciudad_unica())
    hospedaje_id = db.crear_hospedaje(destino.id)

    analisis_id = db.analisis_repo.guardar_lote([_analisis(hospedaje_id)])[0]

    assert analisis_id is not None
    recuperado = db.analisis_repo.obtener_por_hospedajes([hospedaje_id])[
        hospedaje_id
    ]
    assert recuperado.id == analisis_id
    assert recuperado.resumen_ejecutivo == "Excelente opción cerca al centro"
    assert recuperado.puntos_fuertes == "Ubicación céntrica; desayuno incluido"
    assert recuperado.puntos_debiles == "Ruido nocturno"
    assert recuperado.hospedaje_id == hospedaje_id


def test_la_tabla_no_tiene_columna_de_score(db):
    with db.conexion.cursor() as cursor:
        cursor.execute(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_name = 'analisis_ia';"
        )
        columnas = {fila[0] for fila in cursor.fetchall()}

    assert "resumen_ejecutivo" in columnas
    assert "puntos_fuertes" in columnas
    assert "puntos_debiles" in columnas
    assert "version" in columnas
    assert "actualizado_en" in columnas
    assert "score_calidad_precio" not in columnas


def test_duplicar_analisis_del_mismo_hospedaje_actualiza_la_fila(db):
    destino = db.crear_destino(ciudad=_ciudad_unica())
    hospedaje_id = db.crear_hospedaje(destino.id)

    primer_id = db.analisis_repo.guardar_lote(
        [_analisis(hospedaje_id, resumen="Primera versión")]
    )[0]
    segundo_id = db.analisis_repo.guardar_lote(
        [
            _analisis(
                hospedaje_id,
                resumen="Segunda versión",
                fuertes="Otros fuertes",
                debiles="Otros débiles",
            )
        ]
    )[0]

    assert primer_id == segundo_id
    recuperado = db.analisis_repo.obtener_por_hospedajes([hospedaje_id])[
        hospedaje_id
    ]
    assert recuperado.resumen_ejecutivo == "Segunda versión"
    assert recuperado.puntos_fuertes == "Otros fuertes"


def test_un_analisis_de_otra_version_se_ignora_y_se_regenera(db):
    destino = db.crear_destino(ciudad=_ciudad_unica())
    hospedaje_id = db.crear_hospedaje(destino.id)

    with patch(
        "src.infraestructura.persistencia.postgres.repositorio_analisis.settings.ANALISIS_VERSION",
        1,
    ):
        db.analisis_repo.guardar_lote(
            [_analisis(hospedaje_id, resumen="Análisis de la versión anterior")]
        )

    with patch(
        "src.infraestructura.persistencia.postgres.repositorio_analisis.settings.ANALISIS_VERSION",
        2,
    ):
        assert db.analisis_repo.obtener_por_hospedajes([hospedaje_id]) == {}
        db.analisis_repo.guardar_lote(
            [_analisis(hospedaje_id, resumen="Análisis regenerado")]
        )
        recuperado = db.analisis_repo.obtener_por_hospedajes([hospedaje_id])[
            hospedaje_id
        ]
        assert recuperado.resumen_ejecutivo == "Análisis regenerado"


def test_obtener_por_varios_hospedajes_devuelve_solo_los_que_existen(db):
    destino = db.crear_destino(ciudad=_ciudad_unica())
    con_analisis = db.crear_hospedaje(destino.id, nombre="Hotel A")
    sin_analisis = db.crear_hospedaje(destino.id, nombre="Hotel B")
    db.analisis_repo.guardar_lote(
        [_analisis(con_analisis, resumen="Análisis de A")]
    )

    recuperados = db.analisis_repo.obtener_por_hospedajes(
        [con_analisis, sin_analisis]
    )

    assert set(recuperados) == {con_analisis}
    assert recuperados[con_analisis].resumen_ejecutivo == "Análisis de A"


def test_obtener_por_hospedajes_lista_vacia_no_abre_transaccion(db):
    assert db.analisis_repo.obtener_por_hospedajes([]) == {}


def test_guardar_lote_devuelve_ids_enteros_asociados_a_su_hospedaje(db):
    destino = db.crear_destino(ciudad=_ciudad_unica())
    hospedaje_1 = db.crear_hospedaje(destino.id, nombre="Hotel A")
    hospedaje_2 = db.crear_hospedaje(destino.id, nombre="Hotel B")

    ids = db.analisis_repo.guardar_lote(
        [
            _analisis(hospedaje_1, resumen="Análisis 1"),
            _analisis(hospedaje_2, resumen="Análisis 2"),
        ]
    )

    assert len(ids) == 2
    assert all(isinstance(id_generado, int) for id_generado in ids)
    recuperados = db.analisis_repo.obtener_por_hospedajes(
        [hospedaje_1, hospedaje_2]
    )
    assert recuperados[hospedaje_1].id == ids[0]
    assert recuperados[hospedaje_2].id == ids[1]


@pytest.mark.parametrize("posicion_invalida", [1, 2])
def test_error_en_el_lote_queda_todo_o_nada(db, posicion_invalida):
    destino = db.crear_destino(ciudad=_ciudad_unica())
    hospedaje_1 = db.crear_hospedaje(destino.id, nombre="Hotel A")
    hospedaje_2 = db.crear_hospedaje(destino.id, nombre="Hotel B")
    lote = [
        _analisis(hospedaje_1, resumen="Análisis 1"),
        _analisis(hospedaje_2, resumen="Análisis 2"),
    ]
    lote.insert(posicion_invalida, _analisis(999999, resumen="Huérfano"))

    with db.conexion.cursor() as cursor:
        cursor.execute("SELECT COUNT(*) FROM analisis_ia;")
        antes = cursor.fetchone()[0]

    with pytest.raises(psycopg2.IntegrityError):
        db.analisis_repo.guardar_lote(lote)

    with db.conexion.cursor() as cursor:
        cursor.execute("SELECT COUNT(*) FROM analisis_ia;")
        assert cursor.fetchone()[0] == antes


def test_lote_vacio_no_inserta_nada(db):
    with db.conexion.cursor() as cursor:
        cursor.execute("SELECT COUNT(*) FROM analisis_ia;")
        antes = cursor.fetchone()[0]

    assert db.analisis_repo.guardar_lote([]) == []

    with db.conexion.cursor() as cursor:
        cursor.execute("SELECT COUNT(*) FROM analisis_ia;")
        assert cursor.fetchone()[0] == antes
