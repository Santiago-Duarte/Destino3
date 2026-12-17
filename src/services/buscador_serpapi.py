import logging
import math
import re
import time
from datetime import UTC, datetime
from decimal import Decimal
from urllib.parse import quote

import requests

from src.config import settings
from src.exceptions import SerpApiError
from src.models.busqueda import EspecificacionBusqueda
from src.models.destino import Destino
from src.models.hospedaje import Hospedaje
from src.models.tipos import (
    PROPERTY_TYPES_POR_TIPO,
    TipoDetallado,
    tipo_detallado_desde_serpapi,
)
from src.repositories.destino_repository import DestinoRepository
from src.services._rate_limit import RateLimiter
from src.services.precios import extraer_precio

logger = logging.getLogger(__name__)

URL_SERPAPI = "https://serpapi.com/search.json"

_limiter = RateLimiter()

# Google Hotels no ofrece la clase de 1 estrella y su escala llega a 5.
_ESTRELLAS_MIN_SERPAPI = 2
_ESTRELLAS_MAX_SERPAPI = 5

# Códigos del parámetro `rating` de Google Hotels.
_RATING_SERPAPI_MINIMO = Decimal("3.5")
_RATING_SERPAPI_40 = Decimal("4.0")
_RATING_SERPAPI_45 = Decimal("4.5")
_RATING_SERPAPI_CODIGO_35 = 7
_RATING_SERPAPI_CODIGO_40 = 8
_RATING_SERPAPI_CODIGO_45 = 9

# Marcas textuales en las amenidades; el prefiltro server-side es amenities=9.
_MARCAS_DESAYUNO_INCLUIDO = (
    "free",
    "gratis",
    "incluido",
    "included",
    "complimentary",
)
_MARCAS_DESAYUNO_PAGO = (
    "$",
    "\u20ac",
    "\u00a3",
    "de pago",
    "not included",
    "no incluido",
    "extra",
)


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
    """SerpAPI puede devolver ``link`` sin esquema (ej. ``hotel.com``)."""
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


def _parametros_de_busqueda(espec: EspecificacionBusqueda) -> dict[str, str | int]:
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
        "currency": espec.moneda,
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
            parametros["property_types"] = ",".join(
                str(tipo) for tipo in tipos
            )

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


def _amenities(espec: EspecificacionBusqueda) -> str | None:
    """IDs de amenities de Google Hotels que se pueden pedir server-side."""
    ids: list[str] = []
    if espec.mascotas:
        ids.append(settings.SERPAPI_AMENITY_MASCOTAS)
    if espec.desayuno_incluido is True:
        ids.append(settings.SERPAPI_AMENITY_DESAYUNO)
    return ",".join(ids) or None


def _clases_hotel(estrellas_minimas: int | None) -> str | None:
    """Clases de hotel (2 a 5 estrellas) que cumplen el mínimo pedido.

    Con un mínimo de 1 no se envía el filtro para no descartar hoteles que el
    filtro local sí aceptaría.
    """
    if estrellas_minimas is None or estrellas_minimas <= 1:
        return None
    desde = max(_ESTRELLAS_MIN_SERPAPI, estrellas_minimas)
    clases = [
        str(numero)
        for numero in range(desde, _ESTRELLAS_MAX_SERPAPI + 1)
    ]
    return ",".join(clases) or None


def _rating_serpapi(rating_minimo: Decimal | None) -> int | None:
    """Código de ``rating`` de SerpAPI que contiene un mínimo local.

    Se elige la opción más amplia disponible (3.5+, 4.0+, 4.5+) para no
    descartar hoteles que el filtro local sí aceptaría.
    """
    if rating_minimo is None or rating_minimo < _RATING_SERPAPI_MINIMO:
        return None
    if rating_minimo <= _RATING_SERPAPI_40:
        return _RATING_SERPAPI_CODIGO_35
    if rating_minimo <= _RATING_SERPAPI_45:
        return _RATING_SERPAPI_CODIGO_40
    return _RATING_SERPAPI_CODIGO_45


