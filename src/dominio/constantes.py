"""Constantes de dominio compartidas."""

# Campos que la IA puede pedir quitar en una respuesta conversacional.
# ``ciudad`` y ``moneda`` quedan fuera: el destino es obligatorio y la moneda
# solo cambia cuando la persona nombra otra.
CAMPOS_LIMPIABLES: frozenset[str] = frozenset({
    "pais",
    "fecha_entrada",
    "fecha_salida",
    "adultos",
    "ninos",
    "mascotas",
    "presupuesto_monto",
    "presupuesto_sugerido",
    "preferencias",
    "max_distancia_km",
    "punto_referencia",
    "estrellas_minimas",
    "desayuno_incluido",
    "tipo_alojamiento",
    "rating_minimo",
})

# Límites de ocupación aceptados al interpretar una respuesta.
MAX_ADULTOS = 20
MAX_NINOS = 20
