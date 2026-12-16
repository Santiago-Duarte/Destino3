from src.models.hospedaje import Hospedaje
from src.repositories.base_repository import BaseRepository

_COLUMNAS = """
    nombre, tipo, precio_noche, calificacion, descripcion,
    direccion, url_reserva, destino_id, google_place_id,
    latitud, longitud, precio_total, moneda, precio_con_impuestos,
    precio_estimado, precio_noches, precio_consultado_en,
    estrellas, desayuno_incluido, tipo_detallado, reviews
"""

# El grupo de precio se reemplaza en bloque solo cuando la búsqueda nueva
# trae tarifa; si no, se conserva lo que ya estaba guardado.
_CONDICION_PRECIO_NUEVO = (
    "EXCLUDED.precio_noche IS NOT NULL OR EXCLUDED.precio_total IS NOT NULL"
)


def _conservar(columna: str) -> str:
    return (
        f"CASE WHEN {_CONDICION_PRECIO_NUEVO} "
        f"THEN EXCLUDED.{columna} ELSE hospedajes.{columna} END"
    )


class HospedajeRepository(BaseRepository):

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
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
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

        with self._transaccion() as cursor:
            ids_generados = []
            for hospedaje in hospedajes:
                cursor.execute(insertar, self._parametros(hospedaje))
                ids_generados.append(cursor.fetchone()[0])
            return ids_generados

    @staticmethod
    def _parametros(hospedaje: Hospedaje) -> tuple:
        hay_precio = (
            hospedaje.precio_noche is not None
            or hospedaje.precio_total is not None
        )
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
            hospedaje.moneda if hay_precio else None,
            hospedaje.precio_con_impuestos if hay_precio else None,
            hospedaje.precio_estimado if hay_precio else False,
            hospedaje.precio_noches if hay_precio else None,
            hospedaje.precio_consultado_en if hay_precio else None,
            hospedaje.estrellas,
            hospedaje.desayuno_incluido,
            hospedaje.tipo_detallado.value if hospedaje.tipo_detallado else None,
            hospedaje.reviews,
        )

    def obtener_por_destino(self, destino_id: int) -> list[Hospedaje]:
        with self._transaccion() as cursor:
            cursor.execute(
                """
                SELECT id, nombre, tipo, precio_noche, calificacion,
                descripcion, direccion, url_reserva, destino_id, google_place_id,
                latitud, longitud, precio_total, moneda, precio_con_impuestos,
                precio_estimado, precio_noches, precio_consultado_en,
                estrellas, desayuno_incluido, tipo_detallado, reviews
                FROM hospedajes
                WHERE destino_id = %s;
                """,
                (destino_id,),
            )
            return [
                Hospedaje(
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
                for fila in cursor.fetchall()
            ]
