"""Adaptador Gemini del puerto InterpretadorFrase.

Implementación directa usando ClienteGemini y prompts externos.
"""

from __future__ import annotations

import dataclasses
import json
import logging
from datetime import date
from decimal import Decimal

from src.aplicacion.dto.respuesta_conversacion import RespuestaConversacionDTO
from src.aplicacion.dto.turno_conversacion import AccionConversacionDTO
from src.aplicacion.servicios.aplicar_respuesta import aplicar_respuesta
from src.dominio.constantes import CAMPOS_LIMPIABLES
from src.dominio.entidades.criterios_busqueda import CriteriosBusqueda
from src.dominio.servicios.fechas import fechas_deterministas
from src.infraestructura.proveedores.gemini.cliente import ClienteGemini
from src.infraestructura.proveedores.gemini.prompts import cargar_prompt
from src.infraestructura.proveedores.gemini.schemas import (
    InterpretacionFraseIA,
    RespuestaConversacionIA,
)

logger = logging.getLogger(__name__)

_DIAS_SEMANA = (
    "lunes",
    "martes",
    "miércoles",
    "jueves",
    "viernes",
    "sábado",
    "domingo",
)

_TIPOS_ALOJAMIENTO = (
    "hotel",
    "resort",
    "hostal",
    "apartamento",
    "bnb",
    "motel",
    "airbnb",
)

_CAMPOS_TEXTO = f"""
- `ciudad`: destino que pide (ciudad, zona, playa o lugar); cadena vacía si no lo indica.
- `pais`: país del destino si lo dice o lo puedes inferir con seguridad; null si no.
- `fecha_entrada`, `fecha_salida`: fechas en formato YYYY-MM-DD. Resuelve tú las fechas
  relativas y naturales ("este finde", "el próximo fin de semana", "en dos semanas",
  "una semana", "del 12 al 15", "fin de año", "24 y 25 de diciembre") usando la fecha
  de hoy. "fin de semana" o "finde" siempre es de viernes a domingo del próximo fin
  de semana según la fecha de hoy (nunca lunes). Si solo se menciona un mes o falta
  un día concreto, deja null; no inventes.
- `adultos`, `ninos`: número entero; null si no se menciona.
- `mascotas`: true si viaja con mascotas, false si dice que no, null si no se menciona.
- `presupuesto_monto`: número si el monto es claro (convierte "200 mil", "1,5 millones",
  "doscientos mil", "$200.000", "500 USD"); null si no hay monto claro.
- `presupuesto_sugerido`: si el presupuesto es vago ("barato", "económico",
  "no mucho", "presupuesto medio"), propón un máximo realista por noche para ese
  destino; null si no hay presupuesto vago o si no tienes suficiente contexto del destino.
- `moneda`: código ISO 4217 (USD, EUR, COP, MXN, BRL, GBP, ARS, CLP, PEN) solo si la
  frase la nombra explícitamente. Un "$" solo no indica moneda: null.
- `base_presupuesto`: "noche" si el monto es por noche, "total" si es por toda la
  estancia, "no_especificado" si no lo aclara.
- `preferencias`: requisitos adicionales en texto corto; cadena vacía si no hay.
- `max_distancia_km`: número en kilómetros si pide una distancia máxima; null si no.
- `punto_referencia`: lugar específico al que quiere estar cerca (ej. "cerca del metro",
  "cerca del aeropuerto", "cerca de la playa El Rodadero"), tal cual; null si no.
- `estrellas_minimas`: entero 1-5 si pide categoría mínima; null si no.
- `desayuno_incluido`: true solo si pide desayuno incluido o gratis; null en cualquier otro caso.
- `tipo_alojamiento`: uno de {", ".join(_TIPOS_ALOJAMIENTO)} si lo pide explícitamente;
  null si no.
- `rating_minimo`: número 0-5 si pide calificación mínima (ej. "4.5 o más", "rating 4");
  null si no. No confundas estrellas con rating ni con precio.
"""

_REGLAS_TEXTO = f"""
Reglas:
- No inventes datos que la frase no menciona.
- No confundas estrellas con rating ni con precio.
- No deduzcas la moneda del país ni de un símbolo "$".
- `moneda` solo se devuelve si la persona la nombra explícitamente; usa un código ISO 4217.
- `presupuesto_monto` es el número claro que dijo la persona; `presupuesto_sugerido`
  es tu propuesta de máximo por noche cuando el presupuesto es vago.
- `tipo_alojamiento` debe ser uno de: {", ".join(_TIPOS_ALOJAMIENTO)}; null si no se pide.
- Si el destino es ambiguo o no se indica, deja `ciudad` vacía.
- "fin de semana" o "finde" (sin fechas explícitas) es de viernes a domingo del próximo
  fin de semana según la fecha de hoy; nunca devuelvas un lunes como salida.
- Si una fecha de salida mencionada es anterior a la de entrada, devuélvelas tal cual
  (entrada y salida literales); no las corrijas ni las reinterpretes como noches.
"""

