"""Adaptador SerpAPI del puerto ProveedorHoteles.

Implementación directa usando tipos del dominio
y cliente HTTP propio.
"""

from __future__ import annotations

import logging
import math
import re
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from threading import Lock
from urllib.parse import quote

import requests

from src.config import settings
from src.dominio.entidades.criterios_busqueda import CriteriosBusqueda
from src.dominio.entidades.hospedaje import Hospedaje
from src.dominio.excepciones import SerpApiError
from src.dominio.objetos_valor.moneda import Moneda
from src.dominio.objetos_valor.precio_estancia import PrecioEstancia
from src.dominio.objetos_valor.tipos import TipoDetallado
from src.infraestructura.proveedores.serpapi.constantes import (
    ESTRELLAS_MAX_SERPAPI,
    ESTRELLAS_MIN_SERPAPI,
    MARCAS_DESAYUNO_INCLUIDO,
    MARCAS_DESAYUNO_PAGO,
    PROPERTY_TYPES_POR_TIPO,
    RATING_SERPAPI_40,
    RATING_SERPAPI_45,
    RATING_SERPAPI_CODIGO_35,
    RATING_SERPAPI_CODIGO_40,
    RATING_SERPAPI_CODIGO_45,
    RATING_SERPAPI_MINIMO,
    tipo_detallado_desde_serpapi,
)

logger = logging.getLogger(__name__)

URL_SERPAPI = "https://serpapi.com/search.json"

_RATING_MINIMO = Decimal(RATING_SERPAPI_MINIMO)
_RATING_40 = Decimal(RATING_SERPAPI_40)
_RATING_45 = Decimal(RATING_SERPAPI_45)


@dataclass
class _RateLimiter:
    """Limitador simple de peticiones por segundo."""

    _candado: Lock = Lock()
    _ultima_llamada: float = 0.0

    def esperar(self, peticiones_por_segundo: float) -> None:
        if peticiones_por_segundo <= 0:
            return
        intervalo = 1.0 / peticiones_por_segundo
        with self._candado:
            ahora = time.monotonic()
            espera = intervalo - (ahora - self._ultima_llamada)
            if espera > 0:
                time.sleep(espera)
            self._ultima_llamada = time.monotonic()

    def reiniciar(self) -> None:
        """Restablece el último instante de llamada (útil en tests)."""
        with self._candado:
            self._ultima_llamada = 0.0


_limiter = _RateLimiter()


def _consulta_hoteles(ciudad: str, pais: str = "") -> str:
    partes = [ciudad.strip(), (pais or "").strip()]
    destino = " ".join(parte for parte in partes if parte)
    return f"hoteles en {destino}"


def construir_url_reserva(
    token_propiedad: str,
    fecha_entrada: str,
    fecha_salida: str,
    consulta: str,
) -> str:
    return (
        f"https://www.google.com/travel/hotels/entity/{token_propiedad}"
        f"?check_in={fecha_entrada}&check_out={fecha_salida}"
        f"&q={quote(consulta, safe='')}"
        f"&hl={settings.SERPAPI_HL}&gl={settings.SERPAPI_GL}"
    )


def _normalizar_url(url: str | None) -> str:
    if not url:
        return ""
    url = url.strip()
    if url.startswith(("http://", "https://")):
        return url
    if url.startswith("//"):
        return f"https:{url}"
    return f"https://{url}"


def _esperar_turno() -> None:
    _limiter.esperar(settings.SERPAPI_RATE_LIMIT_RPS)


def _segundos_retry_after(respuesta: requests.Response | None) -> float | None:
    if respuesta is None:
        return None
    encabezado = respuesta.headers.get("Retry-After")
    if encabezado is None:
        return None
    try:
        return max(0.0, float(encabezado))
    except (TypeError, ValueError):
        return None


def _es_reintentable(status_code: int | None) -> bool:
    return status_code == 429 or (
        status_code is not None and 500 <= status_code < 600
    )


