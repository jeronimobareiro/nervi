# SPDX-License-Identifier: GPL-3.0-or-later
"""Arranque de la aplicación de escritorio."""

from __future__ import annotations

import os
import sys

from PySide6.QtWidgets import QApplication, QMessageBox

from . import ajustes, estilo
from .sesion import Sesion, documento_ejemplo
from .ventana import Ventana, icono

#: Argumento para abrir sin la pantalla de carga (también NERVI_SIN_PANTALLA_CARGA=1).
SIN_PANTALLA_CARGA = "--sin-pantalla-carga"


def _cargar_nucleo() -> None:
    import nervi._core  # noqa: F401


def _cargar_normas() -> None:
    from .. import normas  # noqa: F401


def _preparar_visor() -> None:
    from . import vista3d

    vista3d.disponible()  # importa PyVista y VTK, lo que más tarda


#: Pasos de la pantalla de carga (Idea 4): texto y lo que se carga. El último abre la
#: ventana con el proyecto.
PASOS_CARGA = (
    ("Iniciando la interfaz…", lambda: None),
    ("Cargando el núcleo de cálculo (nervi_core)…", _cargar_nucleo),
    ("Cargando normas…", _cargar_normas),
    ("Preparando el visor 3D…", _preparar_visor),
    ("Abriendo el proyecto…", lambda: None),
)


def crear_ventana(argumentos: list[str]) -> Ventana:
    """Abre el proyecto indicado en la línea de comandos. Sin archivo, hace lo que
    diga la preferencia *Al abrir Nervi*: el ejemplo (por omisión), el último
    proyecto o un proyecto vacío."""
    archivos = [a for a in argumentos if not a.startswith("-")]
    inicio = ajustes.leer("general/inicio")
    recientes = ajustes.recientes() if inicio == "ultimo" else []
    vacio = inicio == "vacio" or bool(recientes)
    ventana = Ventana(Sesion(None if vacio else documento_ejemplo()))
    if archivos:
        ventana.abrir(archivos[0])
    elif recientes and not ventana.abrir(recientes[0]):
        ventana.sesion.nuevo(documento_ejemplo())
    return ventana


def comprobar_visor3d(captura: str | None = None) -> int:
    """Prueba del visor 3D para el ejecutable empaquetado (``--comprobar-visor3d``).

    Comprueba que PyVista, pyvistaqt y VTK estén incluidos y, con ``captura``,
    renderiza el pórtico de ejemplo a esa imagen sin pantalla. Devuelve 0 si
    todo anda (el ejecutable de Windows no tiene consola: se mira el código).
    """
    from . import vista3d

    motivo = vista3d.disponible()
    if motivo is not None:
        print(motivo, file=sys.stderr)
        return 1
    import vtkmodules.vtkRenderingOpenGL2  # noqa: F401  (el render real de VTK)

    if captura:
        from pathlib import Path

        sesion = Sesion(documento_ejemplo())
        sesion.calcular()
        ruta = vista3d.capturar(
            sesion.modelo, captura, sesion.resultado(), sesion.indices, "M", sesion.combinacion
        )
        if not Path(ruta).is_file() or Path(ruta).stat().st_size == 0:
            print(f"no se pudo escribir {ruta}", file=sys.stderr)
            return 1
    print("visor 3D: ok")
    return 0


def avisar_errores(parent=None) -> None:
    """Ningún error queda en silencio (error E2): una excepción que no atrapó nadie
    dentro de un slot de Qt se escribe en la consola y además se muestra en un aviso,
    con el detalle técnico desplegable para poder informarlo."""
    import traceback

    anterior = sys.excepthook
    mostrando = False

    def aviso(tipo, valor, rastro) -> None:
        nonlocal mostrando
        anterior(tipo, valor, rastro)
        if mostrando or issubclass(tipo, KeyboardInterrupt) or QApplication.instance() is None:
            return
        mostrando = True
        try:
            caja = QMessageBox(QMessageBox.Warning, "Error inesperado", "", parent=parent)
            caja.setText(
                "Nervi encontró un error y no pudo terminar lo que pediste.\n\n"
                f"{tipo.__name__}: {valor}"
            )
            caja.setDetailedText("".join(traceback.format_exception(tipo, valor, rastro)))
            caja.exec()
        finally:
            mostrando = False

    sys.excepthook = aviso


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv if argv is None else argv
    if "--comprobar-visor3d" in argv:
        resto = argv[argv.index("--comprobar-visor3d") + 1 :]
        return comprobar_visor3d(resto[0] if resto else None)
    app = QApplication.instance() or QApplication(argv)
    app.setApplicationName("Nervi")
    app.setOrganizationName("Nervi")
    app.setWindowIcon(icono())
    estilo.aplicar(app, tema=ajustes.tema())
    argumentos = [a for a in argv[1:] if a != SIN_PANTALLA_CARGA]
    pantalla = None
    if SIN_PANTALLA_CARGA not in argv and not os.environ.get("NERVI_SIN_PANTALLA_CARGA"):
        from .pantalla_carga import PantallaCarga

        pantalla = PantallaCarga([texto for texto, _ in PASOS_CARGA])
        pantalla.show()
    for k, (_texto, cargar) in enumerate(PASOS_CARGA[:-1]):
        if pantalla is not None:
            pantalla.paso(k)
        cargar()
    if pantalla is not None:
        pantalla.paso(len(PASOS_CARGA) - 1)
    ventana = crear_ventana(argumentos)
    ventana.show()
    avisar_errores(ventana)
    if pantalla is not None:
        pantalla.terminar(ventana)
    return app.exec()