def _max_price(espec: EspecificacionBusqueda) -> int | None:
    """Tope por noche para la API (prefiltro para no gastar resultados).

    Se envía para todas las monedas; el filtro local hace el corte exacto.
    """
    if espec.presupuesto_monto is None:
        return None
    por_noche = espec.presupuesto_noche()
    if por_noche is None:
        return None
    return int(math.ceil(por_noche))


def _pedir_pagina(parametros: dict[str, str | int]) -> dict:
    """Solicita una página y reintenta solo fallos transitorios.

    Los 4xx distintos de 429 no se reintentan. Si se agotan los reintentos,
    se propaga ``SerpApiError`` para que el llamador decida si conserva
    resultados parciales.
    """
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
    """Lee páginas hasta el tope de páginas o de resultados.

    La configuración debe pedir al menos una página y un resultado: el bucle
    corre una sola vez como mínimo, así que siempre hay una respuesta inicial.
    """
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
    """Consolida la primera respuesta con las propiedades de todas las páginas."""
    respuesta_unida = {
        clave: valor
        for clave, valor in respuesta_inicial.items()
        if clave not in ("properties", "serpapi_pagination")
    }
    respuesta_unida["properties"] = propiedades
    return respuesta_unida


def consultar_serpapi(espec: EspecificacionBusqueda) -> dict:
    if not settings.SERPAPI_KEY:
        logger.error("Falta la credencial requerida del proveedor")
        raise SerpApiError("configuracion", "Falta la credencial del proveedor")

    parametros_base = _parametros_de_busqueda(espec)
    respuesta_inicial, propiedades = _recolectar_propiedades(
        parametros_base,
        settings.SERPAPI_MAX_PAGES,
        settings.SERPAPI_MAX_RESULTS,
    )
    return _unir_paginas(respuesta_inicial, propiedades)


def buscar_hospedajes(espec: EspecificacionBusqueda) -> list[Hospedaje]:
    """Busca hoteles y resuelve su destino.

    Los fallos de SerpAPI o de PostgreSQL se propagan: el CLI debe poder
    distinguir entre “no hay resultados” y “no se pudo buscar”.
    """
    respuesta = consultar_serpapi(espec)
    if not respuesta.get("properties"):
        return []

    id_destino = DestinoRepository().obtener_o_crear(
        Destino(ciudad=espec.ciudad, pais=espec.pais)
    )
    return mapear_hospedajes(respuesta, id_destino, espec)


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
    """Categoría legada que acepta el CHECK de la tabla ``hospedajes``."""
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
    """Detección best-effort en las amenidades devueltas por el proveedor.

    SerpAPI también recibe ``amenities=9`` (Free breakfast) como prefiltro;
    esto solo confirma el dato hotel por hotel.
    """
    if not isinstance(amenities, list):
        return None
    textos = [str(item).strip().lower() for item in amenities if item]

    for texto in textos:
        if "breakfast" in texto or "desayuno" in texto:
            if any(marca in texto for marca in _MARCAS_DESAYUNO_INCLUIDO):
                return True
    for texto in textos:
        if "breakfast" in texto or "desayuno" in texto:
            if any(marca in texto for marca in _MARCAS_DESAYUNO_PAGO):
                return False
    return None


def mapear_hospedajes(
        respuesta: dict,
        id_destino: int,
        espec: EspecificacionBusqueda,
) -> list[Hospedaje]:
    # Las fechas salen de la especificación: la URL de reserva debe coincidir
    # con la búsqueda aunque la respuesta no repita los parámetros.
    fecha_entrada = espec.fecha_entrada.isoformat() if espec.fecha_entrada else None
    fecha_salida = espec.fecha_salida.isoformat() if espec.fecha_salida else None
    consulta = _consulta_hoteles(espec.ciudad, espec.pais)
    noches = espec.noches()
    consultado_en = datetime.now(UTC)

    hospedajes = []
    for propiedad in respuesta.get("properties", []):
        precio = extraer_precio(propiedad, noches, espec.moneda)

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