def _parametros_de_busqueda(espec: CriteriosBusqueda) -> dict[str, str | int]:
    if espec.fecha_entrada is None or espec.fecha_salida is None:
        raise ValueError("La búsqueda requiere fecha de entrada y salida.")

    parametros: dict[str, str | int] = {
        "engine": "google_hotels",
        "q": _consulta_hoteles(espec.ciudad, espec.pais),
        "check_in_date": espec.fecha_entrada.isoformat(),
        "check_out_date": espec.fecha_salida.isoformat(),
        "adults": (
            espec.adultos
            if espec.adultos is not None
            else settings.ADULTOS_POR_DEFECTO
        ),
        "children": (
            espec.ninos
            if espec.ninos is not None
            else settings.NINOS_POR_DEFECTO
        ),
        "currency": espec.moneda.codigo,
        "hl": settings.SERPAPI_HL,
        "gl": settings.SERPAPI_GL,
        "api_key": settings.SERPAPI_KEY,
    }

    amenities = _amenities(espec)
    if amenities:
        parametros["amenities"] = amenities

    if espec.tipo_alojamiento is not None:
        tipos = PROPERTY_TYPES_POR_TIPO.get(espec.tipo_alojamiento, ())
        if tipos:
            parametros["property_types"] = ",".join(str(tipo) for tipo in tipos)

    clases = _clases_hotel(espec.estrellas_minimas)
    if clases:
        parametros["hotel_class"] = clases

    rating = _rating_serpapi(espec.rating_minimo)
    if rating is not None:
        parametros["rating"] = rating

    max_price = _max_price(espec)
    if max_price is not None:
        parametros["max_price"] = max_price

    hijos = parametros["children"]
    if isinstance(hijos, int) and hijos > 0:
        parametros["children_ages"] = ",".join(
            [str(settings.EDAD_NINO_POR_DEFECTO)] * hijos
        )

    return parametros


def _amenities(espec: CriteriosBusqueda) -> str | None:
    ids: list[str] = []
    if espec.mascotas:
        ids.append(settings.SERPAPI_AMENITY_MASCOTAS)
    if espec.desayuno_incluido is True:
        ids.append(settings.SERPAPI_AMENITY_DESAYUNO)
    return ",".join(ids) or None


def _clases_hotel(estrellas_minimas: int | None) -> str | None:
    if estrellas_minimas is None or estrellas_minimas <= 1:
        return None
    desde = max(ESTRELLAS_MIN_SERPAPI, estrellas_minimas)
    clases = [
        str(numero)
        for numero in range(desde, ESTRELLAS_MAX_SERPAPI + 1)
    ]
    return ",".join(clases) or None


def _rating_serpapi(rating_minimo: Decimal | None) -> int | None:
    if rating_minimo is None or rating_minimo < _RATING_MINIMO:
        return None
    if rating_minimo <= _RATING_40:
        return RATING_SERPAPI_CODIGO_35
    if rating_minimo <= _RATING_45:
        return RATING_SERPAPI_CODIGO_40
    return RATING_SERPAPI_CODIGO_45


def _max_price(espec: CriteriosBusqueda) -> int | None:
    if espec.presupuesto_monto is None:
        return None
    por_noche = espec.presupuesto_noche()
    if por_noche is None:
        return None
    return int(math.ceil(por_noche))


def _pedir_pagina(parametros: dict[str, str | int]) -> dict:
    ultimo_error: Exception | None = None

    for intento in range(settings.SERPAPI_MAX_REINTENTOS + 1):
        _esperar_turno()
        try:
            respuesta = requests.get(
                URL_SERPAPI,
                params=parametros,
                timeout=settings.SERPAPI_TIMEOUT,
            )
            respuesta.raise_for_status()
            datos = respuesta.json()
            if "error" in datos:
                raise SerpApiError(
                    "consulta",
                    f"Error reportado por la API: {datos['error']}",
                )
            return datos
        except requests.exceptions.HTTPError as error:
            respuesta_fallida = error.response
            status_code = (
                respuesta_fallida.status_code
                if respuesta_fallida is not None
                else None
            )
            if not _es_reintentable(status_code):
                logger.error("SerpAPI respondió HTTP %s", status_code)
                raise SerpApiError("consulta", f"HTTP {status_code}") from error

            ultimo_error = error
            if intento >= settings.SERPAPI_MAX_REINTENTOS:
                break

            espera = max(
                settings.SERPAPI_BACKOFF_BASE * (2 ** intento),
                _segundos_retry_after(respuesta_fallida) or 0.0,
            )
            logger.warning(
                "SerpAPI respondió HTTP %s; reintento %s de %s en %.2f segundos",
                status_code,
                intento + 1,
                settings.SERPAPI_MAX_REINTENTOS,
                espera,
            )
            if espera > 0:
                time.sleep(espera)
        except (requests.exceptions.Timeout, requests.exceptions.ConnectionError) as error:
            ultimo_error = error
            if intento >= settings.SERPAPI_MAX_REINTENTOS:
                break

            espera = settings.SERPAPI_BACKOFF_BASE * (2 ** intento)
            logger.warning(
                "Error de red con SerpAPI (%s); reintento %s de %s en %.2f segundos",
                type(error).__name__,
                intento + 1,
                settings.SERPAPI_MAX_REINTENTOS,
                espera,
            )
            if espera > 0:
                time.sleep(espera)
        except requests.exceptions.RequestException as error:
            logger.error("Error al consultar SerpAPI: tipo=%s", type(error).__name__)
            raise SerpApiError("consulta", type(error).__name__) from error

    logger.error(
        "SerpAPI agotó los reintentos: %s",
        type(ultimo_error).__name__ if ultimo_error is not None else "sin detalle",
    )
    raise SerpApiError("consulta", "Se agotaron los reintentos") from ultimo_error


