"""Test golden de la salida de la CLI.

Congela la salida literal de ``imprimir_resultado`` para un caso
representativo (top 3 con análisis, precios y distancias). Cualquier cambio
de cadena durante el refactor a hexagonal debe hacerse explícito
actualizando este golden.

No usa PostgreSQL ni APIs externas: solo el formateador de presentación.
"""

from __future__ import annotations

import io
from contextlib import redirect_stdout
from datetime import date, timedelta
from decimal import Decimal

from src.cli.salida import imprimir_resultado
from src.models.analisis import Analisis
from src.models.busqueda import EspecificacionBusqueda
from src.models.hospedaje import Hospedaje
from src.orchestrator.orquestador_integracion import (
    Candidato,
    ResultadoBusqueda,
    rankear_candidatos,
)


def _espec() -> EspecificacionBusqueda:
    entrada = date(2025, 12, 12)
    return EspecificacionBusqueda(
        ciudad="Cartagena",
        pais="Colombia",
        fecha_entrada=entrada,
        fecha_salida=entrada + timedelta(days=3),
        adultos=2,
        ninos=0,
        mascotas=False,
        presupuesto_monto=Decimal("100"),
        moneda="USD",
        moneda_explicita=True,
        preferencias="cerca del metro",
        punto_referencia_usado="estación metro Poblado",
    )


def _candidatos() -> list[Candidato]:
    candidatos = []
    for id_, nombre, precio_noche, cumplimiento in [
        (1, "Hotel A", Decimal("50"), 10),
        (2, "Hotel B", Decimal("60"), 8),
        (3, "Hotel C", Decimal("70"), 6),
    ]:
        hospedaje = Hospedaje(
            id=id_,
            nombre=nombre,
            tipo="hotel",
            precio_noche=precio_noche,
            calificacion=4.5,
            direccion="Calle 1",
            url_reserva="https://hotel.example",
            destino_id=1,
            precio_total=precio_noche * 3,
            moneda="USD",
            precio_con_impuestos=True,
            precio_noches=3,
        )
        candidatos.append(
            Candidato(
                hospedaje=hospedaje,
                analisis=Analisis(
                    resumen_ejecutivo=f"Resumen de {nombre}",
                    puntos_fuertes="Cerca del metro",
                    puntos_debiles="Pocas amenidades",
                    hospedaje_id=id_,
                ),
                score_calidad=8,
                score_cumplimiento=cumplimiento,
                requisitos_cumplidos=["presupuesto hasta 100 USD", "cerca del metro"],
                requisitos_faltantes=[],
            )
        )
    return candidatos


def _resultado() -> ResultadoBusqueda:
    espec = _espec()
    return ResultadoBusqueda(
        especificacion=espec,
        candidatos=rankear_candidatos(_candidatos()),
    )


def test_salida_cli_top3_es_estable() -> None:
    """La salida del top 3 debe ser estable y sin depender de hoy."""
    buffer = io.StringIO()
    with redirect_stdout(buffer):
        imprimir_resultado(_resultado())
    salida = buffer.getvalue()

    # Cabecera: destino, fechas, ocupación, presupuesto, preferencias.
    assert "Búsqueda: Cartagena, Colombia | vie 12/12 → lun 15/12 (3 noches)" in salida
    assert "Presupuesto: hasta US$100,00 por noche" in salida
    assert "Punto de referencia: estación metro Poblado" in salida
    assert "Preferencias: cerca del metro" in salida
    assert "centro de la ciudad" not in salida
    assert "guardado" not in salida
    assert "TOP 3 de 3 candidatos" in salida

    # Primer candidato: precio, calificación, puntaje, análisis, reserva.
    assert "1. Hotel A — US$150,00 total (3 noches) · US$50,00/noche · impuestos incluidos" in salida
    assert "calificación 4.5" in salida
    assert "Cumplimiento 10/10 | calidad 8/10" in salida
    assert "Cumple: presupuesto hasta 100 USD, cerca del metro" in salida
    assert "Resumen de Hotel A" in salida
    assert "Reserva: https://hotel.example" in salida

    # Nota final de precios referenciales.
    assert "Los precios son referenciales" in salida


def test_salida_cli_sin_candidatos() -> None:
    """Cuando no hay candidatos con tarifa, la salida lo indica claramente."""
    espec = _espec()
    resultado = ResultadoBusqueda(especificacion=espec, candidatos=[], descartados_por_filtros=5)
    buffer = io.StringIO()
    with redirect_stdout(buffer):
        imprimir_resultado(resultado)
    salida = buffer.getvalue()

    assert "Ninguno de los 5 hoteles encontrados cumple con los filtros" in salida


def test_salida_cli_sin_candidatos_muestra_desglose_de_descartes() -> None:
    espec = _espec()
    resultado = ResultadoBusqueda(
        especificacion=espec,
        candidatos=[],
        descartados_por_filtros=18,
        hoteles_encontrados=18,
        descartes_por_motivo={
            "distancia no verificable": 14,
            "fuera de presupuesto": 4,
        },
    )
    buffer = io.StringIO()
    with redirect_stdout(buffer):
        imprimir_resultado(resultado)
    salida = buffer.getvalue()

    assert "Ninguno de los 18 hoteles encontrados cumple con los filtros" in salida
    assert (
        "Descartes: 14 por distancia no verificable; "
        "4 por fuera de presupuesto."
    ) in salida


def test_salida_cli_no_muestra_centro_sintetico_sin_punto_pedido() -> None:
    espec = _espec().model_copy(update={
        "punto_referencia": None,
        "punto_referencia_usado": "centro de la ciudad",
    })
    resultado = ResultadoBusqueda(
        especificacion=espec,
        candidatos=[],
    )
    buffer = io.StringIO()
    with redirect_stdout(buffer):
        imprimir_resultado(resultado)
    salida = buffer.getvalue()

    assert "Punto de referencia" not in salida
    assert "centro de la ciudad" not in salida
