import argparse
import logging

from src.cli.prompts import (
    ejecutar_conversacion,
    pedir_frase,
)
from src.cli.salida import imprimir_resultado
from src.dominio.excepciones import (
    CuotaIAError,
    Destino3Error,
    PuntoReferenciaNoResueltoError,
)
from src.infraestructura.configuracion.contenedor import (
    construir_contenedor,
    crear_motor_conversacion,
)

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

    try:
        motor = crear_motor_conversacion()
        criterios = ejecutar_conversacion(motor, frase)
        if criterios is None:
            return 1

        contenedor = construir_contenedor()
        resultado = contenedor.buscar_hospedajes.buscar(criterios)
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
