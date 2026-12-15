"""Tests de los adaptadores de infraestructura.

Verifican la traducción dominio <-> legacy en el borde y que cada adaptador
delega en el servicio legacy con los argumentos correctos.
"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from types import SimpleNamespace

from src.dominio.entidades.criterios_busqueda import CriteriosBusqueda
from src.dominio.entidades.destino import Destino
from src.dominio.entidades.hospedaje import Hospedaje
from src.dominio.objetos_valor.coordenadas import Coordenadas
from src.dominio.objetos_valor.moneda import Moneda
from src.infraestructura.persistencia.postgres.mapeadores import (
    criterios_a_especificacion,
    criterios_desde_especificacion,
    destino_a_legacy,
    destino_desde_legacy,
    hospedaje_a_legacy,
    hospedaje_desde_legacy,
)
from src.infraestructura.persistencia.postgres.repositorio_analisis import (
    RepositorioAnalisisPostgres,
)
from src.infraestructura.persistencia.postgres.repositorio_destinos import (
    RepositorioDestinosPostgres,
)
from src.infraestructura.persistencia.postgres.repositorio_hospedajes import (
    RepositorioHospedajesPostgres,
)
from src.infraestructura.proveedores.gemini.adaptador_evaluador import EvaluadorGemini
from src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles import (
    ProveedorSerpApi,
)
from src.models.busqueda import EspecificacionBusqueda
from src.models.destino import Destino as DestinoLegacy
from src.models.hospedaje import Hospedaje as HospedajeLegacy

HOY = date(2025, 12, 1)


def _criterios() -> CriteriosBusqueda:
    return CriteriosBusqueda(
        ciudad="Medellin",
        pais="Colombia",
        fecha_entrada=HOY + timedelta(days=10),
        fecha_salida=HOY + timedelta(days=13),
        adultos=2,
        ninos=0,
        mascotas=False,
        presupuesto_monto=Decimal("100"),
        moneda=Moneda("USD"),
        preferencias="cerca del metro",
    )


def _hospedaje_dominio() -> Hospedaje:
    return Hospedaje(
        nombre="Hotel A",
        tipo="hotel",
        destino_id=1,
        id=7,
        precio_noche=Decimal("50"),
        precio_total=Decimal("150"),
        moneda=Moneda("USD"),
        precio_con_impuestos=True,
        precio_noches=3,
        calificacion=4.5,
        estrellas=4,
        url_reserva="https://hotel.example",
        latitud=6.24,
        longitud=-75.58,
    )


class TestMapeadores:
    def test_criterios_a_especificacion_conserva_campos(self) -> None:
        espec = criterios_a_especificacion(_criterios())
        assert isinstance(espec, EspecificacionBusqueda)
        assert espec.ciudad == "Medellin"
        assert espec.moneda == "USD"
        assert espec.presupuesto_monto == Decimal("100")
        assert espec.preferencias == "cerca del metro"

    def test_criterios_ida_y_vuelta(self) -> None:
        original = _criterios()
        vuelta = criterios_desde_especificacion(criterios_a_especificacion(original))
        assert vuelta.ciudad == original.ciudad
        assert vuelta.moneda == original.moneda
        assert vuelta.fecha_entrada == original.fecha_entrada
        assert vuelta.presupuesto_monto == original.presupuesto_monto

    def test_hospedaje_ida_y_vuelta(self) -> None:
        original = _hospedaje_dominio()
        vuelta = hospedaje_desde_legacy(hospedaje_a_legacy(original))
        assert vuelta.nombre == original.nombre
        assert vuelta.id == original.id
        assert vuelta.precio_noche == original.precio_noche
        assert vuelta.precio_total == original.precio_total
        assert vuelta.moneda == original.moneda
        assert vuelta.estrellas == original.estrellas
        assert vuelta.coordenadas() == original.coordenadas()

    def test_hospedaje_a_legacy_usa_codigo_de_moneda(self) -> None:
        legacy = hospedaje_a_legacy(_hospedaje_dominio())
        assert isinstance(legacy, HospedajeLegacy)
        assert legacy.moneda == "USD"

    def test_destino_ida_y_vuelta(self) -> None:
        original = Destino(
            ciudad="Medellin",
            pais="Colombia",
            id=3,
            centro=Coordenadas(6.24, -75.58),
            referencia=Coordenadas(6.25, -75.57),
            punto_referencia_usado="metro",
        )
        vuelta = destino_desde_legacy(destino_a_legacy(original))
        assert vuelta.ciudad == original.ciudad
        assert vuelta.id == original.id
        assert vuelta.centro == original.centro
        assert vuelta.referencia == original.referencia
        assert vuelta.punto_referencia_usado == "metro"


class _RepositorioHospedajesFake:
    def __init__(self) -> None:
        self.recibidos: list[HospedajeLegacy] = []

    def guardar_lote(self, hospedajes):
        self.recibidos.extend(hospedajes)
        return list(range(1, len(hospedajes) + 1))

    def obtener_por_destino(self, destino_id):
        return [hospedaje_a_legacy(_hospedaje_dominio())]


class TestRepositorioHospedajesAdaptador:
    def test_guardar_lote_traduce_a_legacy(self) -> None:
        fake = _RepositorioHospedajesFake()
        adaptador = RepositorioHospedajesPostgres(repositorio=fake)  # type: ignore[arg-type]
        ids = adaptador.guardar_lote([_hospedaje_dominio()])
        assert ids == [1]
        assert isinstance(fake.recibidos[0], HospedajeLegacy)

    def test_obtener_por_destino_devuelve_dominio(self) -> None:
        fake = _RepositorioHospedajesFake()
        adaptador = RepositorioHospedajesPostgres(repositorio=fake)  # type: ignore[arg-type]
        encontrados = adaptador.obtener_por_destino(1)
        assert encontrados and isinstance(encontrados[0], Hospedaje)


class _RepositorioDestinosFake:
    def __init__(self, destino: DestinoLegacy | None) -> None:
        self._destino = destino
        self.coordenadas: tuple[int, float, float] | None = None

    def guardar(self, destino):
        return 1

    def obtener_por_ciudad_pais(self, ciudad, pais):
        return self._destino

    def obtener_o_crear(self, destino):
        return 1

    def actualizar_coordenadas(self, destino_id, latitud, longitud):
        self.coordenadas = (destino_id, latitud, longitud)

    def actualizar_coordenadas_referencia(self, destino_id, latitud, longitud, punto):
        pass


class TestRepositorioDestinosAdaptador:
    def test_obtener_convierte_a_dominio(self) -> None:
        legacy = DestinoLegacy(
            ciudad="Medellin", pais="Colombia", id=1,
            latitud=6.24, longitud=-75.58,
        )
        fake = _RepositorioDestinosFake(legacy)
        adaptador = RepositorioDestinosPostgres(repositorio=fake)  # type: ignore[arg-type]
        destino = adaptador.obtener_por_ciudad_pais("Medellin", "Colombia")
        assert destino is not None
        assert destino.centro == Coordenadas(6.24, -75.58)

    def test_actualizar_coordenadas_delega(self) -> None:
        fake = _RepositorioDestinosFake(None)
        adaptador = RepositorioDestinosPostgres(repositorio=fake)  # type: ignore[arg-type]
        adaptador.actualizar_coordenadas(1, 6.24, -75.58)
        assert fake.coordenadas == (1, 6.24, -75.58)


class _RepositorioAnalisisFake:
    def guardar_lote(self, analisis):
        return list(range(1, len(analisis) + 1))

    def obtener_por_hospedajes(self, ids):
        from src.models.analisis import Analisis

        return {1: Analisis("res", "fue", "deb", 1, id=9)}


class TestRepositorioAnalisisAdaptador:
    def test_obtener_convierte_a_dominio(self) -> None:
        adaptador = RepositorioAnalisisPostgres(
            repositorio=_RepositorioAnalisisFake()  # type: ignore[arg-type]
        )
        guardados = adaptador.obtener_por_hospedajes([1])
        assert guardados[1].resumen_ejecutivo == "res"
        assert guardados[1].id == 9


class TestProveedorSerpApi:
    def test_convierte_legacy_a_dominio(self, monkeypatch) -> None:
        legacy = hospedaje_a_legacy(_hospedaje_dominio())

        monkeypatch.setattr(
            "src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.buscar_hospedajes",
            lambda espec: [legacy],
        )
        encontrados = ProveedorSerpApi().buscar(_criterios())
        assert len(encontrados) == 1
        assert isinstance(encontrados[0], Hospedaje)
        assert encontrados[0].nombre == "Hotel A"


class _EvaluadorFake:
    def analizar(self, hospedajes):
        return SimpleNamespace(
            analisis=[
                SimpleNamespace(
                    hospedaje_id=h.id,
                    resumen_ejecutivo=f"Resumen {h.nombre}",
                    puntos_fuertes="F",
                    puntos_debiles="D",
                )
                for h in hospedajes
            ]
        )

    def puntuar(self, hospedajes, analisis, espec):
        return SimpleNamespace(
            puntuaciones=[
                SimpleNamespace(
                    hospedaje_id=h.id,
                    score_calidad=8,
                    score_cumplimiento=9,
                    requisitos_cumplidos=["x"],
                    requisitos_faltantes=[],
                )
                for h in hospedajes
            ]
        )


class TestEvaluadorGemini:
    def test_analizar_devuelve_dtos(self) -> None:
        adaptador = EvaluadorGemini(evaluador=_EvaluadorFake())  # type: ignore[arg-type]
        dtos = adaptador.analizar([_hospedaje_dominio()])
        assert dtos[0].hospedaje_id == 7
        assert dtos[0].resumen_ejecutivo == "Resumen Hotel A"

    def test_puntuar_devuelve_dtos(self) -> None:
        from src.aplicacion.puertos.salida.analizador_hospedajes import (
            AnalisisHospedajeDTO,
        )

        adaptador = EvaluadorGemini(evaluador=_EvaluadorFake())  # type: ignore[arg-type]
        analisis = {7: AnalisisHospedajeDTO(7, "r", "f", "d")}
        dtos = adaptador.puntuar([_hospedaje_dominio()], analisis, _criterios())
        assert dtos[0].score_cumplimiento == 9
        assert dtos[0].requisitos_cumplidos == ["x"]
