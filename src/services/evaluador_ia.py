import json

from src.models.analisis import Analisis
from src.models.analisis_ia import LoteAnalisisIA, LotePuntuacionesIA
from src.models.busqueda import EspecificacionBusqueda
from src.models.hospedaje import Hospedaje
from src.models.tipos import BasePresupuesto
from src.services import gemini


def _precio(valor) -> float | None:
    if valor is None:
        return None
    return float(valor)


def _id(hospedaje: Hospedaje) -> int:
    """Los evaluadores solo operan sobre hospedajes ya persistidos."""
    if hospedaje.id is None:
        raise ValueError("El hospedaje debe estar persistido para evaluarse")
    return hospedaje.id


def _json(datos: list[dict]) -> str:
    return json.dumps(
        datos,
        ensure_ascii=False,
        separators=(",", ":"),
        default=str,
    )


def _resumen_intrinseco(hospedaje: Hospedaje) -> dict:
    """Datos que no cambian con cada búsqueda ni con la tarifa."""
    return {
        "hospedaje_id": _id(hospedaje),
        "nombre": hospedaje.nombre,
        "tipo": hospedaje.tipo,
        "descripcion": hospedaje.descripcion or "",
        "direccion": hospedaje.direccion or "",
    }


def _resumen_comercial(hospedaje: Hospedaje) -> dict:
    resumen = _resumen_intrinseco(hospedaje)
    resumen["precio_noche"] = _precio(hospedaje.precio_noche)
    resumen["precio_total"] = _precio(hospedaje.precio_total)
    resumen["moneda"] = hospedaje.moneda
    resumen["precio_con_impuestos"] = hospedaje.precio_con_impuestos
    resumen["precio_estimado"] = hospedaje.precio_estimado
    resumen["estrellas"] = hospedaje.estrellas
    resumen["desayuno_incluido"] = hospedaje.desayuno_incluido
    resumen["tipo_detallado"] = (
        hospedaje.tipo_detallado.value if hospedaje.tipo_detallado else None
    )
    resumen["reviews"] = hospedaje.reviews
    resumen["calificacion"] = hospedaje.calificacion
    if hospedaje.distancia_km is not None:
        resumen["distancia_km"] = hospedaje.distancia_km
        resumen["tiempo_auto_min"] = hospedaje.tiempo_auto_min
        resumen["tiempo_transit_min"] = hospedaje.tiempo_transit_min
        resumen["tiempo_walking_min"] = hospedaje.tiempo_walking_min
    return resumen


def _prompt_analisis(resumen_candidatos: list[dict]) -> str:
    return f"""
                Eres experto en alojamientos. Analiza cada hotel de este JSON:
                {_json(resumen_candidatos)}

                Instrucciones:
                1. Describe únicamente características objetivas e intrínsecas del alojamiento: no evalúes si sirve o no para quien lo busca.
                2. No menciones precios, tarifas ni calificaciones: cambian con cada búsqueda y este análisis se reutiliza.
                3. Responde con exactamente un elemento por cada `hospedaje_id` recibido; no inventes ni omitas ids.
                4. `resumen_ejecutivo` en una sola frase; `puntos_fuertes` y `puntos_debiles` como hechos separados por punto y coma.
                """


def _especificaciones_usuario(espec: EspecificacionBusqueda) -> list[str]:
    """Líneas de especificaciones activas que ve el modelo al puntuar."""
    if espec.presupuesto_monto is None:
        presupuesto = "Sin límite declarado"
    else:
        base = (
            "por noche"
            if espec.base_presupuesto != BasePresupuesto.TOTAL
            else "por toda la estancia"
        )
        presupuesto = f"{espec.presupuesto_monto} {espec.moneda} {base}"
    if espec.mascotas is None:
        mascotas = "no especificado"
    else:
        mascotas = "sí" if espec.mascotas else "no"
    adultos = espec.adultos if espec.adultos is not None else "?"
    ninos = espec.ninos if espec.ninos is not None else "?"
    punto_pedido = (espec.punto_referencia or "").strip()
    punto_usado = (espec.punto_referencia_usado or "").strip()
    if not punto_pedido and punto_usado.lower() == "centro de la ciudad":
        punto_usado = ""
    punto_ref = punto_usado or punto_pedido or "centro de la ciudad"

    lineas = [
        f"- Destino: {espec.destino_completo()}",
        f"- Ocupación: {adultos} adultos, {ninos} niños",
        f"- Presupuesto máximo: {presupuesto}",
        f"- Viaja con mascotas: {mascotas}",
    ]
    if espec.estrellas_minimas is not None:
        lineas.append(f"- Estrellas mínimas: {espec.estrellas_minimas}")
    if espec.rating_minimo is not None:
        lineas.append(f"- Calificación mínima: {espec.rating_minimo}")
    if espec.tipo_alojamiento is not None:
        tipo = getattr(espec.tipo_alojamiento, "value", espec.tipo_alojamiento)
        lineas.append(f"- Tipo de alojamiento: {tipo}")
    if espec.desayuno_incluido is True:
        lineas.append("- Desayuno incluido: sí")
    if punto_pedido or punto_usado:
        lineas.append(f"- Punto de referencia: {punto_ref}")
    if espec.max_distancia_km is not None:
        lineas.append(
            f"- Distancia máxima: {espec.max_distancia_km:g} km desde {punto_ref}"
        )
    else:
        lineas.append("- Distancia máxima: Sin límite declarado")
    lineas.append(f"- Preferencias: {espec.preferencias.strip() or 'Ninguna especificada'}")
    return lineas


