"""Adaptador PostgreSQL nativo del puerto RepositorioDestinos."""

from __future__ import annotations

from src.dominio.entidades.destino import Destino
from src.dominio.excepciones import PersistenciaError
from src.dominio.objetos_valor.coordenadas import Coordenadas
from src.infraestructura.persistencia.postgres.conexion import transaccion

_DESTINO_COLUMNAS = (
    "id, ciudad, pais, latitud, longitud, "
    "latitud_ref, longitud_ref, punto_referencia_usado"
)


def _normalizar_ciudad_y_pais(destino: Destino) -> tuple[str, str]:
    ciudad = (destino.ciudad or "").strip()
    pais = (destino.pais or "").strip()
    if not ciudad:
        raise ValueError("La ciudad del destino es obligatoria")
    return ciudad, pais


def _coordenadas_o_none(fila: tuple, indice_lat: int, indice_lon: int) -> Coordenadas | None:
    latitud = fila[indice_lat]
    longitud = fila[indice_lon]
    if latitud is None or longitud is None:
        return None
    return Coordenadas(float(latitud), float(longitud))


def _fila_a_destino(fila: tuple) -> Destino:
    return Destino(
        id=fila[0],
        ciudad=fila[1],
        pais=fila[2],
        centro=_coordenadas_o_none(fila, 3, 4),
        referencia=_coordenadas_o_none(fila, 5, 6),
        punto_referencia_usado=fila[7],
    )


def _columnas_coordenadas(
    destino: Destino,
) -> tuple[float | None, float | None, float | None, float | None]:
    centro = destino.centro
    referencia = destino.referencia
    return (
        centro.latitud if centro is not None else None,
        centro.longitud if centro is not None else None,
        referencia.latitud if referencia is not None else None,
        referencia.longitud if referencia is not None else None,
    )


class RepositorioDestinosPostgres:
    """Implementación nativa del puerto RepositorioDestinos."""

    def guardar(self, destino: Destino) -> Destino:
        ciudad, pais = _normalizar_ciudad_y_pais(destino)
        latitud, longitud, latitud_ref, longitud_ref = _columnas_coordenadas(destino)

        with transaccion() as cursor:
            cursor.execute(
                "INSERT INTO destinos (ciudad, pais, latitud, longitud, latitud_ref, longitud_ref, punto_referencia_usado) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id;",
                (
                    ciudad,
                    pais,
                    latitud,
                    longitud,
                    latitud_ref,
                    longitud_ref,
                    destino.punto_referencia_usado,
                ),
            )
            destino.id = cursor.fetchone()[0]
        return destino

    def obtener_por_ciudad_pais(self, ciudad: str, pais: str) -> Destino | None:
        ciudad = (ciudad or "").strip()
        pais = (pais or "").strip()
        if not ciudad:
            return None

        with transaccion() as cursor:
            cursor.execute(
                f"SELECT {_DESTINO_COLUMNAS} FROM destinos "
                "WHERE LOWER(TRIM(ciudad)) = LOWER(%s) "
                "AND LOWER(TRIM(pais)) = LOWER(%s);",
                (ciudad, pais),
            )
            fila = cursor.fetchone()
            if not fila:
                return None
            return _fila_a_destino(fila)

    def obtener_o_crear(self, destino: Destino) -> Destino:
        ciudad, pais = _normalizar_ciudad_y_pais(destino)
        latitud, longitud, latitud_ref, longitud_ref = _columnas_coordenadas(destino)

        buscar_destino = (
            f"SELECT {_DESTINO_COLUMNAS} FROM destinos "
            "WHERE LOWER(TRIM(ciudad)) = LOWER(%s) AND LOWER(TRIM(pais)) = LOWER(%s);"
        )

        with transaccion() as cursor:
            cursor.execute(buscar_destino, (ciudad, pais))
            fila_existente = cursor.fetchone()
            if fila_existente:
                return self._completar_coordenadas(cursor, fila_existente, destino)

            cursor.execute(
                "INSERT INTO destinos (ciudad, pais, latitud, longitud, latitud_ref, longitud_ref, punto_referencia_usado) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s) "
                "ON CONFLICT DO NOTHING RETURNING id;",
                (
                    ciudad,
                    pais,
                    latitud,
                    longitud,
                    latitud_ref,
                    longitud_ref,
                    destino.punto_referencia_usado,
                ),
            )
            fila_insertada = cursor.fetchone()
            if fila_insertada:
                destino.id = fila_insertada[0]
                return destino

            # Otra transacción insertó el destino entre el SELECT y el INSERT.
            cursor.execute(buscar_destino, (ciudad, pais))
            fila_existente = cursor.fetchone()
            if fila_existente:
                return self._completar_coordenadas(cursor, fila_existente, destino)

            raise PersistenciaError(
                "PostgreSQL",
                "obtener_o_crear_destino",
                f"No se pudo obtener ni crear el destino {ciudad}/{pais}",
            )

    def actualizar_coordenadas(self, destino_id: int, latitud: float, longitud: float) -> None:
        with transaccion() as cursor:
            cursor.execute(
                "UPDATE destinos SET latitud = %s, longitud = %s WHERE id = %s;",
                (latitud, longitud, destino_id),
            )

    def actualizar_coordenadas_referencia(
        self, destino_id: int, latitud: float, longitud: float, punto_referencia: str
    ) -> None:
        with transaccion() as cursor:
            cursor.execute(
                "UPDATE destinos SET latitud_ref = %s, longitud_ref = %s, punto_referencia_usado = %s WHERE id = %s;",
                (latitud, longitud, punto_referencia, destino_id),
            )

    @staticmethod
    def _completar_coordenadas(cursor, fila: tuple, destino: Destino) -> Destino:
        """Rellena coordenadas del destino existente si le faltan y las tenemos."""
        existente = _fila_a_destino(fila)
        assert existente.id is not None

        if destino.centro is not None and existente.centro is None:
            cursor.execute(
                "UPDATE destinos SET latitud = %s, longitud = %s WHERE id = %s;",
                (destino.centro.latitud, destino.centro.longitud, existente.id),
            )
            existente.centro = destino.centro

        if (
            destino.referencia is not None
            and destino.punto_referencia_usado
            and (existente.referencia is None or not existente.punto_referencia_usado)
        ):
            cursor.execute(
                "UPDATE destinos SET latitud_ref = %s, longitud_ref = %s, "
                "punto_referencia_usado = %s WHERE id = %s;",
                (
                    destino.referencia.latitud,
                    destino.referencia.longitud,
                    destino.punto_referencia_usado,
                    existente.id,
                ),
            )
            existente.referencia = destino.referencia
            existente.punto_referencia_usado = destino.punto_referencia_usado

        return existente
