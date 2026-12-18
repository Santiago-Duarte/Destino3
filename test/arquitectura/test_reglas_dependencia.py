"""Regla de dependencias de la arquitectura hexagonal.

El dominio debe ser puro: no puede importar frameworks, SDKs de proveedores,
drivers de base de datos, lectura de entorno ni módulos de infraestructura
o presentación. Esto incluye importaciones dinámicas con ``importlib`` o
``__import__``. Estos tests congelan esa frontera desde la Fase 0 y deben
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


def _modulos_importados_de_codigo(
    codigo: str, archivo: Path | None = None
) -> set[str]:
    """Devuelve los módulos importados estática o dinámicamente en `codigo`."""
    try:
        tree = ast.parse(codigo)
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
            if nodo.level and nodo.level > 0 and archivo is not None:
                # Import relativo: resolver contra la ubicación del archivo.
                base = archivo.relative_to(RAIZ_SRC).with_suffix("")
                partes = (
                    base.parts[: -nodo.level]
                    if nodo.level <= len(base.parts)
                    else ()
                )
                modulo_absoluto = (
                    ".".join([*partes, nodo.module]) if nodo.module else ".".join(partes)
                )
                importados.add(modulo_absoluto)
            else:
                importados.add(nodo.module)
        elif isinstance(nodo, ast.Call):
            importados.update(_modulos_importados_dinamicamente(nodo))
    return importados


def _modulos_importados_dinamicamente(nodo: ast.Call) -> set[str]:
    """Extrae el módulo literal de ``importlib.import_module`` / ``__import__``."""
    func = nodo.func
    es_import_lib = isinstance(func, ast.Attribute) and func.attr == "import_module"
    es_import_directo = (
        isinstance(func, ast.Name) and func.id in {"__import__", "import_module"}
    )
    es_builtins = (
        isinstance(func, ast.Attribute)
        and func.attr == "__import__"
        and isinstance(func.value, ast.Name)
        and func.value.id == "builtins"
    )
    if not (es_import_lib or es_import_directo or es_builtins):
        return set()
    if not nodo.args:
        return set()
    argumento = nodo.args[0]
    if isinstance(argumento, ast.Constant) and isinstance(argumento.value, str):
        return {argumento.value}
    return set()


def _modulos_importados(archivo: Path) -> set[str]:
    """Devuelve los módulos absolutos importados en `archivo`."""
    return _modulos_importados_de_codigo(
        archivo.read_text(encoding="utf-8"), archivo
    )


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
    """`aplicacion/` solo depende de dominio y de sus propios puertos."""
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


def test_detecta_importlib_e_import_dinamico_a_modulos_prohibidos() -> None:
    codigo = (
        "import importlib\n"
        "from importlib import import_module\n"
        'importlib.import_module("src.infraestructura.proveedores.gemini")\n'
        'import_module("src.config.settings")\n'
        '__import__("src.infraestructura.configuracion.contenedor")\n'
    )

    modulos = _modulos_importados_de_codigo(codigo)

    prohibidos = {
        modulo
        for modulo in modulos
        if _empieza_con_alguno(modulo, _MODULOS_PROHIBIDOS_APLICACION)
    }
    assert prohibidos == {
        "src.infraestructura.proveedores.gemini",
        "src.config.settings",
        "src.infraestructura.configuracion.contenedor",
    }


def test_importlib_dinamico_en_aplicacion_o_dominio_seria_violacion() -> None:
    assert _empieza_con_alguno(
        "src.infraestructura.x", _MODULOS_PROHIBIDOS_APLICACION
    ) == "src.infraestructura"
    assert _empieza_con_alguno(
        "src.config.settings", _MODULOS_PROHIBIDOS
    ) == "src.config"
