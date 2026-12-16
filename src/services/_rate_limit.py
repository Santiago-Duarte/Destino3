"""Limitador de peticiones compartido por los clientes HTTP.

El límite se pasa en cada llamada para que los tests y `.env` puedan
cambiarlo sin recrear el limitador.
"""

import threading
import time


class RateLimiter:

    def __init__(self) -> None:
        self._candado = threading.Lock()
        self._ultima_llamada = 0.0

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
        with self._candado:
            self._ultima_llamada = 0.0
