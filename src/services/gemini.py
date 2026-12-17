import logging
import random
import time

from google import genai
from google.genai import types

from src.config import settings
from src.exceptions import CuotaIAError, LoteIAError

logger = logging.getLogger(__name__)

_CODIGO_CUOTA = 429


def crear_cliente():
    """Cliente único de Gemini; sin timeout una llamada colgada bloquea el CLI."""
    if not settings.GEMINI_API_KEY:
        raise ValueError("Falta la credencial del proveedor de IA")
    return genai.Client(
        api_key=settings.GEMINI_API_KEY,
        http_options=types.HttpOptions(
            timeout=int(settings.GEMINI_TIMEOUT * 1000),
        ),
    )


def _modelos() -> list[str]:
    """Modelo principal primero y luego los de respaldo, sin repetir."""
    modelos: list[str] = []
    for modelo in (settings.GEMINI_MODELO, *settings.GEMINI_MODELOS_FALLBACK):
        if modelo and modelo not in modelos:
            modelos.append(modelo)
    return modelos


def _generar(cliente, modelo: str, prompt: str, schema):
    """Una sola llamada a Gemini con respuesta validada por ``schema``."""
    respuesta = cliente.models.generate_content(
        model=modelo,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=schema,
            temperature=settings.GEMINI_TEMPERATURA,
        ),
    )
    if not respuesta.text:
        raise ValueError("Gemini devolvió una respuesta vacía")
    return schema.model_validate_json(respuesta.text)


def _cuerpo_error(error: Exception) -> dict:
    """Cuerpo del error de la API, ya sea plano o envuelto en ``error``."""
    detalles = getattr(error, "details", None)
    if not isinstance(detalles, dict):
        return {}
    cuerpo = detalles.get("error", detalles)
    return cuerpo if isinstance(cuerpo, dict) else {}


def _es_error_de_cuota(error: Exception) -> bool:
    """Detecta el 429/RESOURCE_EXHAUSTED con el que Gemini avisa falta de cuota."""
    if getattr(error, "code", None) == _CODIGO_CUOTA:
        return True
    estado = getattr(error, "status", None)
    if isinstance(estado, str) and estado.upper() == "RESOURCE_EXHAUSTED":
        return True
    return "RESOURCE_EXHAUSTED" in str(error).upper()


def _segundos(valor: object) -> float | None:
    """Convierte ``"31s"``, ``"1.5s"`` o ``"500ms"`` en segundos."""
    if isinstance(valor, (int, float)):
        return float(valor) if valor > 0 else None
    if not isinstance(valor, str):
        return None

    texto = valor.strip().lower()
    multiplicador = 1.0
    if texto.endswith("ms"):
        texto, multiplicador = texto[:-2], 0.001
    elif texto.endswith("s"):
        texto = texto[:-1]
    try:
        numero = float(texto)
    except ValueError:
        return None
    return numero * multiplicador if numero > 0 else None


def _espera_sugerida(error: Exception) -> float | None:
    """Lee el ``retryDelay`` que Gemini incluye en el 429 (RetryInfo)."""
    cuerpo = _cuerpo_error(error)
    candidatos: list[object] = []
    if "retryDelay" in cuerpo:
        candidatos.append(cuerpo["retryDelay"])

    detalles = cuerpo.get("details")
    if isinstance(detalles, list):
        for detalle in detalles:
            if isinstance(detalle, dict) and "retryDelay" in detalle:
                candidatos.append(detalle["retryDelay"])

    for candidato in candidatos:
        segundos = _segundos(candidato)
        if segundos is not None:
            return segundos
    return None


def _espera(intento: int, error: Exception | None) -> float:
    """Backoff exponencial; si es un 429 respeta (o supera) el retryDelay."""
    espera = min(
        settings.GEMINI_BACKOFF_BASE * (2 ** intento),
        settings.GEMINI_BACKOFF_MAX,
    )
    if error is None:
        return espera

    sugerida = _espera_sugerida(error)
    if sugerida is not None:
        espera = max(espera, sugerida)
    return espera + random.uniform(0, espera * settings.GEMINI_JITTER)


def generar(
        cliente,
        prompt: str,
        schema,
        operacion: str,
        hospedaje_ids: set[int] | None = None,
):
    """Reintenta ante error o respuesta incompleta y devuelve lo mejor obtenido.

    Ante un 429 espera lo que indique la API y alterna con los modelos de
    respaldo. Sin ``hospedaje_ids`` la respuesta debe llegar completa; con ellos
    se acepta una respuesta parcial tras agotar los reintentos.
    """
    modelos = _modelos()
    intentos = settings.GEMINI_MAX_REINTENTOS + 1
    mejor_parcial = None
    ultimo_error: Exception | None = None
    ultimo_error_es_cuota = False
    espera_restante = settings.GEMINI_ESPERA_MAXIMA
    # Modelos ya probados sin esperar desde el último sleep. Si la API pide
    # una espera que no cabe en el presupuesto, primero se intenta el respaldo.
    modelos_sin_espera: set[str] = set()

    for intento in range(intentos):
        modelo = modelos[intento % len(modelos)]
        error_de_cuota: Exception | None = None
        try:
            lote = _generar(cliente, modelo, prompt, schema)
            if hospedaje_ids is None:
                return lote

            faltantes = hospedaje_ids - lote.hospedaje_ids()
            if not faltantes:
                return lote
            logger.warning(
                "Respuesta de Gemini incompleta: faltan %s de %s",
                len(faltantes), len(hospedaje_ids),
            )
            if mejor_parcial is None or len(lote) > len(mejor_parcial):
                mejor_parcial = lote
        except Exception as error:
            ultimo_error = error
            ultimo_error_es_cuota = _es_error_de_cuota(error)
            if ultimo_error_es_cuota:
                error_de_cuota = error
            logger.error(
                "Error al consultar Gemini con %s (%s): %s",
                modelo,
                type(error).__name__,
                str(error)[:300],
            )

        if intento == intentos - 1:
            break

        espera = _espera(intento, error_de_cuota)
        if espera > espera_restante:
            if error_de_cuota is not None:
                modelos_sin_espera.add(modelo)
                siguiente = modelos[(intento + 1) % len(modelos)]
                if len(modelos) > 1 and siguiente not in modelos_sin_espera:
                    logger.warning(
                        "Cambiando a %s sin esperar: el retryDelay pedido supera la espera máxima",
                        siguiente,
                    )
                    continue
            logger.warning(
                "Se agotó la espera máxima de %.0f s para Gemini; no se reintenta más",
                settings.GEMINI_ESPERA_MAXIMA,
            )
            break

        siguiente = modelos[(intento + 1) % len(modelos)]
        logger.warning(
            "Reintentando Gemini en %.0f s (modelo %s → %s)",
            espera, modelo, siguiente,
        )
        time.sleep(espera)
        espera_restante -= espera
        modelos_sin_espera.clear()

    if mejor_parcial is not None:
        return mejor_parcial

    if ultimo_error is not None and ultimo_error_es_cuota:
        raise CuotaIAError(operacion, _espera_sugerida(ultimo_error)) from ultimo_error

    raise LoteIAError(operacion, "El lote agotó los reintentos") from ultimo_error
