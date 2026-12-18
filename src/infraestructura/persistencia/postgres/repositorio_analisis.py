"""Adaptador PostgreSQL nativo del puerto RepositorioAnalisis."""

from __future__ import annotations

from psycopg2.extras import execute_values

from src.config import settings
from src.dominio.entidades.analisis_hospedaje import AnalisisHospedaje
from src.infraestructura.persistencia.postgres.conexion import transaccion

_PLANTILLA_INSERT = "(%s, %s, %s, %s, %s, CURRENT_TIMESTAMP)"


def _analisis_unicos_para_upsert(
    analisis: list[AnalisisHospedaje],
) -> list[tuple[int, AnalisisHospedaje]]:
    """Conserva la última aparición de cada ``hospedaje_id`` del lote."""
    ultimo_por_hospedaje = {
        item.hospedaje_id: indice for indice, item in enumerate(analisis)
    }
    return [
        (indice, item)
        for indice, item in enumerate(analisis)
        if ultimo_por_hospedaje[item.hospedaje_id] == indice
    ]


class RepositorioAnalisisPostgres:
    """Implementación nativa del puerto RepositorioAnalisis."""

    def guardar_lote(self, analisis: list[AnalisisHospedaje]) -> list[int]:
        """Persiste el análisis y devuelve un id por cada elemento.

        ``UNIQUE (hospedaje_id)`` convierte el insert en upsert: si el hotel
        ya tenía análisis se refresca, y un duplicado dentro del lote no
        rompe la transacción. La versión permite invalidar análisis viejos
        cuando cambia el prompt que los generó.
        """
        if not analisis:
            return []

        guardar_analisis = """
            INSERT INTO analisis_ia (
                resumen_ejecutivo, puntos_fuertes, puntos_debiles,
                hospedaje_id, version, actualizado_en
            )
            VALUES %s
            ON CONFLICT (hospedaje_id) DO UPDATE SET
                resumen_ejecutivo = EXCLUDED.resumen_ejecutivo,
                puntos_fuertes = EXCLUDED.puntos_fuertes,
                puntos_debiles = EXCLUDED.puntos_debiles,
                version = EXCLUDED.version,
                actualizado_en = CURRENT_TIMESTAMP
            RETURNING id;
        """

        elegidos = _analisis_unicos_para_upsert(analisis)
        with transaccion() as cursor:
            filas = execute_values(
                cursor,
                guardar_analisis,
                [
                    (
                        item.resumen_ejecutivo,
                        item.puntos_fuertes,
                        item.puntos_debiles,
                        item.hospedaje_id,
                        settings.ANALISIS_VERSION,
                    )
                    for _, item in elegidos
                ],
                template=_PLANTILLA_INSERT,
                fetch=True,
            )
        ids_por_indice = {
            indice: fila[0]
            for (indice, _), fila in zip(elegidos, filas, strict=True)
        }
        ids_por_hospedaje = {
            item.hospedaje_id: ids_por_indice[indice] for indice, item in elegidos
        }
        return [ids_por_hospedaje[item.hospedaje_id] for item in analisis]

    def obtener_por_hospedajes(
        self, hospedaje_ids: list[int]
    ) -> dict[int, AnalisisHospedaje]:
        if not hospedaje_ids:
            return {}

        with transaccion() as cursor:
            cursor.execute(
                """
                SELECT id, resumen_ejecutivo, puntos_fuertes, puntos_debiles, hospedaje_id
                FROM analisis_ia
                WHERE hospedaje_id = ANY(%s) AND version = %s;
                """,
                (hospedaje_ids, settings.ANALISIS_VERSION),
            )
            return {
                fila[4]: AnalisisHospedaje(
                    id=fila[0],
                    resumen_ejecutivo=fila[1],
                    puntos_fuertes=fila[2],
                    puntos_debiles=fila[3],
                    hospedaje_id=fila[4],
                )
                for fila in cursor.fetchall()
            }
