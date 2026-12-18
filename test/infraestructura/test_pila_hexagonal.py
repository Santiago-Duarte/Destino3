"""Prueba de humo de la pila hexagonal completa (integración).

Ensambla el caso de uso con los adaptadores reales de infraestructura y dobles
solo en el borde externo (proveedor, evaluador). Demuestra que el flujo
dominio -> puertos -> adaptadores funciona de punta a punta.

Requiere base de datos real: ejecutar con REQUIRE_DB_TESTS=1
"""

from __future__ import annotations

import os
from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import Mock

import pytest

from src.aplicacion.casos_uso.buscar_hospedajes import BuscarHospedajes
from src.dominio.entidades.criterios_busqueda import CriteriosBusqueda
from src.dominio.objetos_valor.moneda import Moneda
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
from src.infraestructura.proveedores.gemini.cliente import ClienteGemini
from src.infraestructura.proveedores.gemini.schemas import (
    AnalisisIAOutput,
    LoteAnalisisIA,
    LotePuntuacionesIA,
    PuntuacionIAOutput,
)
from src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles import (
    ProveedorSerpApi,
)

# Saltar si no hay BD de test configurada
pytestmark = pytest.mark.skipif(
    not os.getenv("REQUIRE_DB_TESTS"),
    reason="Requiere base de datos de test (REQUIRE_DB_TESTS=1)",
)

HOY = date(2025, 12, 1)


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


def _cliente_evaluador_fake() -> Mock:
    """Cliente fake que devuelve respuestas predefinidas."""
    cliente = Mock(spec=ClienteGemini)

    def generar_analisis(prompt, schema, operacion, hospedaje_ids=None):
        if operacion == "analizar":
            ids = hospedaje_ids or {1, 2}
            return LoteAnalisisIA(
                analisis=[
                    AnalisisIAOutput(
                        hospedaje_id=id_,
                        resumen_ejecutivo=f"Resumen Hotel {id_}",
                        puntos_fuertes="F",
                        puntos_debiles="D",
                    )
                    for id_ in sorted(ids)
                ]
            )
        elif operacion == "puntuar":
            ids = hospedaje_ids or {1, 2}
            return LotePuntuacionesIA(
                puntuaciones=[
                    PuntuacionIAOutput(
                        hospedaje_id=id_,
                        score_calidad=8,
                        score_cumplimiento=10 if i == 0 else 6,
                        requisitos_cumplidos=["presupuesto"],
                        requisitos_faltantes=[],
                    )
                    for i, id_ in enumerate(sorted(ids))
                ]
            )
        raise ValueError(f"Operación desconocida: {operacion}")

    cliente.generar.side_effect = generar_analisis
    return cliente


def test_pila_hexagonal_completa(monkeypatch) -> None:

    evaluador = EvaluadorGemini(cliente=_cliente_evaluador_fake())

    # Mock the internal _pedir_pagina to return fake properties
    def _propiedad_fake(nombre: str, precio: str) -> dict:
        return {
            "name": nombre,
            "type": "hotel",
            "property_token": f"token-{nombre}",
            "overall_rating": 4.5,
            "description": "Nice hotel",
            "address": "Calle 1",
            "link": "https://hotel.example",
            "gps_coordinates": {"latitude": 6.24, "longitude": -75.58},
            "extracted_hotel_class": 4,
            "amenities": ["Free breakfast"],
            "reviews": 100,
            "rate_per_night": {"extracted_after_taxes_fees": float(precio)},
            "total_rate": {"extracted_after_taxes_fees": float(precio) * 3},
        }

    propiedades_fake = [_propiedad_fake("Hotel A", "50"), _propiedad_fake("Hotel B", "80")]

    def mock_pedir_pagina(parametros):
        return {"properties": propiedades_fake}

    monkeypatch.setattr(
        "src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles._pedir_pagina",
        mock_pedir_pagina,
    )

    caso = BuscarHospedajes(
        proveedor_hoteles=ProveedorSerpApi(),
        repositorio_hospedajes=RepositorioHospedajesPostgres(),
        repositorio_destinos=RepositorioDestinosPostgres(),
        repositorio_analisis=RepositorioAnalisisPostgres(),
        analizador=evaluador,
        puntuador=evaluador,
        geocodificador=_Geocodificador(),
    )

    resultado = caso.buscar(_criterios())

    assert len(resultado.candidatos) == 2
    assert all(c.hospedaje.id is not None for c in resultado.candidatos)
    assert all(c.analisis is not None for c in resultado.candidatos)
    assert resultado.candidatos[0].hospedaje.nombre == "Hotel A"
    assert resultado.candidatos[0].score_cumplimiento == 10
