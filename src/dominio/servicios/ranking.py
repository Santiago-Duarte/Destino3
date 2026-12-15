"""Servicio de dominio: ranking de candidatos.

Orden determinista: cumplimiento ↓, calidad ↓, precio total ↑.
Puro: sin I/O ni settings.
"""

from __future__ import annotations

from decimal import Decimal


def rankear_candidatos(candidatos: list) -> list:
    """Cumplimiento, calidad y, como desempate, el precio total más bajo.

    ``candidatos`` debe exponer: score_cumplimiento, score_calidad, hospedaje
    (con precio_total y precio_noche).
    """

    def clave(candidato) -> tuple:
        hospedaje = candidato.hospedaje
        precio = (
            hospedaje.precio_total
            if hospedaje.precio_total is not None
            else hospedaje.precio_noche
        )
        return (
            candidato.score_cumplimiento is not None,
            candidato.score_cumplimiento or 0,
            candidato.score_calidad or 0,
            precio is not None,
            -(precio if precio is not None else Decimal(0)),
        )

    return sorted(candidatos, key=clave, reverse=True)
