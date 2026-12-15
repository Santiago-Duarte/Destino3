import uuid

import psycopg2

from src.models.hospedaje import Hospedaje
from test.caso_prueba_bd import BaseDBTestCase


def _ciudad_unica(ciudad="Medellin"):
    return f"{ciudad}_{uuid.uuid4().hex}"


class TestHospedajeRepository(BaseDBTestCase):

    def test_guardar_y_obtener_hospedaje(self):
        destino_id = self.crear_destino(ciudad=_ciudad_unica())
        hospedaje_id = self.crear_hospedaje(destino_id)

        hospedajes = self.hospedaje_repo.obtener_por_destino(destino_id)

        self.assertEqual(len(hospedajes), 1)
        hospedaje = hospedajes[0]
        self.assertEqual(hospedaje.id, hospedaje_id)
        self.assertEqual(hospedaje.nombre, "Hotel 1")
        self.assertEqual(hospedaje.tipo, "hotel")
        self.assertEqual(float(hospedaje.precio_noche), 100.0)
        self.assertEqual(float(hospedaje.calificacion), 4.0)
        self.assertEqual(hospedaje.descripcion, "Descripción de prueba")
        self.assertEqual(hospedaje.direccion, "Calle 1")
        self.assertEqual(hospedaje.url_reserva, "https://www.hotel1.com")
        self.assertEqual(hospedaje.destino_id, destino_id)

    def test_guardar_y_obtener_hospedaje_con_google_place_id(self):
        destino_id = self.crear_destino(ciudad=_ciudad_unica())
        google_place_id = f"ChIJ123-{uuid.uuid4().hex}"
        hospedaje_id = self.crear_hospedaje(
            destino_id,
            google_place_id=google_place_id,
        )

        hospedajes = self.hospedaje_repo.obtener_por_destino(destino_id)

        self.assertEqual(hospedajes[0].id, hospedaje_id)
        self.assertEqual(hospedajes[0].google_place_id, google_place_id)

    def test_guardar_y_obtener_coordenadas(self):
        destino_id = self.crear_destino(ciudad=_ciudad_unica())
        self.crear_hospedaje(
            destino_id,
            latitud=6.2442,
            longitud=-75.5812,
        )

        hospedajes = self.hospedaje_repo.obtener_por_destino(destino_id)

        self.assertEqual(hospedajes[0].coordenadas(), (6.2442, -75.5812))

    def test_guardar_y_obtener_campos_de_filtros(self):
        destino_id = self.crear_destino(ciudad=_ciudad_unica())
        self.crear_hospedaje(
            destino_id,
            estrellas=4,
            desayuno_incluido=True,
            tipo_detallado="resort",
            reviews=321,
        )

        hospedajes = self.hospedaje_repo.obtener_por_destino(destino_id)

        self.assertEqual(len(hospedajes), 1)
        hospedaje = hospedajes[0]
        self.assertEqual(hospedaje.estrellas, 4)
        self.assertTrue(hospedaje.desayuno_incluido)
        self.assertEqual(hospedaje.tipo_detallado.value, "resort")
        self.assertEqual(hospedaje.reviews, 321)

    def test_upsert_conserva_campos_de_filtros_si_la_nueva_busqueda_no_los_trae(self):
        destino_id = self.crear_destino(ciudad=_ciudad_unica())
        google_place_id = f"ChIJ-filtros-{uuid.uuid4().hex}"
        self.crear_hospedaje(
            destino_id,
            google_place_id=google_place_id,
            estrellas=5,
            desayuno_incluido=True,
            tipo_detallado="hotel",
            reviews=100,
        )

        self.hospedaje_repo.guardar_lote([
            Hospedaje(
                nombre="Hotel sin metadatos",
                tipo="hotel",
                precio_noche=90,
                calificacion=4.1,
                direccion="Calle 2",
                url_reserva="https://www.hotel2.com",
                destino_id=destino_id,
                google_place_id=google_place_id,
            )
        ])

        persistido = self.hospedaje_repo.obtener_por_destino(destino_id)[0]
        self.assertEqual(persistido.estrellas, 5)
        self.assertTrue(persistido.desayuno_incluido)
        self.assertEqual(persistido.tipo_detallado.value, "hotel")
        self.assertEqual(persistido.reviews, 100)

    def test_upsert_sin_coordenadas_conserva_las_existentes(self):
        destino_id = self.crear_destino(ciudad=_ciudad_unica())
        google_place_id = f"ChIJ-coords-{uuid.uuid4().hex}"
        self.crear_hospedaje(
            destino_id,
            google_place_id=google_place_id,
            latitud=6.2442,
            longitud=-75.5812,
        )

        self.hospedaje_repo.guardar_lote([
            Hospedaje(
                nombre="Hotel sin GPS",
                tipo="hotel",
                precio_noche=90,
                calificacion=4.1,
                descripcion="Sin coordenadas nuevas",
                direccion="Calle 2",
                url_reserva="https://www.hotel2.com",
                destino_id=destino_id,
                google_place_id=google_place_id,
            )
        ])

        persistidos = self.hospedaje_repo.obtener_por_destino(destino_id)
        self.assertEqual(len(persistidos), 1)
        self.assertEqual(persistidos[0].coordenadas(), (6.2442, -75.5812))

    def test_reutiliza_el_hospedaje_por_token_y_refresca_sus_datos(self):
        destino_id = self.crear_destino(ciudad=_ciudad_unica())
        google_place_id = f"ChIJ-refresco-{uuid.uuid4().hex}"
        hospedaje_id = self.crear_hospedaje(
            destino_id,
            google_place_id=google_place_id,
            precio_noche=100,
            calificacion=4,
            url_reserva="https://www.viejo.com",
        )

        id_reutilizado = self.hospedaje_repo.guardar_lote([
            Hospedaje(
                nombre="Hotel Renombrado",
                tipo="hotel",
                precio_noche=80,
                calificacion=4.8,
                descripcion="Nueva descripción",
                direccion="Calle nueva",
                url_reserva="https://www.nuevo.com",
                destino_id=destino_id,
                google_place_id=google_place_id,
            )
        ])[0]

        persistidos = self.hospedaje_repo.obtener_por_destino(destino_id)
        self.assertEqual(id_reutilizado, hospedaje_id)
        self.assertEqual(len(persistidos), 1)
        self.assertEqual(persistidos[0].nombre, "Hotel Renombrado")
        self.assertEqual(persistidos[0].descripcion, "Nueva descripción")
        self.assertEqual(persistidos[0].direccion, "Calle nueva")
        self.assertEqual(float(persistidos[0].precio_noche), 80.0)
        self.assertEqual(float(persistidos[0].calificacion), 4.8)
        self.assertEqual(persistidos[0].url_reserva, "https://www.nuevo.com")

    def test_descripcion_larga_se_persiste_sin_truncarse(self):
        destino_id = self.crear_destino(ciudad=_ciudad_unica())
        descripcion = "d" * 250

        self.crear_hospedaje(
            destino_id,
            descripcion=descripcion,
            google_place_id=f"ChIJ-larga-{uuid.uuid4().hex}",
        )

        persistidos = self.hospedaje_repo.obtener_por_destino(destino_id)
        self.assertEqual(persistidos[0].descripcion, descripcion)

    def test_persistir_dos_hospedajes_sin_google_place_id(self):
        destino_id = self.crear_destino(ciudad=_ciudad_unica())
        hospedajes = [
            Hospedaje(
                nombre=f"Hospedaje sin identificador {indice}",
                tipo="hotel",
                precio_noche=100,
                calificacion=4,
                direccion="Calle de prueba",
                url_reserva=None,
                destino_id=destino_id,
                google_place_id=None,
            )
            for indice in range(2)
        ]

        ids = self.hospedaje_repo.guardar_lote(hospedajes)
        persistidos = self.hospedaje_repo.obtener_por_destino(destino_id)

        self.assertEqual(len(ids), 2)
        self.assertEqual({hospedaje.id for hospedaje in persistidos}, set(ids))
        self.assertTrue(all(hospedaje.google_place_id is None for hospedaje in persistidos))

    def test_google_place_id_duplicado_en_el_lote_reutiliza_la_fila(self):
        destino_id = self.crear_destino(ciudad=_ciudad_unica())
        google_place_id = f"ChIJ-duplicado-{uuid.uuid4().hex}"
        hospedajes = [
            Hospedaje(
                nombre=f"Hospedaje duplicado {indice}",
                tipo="hotel",
                precio_noche=100 + indice,
                calificacion=4,
                direccion="Calle de prueba",
                url_reserva=None,
                destino_id=destino_id,
                google_place_id=google_place_id,
            )
            for indice in range(2)
        ]

        ids = self.hospedaje_repo.guardar_lote(hospedajes)

        self.assertEqual(ids[0], ids[1])
        with self.conexion.cursor() as cursor:
            cursor.execute(
                "SELECT COUNT(*), MAX(nombre), MAX(precio_noche) "
                "FROM hospedajes WHERE google_place_id = %s",
                (google_place_id,),
            )
            cantidad, nombre, precio = cursor.fetchone()

        self.assertEqual(cantidad, 1)
        self.assertEqual(nombre, "Hospedaje duplicado 1")
        self.assertEqual(float(precio), 101.0)

    def test_obtener_hospedajes_sin_registros(self):
        destino_id = self.crear_destino(ciudad=_ciudad_unica())

        self.assertEqual(self.hospedaje_repo.obtener_por_destino(destino_id), [])

    def test_obtener_hospedajes_solo_del_destino_solicitado(self):
        destino_1 = self.crear_destino(ciudad=_ciudad_unica())
        destino_2 = self.crear_destino(ciudad=_ciudad_unica("Bogota"))
        self.crear_hospedaje(destino_1)
        self.crear_hospedaje(destino_2, nombre="Hotel 2")

        hospedajes = self.hospedaje_repo.obtener_por_destino(destino_1)

        self.assertEqual(len(hospedajes), 1)
        self.assertEqual(hospedajes[0].nombre, "Hotel 1")

    def test_guardar_lote_con_campos_opcionales_nulos(self):
        destino_id = self.crear_destino(ciudad=_ciudad_unica())
        hospedaje = Hospedaje(
            nombre="Hostal",
            tipo=None,
            precio_noche=None,
            calificacion=None,
            direccion=None,
            url_reserva=None,
            destino_id=destino_id,
            google_place_id=None,
        )

        ids = self.hospedaje_repo.guardar_lote([hospedaje])

        self.assertIsInstance(ids[0], int)
        hospedajes = self.hospedaje_repo.obtener_por_destino(destino_id)
        self.assertEqual(len(hospedajes), 1)
        self.assertEqual(hospedajes[0].nombre, "Hostal")
        self.assertIsNone(hospedajes[0].tipo)
        self.assertIsNone(hospedajes[0].precio_noche)
        self.assertIsNone(hospedajes[0].calificacion)
        self.assertIsNone(hospedajes[0].direccion)
        self.assertIsNone(hospedajes[0].url_reserva)
        self.assertIsNone(hospedajes[0].google_place_id)

    def test_guardar_lote_con_destino_inexistente_lanza_error(self):
        destino_id = self.crear_destino(ciudad=_ciudad_unica())
        google_place_id = f"ChIJ-destino-inexistente-{uuid.uuid4().hex}"
        hospedaje = Hospedaje(
            nombre="Hotel 1",
            tipo="hotel",
            precio_noche=100,
            calificacion=4,
            direccion="Calle 1",
            url_reserva="https://www.hotel1.com",
            destino_id=999999,
            google_place_id=google_place_id,
        )

        with self.assertRaises(psycopg2.IntegrityError):
            self.hospedaje_repo.guardar_lote([hospedaje])

        self.assertEqual(self.hospedaje_repo.obtener_por_destino(destino_id), [])

    def test_guardar_lote_sin_destino_lanza_error(self):
        google_place_id = f"ChIJ-sin-destino-{uuid.uuid4().hex}"
        hospedaje = Hospedaje(
            nombre="Hotel 1",
            tipo="hotel",
            precio_noche=100,
            calificacion=4,
            direccion="Calle 1",
            url_reserva="https://www.hotel1.com",
            destino_id=None,
            google_place_id=google_place_id,
        )

        with self.assertRaises(psycopg2.IntegrityError):
            self.hospedaje_repo.guardar_lote([hospedaje])

        with self.conexion.cursor() as cursor:
            cursor.execute(
                "SELECT COUNT(*) FROM hospedajes WHERE google_place_id = %s",
                (google_place_id,),
            )
            self.assertEqual(cursor.fetchone()[0], 0)

