# SPDX-License-Identifier: GPL-3.0-or-later
"""Punto de entrada del ejecutable de escritorio (PyInstaller)."""

import faulthandler
import os
import sys
import traceback
from pathlib import Path


def _registro_de_errores() -> None:
    """El ejecutable de Windows no tiene consola: un error al arrancar cierra Nervi sin
    dejar rastro. Los cierres abruptos dentro de Qt o de ``ctypes`` (``faulthandler``)
    y, si no hay consola, toda la salida de errores van a
    ``%LOCALAPPDATA%\\Nervi\\nervi-error.log`` (en Linux, ``~/.local/state/Nervi/``)."""
    base = os.environ.get("LOCALAPPDATA") or os.path.join(Path.home(), ".local", "state")
    carpeta = Path(base) / "Nervi"
    try:
        carpeta.mkdir(parents=True, exist_ok=True)
        registro = open(carpeta / "nervi-error.log", "w", encoding="utf-8", buffering=1)
    except OSError:
        return
    if sys.stderr is None:
        sys.stderr = registro
    if sys.stdout is None:
        sys.stdout = registro
    faulthandler.enable(registro)
    anterior = sys.excepthook

    def _anotar(tipo, valor, rastro):
        traceback.print_exception(tipo, valor, rastro, file=registro)
        anterior(tipo, valor, rastro)

    sys.excepthook = _anotar


if __name__ == "__main__":
    _registro_de_errores()
    from nervi.gui import main

    sys.exit(main())
