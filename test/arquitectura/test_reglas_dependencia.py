"""Regla de dependencias de la arquitectura hexagonal.

El dominio debe ser puro: no puede importar frameworks, SDKs de proveedores,
drivers de base de datos, lectura de entorno ni módulos de infraestructura
o presentación. Estos tests congelan esa frontera desde la Fase 0 y deben
seguir pasando tras cada fase del refactor.
"""

from __future__ import annotations

import ast
import importlib
from pathlib import Path

import pytest

RAIZ_SRC = Path(__file__).resolve().parents[2] / "src"

# Módulos (paquetes raíz importables) prohibidos dentro de `dominio/`.
_MODULOS_PROHIBIDOS = {
    "pydantic",
    "requests",
    "psycopg2",
    "google",
    "dotenv",
    "os",
    "src.config",
    "src.infraestructura",
    "src.presentacion",
    "src.aplicacion.puertos",  # el dominio no conoce los puertos; son de aplicación
}


def _modulos_importados(archivo: Path) -> set[str]:
    """Devuelve los módulos absolutos importados en `archivo`."""
    try:
        tree = ast.parse(archivo.read_text(encoding="utf-8"))
    except SyntaxError:
        return set()

    importados: set[str] = set()
    for nodo in ast.walk(tree):
        if isinstance(nodo, ast.Import):
            for alias in nodo.names:
                importados.add(alias.name.split(".")[0])
        elif isinstance(nodo, ast.ImportFrom):
            if nodo.module is None:
                continue
            if nodo.level and nodo.level > 0:
                # Import relativo: resolver contra la ubicación del archivo.
                base = archivo.relative_to(RAIZ_SRC).with_suffix("")
                partes = base.parts[: -nodo.level] if nodo.level <= len(base.parts) else ()
                modulo_absoluto = ".".join([*partes, nodo.module]) if nodo.module else ".".join(partes)
                importados.add(modulo_absoluto)
            else:
                importados.add(nodo.module)
    return importados


def _empieza_con_alguno(modulo: str, prohibidos: set[str]) -> str | None:
    for prohibido in prohibidos:
        if modulo == prohibido or modulo.startswith(prohibido + "."):
            return prohibido
    return None


@pytest.fixture(scope="module")
def archivos_dominio() -> list[Path]:
    return sorted((RAIZ_SRC / "dominio").rglob("*.py"))


def test_dominio_no_importa_modulos_prohibidos(archivos_dominio: list[Path]) -> None:
    """Ningún archivo de `dominio/` puede importar un módulo prohibido."""
    # Por ahora el dominio aún no tiene archivos de implementación;
    # cuando los tenga en la Fase 1, este test los vigila.
    assert archivos_dominio, "debe existir al menos un archivo en dominio/"

    violaciones: list[str] = []
    for archivo in archivos_dominio:
        if archivo.name == "__init__.py":
            continue
        for modulo in _modulos_importados(archivo):
            prohibido = _empieza_con_alguno(modulo, _MODULOS_PROHIBIDOS)
            if prohibido is not None:
                violaciones.append(
                    f"{archivo.relative_to(RAIZ_SRC)} importa '{modulo}' (prohibido: {prohibido})"
                )
    assert not violaciones, "Dominio con dependencias prohibidas:\n" + "\n".join(violaciones)


def test_dominio_es_importable_sin_env() -> None:
    """Cargar el paquete `dominio` no debe requerir variables de entorno ni .env."""
    importlib.import_module("src.dominio")


# La aplicación puede usar dominio y sus propios puertos, pero no implementaciones
# concretas de infraestructura ni frameworks externos.
_MODULOS_PROHIBIDOS_APLICACION = {
    "pydantic",
    "requests",
    "psycopg2",
    "google",
    "dotenv",
    "src.config",
    "src.infraestructura",
    "src.presentacion",
    "src.services",
    "src.repositories",
    "src.orchestrator",
}


@pytest.fixture(scope="module")
def archivos_aplicacion() -> list[Path]:
    return sorted((RAIZ_SRC / "aplicacion").rglob("*.py"))


def test_aplicacion_no_importa_infraestructura(archivos_aplicacion: list[Path]) -> None:
    """`aplicacion/` solo depende de dominio y de sus puertos."""
    violaciones: list[str] = []
    for archivo in archivos_aplicacion:
        if archivo.name == "__init__.py":
            continue
        for modulo in _modulos_importados(archivo):
            prohibido = _empieza_con_alguno(modulo, _MODULOS_PROHIBIDOS_APLICACION)
            if prohibido is not None:
                violaciones.append(
                    f"{archivo.relative_to(RAIZ_SRC)} importa '{modulo}' (prohibido: {prohibido})"
                )
    assert not violaciones, "Aplicación con dependencias prohibidas:\n" + "\n".join(violaciones)
