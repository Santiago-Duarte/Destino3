"""Tests del caso de uso BuscarHospedajes con fakes de los puertos.

Demuestran que la aplicación se puede ejercitar sin PostgreSQL, sin HTTP y sin
Gemini: solo dominio + dobles de los puertos.
"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

from src.aplicacion.casos_uso.buscar_hospedajes import BuscarHospedajes
from src.dominio.entidades.analisis_hospedaje import AnalisisHospedaje
from src.dominio.entidades.criterios_busqueda import CriteriosBusqueda
from src.dominio.entidades.destino import Destino
from src.dominio.entidades.hospedaje import Hospedaje
from src.dominio.objetos_valor.coordenadas import Coordenadas
from src.dominio.objetos_valor.moneda import Moneda
from src.dominio.objetos_valor.puntuacion import Puntuacion
from src.dominio.objetos_valor.tipos import BasePresupuesto

HOY = date(2025, 12, 1)


def _criterios(**cambios) -> CriteriosBusqueda:
    datos = dict(
        ciudad="Medellin",
        pais="Colombia",
        fecha_entrada=HOY + timedelta(days=10),
        fecha_salida=HOY + timedelta(days=13),
        adultos=2,
        ninos=0,
        mascotas=False,
        presupuesto_monto=Decimal("100"),
        moneda=Moneda("USD"),
        base_presupuesto=BasePresupuesto.NOCHE,
    )
    datos.update(cambios)
    return CriteriosBusqueda(**datos)


def _hospedaje(nombre: str, precio: str, **cambios) -> Hospedaje:
    datos = dict(
        nombre=nombre,
        tipo="hotel",
        destino_id=1,
        precio_noche=Decimal(precio),
        precio_total=Decimal(precio) * 3,
        moneda=Moneda("USD"),
        precio_con_impuestos=True,
        precio_noches=3,
        latitud=6.24,
        longitud=-75.58,
    )
    datos.update(cambios)
    return Hospedaje(**datos)


class ProveedorFake:
    def __init__(self, hospedajes: list[Hospedaje]) -> None:
        self._hospedajes = hospedajes

    def buscar(
        self, criterios: CriteriosBusqueda, destino_id: int
    ) -> list[Hospedaje]:
        self.destino_id = destino_id
        return list(self._hospedajes)


class RepositorioHospedajesFake:
    def __init__(self) -> None:
        self.guardados: list[Hospedaje] = []

    def guardar_lote(self, hospedajes: list[Hospedaje]) -> list[int]:
        self.guardados.extend(hospedajes)
        inicio = 100
        return [inicio + i for i in range(len(hospedajes))]

    def obtener_por_destino(self, destino_id: int) -> list[Hospedaje]:
        return []


class RepositorioDestinosFake:
    def __init__(self, destino: Destino | None) -> None:
        self._destino = destino

    def guardar(self, destino: Destino) -> Destino:
        destino.id = destino.id or 1
        return destino

    def obtener_por_ciudad_pais(self, ciudad: str, pais: str) -> Destino | None:
        return self._destino

    def obtener_o_crear(self, destino: Destino) -> Destino:
        if self._destino is not None:
            return self._destino
        destino.id = 1
        return destino

    def actualizar_coordenadas(self, destino_id: int, latitud: float, longitud: float) -> None:
        pass

    def actualizar_coordenadas_referencia(
        self, destino_id: int, latitud: float, longitud: float, punto_referencia: str
    ) -> None:
        pass


class RepositorioAnalisisFake:
    def __init__(self) -> None:
        self.guardados: list = []

    def guardar_lote(self, analisis: list) -> list[int]:
        self.guardados.extend(analisis)
        return [200 + i for i in range(len(analisis))]

    def obtener_por_hospedajes(self, hospedaje_ids: list[int]) -> dict:
        return {}


class AnalizadorFake:
    def analizar(self, hospedajes: list[Hospedaje]) -> list[AnalisisHospedaje]:
        return [
            AnalisisHospedaje(
                hospedaje_id=h.id or 0,
                resumen_ejecutivo=f"Resumen de {h.nombre}",
                puntos_fuertes="Cerca del metro",
                puntos_debiles="Pocas amenidades",
            )
            for h in hospedajes
        ]


class PuntuadorFake:
    def __init__(self, puntajes: dict[str, tuple[int, int]]) -> None:
        self._puntajes = puntajes

    def puntuar(self, hospedajes, analisis, criterios) -> list[Puntuacion]:
        resultado = []
        for h in hospedajes:
            calidad, cumplimiento = self._puntajes.get(h.nombre, (5, 5))
            resultado.append(
                Puntuacion(
                    hospedaje_id=h.id or 0,
                    score_calidad=calidad,
                    score_cumplimiento=cumplimiento,
                    requisitos_cumplidos=["presupuesto"] if cumplimiento >= 7 else [],
                    requisitos_faltantes=[] if cumplimiento >= 7 else ["preferencias"],
                )
            )
        return resultado


class GeocodificadorFake:
    def geocodificar(self, ciudad: str, pais: str = "") -> tuple[float, float] | None:
        return (6.24, -75.58)

    def geocodificar_punto(self, punto: str, ciudad: str, pais: str = "") -> tuple[float, float] | None:
        return (6.25, -75.57)


def _caso_de_uso(
    hospedajes: list[Hospedaje],
    *,
    destino: Destino | None = None,
    puntajes: dict[str, tuple[int, int]] | None = None,
) -> BuscarHospedajes:
    return BuscarHospedajes(
        proveedor_hoteles=ProveedorFake(hospedajes),
        repositorio_hospedajes=RepositorioHospedajesFake(),
        repositorio_destinos=RepositorioDestinosFake(destino),
        repositorio_analisis=RepositorioAnalisisFake(),
        analizador=AnalizadorFake(),
        puntuador=PuntuadorFake(puntajes or {}),
        geocodificador=GeocodificadorFake(),
    )


def test_sin_hospedajes_devuelve_resultado_vacio() -> None:
    caso = _caso_de_uso([])
    resultado = caso.buscar(_criterios())
    assert resultado.candidatos == []
    assert resultado.sin_precio == []


def test_flujo_completo_persiste_analiza_y_rankear() -> None:
    hospedajes = [
        _hospedaje("Hotel A", "50"),
        _hospedaje("Hotel B", "80"),
        _hospedaje("Hotel C", "120"),
    ]
    caso = _caso_de_uso(
        hospedajes,
        destino=Destino(ciudad="Medellin", pais="Colombia", id=1,
                        centro=Coordenadas(6.24, -75.58)),
        puntajes={"Hotel A": (8, 10), "Hotel B": (9, 6), "Hotel C": (7, 9)},
    )
    resultado = caso.buscar(_criterios())

    # Hotel C (120/noche) queda fuera del presupuesto de 100/noche.
    nombres = [c.hospedaje.nombre for c in resultado.candidatos]
    assert nombres == ["Hotel A", "Hotel B"]
    assert resultado.descartados_por_filtros == 1

    # Los hospedajes persistidos reciben id.
    assert all(c.hospedaje.id is not None for c in resultado.candidatos)
    # Todos los candidatos tienen análisis y puntaje.
    assert all(c.analisis is not None for c in resultado.candidatos)
    assert all(c.score_cumplimiento is not None for c in resultado.candidatos)
    # Distancias calculadas desde el centro.
    assert resultado.candidatos[0].hospedaje.distancia_km is not None
    assert resultado.especificacion.punto_referencia_usado == "centro de la ciudad"


def test_sin_precio_no_entra_al_top_pero_se_lista() -> None:
    hospedajes = [
        _hospedaje("Con precio", "50"),
        _hospedaje("Sin tarifa", "1", precio_noche=None, precio_total=None),
    ]
    caso = _caso_de_uso(hospedajes, destino=Destino(ciudad="Medellin", id=1))
    resultado = caso.buscar(_criterios())

    assert [c.hospedaje.nombre for c in resultado.candidatos] == ["Con precio"]
    assert [h.nombre for h in resultado.sin_precio] == ["Sin tarifa"]


class GeocodificadorPuntoFalle:
    def geocodificar(self, ciudad: str, pais: str = "") -> tuple[float, float] | None:
        return (6.24, -75.58)

    def geocodificar_punto(self, punto: str, ciudad: str, pais: str = "") -> tuple[float, float] | None:
        return None


def test_punto_referencia_no_geocodificado_aborta_sin_persistir_ni_puntuar() -> None:
    import pytest

    from src.dominio.excepciones import PuntoReferenciaNoResueltoError

    hospedajes = [_hospedaje("Hotel A", "50")]
    repo_hospedajes = RepositorioHospedajesFake()
    caso = BuscarHospedajes(
        proveedor_hoteles=ProveedorFake(hospedajes),
        repositorio_hospedajes=repo_hospedajes,
        repositorio_destinos=RepositorioDestinosFake(
            Destino(ciudad="Medellin", pais="Colombia", id=1,
                    centro=Coordenadas(6.24, -75.58))
        ),
        repositorio_analisis=RepositorioAnalisisFake(),
        analizador=AnalizadorFake(),
        puntuador=PuntuadorFake({}),
        geocodificador=GeocodificadorPuntoFalle(),
    )

    with pytest.raises(PuntoReferenciaNoResueltoError) as contexto:
        caso.buscar(_criterios(
            punto_referencia="Aeropuerto Palonegro",
            max_distancia_km=5.0,
        ))

    assert "Aeropuerto Palonegro" in str(contexto.value)
    assert repo_hospedajes.guardados == []


def test_resultado_expone_desglose_de_descartes() -> None:
    hospedajes = [
        _hospedaje("Sin distancia", "50", latitud=None, longitud=None),
        _hospedaje("Lejos", "50", latitud=10.0, longitud=-75.0),
        _hospedaje("Caro", "150", latitud=6.25, longitud=-75.57),
    ]
    caso = _caso_de_uso(
        hospedajes,
        destino=Destino(ciudad="Medellin", pais="Colombia", id=1,
                        centro=Coordenadas(6.24, -75.58)),
    )

    resultado = caso.buscar(_criterios(
        presupuesto_monto=Decimal("100"),
        punto_referencia="Parque",
        max_distancia_km=2.0,
    ))

    assert resultado.candidatos == []
    assert resultado.hoteles_encontrados == 3
    assert resultado.descartados_por_filtros == 3
    assert resultado.descartes_por_motivo == {
        "distancia no verificable": 1,
        "fuera de la distancia máxima": 1,
        "fuera de presupuesto": 1,
    }


class ProveedorQueNoDebeLlamarse:
    def buscar(self, criterios: CriteriosBusqueda, destino_id: int):
        raise AssertionError("No debe consultar el proveedor si el punto no se resuelve")


def test_punto_no_resuelto_aborta_antes_de_consultar_proveedor() -> None:
    import pytest

    from src.dominio.excepciones import PuntoReferenciaNoResueltoError

    caso = BuscarHospedajes(
        proveedor_hoteles=ProveedorQueNoDebeLlamarse(),
        repositorio_hospedajes=RepositorioHospedajesFake(),
        repositorio_destinos=RepositorioDestinosFake(
            Destino(ciudad="Bucaramanga", pais="Colombia", id=1,
                    centro=Coordenadas(7.12, -73.12))
        ),
        repositorio_analisis=RepositorioAnalisisFake(),
        analizador=AnalizadorFake(),
        puntuador=PuntuadorFake({}),
        geocodificador=GeocodificadorPuntoFalle(),
    )

    with pytest.raises(PuntoReferenciaNoResueltoError):
        caso.buscar(_criterios(
            ciudad="Bucaramanga",
            punto_referencia="Aeropuerto Palonegro",
        ))
