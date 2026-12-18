"""Integración del adaptador PostgreSQL de destinos."""

from __future__ import annotations

import uuid
from unittest.mock import MagicMock

import pytest

from src.dominio.entidades.destino import Destino
from src.dominio.objetos_valor.coordenadas import Coordenadas
from src.infraestructura.persistencia.postgres.repositorio_destinos import (
    RepositorioDestinosPostgres,
)


def _ciudad_unica(nombre: str = "Medellin") -> str:
    return f"{nombre}_{uuid.uuid4().hex}"


def test_guardar_y_obtener_destino(db):
    ciudad, pais = _ciudad_unica(), "Colombia"
    guardado = db.crear_destino(ciudad=ciudad, pais=pais)

    assert guardado.id is not None
    leido = db.destino_repo.obtener_por_ciudad_pais(ciudad, pais)
    assert leido is not None
    assert leido.id == guardado.id
    assert leido.ciudad == ciudad
    assert leido.pais == pais
    assert leido.centro is None


def test_guardar_y_obtener_centro_y_referencia(db):
    ciudad = _ciudad_unica()
    guardado = db.crear_destino(
        ciudad=ciudad,
        latitud=6.2442,
        longitud=-75.5812,
        referencia=Coordenadas(6.25, -75.57),
        punto_referencia_usado="  Zona T  ",
    )

    leido = db.destino_repo.obtener_por_ciudad_pais(ciudad, "Colombia")
    assert leido is not None
    assert leido.id == guardado.id
    assert leido.centro == Coordenadas(6.2442, -75.5812)
    assert leido.referencia == Coordenadas(6.25, -75.57)
    assert leido.punto_referencia_usado == "Zona T"


def test_obtener_por_ciudad_pais_es_case_insensitive_y_trim(db):
    ciudad = _ciudad_unica("Ciudad de México")
    db.crear_destino(ciudad=ciudad, pais="México")

    leido = db.destino_repo.obtener_por_ciudad_pais(
        f"  {ciudad.lower()}  ", "  méxico  "
    )
    assert leido is not None
    assert leido.ciudad == ciudad
    assert leido.pais == "México"


def test_obtener_por_ciudad_pais_inexistente_o_vacia_devuelve_none(db):
    assert db.destino_repo.obtener_por_ciudad_pais("NoExiste", "Nada") is None
    assert db.destino_repo.obtener_por_ciudad_pais("", "Colombia") is None
    assert db.destino_repo.obtener_por_ciudad_pais("   ", "Colombia") is None


def test_pais_vacio_es_opcional(db):
    ciudad = _ciudad_unica()
    guardado = db.crear_destino(ciudad=ciudad, pais="")

    leido = db.destino_repo.obtener_por_ciudad_pais(ciudad, "")
    assert leido is not None
    assert leido.id == guardado.id
    assert leido.pais == ""


def test_actualizar_coordenadas(db):
    destino = db.crear_destino(ciudad=_ciudad_unica())

    db.destino_repo.actualizar_coordenadas(destino.id, 6.2442, -75.5812)

    leido = db.destino_repo.obtener_por_ciudad_pais(destino.ciudad, destino.pais)
    assert leido is not None
    assert leido.centro == Coordenadas(6.2442, -75.5812)


def test_actualizar_coordenadas_referencia(db):
    destino = db.crear_destino(ciudad=_ciudad_unica())

    db.destino_repo.actualizar_coordenadas_referencia(
        destino.id, 6.25, -75.57, "Zona T"
    )

    leido = db.destino_repo.obtener_por_ciudad_pais(destino.ciudad, destino.pais)
    assert leido is not None
    assert leido.referencia == Coordenadas(6.25, -75.57)
    assert leido.punto_referencia_usado == "Zona T"


