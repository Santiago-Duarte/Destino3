"""Adaptador PostgreSQL nativo del puerto RepositorioHospedajes."""

from __future__ import annotations

from psycopg2.extras import execute_values

from src.dominio.entidades.hospedaje import Hospedaje
from src.infraestructura.persistencia.postgres.conexion import transaccion

_COLUMNAS = (
    "nombre, tipo, precio_noche, calificacion, descripcion, "
    "direccion, url_reserva, destino_id, google_place_id, "
    "latitud, longitud, precio_total, moneda, precio_con_impuestos, "
    "precio_estimado, precio_noches, precio_consultado_en, "
    "estrellas, desayuno_incluido, tipo_detallado, reviews"
)

_CONDICION_PRECIO_NUEVO = (
    "EXCLUDED.precio_noche IS NOT NULL OR EXCLUDED.precio_total IS NOT NULL"
)
_PLANTILLA_INSERT = "(" + ", ".join(["%s"] * 21) + ")"


def _conservar(columna: str) -> str:
    return (
        f"CASE WHEN {_CONDICION_PRECIO_NUEVO} "
        f"THEN EXCLUDED.{columna} ELSE hospedajes.{columna} END"
    )


def _parametros(hospedaje: Hospedaje) -> tuple:
    hay_precio = hospedaje.precio_noche is not None or hospedaje.precio_total is not None
    return (
        hospedaje.nombre,
        hospedaje.tipo,
        hospedaje.precio_noche,
        hospedaje.calificacion,
        hospedaje.descripcion,
        hospedaje.direccion,
        hospedaje.url_reserva,
        hospedaje.destino_id,
        hospedaje.google_place_id,
        hospedaje.latitud,
        hospedaje.longitud,
        hospedaje.precio_total,
        (
            hospedaje.moneda.codigo
            if hay_precio and hospedaje.moneda is not None
            else None
        ),
        hospedaje.precio_con_impuestos if hay_precio else None,
        hospedaje.precio_estimado if hay_precio else False,
        hospedaje.precio_noches if hay_precio else None,
        hospedaje.precio_consultado_en if hay_precio else None,
        hospedaje.estrellas,
        hospedaje.desayuno_incluido,
        hospedaje.tipo_detallado.value if hospedaje.tipo_detallado else None,
        hospedaje.reviews,
    )


def _hospedajes_unicos_para_upsert(
    hospedajes: list[Hospedaje],
) -> list[tuple[int, Hospedaje]]:
    """Conserva la última aparición de cada ``google_place_id`` del lote.

    PostgreSQL no permite que una sola sentencia ``ON CONFLICT DO UPDATE``
    afecte dos veces la misma fila; además, el último duplicado del lote debe
    ganar. Los hospedajes sin token pueden repetirse porque el índice único
    trata los ``NULL`` como distintos.
    """
    ultimo_por_token = {
        hospedaje.google_place_id: indice
        for indice, hospedaje in enumerate(hospedajes)
        if hospedaje.google_place_id is not None
    }
    return [
        (indice, hospedaje)
        for indice, hospedaje in enumerate(hospedajes)
        if hospedaje.google_place_id is None
        or ultimo_por_token[hospedaje.google_place_id] == indice
    ]


def _fila_a_hospedaje(fila: tuple) -> Hospedaje:
    return Hospedaje(
        id=fila[0],
        nombre=fila[1],
        tipo=fila[2],
        precio_noche=fila[3],
        calificacion=fila[4],
        descripcion=fila[5],
        direccion=fila[6],
        url_reserva=fila[7],
        destino_id=fila[8],
        google_place_id=fila[9],
        latitud=fila[10],
        longitud=fila[11],
        precio_total=fila[12],
        moneda=fila[13],
        precio_con_impuestos=fila[14],
        precio_estimado=fila[15],
        precio_noches=fila[16],
        precio_consultado_en=fila[17],
        estrellas=fila[18],
        desayuno_incluido=fila[19],
        tipo_detallado=fila[20],
        reviews=fila[21],
    )


class RepositorioHospedajesPostgres:
    """Implementación nativa del puerto RepositorioHospedajes."""

    def guardar_lote(self, hospedajes: list[Hospedaje]) -> list[int]:
        """Persiste el lote y devuelve un id por cada hospedaje recibido.

        Con token de Google se hace upsert por ``google_place_id``: resuelve
        duplicados dentro del lote, carreras entre búsquedas y refresca todos
        los datos mutables. Sin token, el índice único trata los NULL como
        distintos y la fila se inserta.
        """
        if not hospedajes:
            return []

        insertar = f"""
            INSERT INTO hospedajes ({_COLUMNAS})
            VALUES %s
            ON CONFLICT (google_place_id) DO UPDATE SET
                nombre = EXCLUDED.nombre,
                tipo = EXCLUDED.tipo,
                calificacion = EXCLUDED.calificacion,
                descripcion = EXCLUDED.descripcion,
                direccion = EXCLUDED.direccion,
                url_reserva = EXCLUDED.url_reserva,
                destino_id = EXCLUDED.destino_id,
                latitud = COALESCE(EXCLUDED.latitud, hospedajes.latitud),
                longitud = COALESCE(EXCLUDED.longitud, hospedajes.longitud),
                precio_noche = {_conservar("precio_noche")},
                precio_total = {_conservar("precio_total")},
                moneda = {_conservar("moneda")},
                precio_con_impuestos = {_conservar("precio_con_impuestos")},
                precio_estimado = {_conservar("precio_estimado")},
                precio_noches = {_conservar("precio_noches")},
                precio_consultado_en = {_conservar("precio_consultado_en")},
                estrellas = COALESCE(EXCLUDED.estrellas, hospedajes.estrellas),
                desayuno_incluido = COALESCE(
                    EXCLUDED.desayuno_incluido, hospedajes.desayuno_incluido
                ),
                tipo_detallado = COALESCE(
                    EXCLUDED.tipo_detallado, hospedajes.tipo_detallado
                ),
                reviews = COALESCE(EXCLUDED.reviews, hospedajes.reviews)
            RETURNING id;
        """

        elegidos = _hospedajes_unicos_para_upsert(hospedajes)
        with transaccion() as cursor:
            filas = execute_values(
                cursor,
                insertar,
                [_parametros(hospedaje) for _, hospedaje in elegidos],
                template=_PLANTILLA_INSERT,
                fetch=True,
            )
        ids_por_indice = {
            indice: fila[0]
            for (indice, _), fila in zip(elegidos, filas, strict=True)
        }
        ids_por_token = {
            hospedaje.google_place_id: ids_por_indice[indice]
            for indice, hospedaje in elegidos
            if hospedaje.google_place_id is not None
        }
        return [
            ids_por_token[hospedaje.google_place_id]
            if hospedaje.google_place_id is not None
            else ids_por_indice[indice]
            for indice, hospedaje in enumerate(hospedajes)
        ]

    def obtener_por_destino(self, destino_id: int) -> list[Hospedaje]:
        with transaccion() as cursor:
            cursor.execute(
                f"""
                SELECT id, {_COLUMNAS}
                FROM hospedajes
                WHERE destino_id = %s;
                """,
                (destino_id,),
            )
            return [_fila_a_hospedaje(fila) for fila in cursor.fetchall()]
