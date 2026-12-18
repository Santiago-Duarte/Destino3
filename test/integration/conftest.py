"""Fixtures para los tests de integración con PostgreSQL real.

Cada prueba corre dentro de un savepoint de una conexión externa. El código
de producción llama a ``transaccion()`` (que hace commit/rollback/close); el
adaptador ``ConexionConSavepoint`` absorbe ese control transaccional y el
teardown revierte todo para dejar la base limpia.
"""

from __future__ import annotations

import os
from typing import Any
from unittest.mock import patch

import pytest
from psycopg2.extensions import connection as ConexionPostgres
from psycopg2.extensions import cursor as CursorPostgres

from src.config.database import obtener_conexion
from src.dominio.entidades.destino import Destino
from src.dominio.entidades.hospedaje import Hospedaje
from src.dominio.objetos_valor.coordenadas import Coordenadas
from src.infraestructura.persistencia.postgres.repositorio_analisis import (
    RepositorioAnalisisPostgres,
)
from src.infraestructura.persistencia.postgres.repositorio_destinos import (
    RepositorioDestinosPostgres,
)
from src.infraestructura.persistencia.postgres.repositorio_hospedajes import (
    RepositorioHospedajesPostgres,
)


class ConexionConSavepoint:
    """Adapta una conexión externa para absorber el control transaccional interno."""

    _NOMBRE_SAVEPOINT = "destino3_test_savepoint"

    def __init__(self, conexion: ConexionPostgres) -> None:
        self._conexion = conexion
        self._ejecutar_control(f"SAVEPOINT {self._NOMBRE_SAVEPOINT}")

    def cursor(self, *args: Any, **kwargs: Any) -> CursorPostgres:
        return self._conexion.cursor(*args, **kwargs)

    def commit(self) -> None:
        self._ejecutar_control(
            f"RELEASE SAVEPOINT {self._NOMBRE_SAVEPOINT}",
            f"SAVEPOINT {self._NOMBRE_SAVEPOINT}",
        )

    def rollback(self) -> None:
        self._ejecutar_control(
            f"ROLLBACK TO SAVEPOINT {self._NOMBRE_SAVEPOINT}",
            f"RELEASE SAVEPOINT {self._NOMBRE_SAVEPOINT}",
            f"SAVEPOINT {self._NOMBRE_SAVEPOINT}",
        )

    def close(self) -> None:
        """No cierra la conexión externa administrada por el fixture."""

    def _ejecutar_control(self, *sentencias: str) -> None:
        cursor = self._conexion.cursor()
        try:
            for sentencia in sentencias:
                cursor.execute(sentencia)
        finally:
            cursor.close()


class BaseDB:
    """Repositorios y helpers compartidos para una prueba transaccional."""

    def __init__(
        self,
        conexion: ConexionPostgres,
        conexion_transaccional: ConexionConSavepoint,
    ) -> None:
        self.conexion = conexion
        self.conexion_transaccional = conexion_transaccional
        self.destino_repo = RepositorioDestinosPostgres()
        self.hospedaje_repo = RepositorioHospedajesPostgres()
        self.analisis_repo = RepositorioAnalisisPostgres()

    def crear_destino(
        self,
        ciudad: str = "Medellin",
        pais: str = "Colombia",
        latitud: float | None = None,
        longitud: float | None = None,
        referencia: Coordenadas | None = None,
        punto_referencia_usado: str | None = None,
    ) -> Destino:
        centro = None
        if latitud is not None and longitud is not None:
            centro = Coordenadas(latitud, longitud)
        return self.destino_repo.guardar(
            Destino(
                ciudad=ciudad,
                pais=pais,
                centro=centro,
                referencia=referencia,
                punto_referencia_usado=punto_referencia_usado,
            )
        )

    def crear_hospedaje(self, destino_id: int, **campos) -> int:
        valores = {
            "nombre": "Hotel 1",
            "tipo": "hotel",
            "precio_noche": 100,
            "calificacion": 4,
            "descripcion": "Descripción de prueba",
            "direccion": "Calle 1",
            "url_reserva": "https://www.hotel1.com",
            "destino_id": destino_id,
            "google_place_id": None,
        }
        valores.update(campos)
        return self.hospedaje_repo.guardar_lote([Hospedaje(**valores)])[0]


@pytest.fixture
def db() -> BaseDB:
    if os.getenv("REQUIRE_DB_TESTS") != "1":
        pytest.skip("Requiere base de datos de test (REQUIRE_DB_TESTS=1)")

    conexion = obtener_conexion()
    if conexion is None:
        raise ConnectionError(
            "No se pudo conectar a la base de datos de testing; "
            "levanta PostgreSQL antes de correr la suite."
        )

    adaptador = ConexionConSavepoint(conexion)
    try:
        with patch(
            "src.infraestructura.persistencia.postgres.conexion.obtener_conexion",
            return_value=adaptador,
        ):
            yield BaseDB(conexion, adaptador)
    finally:
        conexion.rollback()
        conexion.close()
