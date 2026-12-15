"""Adaptador del puerto Reloj basado en el reloj del sistema."""

from __future__ import annotations

from datetime import date


class RelojSistema:
    """Devuelve la fecha actual del sistema."""

    def hoy(self) -> date:
        return date.today()
