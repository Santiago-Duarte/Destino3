"""Gestión de conexiones PostgreSQL para adaptadores de infraestructura."""

from collections.abc import Iterator
from contextlib import contextmanager

from psycopg2.extensions import cursor as CursorPostgres

from src.config.database import obtener_conexion
from src.dominio.excepciones import PersistenciaError


@contextmanager
def transaccion() -> Iterator[CursorPostgres]:
    """Context manager para transacciones con commit/rollback automático."""
    conexion = obtener_conexion()
    if conexion is None:
        raise PersistenciaError(
            "PostgreSQL",
            "conexion",
            "No se pudo establecer conexión con la base de datos",
        )
    try:
        cursor = conexion.cursor()
    except Exception:
        conexion.close()
        raise
    try:
        yield cursor
        conexion.commit()
    except Exception:
        conexion.rollback()
        raise
    finally:
        cursor.close()
        conexion.close()
