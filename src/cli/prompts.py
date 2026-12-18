"""Adaptador de terminal para el motor conversacional hexagonal.

Toda la lógica vive en ``src.aplicacion.servicios.conversacion``. Aquí solo se lee y se escribe.
"""

from src.aplicacion.dto.turno_conversacion import EstadoConversacion
from src.aplicacion.servicios.conversacion import MotorConversacion
from src.dominio.entidades.criterios_busqueda import CriteriosBusqueda

PREGUNTA_FRASE = (
    "¿Qué hoteles buscas? Cuéntamelo como quieras "
    '(por ejemplo, "hoteles en Medellin hasta 100 USD cerca del metro"): '
)


def pedir_frase() -> str | None:
    """Pide la frase por consola hasta recibir una no vacía."""
    while True:
        try:
            frase = input(PREGUNTA_FRASE).strip()
        except (EOFError, KeyboardInterrupt):
            print("\nNo se recibió ninguna frase.")
            return None

        if frase:
            return frase

        print("La frase no puede estar vacía. Inténtalo de nuevo.")


def _leer_respuesta() -> str | None:
    """Lee una respuesta libre; ``None`` si la persona interrumpió."""
    try:
        return input("> ").strip()
    except (EOFError, KeyboardInterrupt):
        print("\nSe interrumpió la conversación.")
        return None


def ejecutar_conversacion(
        motor: MotorConversacion,
        frase: str,
) -> CriteriosBusqueda | None:
    """Muestra los turnos y devuelve la búsqueda confirmada o ``None``."""
    turno = motor.iniciar(frase)

    while turno.estado == EstadoConversacion.ESPERANDO_RESPUESTA:
        print()
        print(turno.mensaje)
        respuesta = _leer_respuesta()
        if respuesta is None:
            return None
        turno = motor.responder(respuesta)

    print(turno.mensaje)
    if turno.estado == EstadoConversacion.CANCELADA:
        return None
    # turno.especificacion ya es CriteriosBusqueda (convertido en _listo)
    return turno.especificacion
