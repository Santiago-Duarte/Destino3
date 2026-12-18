"""Integración: los repositorios no escapan de la transacción externa."""

from __future__ import annotations

import uuid

from src.dominio.entidades.destino import Destino


def test_commit_del_repositorio_y_close_no_escapan_del_rollback_externo(db):
    ciudad = f"E3_{uuid.uuid4().hex}"

    db.destino_repo.guardar(Destino(ciudad=ciudad, pais="Colombia"))

    assert not db.conexion.closed
    with db.conexion.cursor() as cursor:
        cursor.execute(
            "SELECT COUNT(*) FROM destinos WHERE ciudad = %s AND pais = %s",
            (ciudad, "Colombia"),
        )
        assert cursor.fetchone()[0] == 1

    db.conexion.rollback()

    with db.conexion.cursor() as cursor:
        cursor.execute(
            "SELECT COUNT(*) FROM destinos WHERE ciudad = %s AND pais = %s",
            (ciudad, "Colombia"),
        )
        assert cursor.fetchone()[0] == 0
