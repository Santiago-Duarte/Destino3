"""Prueba de humo de la pila hexagonal completa.

Ensambla el caso de uso con los adaptadores reales de infraestructura y dobles
solo en el borde legacy (proveedor, repositorios y evaluador). Demuestra que el
flujo dominio -> puertos -> adaptadores funciona de punta a punta.
"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

from src.aplicacion.casos_uso.buscar_hospedajes import BuscarHospedajes
from src.dominio.entidades.criterios_busqueda import CriteriosBusqueda
from src.dominio.objetos_valor.moneda import Moneda
from src.infraestructura.persistencia.postgres.mapeadores import (
    hospedaje_a_legacy,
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

HOY = date(2025, 12, 1)


class _LegacyHospedajes:
    def guardar_lote(self, hospedajes):
        return list(range(1, len(hospedajes) + 1))

    def obtener_por_destino(self, destino_id):
        return []


class _LegacyDestinos:
    def guardar(self, destino):
        return 1

    def obtener_por_ciudad_pais(self, ciudad, pais):
        return None

    def obtener_o_crear(self, destino):
        return 1

    def actualizar_coordenadas(self, destino_id, latitud, longitud):
        pass

    def actualizar_coordenadas_referencia(self, destino_id, latitud, longitud, punto):
        pass


class _LegacyAnalisis:
    def guardar_lote(self, analisis):
        return list(range(100, 100 + len(analisis)))

    def obtener_por_hospedajes(self, ids):
        return {}


class _Evaluador:
    def analizar(self, hospedajes):
        from types import SimpleNamespace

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
        from types import SimpleNamespace

        return SimpleNamespace(
            puntuaciones=[
                SimpleNamespace(
                    hospedaje_id=h.id,
                    score_calidad=8,
                    score_cumplimiento=10 if i == 0 else 6,
                    requisitos_cumplidos=["presupuesto"],
                    requisitos_faltantes=[],
                )
                for i, h in enumerate(hospedajes)
            ]
        )


class _Geocodificador:
    def geocodificar(self, ciudad, pais=""):
        return (6.24, -75.58)

    def geocodificar_punto(self, punto, ciudad, pais=""):
        return (6.25, -75.57)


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
    )


def test_pila_hexagonal_completa(monkeypatch) -> None:
    from src.dominio.entidades.hospedaje import Hospedaje

    def _legacy(nombre: str, precio: str) -> object:
        return hospedaje_a_legacy(
            Hospedaje(
                nombre=nombre,
                tipo="hotel",
                destino_id=1,
                precio_noche=Decimal(precio),
                precio_total=Decimal(precio) * 3,
                moneda=Moneda("USD"),
                precio_con_impuestos=True,
                precio_noches=3,
            )
        )

    monkeypatch.setattr(
        "src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles.buscar_hospedajes",
        lambda espec: [_legacy("Hotel A", "50"), _legacy("Hotel B", "80")],
    )

    caso = BuscarHospedajes(
        proveedor_hoteles=ProveedorSerpApi(),
        repositorio_hospedajes=RepositorioHospedajesPostgres(
            repositorio=_LegacyHospedajes()  # type: ignore[arg-type]
        ),
        repositorio_destinos=RepositorioDestinosPostgres(
            repositorio=_LegacyDestinos()  # type: ignore[arg-type]
        ),
        repositorio_analisis=RepositorioAnalisisPostgres(
            repositorio=_LegacyAnalisis()  # type: ignore[arg-type]
        ),
        analizador=EvaluadorGemini(evaluador=_Evaluador()),  # type: ignore[arg-type]
        puntuador=EvaluadorGemini(evaluador=_Evaluador()),  # type: ignore[arg-type]
        geocodificador=_Geocodificador(),
    )

    resultado = caso.buscar(_criterios())

    assert len(resultado.candidatos) == 2
    assert all(c.hospedaje.id is not None for c in resultado.candidatos)
    assert all(c.analisis is not None for c in resultado.candidatos)
    assert resultado.candidatos[0].hospedaje.nombre == "Hotel A"
    assert resultado.candidatos[0].score_cumplimiento == 10