def test_obtener_o_crear_crea_y_devuelve_destino_con_id(db):
    ciudad = _ciudad_unica("medellin")
    nuevo = Destino(
        ciudad=f"  {ciudad}  ",
        pais="  Colombia  ",
        centro=Coordenadas(6.2442, -75.5812),
        referencia=Coordenadas(6.25, -75.57),
        punto_referencia_usado="Metro",
    )

    resultado = db.destino_repo.obtener_o_crear(nuevo)

    assert isinstance(resultado, Destino)
    assert isinstance(resultado.id, int)
    leido = db.destino_repo.obtener_por_ciudad_pais(ciudad, "Colombia")
    assert leido is not None
    assert leido.id == resultado.id
    assert leido.ciudad == ciudad
    assert leido.pais == "Colombia"
    assert leido.centro == Coordenadas(6.2442, -75.5812)
    assert leido.referencia == Coordenadas(6.25, -75.57)
    assert leido.punto_referencia_usado == "Metro"


def test_obtener_o_crear_dos_veces_devuelve_el_mismo_destino(db):
    ciudad = _ciudad_unica()

    primero = db.destino_repo.obtener_o_crear(Destino(ciudad=ciudad, pais="Colombia"))
    segundo = db.destino_repo.obtener_o_crear(
        Destino(ciudad=ciudad.lower(), pais="colombia")
    )

    assert primero.id == segundo.id
    assert segundo.ciudad == ciudad


def test_obtener_o_crear_completa_coordenadas_faltantes(db):
    ciudad = _ciudad_unica()
    existente = db.crear_destino(ciudad=ciudad, pais="Colombia")
    assert existente.centro is None

    resultado = db.destino_repo.obtener_o_crear(
        Destino(
            ciudad=ciudad,
            pais="Colombia",
            centro=Coordenadas(6.2442, -75.5812),
            referencia=Coordenadas(6.25, -75.57),
            punto_referencia_usado="Zona T",
        )
    )

    assert resultado.id == existente.id
    assert resultado.centro == Coordenadas(6.2442, -75.5812)
    assert resultado.referencia == Coordenadas(6.25, -75.57)
    leido = db.destino_repo.obtener_por_ciudad_pais(ciudad, "Colombia")
    assert leido.centro == Coordenadas(6.2442, -75.5812)


def test_obtener_o_crear_no_pisa_coordenadas_existentes(db):
    ciudad = _ciudad_unica()
    existente = db.crear_destino(
        ciudad=ciudad, latitud=1.0, longitud=2.0
    )

    resultado = db.destino_repo.obtener_o_crear(
        Destino(ciudad=ciudad, pais="Colombia", centro=Coordenadas(9.0, 9.0))
    )

    assert resultado.id == existente.id
    assert resultado.centro == Coordenadas(1.0, 2.0)
    assert resultado.referencia is None


def test_obtener_o_crear_valida_ciudad_vacia(db):
    invalido = Destino(ciudad="Medellin", pais="Colombia")
    invalido.ciudad = "   "

    with pytest.raises(ValueError):
        db.destino_repo.obtener_o_crear(invalido)


def test_obtener_o_crear_resuelve_carrera_entre_transacciones(monkeypatch):
    conexion = MagicMock()
    cursor = MagicMock()
    conexion.cursor.return_value = cursor
    # 1) SELECT inicial no encuentra, 2) INSERT choca con otra transacción,
    # 3) SELECT final devuelve la fila creada por la otra transacción.
    cursor.fetchone.side_effect = [
        None,
        None,
        (99, "Medellin", "Colombia", None, None, None, None, None),
    ]
    monkeypatch.setattr(
        "src.infraestructura.persistencia.postgres.conexion.obtener_conexion",
        lambda: conexion,
    )

    resultado = RepositorioDestinosPostgres().obtener_o_crear(
        Destino(ciudad="Medellin", pais="Colombia")
    )

    assert resultado.id == 99
    assert resultado.ciudad == "Medellin"
    conexion.commit.assert_called()
    conexion.close.assert_called()


def test_obtener_por_ciudad_pais_no_abre_transaccion_si_ciudad_vacia(monkeypatch):
    creada = MagicMock()
    monkeypatch.setattr(
        "src.infraestructura.persistencia.postgres.conexion.obtener_conexion",
        lambda: creada,
    )

    repo = RepositorioDestinosPostgres()
    assert repo.obtener_por_ciudad_pais("", "Colombia") is None
    creada.cursor.assert_not_called()
