# SPDX-License-Identifier: GPL-3.0-or-later
"""Paneles acoplables de la ventana y distribuciones guardadas.

Cada panel (Estructura, Propiedades, Tablas y resultados, Asistente de IA) es un
``QDockWidget``: se acopla a cualquier borde, se apila en pestañas con otro, se
desacopla a una ventana propia (que puede ir a otro monitor) y se cierra; *Ver ›
Paneles* los vuelve a abrir. La distribución se guarda al cerrar y se recupera al
abrir; además se pueden guardar distribuciones con nombre y volver a la de fábrica.

Todo con Qt (PySide6), sin bibliotecas de acople en C++.
"""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import QByteArray, QSize, Qt
from PySide6.QtGui import QMouseEvent, QPainter, QPaintEvent
from PySide6.QtWidgets import (
    QDockWidget,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QScrollArea,
    QSizePolicy,
    QToolButton,
    QWidget,
)

from . import ajustes, estilo, iconos

#: Versión de la distribución guardada: si cambian los paneles, las viejas no se usan.
#: 2 (03/12/2026): Propiedades pasa debajo del árbol, a la izquierda (Idea 11); la
#: distribución que quedó guardada con la versión 1 se reemplaza por la nueva de fábrica.
VERSION = 2
CLAVE_GEOMETRIA = "ventana/geometria"
CLAVE_ESTADO = "ventana/estado"
GRUPO_DISTRIBUCIONES = "distribuciones"
#: Lo menos que se puede achicar el contenido de un panel antes de desplazarse (E1).
ANCHO_MINIMO = 160
ALTO_MINIMO = 90


class EtiquetaRecortable(QLabel):
    """Etiqueta de una línea que, si no entra, se recorta con «…» en vez de fijar el
    ancho mínimo de la ventana (error E1: en Windows, con la ventana angosta o en una
    distribución de Snap, el nombre del archivo, los textos de la barra de estado y los
    títulos de los paneles empujaban afuera los botones de la ventana y la parte de
    abajo)."""

    def __init__(self, texto: str = "", **kwargs: Any) -> None:
        super().__init__(texto, **kwargs)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)

    def minimumSizeHint(self) -> QSize:
        return QSize(0, super().minimumSizeHint().height())

    def paintEvent(self, evento: QPaintEvent) -> None:
        fm = self.fontMetrics()
        if fm.horizontalAdvance(self.text()) <= self.contentsRect().width():
            super().paintEvent(evento)
            return
        p = QPainter(self)
        p.setPen(self.palette().color(self.foregroundRole()))
        r = self.contentsRect()
        p.drawText(
            r,
            int(self.alignment()),
            fm.elidedText(self.text(), Qt.TextElideMode.ElideRight, r.width()),
        )
        p.end()


class TituloPanel(QWidget):
    """Barra de título de un panel: su nombre, *Desacoplar* y *Cerrar*. Se arrastra
    para moverlo y doble clic lo desacopla o lo vuelve a acoplar."""

    def __init__(self, dock: QDockWidget) -> None:
        super().__init__(dock)
        self.setObjectName("titulo_panel")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.dock = dock
        capa = QHBoxLayout(self)
        capa.setContentsMargins(12, 6, 6, 4)
        capa.setSpacing(2)
        self.etiqueta = EtiquetaRecortable(dock.windowTitle(), objectName="titulo_arbol")
        capa.addWidget(self.etiqueta, 1)
        self.b_flotar = estilo.nombrado(QToolButton(), "boton_panel")
        self.b_cerrar = estilo.nombrado(QToolButton(), "boton_panel")
        for b, ayuda in ((self.b_flotar, "Desacoplar"), (self.b_cerrar, "Cerrar")):
            b.setToolTip(ayuda)
            b.setAccessibleName(ayuda)
            b.setIconSize(QSize(14, 14))
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            capa.addWidget(b)
        self.b_flotar.clicked.connect(lambda: dock.setFloating(not dock.isFloating()))
        self.b_cerrar.clicked.connect(dock.close)
        dock.windowTitleChanged.connect(self.etiqueta.setText)
        dock.topLevelChanged.connect(self._flotando)
        self.actualizar_iconos()

    def agregar_boton(self, icono: str, ayuda: str) -> QToolButton:
        """Un botón propio del panel, antes de *Desacoplar*."""
        b = QToolButton()
        b.setObjectName("boton_panel")
        b.setProperty("icono", icono)
        b.setToolTip(ayuda)
        b.setAccessibleName(ayuda)
        b.setIconSize(QSize(14, 14))
        b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        b.setIcon(iconos.qicon(icono, estilo.actual, 14, self.devicePixelRatioF()))
        capa = self.layout()
        assert isinstance(capa, QHBoxLayout)
        capa.insertWidget(1, b)
        return b

    def _flotando(self, flotando: bool) -> None:
        texto = "Acoplar" if flotando else "Desacoplar"
        self.b_flotar.setToolTip(texto)
        self.b_flotar.setAccessibleName(texto)

    def actualizar_iconos(self) -> None:
        dpr = self.devicePixelRatioF()
        self.b_flotar.setIcon(iconos.qicon("desacoplar", estilo.actual, 14, dpr))
        self.b_cerrar.setIcon(iconos.qicon("cerrar", estilo.actual, 14, dpr))

    def mouseDoubleClickEvent(self, evento: QMouseEvent) -> None:
        if evento.button() == Qt.MouseButton.LeftButton:
            self.dock.setFloating(not self.dock.isFloating())
            evento.accept()
            return
        super().mouseDoubleClickEvent(evento)


