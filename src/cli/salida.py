"""Impresión del resultado de la búsqueda en la terminal."""

from src.config import settings
from src.conversacion.presentacion import (
    formatear_distancia,
    formatear_fechas,
    formatear_ocupacion,
    formatear_precio,
    formatear_presupuesto,
    nombre_punto_referencia,
)
from src.dominio.servicios.ranking import seleccionar_mejores

NOTA_PRECIO_REFERENCIAL = (
    "Los precios son referenciales; el cobro final puede variar por la tasa "
    "de cambio del sitio de reserva."
)


def _calificacion(hospedaje) -> str:
    if hospedaje.calificacion is None:
        return "sin calificación"
    return f"{float(hospedaje.calificacion):g}"


def _imprimir_sin_precio(resultado) -> None:
    if not resultado.sin_precio:
        return
    motivo = (
        "no se pudo verificar el presupuesto"
        if resultado.especificacion.presupuesto_monto is not None
        else "el proveedor no devolvió tarifa"
    )
    print(f"\nSin tarifa disponible ({motivo}):")
    punto = nombre_punto_referencia(resultado.especificacion) or "centro"
    for hospedaje in resultado.sin_precio:
        linea = f"- {hospedaje.nombre} — calificación {_calificacion(hospedaje)}"
        distancia = formatear_distancia(hospedaje, punto)
        if distancia:
            linea += f" — {distancia}"
        print(linea)
    if resultado.sin_precio_omitidos:
        print(f"y {resultado.sin_precio_omitidos} más")


def imprimir_resultado(resultado) -> None:
    espec = resultado.especificacion
    print(
        f"\nBúsqueda: {espec.destino_completo()} | "
        f"{formatear_fechas(espec)} | {formatear_ocupacion(espec)}"
    )
    print(f"Presupuesto: {formatear_presupuesto(espec)}")
    punto_ref = nombre_punto_referencia(espec)
    if espec.max_distancia_km is not None:
        print(
            f"Distancia máxima desde {punto_ref or 'centro de la ciudad'}: "
            f"{espec.max_distancia_km:g} km"
        )
    elif punto_ref:
        print(f"Punto de referencia: {punto_ref}")
    print(f"Preferencias: {espec.preferencias or 'ninguna'}")

    if not resultado.candidatos:
        if resultado.sin_precio:
            print("\nNingún hotel con tarifa verificable para comparar.")
        elif resultado.descartados_por_filtros:
            total = (
                resultado.hoteles_encontrados
                or resultado.descartados_por_filtros
            )
            print(
                "\nNinguno de los "
                f"{total} hoteles encontrados "
                "cumple con los filtros de la búsqueda."
            )
            desglose = getattr(resultado, "descartes_por_motivo", None) or {}
            if desglose:
                detalle = "; ".join(
                    f"{cantidad} por {motivo}"
                    for motivo, cantidad in desglose.items()
                )
                print(f"Descartes: {detalle}.")
        else:
            print("\nNo se encontraron hoteles con esa búsqueda.")
        _imprimir_sin_precio(resultado)
        return

    mejores = seleccionar_mejores(
        resultado.candidatos,
        tiene_preferencias=resultado.especificacion.tiene_preferencias(),
        top=settings.TOP_RESULTADOS,
        score_minimo=settings.SCORE_CUMPLIMIENTO_MINIMO,
    )
    if mejores:
        print(f"\nTOP {len(mejores)} de {len(resultado.candidatos)} candidatos\n")
        lista = mejores
    elif all(candidato.score_cumplimiento is None for candidato in resultado.candidatos):
        print("\nLa IA no pudo puntuar esta búsqueda. Candidatos por calificación:\n")
        lista = resultado.candidatos
    else:
        print("\nNingún hotel cumple con lo que pediste. Te muestro los candidatos ordenados")
        print("por cumplimiento con sus requisitos pendientes:\n")
        lista = resultado.candidatos

    noches = espec.noches()
    punto_referencia = nombre_punto_referencia(espec) or "centro"
    for posicion, candidato in enumerate(lista, start=1):
        hospedaje = candidato.hospedaje
        print(f"{posicion}. {hospedaje.nombre} — "
              f"{formatear_precio(hospedaje, noches)}"
              f" — calificación {_calificacion(hospedaje)}")
        distancia = formatear_distancia(hospedaje, punto_referencia)
        if distancia:
            print(f"   {distancia}")
        if candidato.score_cumplimiento is None:
            print("   Sin puntaje (la IA no respondió para este hotel)")
        else:
            print(f"   Cumplimiento {candidato.score_cumplimiento}/10 | "
                  f"calidad {candidato.score_calidad}/10")
            print(f"   Cumple: {', '.join(candidato.requisitos_cumplidos) or '—'}")
            print(f"   Falta: {', '.join(candidato.requisitos_faltantes) or '—'}")
        if candidato.analisis is not None:
            print(f"   {candidato.analisis.resumen_ejecutivo}")
            print(f"   Fuertes: {candidato.analisis.puntos_fuertes}")
            print(f"   Débiles: {candidato.analisis.puntos_debiles}")
        if hospedaje.url_reserva:
            print(f"   Reserva: {hospedaje.url_reserva}")
        print()

    print(NOTA_PRECIO_REFERENCIAL)
    _imprimir_sin_precio(resultado)
