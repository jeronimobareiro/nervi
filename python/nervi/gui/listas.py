# SPDX-License-Identifier: GPL-3.0-or-later
"""Lista desplegable agrupada (``docs/diseno-interfaz.md`` §Listas, 22/12/2026).

Tres columnas fijas: símbolo o ícono, nombre y, en gris a la derecha, un dato (nivel,
valor, unidad); encabezados de grupo que no se eligen y separadores. El texto de cada
opción (``currentText``) sigue siendo su nombre interno: lo que se dibuja va aparte."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QModelIndex, QPersistentModelIndex, QRect, QSize, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QKeyEvent,
    QPainter,
    QPaintEvent,
    QPen,
    QStandardItem,
    QWheelEvent,
)
from PySide6.QtWidgets import (
    QComboBox,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionComboBox,
    QStyleOptionViewItem,
    QStylePainter,
    QWidget,
)

from . import estilo

_BASE = Qt.ItemDataRole.UserRole.value
ROL_SIMBOLO, ROL_NOMBRE, ROL_DATO, ROL_TENUE, ROL_TIPO, ROL_ACCION = range(_BASE + 1, _BASE + 7)
#: Tipos de fila que no son una opción.
TITULO, SEPARADOR, ACCION = "titulo", "separador", "accion"
#: Ancho máximo de la lista abierta y aire a los costados, en píxeles.
ANCHO_MAXIMO, MARGEN = 360, 8
ALTO_SEPARADOR = 9

_Indice = QModelIndex | QPersistentModelIndex


def _negrita(fuente: QFont) -> QFont:
    f = QFont(fuente)
    f.setWeight(QFont.Weight.DemiBold)
    return f


def _chica(fuente: QFont) -> QFont:
    f = QFont(fuente)
    f.setPointSizeF(max(fuente.pointSizeF() - 1, 7))
    return f


class _Dibujo(QStyledItemDelegate):
    """Dibuja las filas de una :class:`Lista` en sus columnas."""

    def sizeHint(self, opcion: QStyleOptionViewItem, indice: _Indice) -> QSize:
        alto = ALTO_SEPARADOR if indice.data(ROL_TIPO) == SEPARADOR else estilo.actual.fila
        return QSize(0, alto)

    def paint(self, p: QPainter, opcion: QStyleOptionViewItem, indice: _Indice) -> None:
        t = estilo.actual
        lista = self.parent()
        assert isinstance(lista, Lista)
        r = QRect(opcion.rect)
        tipo = indice.data(ROL_TIPO)
        p.save()
        if tipo == SEPARADOR:
            p.setPen(QPen(QColor(t.borde), 1))
            p.drawLine(r.left(), r.center().y(), r.right(), r.center().y())
            p.restore()
            return
        elegida = bool(opcion.state & QStyle.StateFlag.State_Selected)
        if elegida and tipo != TITULO:
            p.fillRect(r, QColor(t.acento_suave))
        r.adjust(MARGEN, 0, -MARGEN, 0)
        fuente = lista.font()
        nombre = indice.data(ROL_NOMBRE) or ""
        if tipo == TITULO:
            f = _negrita(_chica(fuente))
            f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0.5)
            p.setFont(f)
            p.setPen(QColor(t.texto_3))
            p.drawText(r, _IZQUIERDA, nombre.upper())
            p.restore()
            return
        tenue = bool(indice.data(ROL_TENUE))
        if simbolo := indice.data(ROL_SIMBOLO):
            p.setFont(_negrita(fuente))
            p.setPen(QColor(t.texto_3 if tenue else t.texto))
            p.drawText(r, _IZQUIERDA, simbolo)
        if lista.ancho_simbolo:
            r.setLeft(r.left() + lista.ancho_simbolo)
        dato = indice.data(ROL_DATO) or ""
        if dato:
            f = _chica(fuente)
            p.setFont(f)
            p.setPen(QColor(t.texto_3))
            p.drawText(r, _DERECHA, dato)
            r.setRight(r.right() - QFontMetrics(f).horizontalAdvance(dato) - MARGEN)
        actual = indice.row() == lista.currentIndex() and tipo != ACCION
        f = _negrita(fuente) if actual else fuente
        p.setFont(f)
        p.setPen(QColor(t.texto_2 if tipo == ACCION else t.texto_3 if tenue else t.texto))
        ancho = r.width()
        p.drawText(
            r,
            _IZQUIERDA,
            QFontMetrics(f).elidedText(nombre, Qt.TextElideMode.ElideRight, ancho),
        )
        p.restore()


_IZQUIERDA = Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft
_DERECHA = Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight


class Lista(QComboBox):
    """Desplegable agrupado. Se llena con :meth:`agregar`, :meth:`titulo`,
    :meth:`separar` y :meth:`accion`; se usa como cualquier ``QComboBox``."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.ancho_simbolo = 0
        self.setItemDelegate(_Dibujo(self))
        self.setMaxVisibleItems(24)
        #: Última opción elegida: a la que se vuelve después de una fila-acción.
        self._anterior = -1
        #: Si lo que se elige viene de la lista abierta y no de la rueda o las flechas.
        self._desde_lista = False
        self.activated.connect(self._activada)

    # --- Llenado ------------------------------------------------------------------
    def clear(self) -> None:
        super().clear()
        self.ancho_simbolo = 0
        self._anterior = -1

    def agregar(
        self,
        texto: str,
        valor: object = None,
        *,
        simbolo: str = "",
        nombre: str | None = None,
        dato: str = "",
        tenue: bool = False,
        ayuda: str = "",
    ) -> None:
        """Una opción. ``texto`` es su nombre interno (``currentText``) y ``nombre``, lo
        que se lee si es distinto."""
        self.addItem(texto, valor)
        i = self.count() - 1
        self.setItemData(i, simbolo, ROL_SIMBOLO)
        self.setItemData(i, texto if nombre is None else nombre, ROL_NOMBRE)
        self.setItemData(i, dato, ROL_DATO)
        leido = " ".join(p for p in (simbolo, texto if nombre is None else nombre, dato) if p)
        self.setItemData(i, leido, Qt.ItemDataRole.AccessibleTextRole)
        self.setItemData(i, tenue, ROL_TENUE)
        if simbolo:
            ancho = QFontMetrics(_negrita(self.font())).horizontalAdvance(simbolo)
            self.ancho_simbolo = max(self.ancho_simbolo, ancho + 14)
        if self._ancho_fila(i) > ANCHO_MAXIMO:  # se recorta: el nombre entero, en la ayuda
            ayuda = "\n".join(t for t in (self.itemData(i, ROL_NOMBRE), ayuda) if t)
        if ayuda:
            self.setItemData(i, ayuda, Qt.ItemDataRole.ToolTipRole)

    def titulo(self, texto: str) -> None:
        """Encabezado de grupo: se lee, no se elige."""
        self._fija(TITULO, texto)

    def separar(self) -> None:
        self._fija(SEPARADOR, "")

    def _fija(self, tipo: str, texto: str) -> None:
        self.addItem("")
        i = self.count() - 1
        self.setItemData(i, tipo, ROL_TIPO)
        self.setItemData(i, texto, ROL_NOMBRE)
        self.setItemData(i, texto, Qt.ItemDataRole.AccessibleTextRole)
        fila = self.model().item(i)  # type: ignore[attr-defined]
        assert isinstance(fila, QStandardItem)
        fila.setFlags(Qt.ItemFlag.NoItemFlags)

    def accion(self, texto: str, hacer: Callable[[], object], dato: str = "") -> None:
        """Fila que lanza ``hacer`` y no cambia la opción elegida."""
        self.addItem("")
        i = self.count() - 1
        self.setItemData(i, ACCION, ROL_TIPO)
        self.setItemData(i, texto, ROL_NOMBRE)
        self.setItemData(i, dato, ROL_DATO)
        self.setItemData(i, texto, Qt.ItemDataRole.AccessibleTextRole)
        self.setItemData(i, hacer, ROL_ACCION)

    def opciones(self) -> list[int]:
        """Filas que son una opción (sin títulos, separadores ni acciones)."""
        return [i for i in range(self.count()) if self.itemData(i, ROL_TIPO) is None]

    def valores(self) -> list:
        """El dato de cada opción, en orden."""
        return [self.itemData(i) for i in self.opciones()]

    def textos(self) -> list[str]:
        """El nombre interno de cada opción, en orden."""
        return [self.itemText(i) for i in self.opciones()]

    # --- Uso ----------------------------------------------------------------------
    def _activada(self, i: int) -> None:
        hacer = self.itemData(i, ROL_ACCION)
        if hacer is None:
            self._anterior = i
            return
        self.blockSignals(True)
        self.setCurrentIndex(self._anterior)
        self.blockSignals(False)
        # La rueda y las flechas sobre la lista cerrada no lanzan la acción.
        if self._desde_lista:
            hacer()

    def wheelEvent(self, evento: QWheelEvent) -> None:
        self._desde_lista, self._anterior = False, self.currentIndex()
        super().wheelEvent(evento)

    def keyPressEvent(self, evento: QKeyEvent) -> None:
        self._desde_lista, self._anterior = False, self.currentIndex()
        super().keyPressEvent(evento)

    def showPopup(self) -> None:
        self._desde_lista, self._anterior = True, self.currentIndex()
        self.view().setMinimumWidth(max(self.width(), min(self.ancho_contenido(), ANCHO_MAXIMO)))
        super().showPopup()

    def ancho_contenido(self) -> int:
        """Ancho que pide la fila más larga."""
        return max((self._ancho_fila(i) for i in range(self.count())), default=0)

    def _ancho_fila(self, i: int) -> int:
        fm, chica = QFontMetrics(_negrita(self.font())), QFontMetrics(_chica(self.font()))
        dato = self.itemData(i, ROL_DATO) or ""
        ancho = fm.horizontalAdvance(self.itemData(i, ROL_NOMBRE) or "")
        if dato:
            ancho += chica.horizontalAdvance(dato) + 2 * MARGEN
        return ancho + self.ancho_simbolo + 2 * MARGEN + 12

    def rotulo(self) -> str:
        """Lo que se lee con la lista cerrada: símbolo y nombre."""
        i = self.currentIndex()
        simbolo, nombre = self.itemData(i, ROL_SIMBOLO) or "", self.itemData(i, ROL_NOMBRE) or ""
        # «ELU 1 · 1,4 D», pero «Σ Total de servicio».
        return f"{simbolo}{' · ' if len(simbolo) > 1 else '  '}{nombre}" if simbolo else nombre

    def paintEvent(self, evento: QPaintEvent) -> None:
        p = QStylePainter(self)
        opcion = QStyleOptionComboBox()
        self.initStyleOption(opcion)
        opcion.currentText = ""
        p.drawComplexControl(QStyle.ComplexControl.CC_ComboBox, opcion)
        r = self.style().subControlRect(
            QStyle.ComplexControl.CC_ComboBox,
            opcion,
            QStyle.SubControl.SC_ComboBoxEditField,
            self,
        )
        t = estilo.actual
        dato = self.itemData(self.currentIndex(), ROL_DATO) or ""
        fm, chica = self.fontMetrics(), QFontMetrics(_chica(self.font()))
        rotulo = self.rotulo()
        # El dato también se lee cerrada, si entra entero junto al nombre.
        ancho_dato = chica.horizontalAdvance(dato)
        if dato and fm.horizontalAdvance(rotulo) + ancho_dato + MARGEN <= r.width():
            p.setFont(_chica(self.font()))
            p.setPen(QColor(t.texto_3 if self.isEnabled() else t.deshabilitado))
            p.drawText(r, _DERECHA, dato)
            r.setRight(r.right() - ancho_dato - MARGEN)
        p.setFont(self.font())
        p.setPen(QColor(t.texto if self.isEnabled() else t.deshabilitado))
        p.drawText(r, _IZQUIERDA, fm.elidedText(rotulo, Qt.TextElideMode.ElideRight, r.width()))
        p.end()