def desplazable(widget: QWidget) -> QScrollArea:
    """``widget`` dentro de un área que se desplaza cuando el panel queda más chico que
    lo que ``widget`` necesita.

    Sin esto, el mínimo del contenido de cada panel (el formulario de Propiedades, las
    tablas) se sumaba al de la ventana, que no bajaba de unos 900 x 720 px. En Windows,
    una distribución de Snap o una pantalla con escala de 125 a 150 % le dan menos lugar,
    y la ventana quedaba recortada: sin el botón de cerrar ni la parte de abajo (error
    E1). Con el panel de tamaño normal no cambia nada: el área toma todo el contenido y
    no muestra barras de desplazamiento."""
    area = estilo.nombrado(QScrollArea(), "desplazable_panel")
    area.setWidget(widget)
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.Shape.NoFrame)
    # setWidget le pone fondo propio al contenido, con la paleta y no con el tema: se le
    # quita para que se vea el del panel.
    widget.setAutoFillBackground(False)
    area.viewport().setAutoFillBackground(False)
    area.setMinimumSize(ANCHO_MINIMO, ALTO_MINIMO)
    return area


def crear_panel(ventana: QMainWindow, clave: str, titulo: str, widget: QWidget) -> QDockWidget:
    """Un panel acoplable con ``widget`` adentro. ``clave`` es su nombre en la
    distribución guardada (no se cambia)."""
    dock = estilo.nombrado(QDockWidget(titulo, ventana), f"panel_{clave}")
    dock.setWidget(desplazable(widget))
    dock.setFeatures(
        QDockWidget.DockWidgetFeature.DockWidgetClosable
        | QDockWidget.DockWidgetFeature.DockWidgetMovable
        | QDockWidget.DockWidgetFeature.DockWidgetFloatable
    )
    dock.setTitleBarWidget(TituloPanel(dock))
    dock.toggleViewAction().setText(titulo)
    return dock


def _bytes(valor: object) -> QByteArray | None:
    if isinstance(valor, QByteArray) and not valor.isEmpty():
        return valor
    if isinstance(valor, bytes | bytearray) and valor:
        return QByteArray(bytes(valor))
    return None


def guardar_al_cerrar(ventana: QMainWindow) -> None:
    """Guarda el tamaño, la posición y la distribución de la ventana."""
    cfg = ajustes.configuracion()
    cfg.setValue(CLAVE_GEOMETRIA, ventana.saveGeometry())
    cfg.setValue(CLAVE_ESTADO, ventana.saveState(VERSION))


def recuperar(ventana: QMainWindow) -> bool:
    """Vuelve a la ventana y la distribución de la última vez. ``False`` si no había."""
    cfg = ajustes.configuracion()
    geometria = _bytes(cfg.value(CLAVE_GEOMETRIA))
    estado = _bytes(cfg.value(CLAVE_ESTADO))
    if geometria is not None:
        ventana.restoreGeometry(geometria)
    return estado is not None and ventana.restoreState(estado, VERSION)


def distribuciones() -> list[str]:
    """Nombres de las distribuciones guardadas, en orden alfabético."""
    cfg = ajustes.configuracion()
    cfg.beginGroup(GRUPO_DISTRIBUCIONES)
    nombres = sorted(cfg.childKeys(), key=str.casefold)
    cfg.endGroup()
    return nombres


def _clave(nombre: str) -> str:
    nombre = nombre.strip().replace("/", "-").replace("\\", "-")
    if not nombre:
        raise ValueError("La distribución necesita un nombre")
    return f"{GRUPO_DISTRIBUCIONES}/{nombre}"


def guardar_distribucion(ventana: QMainWindow, nombre: str) -> str:
    """Guarda la distribución actual con ``nombre`` (la reemplaza si ya existe)."""
    clave = _clave(nombre)
    ajustes.configuracion().setValue(clave, ventana.saveState(VERSION))
    return clave.split("/", 1)[1]


def aplicar_distribucion(ventana: QMainWindow, nombre: str) -> bool:
    estado = _bytes(ajustes.configuracion().value(_clave(nombre)))
    return estado is not None and ventana.restoreState(estado, VERSION)


def borrar_distribucion(nombre: str) -> None:
    ajustes.configuracion().remove(_clave(nombre))
