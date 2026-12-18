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

from src.aplicacion.dto.candidato import Candidato
from src.aplicacion.dto.resultado_busqueda import ResultadoBusqueda
from src.cli.salida import imprimir_resultado
from src.dominio.entidades.analisis_hospedaje import AnalisisHospedaje
from src.dominio.entidades.criterios_busqueda import CriteriosBusqueda
from src.dominio.entidades.hospedaje import Hospedaje
from src.dominio.objetos_valor.moneda import Moneda
from src.dominio.objetos_valor.tipos import BasePresupuesto
from src.dominio.servicios.ranking import rankear_candidatos


def _criterios() -> CriteriosBusqueda:
    entrada = date(2025, 12, 12)
    return CriteriosBusqueda(
        ciudad="Cartagena",
        pais="Colombia",
        fecha_entrada=entrada,
        fecha_salida=entrada + timedelta(days=3),
        adultos=2,
        ninos=0,
        mascotas=False,
        presupuesto_monto=Decimal("100"),
        moneda=Moneda("USD"),
        moneda_explicita=True,
        base_presupuesto=BasePresupuesto.NOCHE,
        preferencias="cerca del metro",
        max_distancia_km=100.0,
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
            destino_id=1,
            precio_noche=precio_noche,
            precio_total=precio_noche * 3,
            moneda=Moneda("USD"),
            precio_con_impuestos=True,
            precio_noches=3,
            calificacion=4.5,
            direccion="Calle 1",
            url_reserva="https://hotel.example",
            latitud=10.4,
            longitud=-75.5,
        )
        candidatos.append(Candidato(
            hospedaje=hospedaje,
            analisis=AnalisisHospedaje(
                hospedaje_id=id_,
                resumen_ejecutivo=f"Resumen de {nombre}",
                puntos_fuertes="Cerca del metro",
                puntos_debiles="Pocas amenidades",
            ),
            score_calidad=8,
            score_cumplimiento=cumplimiento,
            requisitos_cumplidos=["presupuesto hasta 100 USD", "cerca del metro"],
            requisitos_faltantes=[],
        ))
    return rankear_candidatos(candidatos)


def test_salida_cli_golden() -> None:
    criterios = _criterios()
    resultado = ResultadoBusqueda(criterios, _candidatos())

    salida = io.StringIO()
    with redirect_stdout(salida):
        imprimir_resultado(resultado)

    texto = salida.getvalue()

    # Comprobaciones clave: estructura y datos esperados
    assert "Cartagena, Colombia" in texto
    assert "TOP 3 de 3 candidatos" in texto
    assert "Hotel A" in texto and "Hotel B" in texto and "Hotel C" in texto
    assert "US$150,00 total" in texto  # 50 * 3
    assert "US$50,00/noche" in texto
    assert "impuestos incluidos" in texto
    assert "calificación 4.5" in texto
    assert "Cumplimiento 10/10" in texto
    assert "calidad 8/10" in texto
    assert "Cumple: presupuesto hasta 100 USD, cerca del metro" in texto
    assert "Falta: —" in texto
    assert "Resumen de Hotel A" in texto
    assert "Fuertes: Cerca del metro" in texto
    assert "Débiles: Pocas amenidades" in texto
    assert "Reserva: https://hotel.example" in texto
    assert "Los precios son referenciales" in texto

    # Golden literal completo (actualizar si cambia el formato)
    # Nota: la salida empieza con \n porque imprimir_resultado imprime \nBúsqueda...
    # Nota: las líneas de distancia no aparecen porque el test no ejecuta
    # el cálculo de distancias (aplicar_distancias).
    expected = "\n" + """\
Búsqueda: Cartagena, Colombia | vie 12/12 → lun 15/12 (3 noches) | 2 adultos, 0 niños, sin mascotas
Presupuesto: hasta US$100,00 por noche
Distancia máxima desde estación metro Poblado: 100 km
Preferencias: cerca del metro

TOP 3 de 3 candidatos

1. Hotel A — US$150,00 total (3 noches) · US$50,00/noche · impuestos incluidos — calificación 4.5
   Cumplimiento 10/10 | calidad 8/10
   Cumple: presupuesto hasta 100 USD, cerca del metro
   Falta: —
   Resumen de Hotel A
   Fuertes: Cerca del metro
   Débiles: Pocas amenidades
   Reserva: https://hotel.example

2. Hotel B — US$180,00 total (3 noches) · US$60,00/noche · impuestos incluidos — calificación 4.5
   Cumplimiento 8/10 | calidad 8/10
   Cumple: presupuesto hasta 100 USD, cerca del metro
   Falta: —
   Resumen de Hotel B
   Fuertes: Cerca del metro
   Débiles: Pocas amenidades
   Reserva: https://hotel.example

3. Hotel C — US$210,00 total (3 noches) · US$70,00/noche · impuestos incluidos — calificación 4.5
   Cumplimiento 6/10 | calidad 8/10
   Cumple: presupuesto hasta 100 USD, cerca del metro
   Falta: —
   Resumen de Hotel C
   Fuertes: Cerca del metro
   Débiles: Pocas amenidades
   Reserva: https://hotel.example

Los precios son referenciales; el cobro final puede variar por la tasa de cambio del sitio de reserva.
"""
    assert texto == expected
