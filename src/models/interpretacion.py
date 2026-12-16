from enum import StrEnum

from pydantic import BaseModel, Field, field_validator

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


class AccionConversacion(StrEnum):
    """Qué quiere hacer la persona con la propuesta actual."""

    CONFIRMAR = "confirmar"
    CAMBIAR = "cambiar"
    CANCELAR = "cancelar"
    SIN_LIMITE = "sin_limite"
    RECHAZAR = "rechazar"
    SIN_ENTENDER = "sin_entender"


class InterpretacionFrase(BaseModel):
    """Salida del modelo al leer una frase o una aclaración.

    Se separa de ``EspecificacionBusqueda`` para no exponer ``datetime.date``
    ni ``Decimal`` en el esquema que se envía a Gemini. La normalización a
    tipos cerrados ocurre después, en el interpretador.
    """

    ciudad: str = ""
    pais: str | None = None
    fecha_entrada: str | None = None
    fecha_salida: str | None = None
    adultos: int | None = None
    ninos: int | None = None
    mascotas: bool | None = None

    # Monto claro dado por la persona, o máximo propuesto por la IA cuando
    # el presupuesto es vago ("barato", "económico", "no mucho").
    presupuesto_monto: float | None = None
    presupuesto_sugerido: float | None = None

    moneda: str | None = None
    base_presupuesto: str | None = None
    preferencias: str = ""
    max_distancia_km: float | None = None
    punto_referencia: str | None = None
    estrellas_minimas: int | None = None
    desayuno_incluido: bool | None = None
    tipo_alojamiento: str | None = None
    rating_minimo: float | None = None

    @field_validator("ciudad", mode="before")
    @classmethod
    def _ciudad(cls, valor):
        if valor is None:
            return ""
        return str(valor).strip()

    @field_validator("preferencias", mode="before")
    @classmethod
    def _preferencias(cls, valor):
        if valor is None:
            return ""
        return str(valor).strip()

    @field_validator(
        "pais",
        "fecha_entrada",
        "fecha_salida",
        "moneda",
        "base_presupuesto",
        "punto_referencia",
        "tipo_alojamiento",
        mode="before",
    )
    @classmethod
    def _texto_opcional(cls, valor):
        if valor is None:
            return None
        texto = str(valor).strip()
        return texto or None

    @field_validator(
        "presupuesto_monto",
        "presupuesto_sugerido",
        "max_distancia_km",
        "rating_minimo",
        mode="before",
    )
    @classmethod
    def _numero_opcional(cls, valor):
        if valor is None or isinstance(valor, bool):
            return None
        if isinstance(valor, (int, float)):
            return float(valor)
        if isinstance(valor, str):
            try:
                return float(valor.strip())
            except ValueError:
                return None
        return None

    @field_validator("adultos", "ninos", "estrellas_minimas", mode="before")
    @classmethod
    def _entero_opcional(cls, valor):
        if valor is None or isinstance(valor, bool):
            return None
        if isinstance(valor, int):
            return valor
        if isinstance(valor, float):
            return int(valor) if valor.is_integer() else None
        if isinstance(valor, str):
            try:
                return int(valor.strip())
            except ValueError:
                return None
        return None

    @field_validator("mascotas", "desayuno_incluido", mode="before")
    @classmethod
    def _booleano_opcional(cls, valor):
        if isinstance(valor, bool):
            return valor
        return None


_ACCIONES: frozenset[str] = frozenset(accion.value for accion in AccionConversacion)

# Sinónimos que el modelo podría devolver; se normalizan para no romper el flujo.
_ALIAS_ACCIONES: dict[str, str] = {
    "confirm": AccionConversacion.CONFIRMAR.value,
    "confirmo": AccionConversacion.CONFIRMAR.value,
    "aceptar": AccionConversacion.CONFIRMAR.value,
    "acepto": AccionConversacion.CONFIRMAR.value,
    "si": AccionConversacion.CONFIRMAR.value,
    "sí": AccionConversacion.CONFIRMAR.value,
    "yes": AccionConversacion.CONFIRMAR.value,
    "ok": AccionConversacion.CONFIRMAR.value,
    "dale": AccionConversacion.CONFIRMAR.value,
    "cambio": AccionConversacion.CAMBIAR.value,
    "change": AccionConversacion.CAMBIAR.value,
    "cancel": AccionConversacion.CANCELAR.value,
    "cancelo": AccionConversacion.CANCELAR.value,
    "sin límite": AccionConversacion.SIN_LIMITE.value,
    "sin limite": AccionConversacion.SIN_LIMITE.value,
    "sin_limites": AccionConversacion.SIN_LIMITE.value,
    "rechazo": AccionConversacion.RECHAZAR.value,
    "reject": AccionConversacion.RECHAZAR.value,
    "no": AccionConversacion.RECHAZAR.value,
    "no_entender": AccionConversacion.SIN_ENTENDER.value,
    "no_entiendo": AccionConversacion.SIN_ENTENDER.value,
    "sin entender": AccionConversacion.SIN_ENTENDER.value,
    "unclear": AccionConversacion.SIN_ENTENDER.value,
}


class RespuestaConversacion(InterpretacionFrase):
    """Intención de la persona más los datos que su respuesta aporta.

    Hereda el contrato de ``InterpretacionFrase`` para reutilizar el mapeo al
    dominio. ``accion`` es un string en la frontera, igual que el resto de
    valores cerrados; el interpretador lo normaliza.
    """

    accion: str = AccionConversacion.CAMBIAR.value
    campos_a_limpiar: list[str] = Field(default_factory=list)

    @field_validator("accion", mode="before")
    @classmethod
    def _accion(cls, valor) -> str:
        texto = str(valor or "").strip().lower().replace("-", "_")
        if texto in _ACCIONES:
            return texto
        return _ALIAS_ACCIONES.get(texto, AccionConversacion.SIN_ENTENDER.value)

    @field_validator("campos_a_limpiar", mode="before")
    @classmethod
    def _campos_limpiables(cls, valor) -> list[str]:
        if valor is None:
            return []
        if isinstance(valor, str):
            valor = [
                parte
                for parte in valor.replace(";", ",").split(",")
                if parte.strip()
            ]
        if not isinstance(valor, (list, tuple, set, frozenset)):
            return []

        campos: list[str] = []
        for campo in valor:
            if not isinstance(campo, str):
                continue
            nombre = campo.strip().lower()
            if nombre in CAMPOS_LIMPIABLES and nombre not in campos:
                campos.append(nombre)
        return campos

    def accion_es(self, accion: AccionConversacion) -> bool:
        return self.accion == accion.value
