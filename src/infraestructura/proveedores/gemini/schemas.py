"""Esquemas Pydantic para salidas estructuradas de Gemini."""

from pydantic import BaseModel, Field, field_validator


class _CamposBusquedaIA(BaseModel):
    """Campos opcionales que la IA puede extraer de una frase o respuesta."""

    ciudad: str | None = None
    pais: str | None = None
    fecha_entrada: str | None = None
    fecha_salida: str | None = None
    adultos: int | None = None
    ninos: int | None = None
    mascotas: bool | None = None
    presupuesto_monto: float | None = None
    presupuesto_sugerido: float | None = None
    moneda: str | None = None
    base_presupuesto: str | None = None
    preferencias: str | None = None
    max_distancia_km: float | None = None
    punto_referencia: str | None = None
    estrellas_minimas: int | None = None
    desayuno_incluido: bool | None = None
    tipo_alojamiento: str | None = None
    rating_minimo: float | None = None


class InterpretacionFraseIA(_CamposBusquedaIA):
    """Salida esperada al interpretar la frase inicial."""


class RespuestaConversacionIA(_CamposBusquedaIA):
    """Salida esperada al interpretar una respuesta conversacional."""

    accion: str = "sin_entender"
    campos_a_limpiar: list[str] = Field(default_factory=list)


class AnalisisIAOutput(BaseModel):
    """Descripción intrínseca de un hotel; no depende de quién busca."""

    hospedaje_id: int
    resumen_ejecutivo: str
    puntos_fuertes: str
    puntos_debiles: str


class LoteAnalisisIA(BaseModel):
    analisis: list[AnalisisIAOutput]

    def hospedaje_ids(self) -> set[int]:
        return {analisis.hospedaje_id for analisis in self.analisis}

    def __len__(self) -> int:
        return len(self.analisis)


class PuntuacionIAOutput(BaseModel):
    """Qué tan bien le va este hotel a esta persona; se calcula por búsqueda y no se guarda."""

    hospedaje_id: int
    score_calidad: int = Field(ge=1, le=10)
    score_cumplimiento: int = Field(ge=1, le=10)
    requisitos_cumplidos: list[str] = Field(default_factory=list)
    requisitos_faltantes: list[str] = Field(default_factory=list)

    @field_validator("score_calidad", "score_cumplimiento", mode="before")
    @classmethod
    def _entero_sin_strings(cls, valor):
        """Acepta 8.0 pero rechaza "8", booleanos y decimales no enteros."""
        if isinstance(valor, bool):
            raise ValueError("El score debe ser un entero")
        if isinstance(valor, float):
            if not valor.is_integer():
                raise ValueError("El score debe ser un entero")
            return int(valor)
        if not isinstance(valor, int):
            raise ValueError("El score debe ser un entero")
        return valor


class LotePuntuacionesIA(BaseModel):
    puntuaciones: list[PuntuacionIAOutput]

    def hospedaje_ids(self) -> set[int]:
        return {puntuacion.hospedaje_id for puntuacion in self.puntuaciones}

    def __len__(self) -> int:
        return len(self.puntuaciones)
