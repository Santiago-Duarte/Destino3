"""Integración del adaptador PostgreSQL de hospedajes."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal

import psycopg2
import pytest

from src.dominio.entidades.hospedaje import Hospedaje
from src.dominio.objetos_valor.coordenadas import Coordenadas
from src.dominio.objetos_valor.moneda import Moneda
from src.dominio.objetos_valor.tipos import TipoDetallado


def _ciudad_unica(ciudad: str = "Medellin") -> str:
    return f"{ciudad}_{uuid.uuid4().hex}"


def test_guardar_y_obtener_hospedaje(db):
    destino = db.crear_destino(ciudad=_ciudad_unica())
    hospedaje_id = db.crear_hospedaje(destino.id)

    hospedajes = db.hospedaje_repo.obtener_por_destino(destino.id)

    assert len(hospedajes) == 1
    hospedaje = hospedajes[0]
    assert hospedaje.id == hospedaje_id
    assert hospedaje.nombre == "Hotel 1"
    assert hospedaje.tipo == "hotel"
    assert float(hospedaje.precio_noche) == 100.0
    assert float(hospedaje.calificacion) == 4.0
    assert hospedaje.descripcion == "Descripción de prueba"
    assert hospedaje.direccion == "Calle 1"
    assert hospedaje.url_reserva == "https://www.hotel1.com"
    assert hospedaje.destino_id == destino.id
    assert hospedaje.moneda is None


def test_guardar_y_obtener_hospedaje_con_google_place_id(db):
    destino = db.crear_destino(ciudad=_ciudad_unica())
    google_place_id = f"ChIJ123-{uuid.uuid4().hex}"
    hospedaje_id = db.crear_hospedaje(
        destino.id, google_place_id=google_place_id
    )

    hospedajes = db.hospedaje_repo.obtener_por_destino(destino.id)

    assert hospedajes[0].id == hospedaje_id
    assert hospedajes[0].google_place_id == google_place_id


def test_guardar_y_obtener_grupo_de_precio_completo(db):
    destino = db.crear_destino(ciudad=_ciudad_unica())
    consultado = datetime(2026, 12, 17, 10, 30, tzinfo=UTC)
    db.crear_hospedaje(
        destino.id,
        precio_noche=Decimal("80.50"),
        precio_total=Decimal("161.00"),
        moneda=Moneda("USD"),
        precio_con_impuestos=True,
        precio_estimado=True,
        precio_noches=2,
        precio_consultado_en=consultado,
    )

    hospedaje = db.hospedaje_repo.obtener_por_destino(destino.id)[0]

    assert hospedaje.precio_noche == Decimal("80.50")
    assert hospedaje.precio_total == Decimal("161.00")
    assert hospedaje.moneda == Moneda("USD")
    assert hospedaje.precio_con_impuestos is True
    assert hospedaje.precio_estimado is True
    assert hospedaje.precio_noches == 2
    assert hospedaje.precio_consultado_en is not None


def test_guardar_y_obtener_coordenadas(db):
    destino = db.crear_destino(ciudad=_ciudad_unica())
    db.crear_hospedaje(destino.id, latitud=6.2442, longitud=-75.5812)

    hospedajes = db.hospedaje_repo.obtener_por_destino(destino.id)

    assert hospedajes[0].coordenadas() == Coordenadas(6.2442, -75.5812)


def test_guardar_y_obtener_campos_de_filtros(db):
    destino = db.crear_destino(ciudad=_ciudad_unica())
    db.crear_hospedaje(
        destino.id,
        estrellas=4,
        desayuno_incluido=True,
        tipo_detallado="resort",
        reviews=321,
    )

    hospedaje = db.hospedaje_repo.obtener_por_destino(destino.id)[0]

    assert hospedaje.estrellas == 4
    assert hospedaje.desayuno_incluido is True
    assert hospedaje.tipo_detallado == TipoDetallado.RESORT
    assert hospedaje.reviews == 321


def test_upsert_conserva_campos_de_filtros_si_la_nueva_busqueda_no_los_trae(db):
    destino = db.crear_destino(ciudad=_ciudad_unica())
    google_place_id = f"ChIJ-filtros-{uuid.uuid4().hex}"
    db.crear_hospedaje(
        destino.id,
        google_place_id=google_place_id,
        estrellas=5,
        desayuno_incluido=True,
        tipo_detallado="hotel",
        reviews=100,
    )

    db.hospedaje_repo.guardar_lote(
        [
            Hospedaje(
                nombre="Hotel sin metadatos",
                tipo="hotel",
                precio_noche=90,
                calificacion=4.1,
                direccion="Calle 2",
                url_reserva="https://www.hotel2.com",
                destino_id=destino.id,
                google_place_id=google_place_id,
            )
        ]
    )

    persistido = db.hospedaje_repo.obtener_por_destino(destino.id)[0]
    assert persistido.estrellas == 5
    assert persistido.desayuno_incluido is True
    assert persistido.tipo_detallado == TipoDetallado.HOTEL
    assert persistido.reviews == 100


def test_upsert_sin_coordenadas_conserva_las_existentes(db):
    destino = db.crear_destino(ciudad=_ciudad_unica())
    google_place_id = f"ChIJ-coords-{uuid.uuid4().hex}"
    db.crear_hospedaje(
        destino.id,
        google_place_id=google_place_id,
        latitud=6.2442,
        longitud=-75.5812,
    )

    db.hospedaje_repo.guardar_lote(
        [
            Hospedaje(
                nombre="Hotel sin GPS",
                tipo="hotel",
                precio_noche=90,
                calificacion=4.1,
                descripcion="Sin coordenadas nuevas",
                direccion="Calle 2",
                url_reserva="https://www.hotel2.com",
                destino_id=destino.id,
                google_place_id=google_place_id,
            )
        ]
    )

    persistidos = db.hospedaje_repo.obtener_por_destino(destino.id)
    assert len(persistidos) == 1
    assert persistidos[0].coordenadas() == Coordenadas(6.2442, -75.5812)
    assert persistidos[0].descripcion == "Sin coordenadas nuevas"


def test_upsert_conserva_precios_existentes_si_la_nueva_busqueda_no_trae_precio(db):
    destino = db.crear_destino(ciudad=_ciudad_unica())
    google_place_id = f"ChIJ-precio-{uuid.uuid4().hex}"
    db.crear_hospedaje(
        destino.id,
        google_place_id=google_place_id,
        precio_noche=100,
        moneda="USD",
        precio_noches=3,
    )

    db.hospedaje_repo.guardar_lote(
        [
            Hospedaje(
                nombre="Hotel sin tarifa",
                tipo="hotel",
                precio_noche=None,
                calificacion=4.3,
                direccion="Calle 2",
                url_reserva="https://www.hotel2.com",
                destino_id=destino.id,
                google_place_id=google_place_id,
            )
        ]
    )

    persistido = db.hospedaje_repo.obtener_por_destino(destino.id)[0]
    assert persistido.nombre == "Hotel sin tarifa"
    assert float(persistido.precio_noche) == 100.0
    assert persistido.moneda == Moneda("USD")
    assert persistido.precio_noches == 3


def test_reutiliza_el_hospedaje_por_token_y_refresca_sus_datos(db):
    destino = db.crear_destino(ciudad=_ciudad_unica())
    google_place_id = f"ChIJ-refresco-{uuid.uuid4().hex}"
    hospedaje_id = db.crear_hospedaje(
        destino.id,
        google_place_id=google_place_id,
        precio_noche=100,
        calificacion=4,
        url_reserva="https://www.viejo.com",
    )

    id_reutilizado = db.hospedaje_repo.guardar_lote(
        [
            Hospedaje(
                nombre="Hotel Renombrado",
                tipo="hotel",
                precio_noche=80,
                calificacion=4.8,
                descripcion="Nueva descripción",
                direccion="Calle nueva",
                url_reserva="https://www.nuevo.com",
                destino_id=destino.id,
                google_place_id=google_place_id,
            )
        ]
    )[0]

    persistidos = db.hospedaje_repo.obtener_por_destino(destino.id)
    assert id_reutilizado == hospedaje_id
    assert len(persistidos) == 1
    assert persistidos[0].nombre == "Hotel Renombrado"
    assert persistidos[0].descripcion == "Nueva descripción"
    assert persistidos[0].direccion == "Calle nueva"
    assert float(persistidos[0].precio_noche) == 80.0
    assert float(persistidos[0].calificacion) == 4.8
    assert persistidos[0].url_reserva == "https://www.nuevo.com"


def test_descripcion_larga_se_persiste_sin_truncarse(db):
    destino = db.crear_destino(ciudad=_ciudad_unica())
    descripcion = "d" * 250

    db.crear_hospedaje(
        destino.id,
        descripcion=descripcion,
        google_place_id=f"ChIJ-larga-{uuid.uuid4().hex}",
    )

    persistidos = db.hospedaje_repo.obtener_por_destino(destino.id)
    assert persistidos[0].descripcion == descripcion


def test_persistir_dos_hospedajes_sin_google_place_id(db):
    destino = db.crear_destino(ciudad=_ciudad_unica())
    hospedajes = [
        Hospedaje(
            nombre=f"Hospedaje sin identificador {indice}",
            tipo="hotel",
            precio_noche=100,
            calificacion=4,
            direccion="Calle de prueba",
            url_reserva=None,
            destino_id=destino.id,
            google_place_id=None,
        )
        for indice in range(2)
    ]

    ids = db.hospedaje_repo.guardar_lote(hospedajes)
    persistidos = db.hospedaje_repo.obtener_por_destino(destino.id)

    assert len(ids) == 2
    assert {hospedaje.id for hospedaje in persistidos} == set(ids)
    assert all(hospedaje.google_place_id is None for hospedaje in persistidos)


def test_google_place_id_duplicado_en_el_lote_reutiliza_la_fila(db):
    destino = db.crear_destino(ciudad=_ciudad_unica())
    google_place_id = f"ChIJ-duplicado-{uuid.uuid4().hex}"
    hospedajes = [
        Hospedaje(
            nombre=f"Hospedaje duplicado {indice}",
            tipo="hotel",
            precio_noche=100 + indice,
            calificacion=4,
            direccion="Calle de prueba",
            url_reserva=None,
            destino_id=destino.id,
            google_place_id=google_place_id,
        )
        for indice in range(2)
    ]

    ids = db.hospedaje_repo.guardar_lote(hospedajes)

    assert ids[0] == ids[1]
    with db.conexion.cursor() as cursor:
        cursor.execute(
            "SELECT COUNT(*), MAX(nombre), MAX(precio_noche) "
            "FROM hospedajes WHERE google_place_id = %s",
            (google_place_id,),
        )
        cantidad, nombre, precio = cursor.fetchone()

    assert cantidad == 1
    assert nombre == "Hospedaje duplicado 1"
    assert float(precio) == 101.0


def test_obtener_hospedajes_sin_registros(db):
    destino = db.crear_destino(ciudad=_ciudad_unica())
    assert db.hospedaje_repo.obtener_por_destino(destino.id) == []


def test_obtener_hospedajes_solo_del_destino_solicitado(db):
    destino_1 = db.crear_destino(ciudad=_ciudad_unica())
    destino_2 = db.crear_destino(ciudad=_ciudad_unica("Bogota"))
    db.crear_hospedaje(destino_1.id)
    db.crear_hospedaje(destino_2.id, nombre="Hotel 2")

    hospedajes = db.hospedaje_repo.obtener_por_destino(destino_1.id)

    assert len(hospedajes) == 1
    assert hospedajes[0].nombre == "Hotel 1"


def test_guardar_lote_con_campos_opcionales_nulos(db):
    destino = db.crear_destino(ciudad=_ciudad_unica())
    hospedaje = Hospedaje(
        nombre="Hostal",
        tipo=None,
        precio_noche=None,
        calificacion=None,
        direccion=None,
        url_reserva=None,
        destino_id=destino.id,
        google_place_id=None,
    )

    ids = db.hospedaje_repo.guardar_lote([hospedaje])

    assert isinstance(ids[0], int)
    hospedajes = db.hospedaje_repo.obtener_por_destino(destino.id)
    assert len(hospedajes) == 1
    assert hospedajes[0].nombre == "Hostal"
    assert hospedajes[0].tipo is None
    assert hospedajes[0].precio_noche is None
    assert hospedajes[0].calificacion is None
    assert hospedajes[0].direccion is None
    assert hospedajes[0].url_reserva is None
    assert hospedajes[0].google_place_id is None


def test_guardar_lote_con_destino_inexistente_lanza_error(db):
    destino = db.crear_destino(ciudad=_ciudad_unica())
    hospedaje = Hospedaje(
        nombre="Hotel 1",
        tipo="hotel",
        precio_noche=100,
        calificacion=4,
        direccion="Calle 1",
        url_reserva="https://www.hotel1.com",
        destino_id=999999,
        google_place_id=f"ChIJ-destino-inexistente-{uuid.uuid4().hex}",
    )

    with pytest.raises(psycopg2.IntegrityError):
        db.hospedaje_repo.guardar_lote([hospedaje])

    assert db.hospedaje_repo.obtener_por_destino(destino.id) == []


def test_guardar_lote_sin_destino_lanza_error(db):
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

    with pytest.raises(psycopg2.IntegrityError):
        db.hospedaje_repo.guardar_lote([hospedaje])

    with db.conexion.cursor() as cursor:
        cursor.execute(
            "SELECT COUNT(*) FROM hospedajes WHERE google_place_id = %s;",
            (google_place_id,),
        )
        assert cursor.fetchone()[0] == 0


def test_guardar_lote_vacio_no_inserta_nada(db):
    assert db.hospedaje_repo.guardar_lote([]) == []


def test_guardar_lote_es_todo_o_nada(db):
    destino = db.crear_destino(ciudad=_ciudad_unica())
    lote = [
        Hospedaje(
            nombre=f"Hotel {indice}",
            tipo="hotel",
            precio_noche=100,
            calificacion=4,
            direccion="Calle 1",
            url_reserva=f"https://www.hotel{indice}.com",
            destino_id=destino.id,
            google_place_id=f"ChIJ-lote-{uuid.uuid4().hex}-{indice}",
        )
        for indice in range(2)
    ]
    lote.append(
        Hospedaje(
            nombre="Huérfano",
            tipo="hotel",
            precio_noche=100,
            calificacion=4,
            direccion="Calle 1",
            url_reserva=None,
            destino_id=999999,
            google_place_id=f"ChIJ-lote-{uuid.uuid4().hex}-fantasma",
        )
    )

    with pytest.raises(psycopg2.IntegrityError):
        db.hospedaje_repo.guardar_lote(lote)

    assert db.hospedaje_repo.obtener_por_destino(destino.id) == []