def _recolectar_propiedades(
    parametros_base: dict[str, str | int],
    max_paginas: int,
    max_resultados: int,
) -> tuple[dict, list[dict]]:
    if max_paginas < 1 or max_resultados < 1:
        raise ValueError("SerpAPI debe pedir al menos una página y un resultado.")

    propiedades: list[dict] = []
    respuesta_inicial: dict | None = None
    token_siguiente_pagina: str | None = None
    paginas_leidas = 0

    while paginas_leidas < max_paginas and len(propiedades) < max_resultados:
        parametros_pagina = dict(parametros_base)
        if token_siguiente_pagina is not None:
            parametros_pagina["next_page_token"] = token_siguiente_pagina

        try:
            respuesta_pagina = _pedir_pagina(parametros_pagina)
        except SerpApiError as error:
            if propiedades:
                logger.warning(
                    "Se conservan %s propiedades ya obtenidas: %s",
                    len(propiedades),
                    error,
                )
                break
            raise

        if respuesta_inicial is None:
            respuesta_inicial = respuesta_pagina

        propiedades.extend(respuesta_pagina.get("properties", []))
        paginas_leidas += 1

        if len(propiedades) >= max_resultados:
            propiedades = propiedades[:max_resultados]
            break

        paginacion = respuesta_pagina.get("serpapi_pagination") or {}
        token_siguiente_pagina = paginacion.get("next_page_token")
        if not token_siguiente_pagina:
            break

    return respuesta_inicial or {}, propiedades


def _unir_paginas(respuesta_inicial: dict, propiedades: list[dict]) -> dict:
    respuesta_unida = {
        clave: valor
        for clave, valor in respuesta_inicial.items()
        if clave not in ("properties", "serpapi_pagination")
    }
    respuesta_unida["properties"] = propiedades
    return respuesta_unida


def _decimal(valor: object) -> Decimal | None:
    if valor is None or isinstance(valor, bool):
        return None
    try:
        numero = valor if isinstance(valor, Decimal) else Decimal(str(valor))
    except (InvalidOperation, TypeError, ValueError):
        return None
    if not numero.is_finite() or numero <= 0:
        return None
    return numero


def _nivel(bloque: object, nivel: str) -> Decimal | None:
    if not isinstance(bloque, dict):
        return None
    return _decimal(bloque.get(f"extracted_{nivel}"))


def _extraer_precio(
    propiedad: dict,
    noches: int | None,
    moneda: Moneda,
) -> PrecioEstancia:
    """Elige el nivel de impuestos y deriva noche/total desde ese mismo nivel.

    Dentro del nivel se prefiere el valor real de la API sobre el calculado.
    Noche y total SIEMPRE salen del mismo nivel para que con_impuestos sea coherente.
    """
    # Orden de preferencia del nivel de impuestos: gana el más explícito.
    # El valor ``None`` significa "no se sabe si incluye impuestos".
    NIVELES: tuple[tuple[str, bool | None], ...] = (
        ("after_taxes_fees", True),
        ("lowest", None),
        ("before_taxes_fees", False),
    )

    puede_dividir = noches is not None and noches > 0
    noches_val = noches if puede_dividir else None

    for nivel, con_impuestos in NIVELES:
        noche_real = _nivel(propiedad.get("rate_per_night"), nivel)
        total_real = _nivel(propiedad.get("total_rate"), nivel)
        if noche_real is None and total_real is None:
            continue

        estimado = False
        total = total_real
        if total is None and noche_real is not None and noches_val is not None:
            total = (noche_real * noches_val).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            estimado = True

        noche = noche_real
        if noche is None and total_real is not None and noches_val is not None:
            noche = (total_real / noches_val).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            estimado = True

        return PrecioEstancia(
            noche=noche,
            total=total,
            moneda=moneda,
            con_impuestos=con_impuestos,
            estimado=estimado,
        )

    return PrecioEstancia(
        noche=None,
        total=None,
        moneda=moneda,
        con_impuestos=None,
        estimado=False,
    )


def _numero(valor) -> float | None:
    if valor is None or isinstance(valor, bool):
        return None
    try:
        numero = float(valor)
    except (TypeError, ValueError):
        return None
    return numero if math.isfinite(numero) else None


def _entero_no_negativo(valor) -> int | None:
    if valor is None or isinstance(valor, bool):
        return None
    try:
        numero = int(valor)
    except (TypeError, ValueError):
        return None
    return numero if numero >= 0 else None


