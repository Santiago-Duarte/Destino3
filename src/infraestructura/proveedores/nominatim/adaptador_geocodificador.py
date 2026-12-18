"""Adaptador Nominatim del puerto Geocodificador.

Implementa geocodificación contra OpenStreetMap/Nominatim con rate limiting,
caché en memoria y generación de variantes para puntos de referencia.
"""

from __future__ import annotations

import logging
import re
import unicodedata
from threading import Lock

import requests

from src.config import settings
from src.dominio.servicios.calculo_distancias import distancia_haversine

logger = logging.getLogger(__name__)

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


class _RateLimiter:
    """Limitador simple de peticiones por segundo."""

    def __init__(self) -> None:
        self._candado = Lock()
        self._ultima_llamada = 0.0

    def esperar(self, peticiones_por_segundo: float) -> None:
        if peticiones_por_segundo <= 0:
            return
        import time
        intervalo = 1.0 / peticiones_por_segundo
        with self._candado:
            ahora = time.monotonic()
            espera = intervalo - (ahora - self._ultima_llamada)
            if espera > 0:
                time.sleep(espera)
            self._ultima_llamada = time.monotonic()

    def reiniciar(self) -> None:
        with self._candado:
            self._ultima_llamada = 0.0


_limiter = _RateLimiter()
_cache: dict[str, tuple[float, float]] = {}
_cache_lock = Lock()


def _normalizar_texto(texto: str) -> str:
    sin_tildes = "".join(
        c for c in unicodedata.normalize("NFKD", texto)
        if not unicodedata.combining(c)
    )
    limpio = re.sub(r"[^\w\s]", " ", sin_tildes)
    return " ".join(limpio.split())


def _coordenadas_validas(latitud: float, longitud: float) -> bool:
    return -90.0 <= latitud <= 90.0 and -180.0 <= longitud <= 180.0


def _geocodificar_raw(consulta: str) -> tuple[float, float] | None:
    consulta = " ".join((consulta or "").split())
    if not consulta:
        return None

    clave = consulta.lower()
    with _cache_lock:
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
        logger.warning("No se pudo geocodificar %s: %s", consulta, type(error).__name__)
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

    with _cache_lock:
        _cache[clave] = (latitud, longitud)
    return _cache[clave]


def _componer(*partes: str | None) -> str:
    return ", ".join(p.strip() for p in partes if p and p.strip())


def _variantes_de_punto(punto: str) -> list[str]:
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
    for v in variantes:
        clave = v.lower()
        if clave and clave not in vistas:
            vistas.add(clave)
            unicas.append(v)
    return unicas


def _consultas_de_punto(punto: str, ciudad: str, pais: str) -> list[str]:
    consultas: list[str] = []
    vistas: set[str] = set()
    for idx, variante in enumerate(_variantes_de_punto(punto)):
        cand = [_componer(variante, ciudad, pais)]
        if idx > 0 and variante.lower().startswith("aeropuerto"):
            cand.append(_componer(variante, pais))
        for c in cand:
            clave = c.lower()
            if c and clave not in vistas:
                vistas.add(clave)
                consultas.append(c)
    return consultas


class GeocodificadorNominatim:
    """Implementa el puerto Geocodificador usando Nominatim (OSM)."""

    def geocodificar(self, ciudad: str, pais: str = "") -> tuple[float, float] | None:
        ciudad = (ciudad or "").strip()
        if not ciudad:
            return None
        return _geocodificar_raw(_componer(ciudad, pais))

    def geocodificar_punto(
        self, punto: str, ciudad: str, pais: str = ""
    ) -> tuple[float, float] | None:
        punto = (punto or "").strip()
        ciudad = (ciudad or "").strip()
        if not punto or not ciudad:
            return None

        for idx, consulta in enumerate(_consultas_de_punto(punto, ciudad, pais)):
            coords = _geocodificar_raw(consulta)
            if coords is None:
                continue
            if idx == 0:
                return coords
            centro = self.geocodificar(ciudad, pais)
            if centro is None or distancia_haversine(centro, coords) <= _RADIO_MAXIMO_FALLBACK_KM:
                return coords
            logger.warning("Nominatim devolvió un lugar lejano para %s; se descarta", consulta)
        return None

    @staticmethod
    def limpiar_cache() -> None:
        """Vacía la caché (útil en tests)."""
        global _cache
        with _cache_lock:
            _cache.clear()
        _limiter.reiniciar()