def _prompt_puntuacion(resumen_candidatos: list[dict], espec: EspecificacionBusqueda) -> str:
    punto_pedido = (espec.punto_referencia or "").strip()
    punto_usado = (espec.punto_referencia_usado or "").strip()
    if not punto_pedido and punto_usado.lower() == "centro de la ciudad":
        punto_usado = ""
    punto_ref = punto_usado or punto_pedido or "centro de la ciudad"
    especificaciones = "\n".join(_especificaciones_usuario(espec))
    return f"""
                Eres un asistente experto en viajes. Puntúa los hoteles de este JSON según lo que pide esta persona:
                {_json(resumen_candidatos)}

                Especificaciones del usuario:
                {especificaciones}

                Instrucciones:
                1. Responde con exactamente un elemento por cada `hospedaje_id` recibido; no inventes ni omitas ids.
                2. `score_calidad`: calidad intrínseca del alojamiento del 1 al 10, sin mirar las preferencias.
                3. `score_cumplimiento`: qué tan bien cumple las especificaciones del usuario, del 1 al 10 (1=no cumple, 10=las cumple todas).
                4. `requisitos_cumplidos` y `requisitos_faltantes`: textos breves como "4+ estrellas", "desayuno incluido", "hasta 100 USD", "admite mascotas" o "cerca del metro"; no copies literalmente las líneas de especificaciones. Cubre cada filtro duro activo y cada preferencia en una de las dos listas.
                5. Cuando el hotel traiga un `analisis` previo, úselo para responder; no uses información que no esté en los datos de entrada.
                6. Las distancias y tiempos (`distancia_km`, `tiempo_auto_min`, `tiempo_transit_min`, `tiempo_walking_min`) se miden en línea recta desde **{punto_ref}**. Úsalos como datos objetivos para evaluar cercanía cuando haya distancia máxima o una preferencia de cercanía; si no, no los conviertas en requisito. No inventes distancias ni ubicaciones.
                7. `precio_noche`, `precio_total`, `moneda`, `estrellas`, `desayuno_incluido` y `reviews` son datos objetivos: si vienen en null o vacíos, no los inventes ni los supongas.
                8. Los filtros duros (presupuesto, estrellas, rating, tipo, desayuno, mascotas y distancia máxima) ya se aplicaron antes de esta llamada: por construcción cada filtro duro activo se cumple y debe figurar en `requisitos_cumplidos`; no lo pongas en `requisitos_faltantes`. El punto de referencia sin distancia máxima es solo contexto para las distancias, no un requisito.
                9. Si la descripción o el análisis previo mencionan explícitamente un atributo equivalente a una preferencia (por ejemplo "frente a la playa" para "vista al mar"), considéralo cumplido y no lo marques como faltante.
                """


class EvaluadorIA:

    def __init__(self) -> None:
        self._cliente = gemini.crear_cliente()

    def analizar(self, hospedajes: list[Hospedaje]) -> LoteAnalisisIA:
        """Descripción intrínseca de los candidatos; se persiste y se reutiliza."""
        return gemini.generar(
            self._cliente,
            _prompt_analisis([
                _resumen_intrinseco(hospedaje) for hospedaje in hospedajes
            ]),
            LoteAnalisisIA,
            "analizar",
            hospedaje_ids={_id(hospedaje) for hospedaje in hospedajes},
        )

    def puntuar(
            self,
            hospedajes: list[Hospedaje],
            analisis: dict[int, Analisis],
            espec: EspecificacionBusqueda,
    ) -> LotePuntuacionesIA:
        """Doble score contra lo que pidió esta persona; no se persiste."""
        candidatos = []
        for hospedaje in hospedajes:
            resumen = _resumen_comercial(hospedaje)
            analisis_previo = analisis.get(_id(hospedaje))
            if analisis_previo is not None:
                resumen["analisis"] = {
                    "resumen_ejecutivo": analisis_previo.resumen_ejecutivo,
                    "puntos_fuertes": analisis_previo.puntos_fuertes,
                    "puntos_debiles": analisis_previo.puntos_debiles,
                }
            candidatos.append(resumen)

        return gemini.generar(
            self._cliente,
            _prompt_puntuacion(candidatos, espec),
            LotePuntuacionesIA,
            "puntuar",
            hospedaje_ids={_id(hospedaje) for hospedaje in hospedajes},
        )
