"""Formateo de dinero en convención es-CO.

El parsing del monto ahora lo hace 100% la IA (Gemini). Este módulo solo expone
utilidades de formato para consola.
"""

from decimal import ROUND_HALF_UP, Decimal

from src.models.tipos import MONEDAS_SIN_DECIMALES, SIMBOLOS_MONEDA

# --------- Formato de dinero para consola (convención es-CO) ----------

def formatear_monto(valor: Decimal | float | int, moneda: str | object) -> str:
    """Formatea dinero en convención es-CO, sin inventar decimales.

    Acepta tanto un código ISO (``"USD"``) como un objeto de dominio con
    atributo ``codigo`` (``Moneda``).
    """
    codigo = getattr(moneda, "codigo", moneda)
    moneda = str(codigo)
    numero = Decimal(str(valor))
    decimales = 0 if moneda in MONEDAS_SIN_DECIMALES else 2
    cuantizado = numero.quantize(
        Decimal(1).scaleb(-decimales), rounding=ROUND_HALF_UP
    )
    texto = f"{cuantizado:,.{decimales}f}"
    if decimales:
        texto = texto.replace(",", "\u0000").replace(".", ",").replace("\u0000", ".")
    else:
        texto = texto.replace(",", ".")
    simbolo = SIMBOLOS_MONEDA.get(moneda, moneda)
    return f"{simbolo}{texto}"
