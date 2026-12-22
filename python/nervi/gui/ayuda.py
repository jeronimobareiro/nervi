# SPDX-License-Identifier: GPL-3.0-or-later
"""Ventanas del menú *Ayuda*: *Primeros pasos* (F1), el recorrido por las etapas, y
*Atajos de teclado*, que sale de las acciones de la ventana para no quedar vieja."""

from __future__ import annotations

from collections.abc import Callable, Sequence

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (
    QDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from . import estilo, iconos
from .etapas import ETAPAS, ICONOS

#: Qué se hace en cada etapa, en el orden de ``etapas.ETAPAS``.
PASOS_EDIFICIO: tuple[str, ...] = (
    "Definí los pisos y los ejes, y dibujá columnas, vigas, losas y muros en la planta. "
    "El modelo de cálculo se arma solo.",
    "Cargá cada piso (permanente, sobrecarga, viento) y revisá las combinaciones. El peso "
    "propio ya está incluido.",
    "Tocá Calcular o F5. Vas a ver los diagramas, las reacciones y los desplazamientos.",
    "Con F6, Nervi arma vigas y columnas con la norma del proyecto y marca las que no cumplen.",
    "Elegí los capítulos y exportá la memoria de cálculo en PDF.",
)
PASOS_BARRAS: tuple[str, ...] = (
    "Dibujá los nudos, las barras y los apoyos.",
    "Poné cargas sobre nudos y barras, y armá las combinaciones.",
    *PASOS_EDIFICIO[2:],
)

#: Teclas de los lienzos, que no son acciones de la ventana.
TECLAS_DIBUJO: tuple[tuple[str, str], ...] = (
    ("Esc", "Cancelar la herramienta y volver a Seleccionar"),
    ("Retroceso", "Quitar el último punto dibujado"),
    ("Supr", "Borrar lo elegido"),
    ("Shift + clic", "Sumar a la elección"),
    ("Ctrl + clic", "Quitar de la elección"),
    ("F o Inicio", "Encuadrar todo"),
    ("+ y −", "Acercar y alejar (también la rueda)"),
    ("Espacio + arrastrar", "Desplazar la vista (también el botón del medio)"),
)


class _Ventana(QDialog):
    """Cabecera con título, contenido y *Cerrar* (patrón P3 de ``docs/interfaz.md``)."""

    def __init__(self, titulo: str, icono: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(titulo)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(0, 0, 0, 0)
        raiz.setSpacing(0)
        cabecera, c = self._franja("barra")
        dibujo = QLabel()
        dibujo.setPixmap(iconos.pixmap(icono, estilo.actual.acento, 20, self.devicePixelRatioF()))
        rotulo = QLabel(titulo)
        rotulo.setObjectName("titulo")
        c.addWidget(dibujo)
        c.addWidget(rotulo)
        c.addStretch()
        raiz.addWidget(cabecera)
        pagina = QWidget()
        pagina.setObjectName("pagina_ajustes")
        pagina.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.cuerpo = QVBoxLayout(pagina)
        self.cuerpo.setContentsMargins(20, 16, 20, 16)
        self.cuerpo.setSpacing(12)
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QScrollArea.Shape.NoFrame)
        area.setWidget(pagina)
        raiz.addWidget(area, 1)
        pie, p = self._franja("pie_ajustes")
        p.addStretch()
        cerrar = QPushButton("Cerrar")
        cerrar.setObjectName("primario")
        cerrar.setDefault(True)
        cerrar.clicked.connect(self.accept)
        p.addWidget(cerrar)
        raiz.addWidget(pie)

    @staticmethod
    def _franja(nombre: str) -> tuple[QWidget, QHBoxLayout]:
        w = QWidget()
        w.setObjectName(nombre)
        w.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        h = QHBoxLayout(w)
        h.setContentsMargins(16, 10, 16, 10)
        return w, h


class PrimerosPasos(_Ventana):
    """El recorrido por las etapas; el botón de cada paso lleva a la suya. Sin ``ir``
    (desde la pantalla de inicio, sin proyecto todavía) no hay botones."""

    def __init__(self, edificio: bool, ir: Callable[[int], None] | None, parent: QWidget) -> None:
        super().__init__("Primeros pasos", "ayuda", parent)
        self.resize(620, 480)
        self.botones: list[QPushButton] = []
        pasos = PASOS_EDIFICIO if edificio else PASOS_BARRAS
        for n, (nombre, texto) in enumerate(zip(ETAPAS, pasos, strict=True)):
            fila = QHBoxLayout()
            fila.setSpacing(12)
            dibujo = QLabel()
            dibujo.setPixmap(
                iconos.pixmap(ICONOS[n], estilo.actual.acento, 24, self.devicePixelRatioF())
            )
            fila.addWidget(dibujo, 0, Qt.AlignmentFlag.AlignTop)
            capa = QVBoxLayout()
            capa.setSpacing(2)
            titulo = QLabel(nombre)
            titulo.setObjectName("titulo")
            detalle = QLabel(texto)
            detalle.setObjectName("tenue")
            detalle.setWordWrap(True)
            capa.addWidget(titulo)
            capa.addWidget(detalle)
            fila.addLayout(capa, 1)
            if ir is not None:
                boton = QPushButton("Ir")
                boton.setAccessibleName(f"Ir a {nombre}")
                boton.setToolTip(f"Ir a {nombre} · Ctrl+{n + 1}")
                boton.setAutoDefault(False)
                boton.clicked.connect(self.accept)
                boton.clicked.connect(lambda _=False, n=n, ir=ir: ir(n))
                self.botones.append(boton)
                fila.addWidget(boton, 0, Qt.AlignmentFlag.AlignTop)
            self.cuerpo.addLayout(fila)
        self.cuerpo.addStretch()


class AtajosTeclado(_Ventana):
    """Los atajos de ``acciones`` (las visibles que tienen uno) y las teclas del dibujo."""

    def __init__(self, acciones: Sequence[QAction], parent: QWidget) -> None:
        super().__init__("Atajos de teclado", "ayuda", parent)
        self.resize(520, 560)
        self.filas: list[tuple[str, str]] = []
        vistos: set[str] = set()
        for a in acciones:
            tecla = a.shortcut().toString(QKeySequence.SequenceFormat.NativeText)
            if tecla and a.isVisible() and tecla not in vistos:
                vistos.add(tecla)
                self.filas.append((tecla, a.text().replace("&", "")))
        self._grupo("Programa", self.filas)
        self._grupo("Dibujo y vistas", TECLAS_DIBUJO)
        self.cuerpo.addStretch()

    def _grupo(self, titulo: str, filas: Sequence[tuple[str, str]]) -> None:
        rotulo = QLabel(titulo.upper())
        rotulo.setObjectName("seccion")
        self.cuerpo.addWidget(rotulo)
        grilla = QGridLayout()
        grilla.setHorizontalSpacing(20)
        grilla.setVerticalSpacing(6)
        grilla.setColumnStretch(1, 1)
        for k, (tecla, texto) in enumerate(filas):
            etiqueta = QLabel(tecla)
            etiqueta.setObjectName("etiqueta")
            grilla.addWidget(etiqueta, k, 0, Qt.AlignmentFlag.AlignLeft)
            grilla.addWidget(QLabel(texto), k, 1)
        self.cuerpo.addLayout(grilla)
