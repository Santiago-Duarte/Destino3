import argparse
import logging

from src.cli.prompts import (
    ejecutar_conversacion,
    pedir_frase,
)
from src.conversacion.motor import MotorConversacion
from src.exceptions import (
    CuotaIAError,
    Destino3Error,
    PuntoReferenciaNoResueltoError,
)
from src.presentacion.cli import imprimir_resultado

logger = logging.getLogger(__name__)


def crear_parser() -> argparse.ArgumentParser:
    return argparse.ArgumentParser(
        description="Busca hoteles con una frase y devuelve los 3 mejores candidatos",
    )


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    crear_parser().parse_args(argv)

    frase = pedir_frase()
    if frase is None:
        return 1

    from src.infraestructura.configuracion.contenedor import construir_contenedor
    from src.orchestrator.orquestador_integracion import OrquestadorIntegracion
    from src.services.interpretador_ia import InterpretadorIA

    try:
        interpretador = InterpretadorIA()
        motor = MotorConversacion(interpretador)
        espec = ejecutar_conversacion(motor, frase)
        if espec is None:
            return 1

        contenedor = construir_contenedor()
        resultado = OrquestadorIntegracion(
            caso_de_uso=contenedor.buscar_hospedajes
        ).buscar(espec)
    except CuotaIAError as error:
        print(f"\n{error.detalle}")
        return 1
    except PuntoReferenciaNoResueltoError as error:
        print(f"\n{error.detalle}")
        return 1
    except (ValueError, Destino3Error) as error:
        logger.error("%s", error)
        return 1
    except Exception as error:
        logger.error(
            "Falló la búsqueda: %s: %s",
            type(error).__name__,
            error,
        )
        logger.debug("Detalle inesperado", exc_info=True)
        return 1

    imprimir_resultado(resultado)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
