"""Pruebas de aceptación: 10 escenarios representativos del programa.

Cubren caminos felices, datos incompletos, presupuestos ambiguos, validaciones,
resultados vacíos, filtros duros, fallos de geocodificación, degradación de la IA,
fallos de infraestructura/cancelación y la integración con PostgreSQL real.
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import patch

import pytest

from src.aplicacion.casos_uso.buscar_hospedajes import BuscarHospedajes
from src.aplicacion.dto.respuesta_conversacion import RespuestaConversacionDTO
from src.aplicacion.dto.turno_conversacion import (
    AccionConversacionDTO,
    CampoPendiente,
    ConfiguracionConversacion,
    EstadoConversacion,
)
from src.aplicacion.servicios.conversacion import MotorConversacion
from src.cli.prompts import ejecutar_conversacion, pedir_frase
from src.cli.salida import imprimir_resultado
from src.config import settings
from src.dominio.entidades.analisis_hospedaje import AnalisisHospedaje
from src.dominio.entidades.criterios_busqueda import CriteriosBusqueda
from src.dominio.entidades.hospedaje import Hospedaje
from src.dominio.excepciones import (
    CuotaIAError,
    LoteIAError,
    PersistenciaError,
    PuntoReferenciaNoResueltoError,
    SerpApiError,
)
from src.dominio.objetos_valor.moneda import Moneda
from src.dominio.objetos_valor.puntuacion import Puntuacion
from src.dominio.objetos_valor.tipos import (
    BasePresupuesto,
    TipoAlojamiento,
    TipoDetallado,
)
from src.infraestructura.persistencia.postgres.repositorio_hospedajes import (
    RepositorioHospedajesPostgres,
)
from src.infraestructura.proveedores.serpapi.adaptador_proveedor_hoteles import (
    ProveedorSerpApi,
)
from src.main import main

HOY = date(2026, 11, 25)  # miércoles
PROXIMO_FIN_DE_SEMANA = (date(2026, 11, 27), date(2026, 11, 29))


def _ciudad_unica() -> str:
    return f"Ciudad_{uuid.uuid4().hex}"


def _criterios(**cambios) -> CriteriosBusqueda:
    datos = {
        "ciudad": "Medellin",
        "pais": "Colombia",
        "fecha_entrada": date(2026, 12, 4),
        "fecha_salida": date(2026, 12, 6),
        "adultos": 2,
        "ninos": 0,
        "mascotas": False,
        "presupuesto_monto": Decimal("100"),
        "presupuesto_sugerido": None,
        "moneda": Moneda("USD"),
        "moneda_explicita": True,
        "base_presupuesto": BasePresupuesto.NOCHE,
        "preferencias": "cerca del metro",
        "punto_referencia": None,
    }
    datos.update(cambios)
    return CriteriosBusqueda(**datos)


def _respuesta(accion: str = "cambiar", **cambios) -> RespuestaConversacionDTO:
    return RespuestaConversacionDTO(
        accion=AccionConversacionDTO(accion),
        **cambios,
    )


def _hospedaje(
    nombre: str,
    precio: str | None,
    *,
    tipo_detallado: TipoDetallado = TipoDetallado.HOTEL,
    **cambios,
) -> Hospedaje:
    precio_decimal = Decimal(precio) if precio is not None else None
    datos = {
        "nombre": nombre,
        "tipo": "hotel",
        "destino_id": None,
        "google_place_id": f"ChIJ-escenario-{uuid.uuid4().hex}",
        "precio_noche": precio_decimal,
        "precio_total": precio_decimal * 2 if precio_decimal is not None else None,
        "moneda": Moneda("USD"),
        "precio_con_impuestos": True,
        "precio_noches": 2,
        "calificacion": 4.5,
        "url_reserva": "https://hotel.example/reserva",
        "estrellas": 4,
        "desayuno_incluido": True,
        "tipo_detallado": tipo_detallado,
        "latitud": 6.2442,
        "longitud": -75.5812,
    }
    datos.update(cambios)
    return Hospedaje(**datos)


class _InterpretadorGuion:
    def __init__(self, inicial: CriteriosBusqueda, *respuestas: RespuestaConversacionDTO):
        self.inicial = inicial
        self.respuestas = list(respuestas)
        self.contextos: list[dict] = []

    def interpretar(self, frase: str, hoy: str | None = None) -> CriteriosBusqueda:
        return self.inicial

    def responder(
        self, criterios: CriteriosBusqueda, texto: str, hoy: str | None = None, **kwargs
    ) -> RespuestaConversacionDTO:
        self.contextos.append(kwargs)
        return self.respuestas.pop(0)


def _motor(
    inicial: CriteriosBusqueda,
    *respuestas: RespuestaConversacionDTO,
    configuracion: ConfiguracionConversacion | None = None,
) -> MotorConversacion:
    return MotorConversacion(
        _InterpretadorGuion(inicial, *respuestas),
        hoy=HOY,
        configuracion=configuracion,
    )


class _ProveedorFake:
    def __init__(self, hospedajes: list[Hospedaje], error: Exception | None = None):
        self._hospedajes = hospedajes
        self._error = error
        self.llamadas: list[tuple[CriteriosBusqueda, int]] = []

    def buscar(
        self, criterios: CriteriosBusqueda, destino_id: int
    ) -> list[Hospedaje]:
        self.llamadas.append((criterios, destino_id))
        if self._error is not None:
            raise self._error
        return [replace(h, destino_id=destino_id) for h in self._hospedajes]


class _AnalizadorFake:
    def __init__(self, error: Exception | None = None):
        self._error = error
        self.llamadas: list[list[str]] = []

    def analizar(self, hospedajes: list[Hospedaje]) -> list[AnalisisHospedaje]:
        self.llamadas.append([h.nombre for h in hospedajes])
        if self._error is not None:
            raise self._error
        return [
            AnalisisHospedaje(
                hospedaje_id=h.id or 0,
                resumen_ejecutivo=f"Resumen de {h.nombre}",
                puntos_fuertes="Ubicación y desayuno",
                puntos_debiles="Habitaciones pequeñas",
            )
            for h in hospedajes
        ]


class _PuntuadorFake:
    def __init__(
        self,
        puntajes: dict[str, tuple[int, int]] | None = None,
        error: Exception | None = None,
    ):
        self._puntajes = puntajes or {}
        self._error = error
        self.llamadas: list[list[str]] = []

    def puntuar(self, hospedajes, analisis, criterios) -> list[Puntuacion]:
        self.llamadas.append([h.nombre for h in hospedajes])
        if self._error is not None:
            raise self._error
        resultado = []
        for h in hospedajes:
            calidad, cumplimiento = self._puntajes.get(h.nombre, (8, 8))
            resultado.append(
                Puntuacion(
                    hospedaje_id=h.id or 0,
                    score_calidad=calidad,
                    score_cumplimiento=cumplimiento,
                    requisitos_cumplidos=["presupuesto"] if cumplimiento >= 7 else [],
                    requisitos_faltantes=[] if cumplimiento >= 7 else ["preferencias"],
                )
            )
        return resultado


class _GeocodificadorFake:
    def __init__(
        self,
        centro: tuple[float, float] | None = (6.2442, -75.5812),
        referencia: tuple[float, float] | None = (6.2500, -75.5700),
        *,
        fallo_centro: Exception | None = None,
        fallo_punto: Exception | None = None,
    ):
        self._centro = centro
        self._referencia = referencia
        self._fallo_centro = fallo_centro
        self._fallo_punto = fallo_punto

    def geocodificar(self, ciudad: str, pais: str = ""):
        if self._fallo_centro is not None:
            raise self._fallo_centro
        return self._centro

    def geocodificar_punto(self, punto: str, ciudad: str, pais: str = ""):
        if self._fallo_punto is not None:
            raise self._fallo_punto
        return self._referencia


def _caso_con_db(
    db,
    hospedajes: list[Hospedaje],
    *,
    proveedor=None,
    analizador=None,
    puntuador=None,
    geocodificador=None,
) -> BuscarHospedajes:
    return BuscarHospedajes(
        proveedor_hoteles=proveedor or _ProveedorFake(hospedajes),
        repositorio_hospedajes=db.hospedaje_repo,
        repositorio_destinos=db.destino_repo,
        repositorio_analisis=db.analisis_repo,
        analizador=analizador or _AnalizadorFake(),
        puntuador=puntuador or _PuntuadorFake(),
        geocodificador=geocodificador or _GeocodificadorFake(),
    )


# ---------------------------------------------------------------------------
# 1. Flujo feliz completo: conversación -> búsqueda -> PostgreSQL -> salida
# ---------------------------------------------------------------------------


def test_escenario_01_flujo_completo_feliz(db, capsys) -> None:
    ciudad = _ciudad_unica()
    hospedajes = [
        _hospedaje("Hotel A", "80"),
        _hospedaje("Hotel B", "90"),
        _hospedaje("Hotel C", "60"),
    ]
    inicial = _criterios(
        ciudad=ciudad,
        punto_referencia="Estación Poblado",
        preferencias="cerca del metro",
    )

    motor = _motor(inicial, _respuesta("confirmar"))
    turno = motor.iniciar("hoteles en Medellin cerca del metro")
    assert turno.estado == EstadoConversacion.ESPERANDO_RESPUESTA
    assert turno.campo_pendiente == CampoPendiente.RESUMEN
    assert "¿Busco así?" in turno.mensaje

    turno = motor.responder("dale")
    assert turno.estado == EstadoConversacion.LISTO
    criterios = turno.especificacion
    assert criterios is not None

    caso = _caso_con_db(
        db,
        hospedajes,
        puntuador=_PuntuadorFake(
            {"Hotel A": (9, 10), "Hotel B": (8, 8), "Hotel C": (7, 8)}
        ),
    )
    resultado = caso.buscar(criterios)

    assert resultado.especificacion.punto_referencia_usado == "Estación Poblado"
    assert [c.hospedaje.nombre for c in resultado.candidatos] == [
        "Hotel A",
        "Hotel B",
        "Hotel C",
    ]
    assert all(c.hospedaje.id is not None for c in resultado.candidatos)
    assert all(c.analisis is not None for c in resultado.candidatos)
    assert all(c.score_cumplimiento is not None for c in resultado.candidatos)
    assert all(c.hospedaje.distancia_km is not None for c in resultado.candidatos)

    destino = db.destino_repo.obtener_por_ciudad_pais(ciudad, "Colombia")
    assert destino is not None and destino.id is not None
    assert len(db.hospedaje_repo.obtener_por_destino(destino.id)) == 3
    ids = [c.hospedaje.id for c in resultado.candidatos]
    assert len(db.analisis_repo.obtener_por_hospedajes(ids)) == 3

    imprimir_resultado(resultado)
    salida = capsys.readouterr().out
    assert "TOP 3 de 3 candidatos" in salida
    assert "Hotel A" in salida
    assert "US$" in salida
    assert "Reserva:" in salida


# ---------------------------------------------------------------------------
# 2. Datos faltantes, defaults visibles, corrección y país opcional
# ---------------------------------------------------------------------------


def test_escenario_02_datos_faltantes_defaults_y_correccion() -> None:
    inicial = CriteriosBusqueda()
    motor = _motor(
        inicial,
        _respuesta(ciudad="Cartagena"),
        _respuesta("cambiar", fecha_entrada="2026-12-10", fecha_salida="2026-12-12"),
        _respuesta("confirmar"),
    )

    turno = motor.iniciar("hoteles")
    assert turno.campo_pendiente == CampoPendiente.DESTINO
    assert "destino" in turno.mensaje.lower()

    turno = motor.responder("en Cartagena")
    assert turno.campo_pendiente == CampoPendiente.RESUMEN
    assert turno.especificacion.ciudad == "Cartagena"
    assert turno.especificacion.pais == ""
    assert (
        turno.especificacion.fecha_entrada,
        turno.especificacion.fecha_salida,
    ) == PROXIMO_FIN_DE_SEMANA
    assert turno.especificacion.adultos == 2
    assert turno.especificacion.ninos == 0
    assert turno.especificacion.mascotas is False
    assert "2 adultos, 0 niños, sin mascotas" in turno.mensaje
    assert "Destino: Cartagena" in turno.mensaje

    turno = motor.responder("mejor del 10 al 12 de diciembre")
    assert turno.campo_pendiente == CampoPendiente.RESUMEN
    assert turno.especificacion.fecha_entrada == date(2026, 12, 10)
    assert turno.especificacion.fecha_salida == date(2026, 12, 12)
    assert "2 noches" in turno.mensaje

    turno = motor.responder("sí")
    assert turno.estado == EstadoConversacion.LISTO
    assert turno.especificacion.ciudad == "Cartagena"


# ---------------------------------------------------------------------------
# 3. Presupuesto vago, moneda no explícita, sin límite y moneda inválida
# ---------------------------------------------------------------------------


def test_escenario_03_presupuesto_vago_moneda_y_sin_limite() -> None:
    motor = _motor(
        _criterios(
            presupuesto_monto=None,
            presupuesto_sugerido=Decimal("80"),
            moneda="COP",
            moneda_explicita=False,
        ),
        _respuesta("confirmar"),
    )
    turno = motor.iniciar("hoteles baratos en Medellin")
    assert turno.campo_pendiente == CampoPendiente.PRESUPUESTO
    assert "máximo razonable" in turno.mensaje

    turno = motor.responder("dale, me sirve")
    assert turno.campo_pendiente == CampoPendiente.RESUMEN
    assert turno.especificacion.presupuesto_monto == Decimal("80")
    assert turno.especificacion.presupuesto_sugerido is None
    assert turno.especificacion.moneda == Moneda("COP")

    motor = _motor(
        _criterios(
            presupuesto_monto=None,
            presupuesto_sugerido=Decimal("80"),
            moneda="COP",
            moneda_explicita=False,
        ),
        _respuesta("sin_limite"),
    )
    motor.iniciar("hoteles baratos en Medellin")
    turno = motor.responder("sin límite")
    assert turno.campo_pendiente == CampoPendiente.RESUMEN
    assert turno.especificacion.presupuesto_monto is None
    assert turno.especificacion.presupuesto_sugerido is None
    assert "sin límite" in turno.mensaje

    motor = _motor(
        _criterios(
            presupuesto_monto=Decimal("100"),
            moneda="COP",
            moneda_explicita=False,
        ),
        _respuesta("cambiar", moneda="USD", presupuesto_sugerido=80),
        _respuesta("confirmar"),
    )
    turno = motor.iniciar("hoteles en Medellin hasta 100")
    assert turno.campo_pendiente == CampoPendiente.MONEDA
    assert "moneda" in turno.mensaje.lower()

    turno = motor.responder("en dólares")
    assert turno.campo_pendiente == CampoPendiente.PRESUPUESTO
    assert turno.especificacion.moneda == Moneda("USD")
    assert turno.especificacion.moneda_explicita is True
    assert turno.especificacion.presupuesto_sugerido == Decimal("80")
    assert "US$80,00" in turno.mensaje

    turno = motor.responder("dale")
    assert turno.campo_pendiente == CampoPendiente.RESUMEN
    assert turno.especificacion.presupuesto_monto == Decimal("80")

    motor = _motor(
        _criterios(
            presupuesto_monto=Decimal("100"),
            moneda="COP",
            moneda_explicita=False,
        ),
        _respuesta("cambiar", moneda="XYZ"),
        _respuesta("cambiar", moneda="USD"),
    )
    motor.iniciar("hoteles en Medellin hasta 100")
    turno = motor.responder("en créditos")
    assert turno.campo_pendiente == CampoPendiente.MONEDA
    assert any("Moneda no reconocida" in aviso for aviso in turno.especificacion.avisos)
    turno = motor.responder("en dólares")
    assert turno.campo_pendiente == CampoPendiente.RESUMEN
    assert turno.especificacion.moneda == Moneda("USD")


# ---------------------------------------------------------------------------
# 4. Fechas inválidas y límites de entrada; corrección; ocupación y tipo
# ---------------------------------------------------------------------------


def test_escenario_04_fechas_invalidas_y_limites_de_entrada() -> None:
    casos_invalidos = [
        (
            _criterios(
                fecha_entrada=date(2026, 12, 10),
                fecha_salida=date(2026, 12, 8),
            ),
            "posterior a la entrada",
        ),
        (
            _criterios(
                fecha_entrada=HOY - timedelta(days=1),
                fecha_salida=HOY + timedelta(days=1),
            ),
            "anterior a hoy",
        ),
        (
            _criterios(
                fecha_entrada=HOY + timedelta(days=2),
                fecha_salida=HOY + timedelta(days=33),
            ),
            "30 noches",
        ),
        (
            _criterios(
                fecha_entrada=HOY + timedelta(days=366),
                fecha_salida=HOY + timedelta(days=368),
            ),
            "más de un año",
        ),
    ]
    for inicial, esperado in casos_invalidos:
        motor = _motor(inicial)
        turno = motor.iniciar("hoteles en Medellin")
        assert turno.campo_pendiente == CampoPendiente.FECHAS
        assert esperado in turno.mensaje

    motor = _motor(
        _criterios(
            fecha_entrada=date(2026, 12, 10),
            fecha_salida=date(2026, 12, 8),
        ),
        _respuesta(
            "cambiar",
            fecha_entrada="2026-12-12",
            fecha_salida="2026-12-16",
        ),
    )
    motor.iniciar("hoteles en Medellin")
    turno = motor.responder("mejor del 12 al 16")
    assert turno.campo_pendiente == CampoPendiente.RESUMEN
    assert turno.especificacion.fecha_entrada == date(2026, 12, 12)
    assert turno.especificacion.fecha_salida == date(2026, 12, 16)
    assert "4 noches" in turno.mensaje

    motor = _motor(
        _criterios(),
        _respuesta("cambiar", adultos=99),
        _respuesta("cambiar", adultos=4),
    )
    motor.iniciar("hoteles en Medellin")
    turno = motor.responder("somos 99")
    assert turno.estado == EstadoConversacion.ESPERANDO_RESPUESTA
    assert turno.campo_pendiente == CampoPendiente.RESUMEN
    assert any("Adultos fuera de rango" in aviso for aviso in turno.especificacion.avisos)
    turno = motor.responder("mejor 4 adultos")
    assert turno.especificacion.adultos == 4
    assert "4 adultos" in turno.mensaje

    motor = _motor(
        _criterios(),
        _respuesta("cambiar", tipo_alojamiento="airbnb"),
        _respuesta("cambiar", tipo_alojamiento="hotel"),
    )
    motor.iniciar("hoteles en Medellin")
    turno = motor.responder("mejor un airbnb")
    assert any("Airbnb no soportado" in aviso for aviso in turno.especificacion.avisos)
    turno = motor.responder("mejor hotel")
    assert turno.especificacion.tipo_alojamiento == TipoAlojamiento.HOTEL


# ---------------------------------------------------------------------------
# 5. Sin disponibilidad: respuesta vacía y salida clara
# ---------------------------------------------------------------------------


def test_escenario_05_sin_disponibilidad_devuelve_vacio(db, capsys) -> None:
    ciudad = _ciudad_unica()
    proveedor = _ProveedorFake([])
    caso = _caso_con_db(db, [], proveedor=proveedor)
    resultado = caso.buscar(_criterios(ciudad=ciudad))

    assert resultado.candidatos == []
    assert resultado.sin_precio == []
    assert resultado.hoteles_encontrados == 0
    assert len(proveedor.llamadas) == 1

    destino = db.destino_repo.obtener_por_ciudad_pais(ciudad, "Colombia")
    assert destino is not None and destino.id is not None
    assert db.hospedaje_repo.obtener_por_destino(destino.id) == []

    imprimir_resultado(resultado)
    assert "No se encontraron hoteles con esa búsqueda." in capsys.readouterr().out


# ---------------------------------------------------------------------------
# 6. Filtros duros combinados, descartes con motivo y hoteles sin tarifa
# ---------------------------------------------------------------------------


def test_escenario_06_filtros_duros_sin_precio_y_descartes(db, capsys) -> None:
    ciudad = _ciudad_unica()
    hospedajes = [
        _hospedaje("Hotel Cumple", "80"),
        _hospedaje("Hotel Caro", "150"),
        _hospedaje("Hotel Sin Tarifa", None),
        _hospedaje("Hotel Lejos", "80", latitud=6.6, longitud=-75.9),
        _hospedaje("Hotel Pocas Estrellas", "80", estrellas=3),
        _hospedaje("Hotel Sin Desayuno", "80", desayuno_incluido=False),
        _hospedaje(
            "Hotel Otro Tipo", "80", tipo_detallado=TipoDetallado.APARTAMENTO
        ),
        _hospedaje("Hotel Mal Rating", "80", calificacion=3.5),
    ]
    criterios = _criterios(
        ciudad=ciudad,
        presupuesto_monto=Decimal("100"),
        moneda="USD",
        max_distancia_km=5.0,
        estrellas_minimas=4,
        desayuno_incluido=True,
        tipo_alojamiento=TipoAlojamiento.HOTEL,
        rating_minimo=Decimal("4.0"),
    )
    caso = _caso_con_db(db, hospedajes)
    resultado = caso.buscar(criterios)

    assert [c.hospedaje.nombre for c in resultado.candidatos] == ["Hotel Cumple"]
    assert [h.nombre for h in resultado.sin_precio] == ["Hotel Sin Tarifa"]
    assert resultado.hoteles_encontrados == 8
    assert resultado.descartados_por_filtros == 6
    assert resultado.descartes_por_motivo == {
        "desayuno no incluido": 1,
        "estrellas insuficientes": 1,
        "fuera de presupuesto": 1,
        "fuera de la distancia máxima": 1,
        "rating insuficiente": 1,
        "tipo de alojamiento no coincide": 1,
    }

    destino = db.destino_repo.obtener_por_ciudad_pais(ciudad, "Colombia")
    assert destino is not None and destino.id is not None
    assert len(db.hospedaje_repo.obtener_por_destino(destino.id)) == 2

    imprimir_resultado(resultado)
    salida = capsys.readouterr().out
    assert "Hotel Cumple" in salida
    assert "Sin tarifa disponible" in salida
    assert "Hotel Sin Tarifa" in salida


# ---------------------------------------------------------------------------
# 7. Punto de referencia no geocodificable: aborta sin consultar proveedor
# ---------------------------------------------------------------------------


def test_escenario_07_punto_referencia_no_resuelto_aborta(db) -> None:
    for fallo_punto in (None, RuntimeError("Nominatim caído")):
        ciudad = _ciudad_unica()
        proveedor = _ProveedorFake([_hospedaje("Hotel A", "50")])
        caso = _caso_con_db(
            db,
            [],
            proveedor=proveedor,
            geocodificador=_GeocodificadorFake(
                referencia=None,
                fallo_punto=fallo_punto,
            ),
        )
        criterios = _criterios(
            ciudad=ciudad,
            punto_referencia="Aeropuerto Inexistente",
            max_distancia_km=5.0,
        )

        with pytest.raises(PuntoReferenciaNoResueltoError) as contexto:
            caso.buscar(criterios)

        assert "Aeropuerto Inexistente" in contexto.value.detalle
        assert proveedor.llamadas == []
        destino = db.destino_repo.obtener_por_ciudad_pais(ciudad, "Colombia")
        assert destino is not None and destino.id is not None
        assert db.hospedaje_repo.obtener_por_destino(destino.id) == []


# ---------------------------------------------------------------------------
# 8. IA degradada: búsqueda continúa sin análisis ni puntajes
# ---------------------------------------------------------------------------


def test_escenario_08_ia_degradada_no_rompe_la_busqueda(db, capsys) -> None:
    ciudad = _ciudad_unica()
    analizador = _AnalizadorFake(
        error=LoteIAError("analizar", "La llamada a Gemini agotó los reintentos")
    )
    puntuador = _PuntuadorFake(
        error=LoteIAError("puntuar", "La llamada a Gemini agotó los reintentos")
    )
    caso = _caso_con_db(
        db,
        [_hospedaje("Hotel A", "50"), _hospedaje("Hotel B", "70")],
        analizador=analizador,
        puntuador=puntuador,
    )
    resultado = caso.buscar(_criterios(ciudad=ciudad))

    assert len(resultado.candidatos) == 2
    assert all(c.analisis is None for c in resultado.candidatos)
    assert all(c.score_cumplimiento is None for c in resultado.candidatos)
    assert all(c.score_calidad is None for c in resultado.candidatos)
    assert len(analizador.llamadas) == 1
    assert len(puntuador.llamadas) == 1

    destino = db.destino_repo.obtener_por_ciudad_pais(ciudad, "Colombia")
    assert destino is not None and destino.id is not None
    assert len(db.hospedaje_repo.obtener_por_destino(destino.id)) == 2
    ids = [c.hospedaje.id for c in resultado.candidatos]
    assert db.analisis_repo.obtener_por_hospedajes(ids) == {}

    imprimir_resultado(resultado)
    salida = capsys.readouterr().out
    assert "La IA no pudo puntuar" in salida
    assert "Sin puntaje" in salida


# ---------------------------------------------------------------------------
# 9. Fallos de infraestructura y configuración, incluyendo salida de la CLI
# ---------------------------------------------------------------------------


class _CasoFalla:
    def __init__(self, error: Exception) -> None:
        self._error = error

    def buscar(self, criterios: CriteriosBusqueda):
        raise self._error


class _ContenedorFalla:
    def __init__(self, error: Exception) -> None:
        self.buscar_hospedajes = _CasoFalla(error)


def test_escenario_09_fallos_infraestructura_y_configuracion(
    monkeypatch, capsys, caplog
) -> None:
    # Configuración incompleta: el adaptador SerpAPI exige su credencial.
    with patch.object(settings, "SERPAPI_KEY", ""):
        with pytest.raises(SerpApiError, match="credencial"):
            ProveedorSerpApi().buscar(_criterios(), 1)

    # Base de datos caída: el repositorio traduce a PersistenciaError.
    with patch(
        "src.infraestructura.persistencia.postgres.conexion.obtener_conexion",
        return_value=None,
    ):
        with pytest.raises(PersistenciaError, match="conexión"):
            RepositorioHospedajesPostgres().guardar_lote([_hospedaje("Hotel A", "50")])

    # La CLI captura errores de dominio/IA, informa y termina con código 1.
    casos = [
        (SerpApiError("consulta", "error de red"), "log"),
        (PersistenciaError("PostgreSQL", "guardar", "conexión perdida"), "log"),
        (CuotaIAError("evaluar"), "stdout"),
        (PuntoReferenciaNoResueltoError("Aeropuerto X"), "stdout"),
    ]
    for error, destino_salida in casos:
        with monkeypatch.context() as m:
            m.setattr("src.main.pedir_frase", lambda: "hoteles en Medellin")
            m.setattr("src.main.crear_motor_conversacion", lambda: object())
            m.setattr(
                "src.main.ejecutar_conversacion",
                lambda motor, frase: _criterios(),
            )
            m.setattr(
                "src.main.construir_contenedor",
                lambda error=error: _ContenedorFalla(error),
            )
            caplog.clear()
            capsys.readouterr()
            with caplog.at_level(logging.ERROR):
                codigo = main([])
            assert codigo == 1
            if destino_salida == "stdout":
                assert error.detalle in capsys.readouterr().out
            else:
                assert error.detalle in caplog.text


# ---------------------------------------------------------------------------
# 10. Cancelación explícita, intentos sin progreso, estado final e interrupción
# ---------------------------------------------------------------------------


def test_escenario_10_cancelacion_reintentos_y_estado_final(capsys) -> None:
    motor = _motor(
        _criterios(),
        _respuesta("rechazar"),
        _respuesta("sin_entender"),
        _respuesta("cancelar"),
    )
    assert motor.iniciar("hoteles en Medellin").campo_pendiente == CampoPendiente.RESUMEN
    assert motor.responder("no").estado == EstadoConversacion.ESPERANDO_RESPUESTA
    assert motor.responder("ehhh").estado == EstadoConversacion.ESPERANDO_RESPUESTA
    turno = motor.responder("cancela")
    assert turno.estado == EstadoConversacion.CANCELADA
    assert turno.especificacion is None
    assert "cancelada" in turno.mensaje.lower()

    motor = _motor(
        _criterios(),
        _respuesta("rechazar"),
        _respuesta("rechazar"),
        configuracion=ConfiguracionConversacion(max_intentos_aclaracion=2),
    )
    motor.iniciar("hoteles en Medellin")
    motor.responder("no")
    turno = motor.responder("no")
    assert turno.estado == EstadoConversacion.CANCELADA
    assert "varios intentos" in turno.mensaje

    motor = _motor(_criterios(), _respuesta("confirmar"))
    motor.iniciar("hoteles en Medellin")
    assert motor.responder("dale").estado == EstadoConversacion.LISTO
    turno = motor.responder("otra vez")
    assert turno.estado == EstadoConversacion.LISTO
    assert turno.especificacion.ciudad == "Medellin"

    with patch("builtins.input", side_effect=EOFError):
        assert pedir_frase() is None

    motor = _motor(_criterios(), _respuesta("cancelar"))
    with patch("builtins.input", return_value="cancela"):
        assert ejecutar_conversacion(motor, "hoteles en Medellin") is None
    assert "cancelada" in capsys.readouterr().out.lower()