_ACCIONES_TEXTO = ", ".join(accion.value for accion in AccionConversacionDTO)
_CAMPOS_LIMPIABLES_TEXTO = ", ".join(sorted(CAMPOS_LIMPIABLES))

_CONTEXTO_PRESUPUESTO_SUGERIDO = """
La persona responde a la propuesta de un máximo por noche.
- "sí", "dale", "me sirve", "perfecto" -> confirmar.
- "mejor 200", "hasta 150", "300 mil" -> cambiar con `presupuesto_monto`.
- "sin límite", "no importa", "lo que sea" -> sin_limite.
- "no", "no me sirve" sin monto -> rechazar.
"""

_CONTEXTO_RESUMEN = """
La persona responde al resumen final.
- "dale", "sí", "perfecto", "ok" -> confirmar.
- "mejor en Cartagena", "sí pero del 10 al 12", "para 4 adultos" -> cambiar.
- "no" o "no sé" -> rechazar (no cancelar).
- "cancela", "olvídalo", "déjalo" -> cancelar.
"""


def _numero_o_none(valor: Decimal | None) -> float | None:
    return float(valor) if valor is not None else None


def _criterios_a_dict(espec: CriteriosBusqueda) -> dict[str, object]:
    """Serializa ``CriteriosBusqueda`` para el prompt sin dataclasses.asdict."""
    return {
        "ciudad": espec.ciudad,
        "pais": espec.pais,
        "fecha_entrada": (
            espec.fecha_entrada.isoformat() if espec.fecha_entrada else None
        ),
        "fecha_salida": (
            espec.fecha_salida.isoformat() if espec.fecha_salida else None
        ),
        "adultos": espec.adultos,
        "ninos": espec.ninos,
        "mascotas": espec.mascotas,
        "presupuesto_monto": _numero_o_none(espec.presupuesto_monto),
        "presupuesto_sugerido": _numero_o_none(espec.presupuesto_sugerido),
        "moneda": (
            espec.moneda.codigo if espec.moneda_explicita else None
        ),
        "moneda_explicita": espec.moneda_explicita,
        "base_presupuesto": espec.base_presupuesto.value,
        "preferencias": espec.preferencias,
        "max_distancia_km": espec.max_distancia_km,
        "punto_referencia": espec.punto_referencia,
        "estrellas_minimas": espec.estrellas_minimas,
        "desayuno_incluido": espec.desayuno_incluido,
        "tipo_alojamiento": (
            espec.tipo_alojamiento.value
            if espec.tipo_alojamiento is not None
            else None
        ),
        "rating_minimo": _numero_o_none(espec.rating_minimo),
    }


def _parsear_accion(valor: str | None) -> AccionConversacionDTO:
    texto = (valor or "").strip().lower()
    try:
        return AccionConversacionDTO(texto)
    except ValueError:
        logger.warning("Acción conversacional no reconocida: %r", valor)
        return AccionConversacionDTO.SIN_ENTENDER


def _construir_dto(
    datos: InterpretacionFraseIA | RespuestaConversacionIA,
    accion: AccionConversacionDTO,
    campos_a_limpiar: list[str],
) -> RespuestaConversacionDTO:
    return RespuestaConversacionDTO(
        accion=accion,
        campos_a_limpiar=campos_a_limpiar,
        ciudad=datos.ciudad,
        pais=datos.pais,
        fecha_entrada=datos.fecha_entrada,
        fecha_salida=datos.fecha_salida,
        adultos=datos.adultos,
        ninos=datos.ninos,
        mascotas=datos.mascotas,
        presupuesto_monto=datos.presupuesto_monto,
        presupuesto_sugerido=datos.presupuesto_sugerido,
        moneda=datos.moneda,
        base_presupuesto=datos.base_presupuesto,
        preferencias=datos.preferencias,
        max_distancia_km=datos.max_distancia_km,
        punto_referencia=datos.punto_referencia,
        estrellas_minimas=datos.estrellas_minimas,
        desayuno_incluido=datos.desayuno_incluido,
        tipo_alojamiento=datos.tipo_alojamiento,
        rating_minimo=datos.rating_minimo,
    )


