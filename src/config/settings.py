import os

from src.dominio.objetos_valor.tipos import MONEDAS_SOPORTADAS

# src/config/__init__.py carga el .env antes de importar este módulo.


def _leer_variable(nombre: str, defecto: str = "") -> str:
    valor = os.getenv(nombre)
    if valor is None or valor.strip() == "":
        return defecto
    return valor


def _leer_lista(nombre: str, defecto: tuple[str, ...]) -> tuple[str, ...]:
    valor = os.getenv(nombre)
    if valor is None or valor.strip() == "":
        return defecto
    elementos = tuple(parte.strip() for parte in valor.split(",") if parte.strip())
    return elementos or defecto


def _leer_entero(nombre: str, defecto: int) -> int:
    valor = _leer_variable(nombre).strip()
    if not valor:
        return defecto
    try:
        return int(valor)
    except ValueError:
        return defecto


def _leer_flotante(nombre: str, defecto: float) -> float:
    valor = _leer_variable(nombre).strip()
    if not valor:
        return defecto
    try:
        return float(valor)
    except ValueError:
        return defecto


def _leer_booleano(nombre: str, defecto: bool) -> bool:
    valor = _leer_variable(nombre).strip().lower()
    if valor in ("1", "true", "si", "sí", "yes", "s"):
        return True
    if valor in ("0", "false", "no", "n"):
        return False
    return defecto


# Nunca registrar credenciales.
SERPAPI_KEY = _leer_variable("SERPAPI_KEY")
GEMINI_API_KEY = _leer_variable("GEMINI_API_KEY")

SERPAPI_TIMEOUT = 15.0
# Una página de Google Hotels ronda los 20 resultados. El MVP lee una sola
# página para acotar costo y latencia; para paginar hay que subir
# SERPAPI_MAX_PAGES y SERPAPI_MAX_RESULTS de forma conjunta.
SERPAPI_MAX_PAGES = 1
SERPAPI_MAX_RESULTS = 20
SERPAPI_RATE_LIMIT_RPS = 1.0
SERPAPI_MAX_REINTENTOS = 3
SERPAPI_BACKOFF_BASE = 0.5

GEMINI_MODELO = _leer_variable("GEMINI_MODELO", "gemini-3.6-flash")
# Si el modelo principal agota su cuota (429), se alterna con estos en orden.
# Configurable en .env con una lista separada por comas.
GEMINI_MODELOS_FALLBACK = _leer_lista(
    "GEMINI_MODELOS_FALLBACK", ("gemini-3.5-flash-lite",)
)
GEMINI_TIMEOUT = 60.0
GEMINI_MAX_REINTENTOS = 3
GEMINI_BACKOFF_BASE = 2.0
GEMINI_BACKOFF_MAX = 30.0
# Espera máxima que una sola llamada puede acumular reintentando (segundos).
GEMINI_ESPERA_MAXIMA = 120.0
# Porcentaje de espera extra aleatorio cuando la API pide un retryDelay.
GEMINI_JITTER = 0.2
GEMINI_TEMPERATURA = 0.2

# Moneda que se asume cuando la frase no nombra ninguna. Se configura en
# .env; un valor desconocido cae a COP.
MONEDA_POR_DEFECTO = _leer_variable("MONEDA_POR_DEFECTO", "COP").strip().upper()
if MONEDA_POR_DEFECTO not in MONEDAS_SOPORTADAS:
    MONEDA_POR_DEFECTO = "COP"

# Reglas de estancia y ocupación (configurables en .env).
MAX_NOCHES = _leer_entero("MAX_NOCHES", 30)
MAX_DIAS_ANTELACION = _leer_entero("MAX_DIAS_ANTELACION", 365)
ADULTOS_POR_DEFECTO = _leer_entero("ADULTOS_POR_DEFECTO", 2)
NINOS_POR_DEFECTO = _leer_entero("NINOS_POR_DEFECTO", 0)
# Edad enviada a SerpAPI por cada niño cuando la frase no la especifica.
EDAD_NINO_POR_DEFECTO = min(17, max(0, _leer_entero("EDAD_NINO_POR_DEFECTO", 10)))
MASCOTAS_POR_DEFECTO = _leer_booleano("MASCOTAS_POR_DEFECTO", False)
NOCHES_POR_DEFECTO = _leer_entero("NOCHES_POR_DEFECTO", 2)
MAX_ADULTOS = _leer_entero("MAX_ADULTOS", 20)
MAX_NINOS = _leer_entero("MAX_NINOS", 20)
# Rondas de aclaración permitidas antes de cancelar la búsqueda.
MAX_INTENTOS_ACLARACION = _leer_entero("MAX_INTENTOS_ACLARACION", 3)

# Localización de las consultas y URLs de Google Hotels.
SERPAPI_HL = _leer_variable("SERPAPI_HL", "es")
SERPAPI_GL = _leer_variable("SERPAPI_GL", "us")
# IDs de amenities de Google Hotels que se pueden pedir server-side.
SERPAPI_AMENITY_MASCOTAS = "19"   # Pet-friendly
SERPAPI_AMENITY_DESAYUNO = "9"    # Free breakfast

# Velocidades medias urbanas para estimar tiempos (no son rutas reales).
VELOCIDAD_AUTO_KMH = _leer_flotante("VELOCIDAD_AUTO_KMH", 30.0)
VELOCIDAD_TRANSIT_KMH = _leer_flotante("VELOCIDAD_TRANSIT_KMH", 20.0)
VELOCIDAD_CAMINANDO_KMH = _leer_flotante("VELOCIDAD_CAMINANDO_KMH", 5.0)

# Tope de hoteles sin tarifa que se listan en pantalla; el resto se resume.
MAX_SIN_PRECIO = 10

MAX_CANDIDATOS_IA = 10
TOP_RESULTADOS = 3
SCORE_CUMPLIMIENTO_MINIMO = 7
# Súbelo cuando cambie el prompt de análisis: los análisis guardados con una
# versión anterior se ignoran y se regeneran en la siguiente búsqueda.
ANALISIS_VERSION = 1

# Geocodificación del centro del destino con Nominatim (OpenStreetMap).
# La política de uso exige un User-Agent identificable y como máximo 1 req/s.
NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
NOMINATIM_TIMEOUT = 10.0
NOMINATIM_RATE_LIMIT_RPS = 1.0
NOMINATIM_USER_AGENT = "Destino3/1.0 (herramienta personal de búsqueda de hoteles)"
