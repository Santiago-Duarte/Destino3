"""Adaptador SerpAPI del puerto ProveedorHoteles."""

from __future__ import annotations

from src.dominio.entidades.criterios_busqueda import CriteriosBusqueda
from src.dominio.entidades.hospedaje import Hospedaje
from src.infraestructura.persistencia.postgres.mapeadores import (
    criterios_a_especificacion,
    hospedaje_desde_legacy,
)
from src.services.buscador_serpapi import buscar_hospedajes


class ProveedorSerpApi:
    """Implementa el puerto de salida delegando en el buscador legacy."""

    def buscar(self, criterios: CriteriosBusqueda) -> list[Hospedaje]:
        encontrados = buscar_hospedajes(criterios_a_especificacion(criterios))
        return [hospedaje_desde_legacy(h) for h in encontrados]
