import json
import logging
import re
import unicodedata
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import cast

from src.config import settings
from src.dominio.servicios.politica_fechas import proximo_fin_de_semana
from src.models.busqueda import EspecificacionBusqueda
from src.models.interpretacion import (
    CAMPOS_LIMPIABLES,
    AccionConversacion,
    InterpretacionFrase,
    RespuestaConversacion,
)
from src.models.tipos import (
    BasePresupuesto,
    Moneda,
    TipoAlojamiento,
    moneda_valida,
    tipo_alojamiento_valido,
)
from src.services import gemini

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

_CAMPOS = f"""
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
  null si no. No confundas estrellas con rating.
"""

_REGLAS = f"""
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


def _fecha_de_hoy(hoy: date) -> str:
    return f"{hoy.isoformat()} ({_DIAS_SEMANA[hoy.weekday()]})"


def _prompt_frase(frase: str, hoy: date) -> str:
    return f"""
Hoy es {_fecha_de_hoy(hoy)}.

Interpreta la siguiente frase de una persona que busca alojamiento:
"{frase}"

Devuelve JSON con:
{_CAMPOS}
{_REGLAS}
"""


def _contexto_respuesta(
        estado: str,
        campo_pendiente: str | None,
) -> str:
    if estado == "presupuesto_sugerido":
        return """
La persona responde a la propuesta de un máximo por noche.
- "sí", "dale", "me sirve", "perfecto" -> confirmar.
- "mejor 200", "hasta 150", "300 mil" -> cambiar con `presupuesto_monto`.
- "sin límite", "no importa", "lo que sea" -> sin_limite.
- "no", "no me sirve" sin monto -> rechazar.
"""
    if estado == "resumen":
        return """
La persona responde al resumen final.
- "dale", "sí", "perfecto", "ok" -> confirmar.
- "mejor en Cartagena", "sí pero del 10 al 12", "para 4 adultos" -> cambiar.
- "no" o "no sé" -> rechazar (no cancelar).
- "cancela", "olvídalo", "déjalo" -> cancelar.
"""
    etiqueta = campo_pendiente or "un dato"
    return f"""
La persona responde a la pregunta sobre {etiqueta}. Puede dar ese dato o
cambiar cualquier otro dato de la búsqueda. Si solo confirma sin aportar
datos, usa "confirmar"; si dice "no", usa "rechazar".
"""


def _prompt_respuesta(
        espec: EspecificacionBusqueda,
        respuesta: str,
        hoy: date,
        *,
        estado: str,
        campo_pendiente: str | None,
        resumen_actual: str,
) -> str:
    datos = espec.model_dump(
        mode="json",
        exclude={"punto_referencia_usado", "avisos"},
    )
    if not espec.moneda_explicita:
        datos["moneda"] = None

    acciones = ", ".join(accion.value for accion in AccionConversacion)

    return f"""
Hoy es {_fecha_de_hoy(hoy)}.

Estamos completando esta búsqueda de alojamiento:
{json.dumps(datos, ensure_ascii=False, indent=2)}

Resumen que vio la persona:
{resumen_actual or "(todavía no se mostró un resumen)"}

La persona respondió: "{respuesta}"

{_contexto_respuesta(estado, campo_pendiente)}

Devuelve JSON con:
- `accion`: una de {acciones}.
  - "confirmar": acepta la propuesta o el resumen sin cambiar ni añadir datos.
  - "cambiar": aporta, corrige o quita cualquier dato, aunque empiece por "sí".
  - "cancelar": pide explícitamente cancelar o dejar la búsqueda.
  - "sin_limite": pide buscar sin límite de presupuesto.
  - "rechazar": dice "no" sin aclarar qué cambiar, o rechaza el máximo sugerido
    sin dar otro monto ni pedir sin límite.
  - "sin_entender": no se puede determinar la intención.
{_CAMPOS}
- `campos_a_limpiar`: lista de campos que la persona pidió quitar. Solo estos:
  {", ".join(sorted(CAMPOS_LIMPIABLES))}.
  Si no pide quitar nada, deja [].
{_REGLAS}
- Si hay cualquier cambio o limpieza, `accion` debe ser "cambiar", aunque la
  respuesta empiece por "sí".
- Si `accion` es "cancelar", no devuelvas cambios ni limpiezas.
- Si `accion` es "confirmar", deja los campos de la búsqueda en null/"" y
  `campos_a_limpiar` en [].
- Una respuesta "no" sola no cancela: usa "rechazar".
- "sin límite", "no importa el precio" o "lo que sea" usa "sin_limite".
- Resuelve fechas relativas usando la fecha de hoy, igual que en la frase inicial.
- No devuelvas `moneda` salvo que la respuesta mencione una moneda explícitamente.
- Si la respuesta aclara la moneda y todavía no hay un monto claro, vuelve a proponer
  `presupuesto_sugerido` en esa moneda; no reutilices una propuesta hecha en otra moneda.
