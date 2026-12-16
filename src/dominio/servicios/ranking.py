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


def seleccionar_mejores(
    candidatos: list,
    *,
    tiene_preferencias: bool,
    top: int,
    score_minimo: int,
) -> list:
    """Devuelve el top de candidatos puntuados.

    Con preferencias blandas, un candidato entra si la IA reportó al menos un
    requisito cumplido o si su score es suficientemente alto. Los filtros duros
    ya se aplicaron antes de llamar a la IA.
    """
    puntuados = [
        candidato for candidato in candidatos
        if candidato.score_cumplimiento is not None
    ]
    if tiene_preferencias:
        puntuados = [
            candidato for candidato in puntuados
            if candidato.requisitos_cumplidos
            or (candidato.score_cumplimiento or 0) >= score_minimo
        ]
    return puntuados[:top]
