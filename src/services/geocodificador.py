"""Geocodificación de destinos y puntos de referencia con Nominatim (OSM).

Nominatim es gratuito y no requiere clave, pero su política de uso exige un
``User-Agent`` identificable y como máximo una petición por segundo. Las
coordenadas se cachean solo cuando la consulta tiene éxito: un fallo de red no
debe envenenar la caché y bloquear búsquedas posteriores.
"""

import logging
import re
import unicodedata

import requests

from src.config import settings
from src.dominio.servicios.calculo_distancias import distancia_haversine
from src.services._rate_limit import RateLimiter

logger = logging.getLogger(__name__)

_limiter = RateLimiter()

_RADIO_MAXIMO_FALLBACK_KM = 80.0
_PREFIJOS_METRO = (
    "estacion de metro",
    "estacion metro",
    "estacion de",
    "estacion",
)
_PREFIJOS_AEROPUERTO = (
    "aeropuerto internacional de",
    "aeropuerto internacional",
    "aeropuerto",
)


def _normalizar_texto(texto: str) -> str:
    """Quita tildes y puntuación y colapsa espacios."""
    sin_tildes = "".join(
        caracter
        for caracter in unicodedata.normalize("NFKD", texto)
        if not unicodedata.combining(caracter)
    )
    limpio = re.sub(r"[^\w\s]", " ", sin_tildes)
    return " ".join(limpio.split())
_cache: dict[str, tuple[float, float]] = {}


def limpiar_cache() -> None:
    """Vacía la caché de geocodificación (útil en pruebas y diagnósticos)."""
    _cache.clear()
    _limiter.reiniciar()


def _coordenadas_validas(latitud: float, longitud: float) -> bool:
    return -90.0 <= latitud <= 90.0 and -180.0 <= longitud <= 180.0


def _geocodificar(consulta: str) -> tuple[float, float] | None:
    """Devuelve ``(latitud, longitud)`` de una consulta ya compuesta."""
    consulta = " ".join((consulta or "").split())
    if not consulta:
        return None

    clave = consulta.lower()
    if clave in _cache:
        return _cache[clave]

    _limiter.esperar(settings.NOMINATIM_RATE_LIMIT_RPS)
    parametros: dict[str, str | int] = {
        "q": consulta,
        "format": "jsonv2",
        "limit": 1,
        "addressdetails": 0,
        "accept-language": "es",
    }
    try:
        respuesta = requests.get(
            settings.NOMINATIM_URL,
            params=parametros,
            headers={"User-Agent": settings.NOMINATIM_USER_AGENT},
            timeout=settings.NOMINATIM_TIMEOUT,
        )
        respuesta.raise_for_status()
        datos = respuesta.json()
    except (requests.RequestException, ValueError) as error:
        logger.warning(
            "No se pudo geocodificar %s: %s",
            consulta,
            type(error).__name__,
        )
        return None

    if not isinstance(datos, list) or not datos:
        logger.warning("Nominatim no encontró coordenadas para %s", consulta)
        return None

    primer_resultado = datos[0]
    if not isinstance(primer_resultado, dict):
        return None

    try:
        latitud = float(primer_resultado["lat"])
        longitud = float(primer_resultado["lon"])
    except (KeyError, TypeError, ValueError):
        logger.warning("Nominatim devolvió coordenadas inválidas para %s", consulta)
        return None

    if not _coordenadas_validas(latitud, longitud):
        logger.warning("Nominatim devolvió coordenadas fuera de rango para %s", consulta)
        return None

    _cache[clave] = (latitud, longitud)
    return _cache[clave]


def _componer(*partes: str | None) -> str:
    return ", ".join(parte.strip() for parte in partes if parte and parte.strip())


def geocodificar(ciudad: str, pais: str = "") -> tuple[float, float] | None:
    """Devuelve ``(latitud, longitud)`` del centro de ``ciudad[, pais]``.

    El país es opcional: Nominatim puede resolver muchas ciudades solo con el
    nombre. Devuelve ``None`` si la consulta no tiene resultados, la respuesta
    es inválida o la red falla; un fallo no interrumpe la búsqueda de hoteles.
    """
    ciudad = (ciudad or "").strip()
    if not ciudad:
        return None
    return _geocodificar(_componer(ciudad, pais))


def _variantes_de_punto(punto: str) -> list[str]:
    """Variantes razonables para un punto que Nominatim no resolvió literal."""
    variantes: list[str] = [punto]
    normalizado = _normalizar_texto(punto)
    if normalizado and normalizado.lower() != punto.lower():
        variantes.append(normalizado)

    base = normalizado or punto
    minusculas = base.lower()
    for prefijo in _PREFIJOS_METRO:
        if minusculas.startswith(prefijo + " "):
            resto = base[len(prefijo):].strip(" ,.-")
            if resto:
                variantes.append(resto)
            break
    for prefijo in _PREFIJOS_AEROPUERTO:
        if minusculas.startswith(prefijo + " "):
            resto = base[len(prefijo):].strip(" ,.-")
            if resto:
                variantes.append(f"Aeropuerto Internacional {resto}")
                variantes.append(resto)
            break

    vistas: set[str] = set()
    unicas: list[str] = []
    for variante in variantes:
        clave = variante.lower()
        if clave and clave not in vistas:
            vistas.add(clave)
            unicas.append(variante)
    return unicas


def _consultas_de_punto(
        punto: str,
        ciudad: str,
        pais: str,
) -> list[str]:
    consultas: list[str] = []
    vistas: set[str] = set()
    variantes = _variantes_de_punto(punto)
    for indice, variante in enumerate(variantes):
        candidatas = [_componer(variante, ciudad, pais)]
        if indice > 0 and variante.lower().startswith("aeropuerto"):
            candidatas.append(_componer(variante, pais))
        for consulta in candidatas:
            clave = consulta.lower()
            if consulta and clave not in vistas:
                vistas.add(clave)
                consultas.append(consulta)
    return consultas


def geocodificar_punto(
        punto: str,
        ciudad: str,
        pais: str = "",
) -> tuple[float, float] | None:
    """Devuelve ``(latitud, longitud)`` de ``punto, ciudad[, pais]``.

    Si la consulta literal no tiene resultados prueba variantes normalizadas
    (sin tildes, sin prefijos genéricos como "estación de metro" o
    "aeropuerto") y valida que el resultado no quede lejos de la ciudad.
    """
    punto = (punto or "").strip()
    ciudad = (ciudad or "").strip()
    if not punto or not ciudad:
        return None

    for indice, consulta in enumerate(_consultas_de_punto(punto, ciudad, pais)):
        coordenadas = _geocodificar(consulta)
        if coordenadas is None:
            continue
        if indice == 0:
            return coordenadas
        centro = geocodificar(ciudad, pais)
        if centro is None or distancia_haversine(centro, coordenadas) <= _RADIO_MAXIMO_FALLBACK_KM:
            return coordenadas
        logger.warning(
            "Nominatim devolvió un lugar lejano para %s; se descarta",
            consulta,
        )
    return None