"""


def _fecha(valor: str | None) -> date | None:
    if not valor:
        return None
    try:
        return date.fromisoformat(valor.strip())
    except ValueError:
        logger.warning("El interpretador devolvió una fecha inválida: %r", valor)
        return None


def _decimal(valor: float | None) -> Decimal | None:
    if valor is None:
        return None
    try:
        numero = Decimal(str(valor))
    except (InvalidOperation, TypeError, ValueError):
        return None
    if not numero.is_finite() or numero <= 0:
        return None
    return numero


def _entero(
        valor: int | None,
        minimo: int,
        maximo: int,
        nombre: str,
        avisos: list[str],
) -> int | None:
    if valor is None:
        return None
    if not minimo <= valor <= maximo:
        logger.warning("%s fuera de rango: %s", nombre, valor)
        avisos.append(f"{nombre} fuera de rango ({valor}); se usará el valor por defecto.")
        return None
    return valor


def _estrellas(valor: int | None, avisos: list[str]) -> int | None:
    if valor is None:
        return None
    if not 1 <= valor <= 5:
        logger.warning("Estrellas fuera de rango: %s", valor)
        avisos.append("Categoría de estrellas fuera de rango; se ignora.")
        return None
    return valor


def _rating(valor: float | None) -> Decimal | None:
    if valor is None:
        return None
    numero = Decimal(str(valor))
    if not numero.is_finite() or not Decimal("0") < numero <= Decimal("5"):
        return None
    return numero


def _tipo(valor: str | None, avisos: list[str]) -> TipoAlojamiento | None:
    if not valor:
        return None
    texto = valor.strip().lower()
    tipo = tipo_alojamiento_valido(texto)
    if tipo is not None:
        return tipo
    if texto == "airbnb":
        avisos.append("Airbnb no soportado; se buscan hoteles.")
    else:
        logger.warning("Tipo de alojamiento no reconocido: %r", valor)
        avisos.append(f"Tipo de alojamiento no reconocido: {valor}; se ignora.")
    return None


def _base(valor: str | None) -> BasePresupuesto:
    if not valor:
        return BasePresupuesto.NOCHE
    texto = valor.strip().lower()
    if texto == BasePresupuesto.TOTAL:
        return BasePresupuesto.TOTAL
    return BasePresupuesto.NOCHE


def _mapear(datos: InterpretacionFrase) -> EspecificacionBusqueda:
    avisos: list[str] = []

    monto = _decimal(datos.presupuesto_monto)
    sugerido = _decimal(datos.presupuesto_sugerido) if monto is None else None

    moneda_codigo = moneda_valida(datos.moneda) if datos.moneda else None
    if datos.moneda and moneda_codigo is None:
        logger.warning("Moneda no reconocida: %r", datos.moneda)
        avisos.append(f"Moneda no reconocida: {datos.moneda}.")
    moneda_explicita = moneda_codigo is not None
    moneda = cast(Moneda, moneda_codigo or settings.MONEDA_POR_DEFECTO)

    max_distancia = datos.max_distancia_km
    if max_distancia is not None and max_distancia <= 0:
        max_distancia = None

    return EspecificacionBusqueda(
        ciudad=datos.ciudad.strip(),
        pais=(datos.pais or "").strip(),
        fecha_entrada=_fecha(datos.fecha_entrada),
        fecha_salida=_fecha(datos.fecha_salida),
        adultos=_entero(
            datos.adultos, 1, settings.MAX_ADULTOS, "Adultos", avisos
        ),
        ninos=_entero(
            datos.ninos, 0, settings.MAX_NINOS, "Niños", avisos
        ),
        mascotas=datos.mascotas,
        presupuesto_monto=monto,
        presupuesto_sugerido=sugerido,
        moneda=moneda,
        moneda_explicita=moneda_explicita,
        base_presupuesto=_base(datos.base_presupuesto),
        avisos=avisos,
        preferencias=datos.preferencias.strip(),
        max_distancia_km=max_distancia,
        punto_referencia=(
            datos.punto_referencia.strip() if datos.punto_referencia else None
        ),
        estrellas_minimas=_estrellas(datos.estrellas_minimas, avisos),
        desayuno_incluido=True if datos.desayuno_incluido is True else None,
        tipo_alojamiento=_tipo(datos.tipo_alojamiento, avisos),
        rating_minimo=_rating(datos.rating_minimo),
    )


_VALORES_VACIOS: dict[str, object] = {
    "pais": "",
    "fecha_entrada": None,
    "fecha_salida": None,
    "adultos": None,
    "ninos": None,
    "mascotas": None,
    "presupuesto_monto": None,
    "presupuesto_sugerido": None,
    "preferencias": "",
    "max_distancia_km": None,
    "punto_referencia": None,
    "estrellas_minimas": None,
    "desayuno_incluido": None,
    "tipo_alojamiento": None,
    "rating_minimo": None,
}


def aplicar_respuesta(
        actual: EspecificacionBusqueda,
        datos: RespuestaConversacion,
) -> EspecificacionBusqueda:
    """Aplica cambios y limpiezas de una respuesta conversacional.

    Un ``null`` normal significa "no cambiar": solo ``campos_a_limpiar``
    borra datos ya conocidos. Las limpiezas se aplican primero para que un
    valor explícito en la misma respuesta tenga la última palabra.
    """
    nuevo = _mapear(datos)
    cambios: dict[str, object] = {}

    for campo in datos.campos_a_limpiar:
        if campo in _VALORES_VACIOS:
            cambios[campo] = _VALORES_VACIOS[campo]
    if "presupuesto_monto" in datos.campos_a_limpiar:
        cambios["presupuesto_sugerido"] = None

    if nuevo.ciudad:
        cambios["ciudad"] = nuevo.ciudad
    if nuevo.pais:
        cambios["pais"] = nuevo.pais
    if nuevo.fecha_entrada is not None:
        cambios["fecha_entrada"] = nuevo.fecha_entrada
    if nuevo.fecha_salida is not None:
        cambios["fecha_salida"] = nuevo.fecha_salida
    if nuevo.adultos is not None:
        cambios["adultos"] = nuevo.adultos
    if nuevo.ninos is not None:
        cambios["ninos"] = nuevo.ninos
    if nuevo.mascotas is not None:
        cambios["mascotas"] = nuevo.mascotas
    if nuevo.presupuesto_monto is not None:
        cambios["presupuesto_monto"] = nuevo.presupuesto_monto
        cambios["presupuesto_sugerido"] = None
    elif nuevo.presupuesto_sugerido is not None:
        cambios["presupuesto_monto"] = None
        cambios["presupuesto_sugerido"] = nuevo.presupuesto_sugerido
    if nuevo.moneda_explicita:
        cambios["moneda"] = nuevo.moneda
        cambios["moneda_explicita"] = True
    texto_base = (datos.base_presupuesto or "").strip().lower()
    if texto_base in (BasePresupuesto.NOCHE, BasePresupuesto.TOTAL):
        cambios["base_presupuesto"] = _base(texto_base)
    if nuevo.preferencias:
        cambios["preferencias"] = nuevo.preferencias
    if nuevo.max_distancia_km is not None:
        cambios["max_distancia_km"] = nuevo.max_distancia_km
    if nuevo.punto_referencia is not None:
        cambios["punto_referencia"] = nuevo.punto_referencia
    if nuevo.estrellas_minimas is not None:
        cambios["estrellas_minimas"] = nuevo.estrellas_minimas
    if nuevo.desayuno_incluido is not None:
        cambios["desayuno_incluido"] = nuevo.desayuno_incluido
    if nuevo.tipo_alojamiento is not None:
        cambios["tipo_alojamiento"] = nuevo.tipo_alojamiento
    if nuevo.rating_minimo is not None:
        cambios["rating_minimo"] = nuevo.rating_minimo

    avisos = list(dict.fromkeys([*actual.avisos, *nuevo.avisos]))
    if avisos:
        cambios["avisos"] = avisos

    datos_actuales = actual.model_dump()
    datos_actuales.update(cambios)
    return EspecificacionBusqueda(**datos_actuales)


_MESES = {
    "enero": 1,
    "febrero": 2,
    "marzo": 3,
    "abril": 4,
    "mayo": 5,
    "junio": 6,
    "julio": 7,
    "agosto": 8,
    "septiembre": 9,
    "setiembre": 9,
    "octubre": 10,
    "noviembre": 11,
    "diciembre": 12,
}

_RE_FIN_DE_SEMANA = re.compile(r"\b(fin\s+de\s+semana|finde)\b")
_RE_MES = re.compile(
    r"\b(enero|febrero|marzo|abril|mayo|junio|julio|agosto|"
    r"septiembre|setiembre|octubre|noviembre|diciembre)\b"
)
_RE_RANGO_DIAS = re.compile(
    r"\bdel?\s+(\d{1,2})(?:\s+de\s+([a-z]+))?\s+al?\s+"
    r"(\d{1,2})\s+de\s+([a-z]+)\b"
)
_RE_FECHA_EXPLICITA = re.compile(
    r"\b\d{1,2}\s*(?:de\s+[a-z]+|[/.-]\d)|\b(?:del?|al?)\s+\d{1,2}\b"
)


def _normalizar_frase(texto: str) -> str:
    sin_tildes = "".join(
        caracter
        for caracter in unicodedata.normalize("NFKD", texto.lower())
        if not unicodedata.combining(caracter)
    )
    return " ".join(sin_tildes.split())


def _anio_para(fecha: date, hoy: date) -> date:
    return fecha.replace(year=fecha.year + 1) if fecha < hoy else fecha


def _rango_invertido_determinista(
        texto: str,
        hoy: date,
) -> tuple[date, date] | None:
    """Detecta "del 10 al 8 de enero" y conserva las fechas literales.

    El modelo tiende a "corregir" el rango invirtiéndolo o convertirlo en
    noches; devolver las fechas tal cual permite que la validación lo rechace.
    """
    normalizado = _normalizar_frase(texto)
    for coincidencia in _RE_RANGO_DIAS.finditer(normalizado):
        dia_entrada = int(coincidencia.group(1))
        mes_entrada_texto = coincidencia.group(2)
        dia_salida = int(coincidencia.group(3))
        mes_salida_texto = coincidencia.group(4)
        mes_salida = _MESES.get(mes_salida_texto)
        mes_entrada = (
            _MESES.get(mes_entrada_texto)
            if mes_entrada_texto
            else mes_salida
        )
        if (
            mes_entrada is None
            or mes_salida is None
            or mes_entrada != mes_salida
            or dia_entrada <= dia_salida
        ):
            continue
        try:
            entrada = _anio_para(date(hoy.year, mes_entrada, dia_entrada), hoy)
            salida = _anio_para(date(hoy.year, mes_salida, dia_salida), hoy)
        except ValueError:
            continue
        return entrada, salida
    return None


def _fechas_deterministas(
        texto: str,
        hoy: date,
) -> tuple[date, date] | None:
    """Fechas que no deben depender de la interpretación del modelo."""
    normalizado = _normalizar_frase(texto)
    if _RE_FIN_DE_SEMANA.search(normalizado):
        tiene_fecha_explicita = bool(_RE_MES.search(normalizado)) or bool(
            _RE_FECHA_EXPLICITA.search(normalizado)
        )
        if not tiene_fecha_explicita:
            return proximo_fin_de_semana(hoy)
    return _rango_invertido_determinista(texto, hoy)


def _aplicar_fechas_deterministas(
        espec: EspecificacionBusqueda,
        texto: str,
        hoy: date,
) -> EspecificacionBusqueda:
    fechas = _fechas_deterministas(texto, hoy)
    if fechas is None:
        return espec
    entrada, salida = fechas
    return espec.model_copy(update={
        "fecha_entrada": entrada,
        "fecha_salida": salida,
    })


class InterpretadorIA:

    def __init__(self) -> None:
        self._cliente = gemini.crear_cliente()

    def interpretar(self, frase: str, hoy: date | None = None) -> EspecificacionBusqueda:
        fecha_hoy = hoy or date.today()
        datos = gemini.generar(
            self._cliente,
            _prompt_frase(frase, fecha_hoy),
            InterpretacionFrase,
            "interpretar_frase",
        )
        espec = _mapear(datos)
        return _aplicar_fechas_deterministas(espec, frase, fecha_hoy)

    def responder(
            self,
            espec: EspecificacionBusqueda,
            respuesta: str,
            hoy: date | None = None,
            *,
            estado: str = "aclarando",
            campo_pendiente: str | None = None,
            resumen_actual: str = "",
    ) -> RespuestaConversacion:
        """Interpreta la intención y los datos de una respuesta libre."""
        fecha_hoy = hoy or date.today()
        decision = gemini.generar(
            self._cliente,
            _prompt_respuesta(
                espec,
                respuesta,
                fecha_hoy,
                estado=estado,
                campo_pendiente=campo_pendiente,
                resumen_actual=resumen_actual,
            ),
            RespuestaConversacion,
            "responder_conversacion",
        )
        if not decision.accion_es(AccionConversacion.CANCELAR):
            fechas = _fechas_deterministas(respuesta, fecha_hoy)
            if fechas is not None:
                entrada, salida = fechas
                cambios: dict[str, object] = {
                    "fecha_entrada": entrada.isoformat(),
                    "fecha_salida": salida.isoformat(),
                }
                if decision.accion_es(AccionConversacion.CONFIRMAR):
                    cambios["accion"] = AccionConversacion.CAMBIAR.value
                decision = decision.model_copy(update=cambios)
        return decision
