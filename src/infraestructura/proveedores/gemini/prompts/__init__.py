"""Carga de prompts desde archivos externos."""

from __future__ import annotations

from pathlib import Path

_PROMPTS_DIR = Path(__file__).parent


def cargar_prompt(nombre: str) -> str:
    """Carga un prompt desde ``prompts/{nombre}.txt``."""
    ruta = _PROMPTS_DIR / f"{nombre}.txt"
    return ruta.read_text(encoding="utf-8")