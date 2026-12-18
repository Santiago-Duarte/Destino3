"""Tests de los adaptadores de infraestructura.

Verifican el adaptador SerpAPI.
"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

import pytest

from src.dominio.entidades.criterios_busqueda import CriteriosBusqueda
from src.dominio.entidades.hospedaje import Hospedaje
from src.dominio.objetos_valor.moneda import Moneda
from src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles import (
    ProveedorSerpApi,
)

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


class TestProveedorSerpApi:
    def test_buscar_devuelve_entidades_dominio(self, monkeypatch: pytest.MonkeyPatch) -> None:
        # Mock the internal _pedir_pagina to return fake properties
        propiedades_fake = [{
            "name": "Hotel A",
            "type": "hotel",
            "property_token": "token123",
            "overall_rating": 4.5,
            "description": "Nice hotel",
            "address": "Calle 1",
            "link": "https://hotel.example",
            "gps_coordinates": {"latitude": 6.24, "longitude": -75.58},
            "extracted_hotel_class": 4,
            "amenities": ["Free breakfast"],
            "reviews": 100,
            "rate_per_night": {"extracted_after_taxes_fees": 50.0},
            "total_rate": {"extracted_after_taxes_fees": 150.0},
        }]

        def mock_pedir_pagina(parametros):
            return {"properties": propiedades_fake}

        monkeypatch.setattr(
            "src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles._pedir_pagina",
            mock_pedir_pagina,
        )

        encontrados = ProveedorSerpApi().buscar(_criterios(), destino_id=1)
        assert len(encontrados) == 1
        assert isinstance(encontrados[0], Hospedaje)
        assert encontrados[0].nombre == "Hotel A"
