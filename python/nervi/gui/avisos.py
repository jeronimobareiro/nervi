# SPDX-License-Identifier: GPL-3.0-or-later
"""Ventanas de aviso de la interfaz, con un solo criterio (``docs/interfaz.md`` §3.1, P9).

Toda ventana modal que le avisa algo a la persona sale de acá: el ícono es del catálogo
(``iconos.py``) en los colores del tema, sin los íconos nativos del sistema, y los
botones dicen su texto en español aunque falte la traducción de Qt. Aprobado por
Jerónimo Bareiro el 03/12/2026.

- :func:`aviso`: algo no se pudo hacer (abrir, guardar, importar, exportar, conectar),
  falta un componente o hubo un error inesperado. Ícono ``aviso`` en ``aviso_texto``.
- :func:`informacion`: algo que conviene saber y no corta el trabajo. Ícono ``info``
  en ``acento``.
- :func:`pregunta`: hay que decidir antes de seguir. Ícono ``ayuda`` en ``acento``.

:func:`instalar_traduccion` carga la traducción al español de Qt para los textos
propios de Qt (*Mostrar detalles…*, diálogos de archivos).

:class:`IconoAyuda` es el ícono universal de ayuda (fila 8 de la tabla): un «?» chico
que muestra la ayuda con solo pasar el mouse, en vez de un texto escrito en el panel.
"""

from __future__ import annotations

from PySide6.QtCore import QEvent, QLibraryInfo, QLocale, QPoint, QSize, Qt, QTranslator
from PySide6.QtGui import QEnterEvent, QPainter, QPaintEvent
from PySide6.QtWidgets import QApplication, QMessageBox, QToolTip, QWidget

from . import estilo, iconos

#: Ícono del catálogo de cada clase de aviso.
ICONOS = {"aviso": "aviso", "informacion": "info", "pregunta": "ayuda"}
#: Texto en español de los botones estándar.
BOTONES = {
    QMessageBox.StandardButton.Ok: "Aceptar",
    QMessageBox.StandardButton.Cancel: "Cancelar",
    QMessageBox.StandardButton.Discard: "Descartar",
    QMessageBox.StandardButton.Yes: "Sí",
    QMessageBox.StandardButton.No: "No",
    QMessageBox.StandardButton.Save: "Guardar",
    QMessageBox.StandardButton.Close: "Cerrar",
}
LADO_ICONO = 36


def _color(clase: str) -> str:
    t = estilo.actual
    return t.aviso_texto if clase == "aviso" else t.acento


def caja(
    clase: str,
    parent: QWidget | None,
    titulo: str,
    texto: str,
    botones: QMessageBox.StandardButton = QMessageBox.StandardButton.Ok,
    defecto: QMessageBox.StandardButton = QMessageBox.StandardButton.NoButton,
    detalle: str | None = None,
) -> QMessageBox:
    """La ventana de aviso armada, sin mostrar (para quien necesite ajustarla)."""
    c = QMessageBox(QMessageBox.Icon.NoIcon, titulo, texto, botones, parent)
    escala = c.devicePixelRatioF() if parent is None else parent.devicePixelRatioF()
    c.setIconPixmap(iconos.pixmap(ICONOS[clase], _color(clase), LADO_ICONO, escala))
    c.setAccessibleName(titulo)
    for boton, nombre in BOTONES.items():
        b = c.button(boton)
        if b is not None:
            b.setText(nombre)
    if defecto != QMessageBox.StandardButton.NoButton:
        c.setDefaultButton(defecto)
    if detalle:
        c.setDetailedText(detalle)
    return c


def aviso(parent: QWidget | None, titulo: str, texto: str, detalle: str | None = None) -> None:
    caja("aviso", parent, titulo, texto, detalle=detalle).exec()


def informacion(parent: QWidget | None, titulo: str, texto: str) -> None:
    caja("informacion", parent, titulo, texto).exec()


def pregunta(
    parent: QWidget | None,
    titulo: str,
    texto: str,
    botones: QMessageBox.StandardButton = QMessageBox.StandardButton.Yes
    | QMessageBox.StandardButton.No,
    defecto: QMessageBox.StandardButton = QMessageBox.StandardButton.NoButton,
) -> QMessageBox.StandardButton:
    """Devuelve el botón elegido (``QMessageBox.Yes``, ``Discard``…)."""
    return QMessageBox.StandardButton(
        caja("pregunta", parent, titulo, texto, botones, defecto).exec()
    )


def instalar_traduccion(app: QApplication) -> bool:
    """Carga la traducción al español de los textos propios de Qt. ``False`` si no está
    (los botones de :func:`caja` igual van en español)."""
    traductor = QTranslator(app)  # con ``app`` de padre, Qt lo mantiene vivo
    ruta = QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
    if not traductor.load(QLocale(QLocale.Language.Spanish), "qtbase", "_", ruta):
        return False
    app.installTranslator(traductor)
    return True


class IconoAyuda(QWidget):
    """Ícono universal de ayuda (``ayuda`` del catálogo, 16 px): al pasar el mouse muestra
    su texto enseguida, sin hacer clic. En ``texto_3`` y en ``acento`` con el mouse encima.
    Aprobado por Jerónimo Bareiro el 03/12/2026 (``docs/interfaz.md`` §3.1, fila 8)."""

    LADO = 16

    def __init__(self, texto: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._encima = False
        self.setFixedSize(QSize(self.LADO + 4, self.LADO + 4))
        self.setCursor(Qt.CursorShape.WhatsThisCursor)
        self.ayuda(texto)

    def ayuda(self, texto: str) -> None:
        self.setToolTip(texto)
        self.setAccessibleName("Ayuda")
        self.setAccessibleDescription(texto)

    def enterEvent(self, evento: QEnterEvent) -> None:
        self._encima = True
        self.update()
        if self.toolTip():
            QToolTip.showText(self.mapToGlobal(QPoint(0, self.height())), self.toolTip(), self)
        super().enterEvent(evento)

    def leaveEvent(self, evento: QEvent) -> None:
        self._encima = False
        self.update()
        QToolTip.hideText()
        super().leaveEvent(evento)

    def paintEvent(self, _evento: QPaintEvent) -> None:
        t = estilo.actual
        color = t.acento if self._encima else t.texto_3
        p = QPainter(self)
        p.drawPixmap(2, 2, iconos.pixmap("ayuda", color, self.LADO, self.devicePixelRatioF()))
        p.end()
