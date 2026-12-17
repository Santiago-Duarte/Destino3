import os
import subprocess
import sys
import textwrap
from pathlib import Path

RAIZ = Path(__file__).parents[2]


def _ejecutar(entorno_extra: dict[str, str]) -> str:
    codigo = textwrap.dedent("""
        from src.config import settings
        print(settings.GEMINI_MODELO)
        print(settings.EDAD_NINO_POR_DEFECTO)
    """)
    entorno = {
        "PATH": os.environ.get("PATH", ""),
        "HOME": os.environ.get("HOME", ""),
        "PYTHONPATH": str(RAIZ),
        **entorno_extra,
    }
    resultado = subprocess.run(
        [sys.executable, "-c", codigo],
        cwd=RAIZ,
        env=entorno,
        capture_output=True,
        text=True,
        check=False,
    )
    assert resultado.returncode == 0, resultado.stderr
    return resultado.stdout.strip().splitlines()


def test_modelo_gemini_y_edad_nino_se_configuran_por_entorno() -> None:
    modelo, edad = _ejecutar({
        "GEMINI_MODELO": "gemini-otro",
        "EDAD_NINO_POR_DEFECTO": "7",
    })

    assert modelo == "gemini-otro"
    assert edad == "7"


def test_edad_nino_por_defecto_se_acota_a_17() -> None:
    _, edad = _ejecutar({"EDAD_NINO_POR_DEFECTO": "99"})

    assert edad == "17"
