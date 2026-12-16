"""Puerto de salida: geocodificador."""

from __future__ import annotations

from typing import Protocol


class Geocodificador(Protocol):
    def geocodificar(self, ciudad: str, pais: str = "") -> tuple[float, float] | None: ...
    def geocodificar_punto(
        self, punto: str, ciudad: str, pais: str = ""
    ) -> tuple[float, float] | None: ...
