"""Puerto de salida: reloj.

Permite inyectar el tiempo en tests en vez de usar date.today().
"""

from __future__ import annotations

from datetime import date
from typing import Protocol


class Reloj(Protocol):
    def hoy(self) -> date: ...