class InterpretadorGemini:
    """Implementa InterpretadorFrase usando Gemini."""

    def __init__(self, cliente: ClienteGemini | None = None) -> None:
        self._cliente = cliente or ClienteGemini()

    def interpretar(
        self,
        frase: str,
        hoy: str | None = None,
    ) -> CriteriosBusqueda:
        fecha_hoy = date.fromisoformat(hoy) if hoy else date.today()
        prompt = self._construir_prompt_frase(frase, fecha_hoy)
        datos = self._cliente.generar(
            prompt=prompt,
            schema=InterpretacionFraseIA,
            operacion="interpretar_frase",
        )
        dto = _construir_dto(datos, AccionConversacionDTO.CAMBIAR, [])
        criterios = aplicar_respuesta(CriteriosBusqueda(), dto)
        fechas = fechas_deterministas(frase, fecha_hoy)
        if fechas is not None:
            entrada, salida = fechas
            criterios = criterios.copiar(
                fecha_entrada=entrada,
                fecha_salida=salida,
            )
        return criterios

    def responder(
        self,
        criterios: CriteriosBusqueda,
        respuesta: str,
        hoy: str | None = None,
        *,
        estado: str = "aclarando",
        campo_pendiente: str | None = None,
        resumen_actual: str = "",
    ) -> RespuestaConversacionDTO:
        fecha_hoy = date.fromisoformat(hoy) if hoy else date.today()
        prompt = self._construir_prompt_respuesta(
            criterios,
            respuesta,
            fecha_hoy,
            estado=estado,
            campo_pendiente=campo_pendiente,
            resumen_actual=resumen_actual,
        )
        datos = self._cliente.generar(
            prompt=prompt,
            schema=RespuestaConversacionIA,
            operacion="responder_conversacion",
        )
        accion = _parsear_accion(datos.accion)
        campos_a_limpiar = list(
            dict.fromkeys(
                campo
                for campo in datos.campos_a_limpiar
                if campo in CAMPOS_LIMPIABLES
            )
        )
        decision = _construir_dto(datos, accion, campos_a_limpiar)
        if accion != AccionConversacionDTO.CANCELAR:
            fechas = fechas_deterministas(respuesta, fecha_hoy)
            if fechas is not None:
                entrada, salida = fechas
                decision = dataclasses.replace(
                    decision,
                    fecha_entrada=entrada.isoformat(),
                    fecha_salida=salida.isoformat(),
                    accion=(
                        AccionConversacionDTO.CAMBIAR
                        if accion == AccionConversacionDTO.CONFIRMAR
                        else decision.accion
                    ),
                )
        return decision

    # --- Métodos privados ---

    def _construir_prompt_frase(self, frase: str, hoy: date) -> str:
        template = cargar_prompt("interpretar_frase")
        return (
            template.replace("{{fecha_hoy}}", self._fecha_de_hoy(hoy))
            .replace("{{frase}}", frase)
            .replace("{{campos}}", _CAMPOS_TEXTO)
            .replace("{{reglas}}", _REGLAS_TEXTO)
        )

    def _construir_prompt_respuesta(
        self,
        espec: CriteriosBusqueda,
        respuesta: str,
        hoy: date,
        *,
        estado: str,
        campo_pendiente: str | None,
        resumen_actual: str,
    ) -> str:
        datos = _criterios_a_dict(espec)
        template = cargar_prompt("responder_conversacion")
        contexto = self._contexto_respuesta(estado, campo_pendiente)
        return (
            template
            .replace("{{fecha_hoy}}", self._fecha_de_hoy(hoy))
            .replace(
                "{{busqueda_json}}",
                json.dumps(datos, ensure_ascii=False, indent=2),
            )
            .replace(
                "{{resumen_actual}}",
                resumen_actual or "(todavía no se mostró un resumen)",
            )
            .replace("{{respuesta}}", respuesta)
            .replace("{{contexto_respuesta}}", contexto)
            .replace("{{acciones}}", _ACCIONES_TEXTO)
            .replace("{{campos}}", _CAMPOS_TEXTO)
            .replace("{{campos_limpiables}}", _CAMPOS_LIMPIABLES_TEXTO)
            .replace("{{reglas}}", _REGLAS_TEXTO)
        )

    @staticmethod
    def _fecha_de_hoy(hoy: date) -> str:
        return f"{hoy.isoformat()} ({_DIAS_SEMANA[hoy.weekday()]})"

    @staticmethod
    def _contexto_respuesta(estado: str, campo_pendiente: str | None) -> str:
        if estado == "presupuesto_sugerido":
            return _CONTEXTO_PRESUPUESTO_SUGERIDO
        if estado == "resumen":
            return _CONTEXTO_RESUMEN
        etiqueta = campo_pendiente or "un dato"
        return f"""
La persona responde a la pregunta sobre {etiqueta}. Puede dar ese dato o
cambiar cualquier otro dato de la búsqueda. Si solo confirma sin aportar
datos, usa "confirmar"; si dice "no", usa "rechazar".
"""