class TestGuardarLoteHospedajes(BaseDBTestCase):
    """El lote se persiste en una única transacción."""

    def _crear_lote(self, destino_id, cantidad=3):
        lote_id = uuid.uuid4().hex
        return [
            Hospedaje(
                nombre=f"Hotel {i}",
                tipo="hotel",
                precio_noche=100,
                calificacion=4,
                direccion="Calle 1",
                url_reserva=f"https://www.hotel{i}.com",
                destino_id=destino_id,
                google_place_id=f"ChIJ-lote-{lote_id}-{i}",
            )
            for i in range(1, cantidad + 1)
        ]

    def _contar_hospedajes(self, destino_id):
        with self.conexion.cursor() as cursor:
            cursor.execute(
                "SELECT COUNT(*) FROM hospedajes WHERE destino_id = %s",
                (destino_id,),
            )
            return cursor.fetchone()[0]

    def test_guardar_lote_devuelve_tres_ids_enteros(self):
        destino_id = self.crear_destino(ciudad=_ciudad_unica())

        ids = self.hospedaje_repo.guardar_lote(self._crear_lote(destino_id))

        self.assertEqual(len(ids), 3)
        for id_generado in ids:
            self.assertIsInstance(id_generado, int)
        self.assertEqual(self._contar_hospedajes(destino_id), 3)

    def test_con_error_en_el_tercero_la_tabla_queda_sin_filas(self):
        destino_id = self.crear_destino(ciudad=_ciudad_unica())
        lote = self._crear_lote(destino_id, cantidad=2)
        lote.append(self._crear_lote(999999, cantidad=1)[0])
        hospedajes_antes = self._contar_hospedajes(destino_id)

        with self.assertRaises(psycopg2.IntegrityError):
            self.hospedaje_repo.guardar_lote(lote)

        self.assertEqual(self._contar_hospedajes(destino_id), hospedajes_antes)