def _tipo_detallado(propiedad: dict) -> TipoDetallado:
    return tipo_detallado_desde_serpapi(str(propiedad.get("type") or ""))


def _tipo_hospedaje(detallado: TipoDetallado) -> str:
    if detallado == TipoDetallado.AIRBNB:
        return "airbnb"
    if detallado == TipoDetallado.OTRO:
        return "otro"
    return "hotel"


def _estrellas(propiedad: dict) -> int | None:
    extraido = propiedad.get("extracted_hotel_class")
    if isinstance(extraido, int) and not isinstance(extraido, bool):
        return extraido if 1 <= extraido <= 5 else None
    texto = str(propiedad.get("hotel_class") or "")
    coincidencia = re.search(r"(\d)", texto)
    if coincidencia is None:
        return None
    estrellas = int(coincidencia.group(1))
    return estrellas if 1 <= estrellas <= 5 else None


def _desayuno_incluido(amenities) -> bool | None:
    if not isinstance(amenities, list):
        return None
    textos = [str(item).strip().lower() for item in amenities if item]

    for texto in textos:
        if "breakfast" in texto or "desayuno" in texto:
            if any(marca in texto for marca in MARCAS_DESAYUNO_INCLUIDO):
                return True
    for texto in textos:
        if "breakfast" in texto or "desayuno" in texto:
            if any(marca in texto for marca in MARCAS_DESAYUNO_PAGO):
                return False
    return None


def _mapear_hospedajes(
    respuesta: dict,
    id_destino: int,
    espec: CriteriosBusqueda,
) -> list[Hospedaje]:
    fecha_entrada = espec.fecha_entrada.isoformat() if espec.fecha_entrada else None
    fecha_salida = espec.fecha_salida.isoformat() if espec.fecha_salida else None
    consulta = _consulta_hoteles(espec.ciudad, espec.pais)
    noches = espec.noches()
    consultado_en = datetime.now(UTC)

    hospedajes = []
    for propiedad in respuesta.get("properties", []):
        precio = _extraer_precio(propiedad, noches, espec.moneda)

        token_propiedad = propiedad.get("property_token")
        if token_propiedad and fecha_entrada and fecha_salida:
            url_reserva = construir_url_reserva(
                token_propiedad, fecha_entrada, fecha_salida, consulta
            )
        else:
            url_reserva = _normalizar_url(propiedad.get("link"))

        nombre = str(propiedad.get("name") or "Sin nombre")[:200]
        descripcion = str(
            propiedad.get("description") or "Sin descripción disponible"
        )[:4000]
        direccion = str(propiedad.get("address") or "").strip() or None
        gps = propiedad.get("gps_coordinates") or {}
        latitud = _numero(gps.get("latitude"))
        longitud = _numero(gps.get("longitude"))
        detallado = _tipo_detallado(propiedad)

        hospedajes.append(Hospedaje(
            destino_id=id_destino,
            nombre=nombre,
            tipo=_tipo_hospedaje(detallado),
            precio_noche=precio.noche,
            calificacion=_numero(propiedad.get("overall_rating")),
            descripcion=descripcion,
            direccion=direccion,
            url_reserva=url_reserva,
            google_place_id=token_propiedad or None,
            latitud=latitud,
            longitud=longitud,
            precio_total=precio.total,
            moneda=precio.moneda,
            precio_con_impuestos=precio.con_impuestos,
            precio_estimado=precio.estimado,
            precio_noches=noches,
            precio_consultado_en=consultado_en if (
                precio.noche is not None or precio.total is not None
            ) else None,
            estrellas=_estrellas(propiedad),
            desayuno_incluido=_desayuno_incluido(propiedad.get("amenities")),
            tipo_detallado=detallado,
            reviews=_entero_no_negativo(propiedad.get("reviews")),
        ))

    return hospedajes


class ProveedorSerpApi:
    """Implementa el puerto ProveedorHoteles usando SerpAPI (Google Hotels)."""

    def buscar(
        self, criterios: CriteriosBusqueda, destino_id: int
    ) -> list[Hospedaje]:
        if not settings.SERPAPI_KEY:
            logger.error("Falta la credencial requerida del proveedor")
            raise SerpApiError("configuracion", "Falta la credencial del proveedor")

        parametros_base = _parametros_de_busqueda(criterios)
        respuesta_inicial, propiedades = _recolectar_propiedades(
            parametros_base,
            settings.SERPAPI_MAX_PAGES,
            settings.SERPAPI_MAX_RESULTS,
        )
        respuesta = _unir_paginas(respuesta_inicial, propiedades)

        if not respuesta.get("properties"):
            return []

        return _mapear_hospedajes(respuesta, destino_id, criterios)