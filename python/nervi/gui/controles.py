# SPDX-License-Identifier: GPL-3.0-or-later
"""Controles propios de la ventana con el estado del trabajo a la vista: las flechas entre
etapas, el punto de estado del cálculo, el botón *Calcular* y los botones de la barra de
estado (``docs/interfaz.md``, zonas 1 y 9; aprobados con maqueta el 22/12/2026).

Se dibujan con ``estilo.actual`` en cada pintada, así que siguen el cambio de tema."""

from __future__ import annotations

from enum import Enum

from PySide6.QtCore import QObject, QPoint, QPointF, QRect, QRectF, QSize, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QPainter,
    QPaintEvent,
    QPen,
    QPolygonF,
    QResizeEvent,
)
from PySide6.QtWidgets import (
    QCheckBox,
    QLabel,
    QPushButton,
    QRadioButton,
    QSizePolicy,
    QStyle,
    QStyleOptionButton,
    QStylePainter,
    QWidget,
    QWidgetAction,
)

from . import estilo


class EstadoCalculo(Enum):
    """Cómo están los resultados respecto del modelo."""

    VACIO = "vacio"
    SIN_CALCULAR = "sin_calcular"
    DESACTUALIZADO = "desactualizado"
    AL_DIA = "al_dia"


#: Texto de cada estado en la barra de estado y en la ayuda de *Calcular*.
TEXTOS_ESTADO: dict[EstadoCalculo, str] = {
    EstadoCalculo.VACIO: "Modelo vacío",
    EstadoCalculo.SIN_CALCULAR: "Sin calcular · F5 para calcular",
    EstadoCalculo.DESACTUALIZADO: "Resultados desactualizados · F5 para calcular",
    EstadoCalculo.AL_DIA: "Resultados al día",
}


def color_estado(estado: EstadoCalculo) -> str | None:
    """Color del punto de ``estado`` en el tema actual; ``None`` si no lleva punto."""
    if estado is EstadoCalculo.VACIO:
        return None
    return estilo.actual.ok if estado is EstadoCalculo.AL_DIA else estilo.actual.pendiente


def _dibujar_punto(p: QPainter, estado: EstadoCalculo, centro: QPointF, radio: float) -> None:
    color = color_estado(estado)
    if color is None:
        return
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(color))
    p.drawEllipse(centro, radio, radio)


class FlechaEtapa(QWidget):
    """Ángulo recto y plano entre dos etapas: en el acento hasta la etapa activa y en
    ``borde_fuerte`` lo que falta."""

    #: Vértices del trazo, en píxeles, dentro de los 9 x 14 del control.
    PUNTOS = ((1.5, 1.5), (7.0, 7.0), (1.5, 12.5))
    TRAZO = 2.5

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(9, 14)
        self.recorrida = False

    def marcar(self, recorrida: bool) -> None:
        if recorrida != self.recorrida:
            self.recorrida = recorrida
            self.update()

    def color(self) -> str:
        return estilo.actual.acento if self.recorrida else estilo.actual.borde_fuerte

    def paintEvent(self, evento: QPaintEvent) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(
            QPen(
                QColor(self.color()),
                self.TRAZO,
                Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.FlatCap,
                Qt.PenJoinStyle.MiterJoin,
            )
        )
        p.drawPolyline(QPolygonF([QPointF(x, y) for x, y in self.PUNTOS]))
        p.end()


class PuntoEstado(QWidget):
    """Punto de 8 px con el color del estado del cálculo."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(14, 14)
        self.estado = EstadoCalculo.VACIO

    def poner(self, estado: EstadoCalculo) -> None:
        self.estado = estado
        self.setVisible(color_estado(estado) is not None)
        self.update()

    def paintEvent(self, evento: QPaintEvent) -> None:
        p = QPainter(self)
        _dibujar_punto(p, self.estado, QRectF(self.rect()).center() + QPointF(2, 0), 4)
        p.end()


class BotonCalcular(QPushButton):
    """Botón principal de la ventana: ícono, «Calcular», punto de estado y «F5». Compacto
    (ventana angosta) queda en el ícono y el punto."""

    TEXTO, ATAJO = "Calcular", "F5"
    LADO, HUECO, MARGEN, PUNTO = 16, 7, 12, 8
    ANCHO_COMPACTO = 44

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("primario")
        self.setProperty("sobre_primario", True)
        self.setProperty("icono", "calcular")
        self.setIconSize(QSize(self.LADO, self.LADO))
        self.setAccessibleName(self.TEXTO)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.compacto = False
        self.estado = EstadoCalculo.VACIO
        self.poner_estado(EstadoCalculo.VACIO)

    def poner_estado(self, estado: EstadoCalculo) -> None:
        self.estado = estado
        self.setToolTip(f"Calcular (F5) · {TEXTOS_ESTADO[estado].split(' · ')[0]}")
        self.setAccessibleDescription(TEXTOS_ESTADO[estado])
        self.update()

    def poner_compacto(self, compacto: bool) -> None:
        if compacto != self.compacto:
            self.compacto = compacto
            self.updateGeometry()
            self.update()

    def _fuente_atajo(self) -> QFont:
        f = QFont(self.font())
        f.setWeight(QFont.Weight.Normal)
        f.setPointSizeF(max(self.font().pointSizeF() - 1, 7))
        return f

    def _anchos(self) -> list[int]:
        """Ancho de cada pieza, de izquierda a derecha. El lugar del punto se reserva
        siempre: el botón no cambia de ancho con el estado."""
        if self.compacto:
            return [self.LADO, self.PUNTO]
        return [
            self.LADO,
            self.fontMetrics().horizontalAdvance(self.TEXTO),
            self.PUNTO,
            QFontMetrics(self._fuente_atajo()).horizontalAdvance(self.ATAJO),
        ]

    def sizeHint(self) -> QSize:
        self.ensurePolished()
        alto = super().sizeHint().height()
        if self.compacto:
            return QSize(self.ANCHO_COMPACTO, alto)
        anchos = self._anchos()
        return QSize(sum(anchos) + self.HUECO * (len(anchos) - 1) + 2 * self.MARGEN, alto)

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    def paintEvent(self, evento: QPaintEvent) -> None:
        p = QStylePainter(self)
        opcion = QStyleOptionButton()
        self.initStyleOption(opcion)
        opcion.icon = type(opcion.icon)()
        p.drawControl(QStyle.ControlElement.CE_PushButton, opcion)

        anchos = self._anchos()
        x = (self.width() - sum(anchos) - self.HUECO * (len(anchos) - 1)) // 2
        alto = self.height()
        self.icon().paint(p, QRect(x, (alto - self.LADO) // 2, self.LADO, self.LADO))
        x += anchos[0] + self.HUECO
        color = QColor(
            estilo.actual.sobre_primario if self.isEnabled() else estilo.actual.deshabilitado
        )
        if not self.compacto:
            p.setPen(color)
            p.setFont(self.font())
            p.drawText(QRect(x, 0, anchos[1], alto), Qt.AlignmentFlag.AlignCenter, self.TEXTO)
            x += anchos[1] + self.HUECO
        _dibujar_punto(p, self.estado, QPointF(x + self.PUNTO / 2, alto / 2), self.PUNTO / 2)
        if not self.compacto:
            x += self.PUNTO + self.HUECO
            color.setAlphaF(0.7)
            p.setPen(color)
            p.setFont(self._fuente_atajo())
            p.drawText(QRect(x, 0, anchos[3], alto), Qt.AlignmentFlag.AlignCenter, self.ATAJO)
        p.end()


class BotonPie(QPushButton):
    """Botón de la barra de estado. Si no entra se recorta con «…», como
    ``paneles.EtiquetaRecortable``: no fija el ancho mínimo de la ventana (error E1)."""

    def __init__(self, ayuda: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("pie")
        self.setToolTip(ayuda)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)

    def minimumSizeHint(self) -> QSize:
        return QSize(0, super().minimumSizeHint().height())

    def paintEvent(self, evento: QPaintEvent) -> None:
        p = QStylePainter(self)
        opcion = QStyleOptionButton()
        self.initStyleOption(opcion)
        falta = self.sizeHint().width() - self.width()
        if falta > 0:
            fm = self.fontMetrics()
            lugar = max(fm.horizontalAdvance(self.text()) - falta, 0)
            opcion.text = fm.elidedText(self.text(), Qt.TextElideMode.ElideRight, lugar)
        p.drawControl(QStyle.ControlElement.CE_PushButton, opcion)
        p.end()


class Interruptor(QCheckBox):
    """Prende o apaga una parte de la interfaz (*Preferencias › Interfaz*): riel de
    34 x 18 px con el tirador a la derecha cuando está prendido."""

    ANCHO, ALTO = 34, 18

    def __init__(self, nombre: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setAccessibleName(nombre)
        self.setFixedSize(self.ANCHO + 4, self.ALTO + 4)

    def hitButton(self, pos: QPoint) -> bool:
        return self.rect().contains(pos)

    def paintEvent(self, evento: QPaintEvent) -> None:
        t = estilo.actual
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        riel = QRectF(2, 2, self.ANCHO, self.ALTO)
        if self.hasFocus():
            p.setPen(QPen(QColor(t.foco), 1))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(riel.adjusted(-1.5, -1.5, 1.5, 1.5), 10.5, 10.5)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(t.acento if self.isChecked() else t.borde_fuerte))
        p.drawRoundedRect(riel, self.ALTO / 2, self.ALTO / 2)
        x = riel.right() - self.ALTO / 2 if self.isChecked() else riel.left() + self.ALTO / 2
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(QPointF(x, riel.center().y()), self.ALTO / 2 - 3, self.ALTO / 2 - 3)
        p.end()


class TarjetaOpcion(QRadioButton):
    """Opción de un grupo excluyente con su explicación debajo, en un recuadro que toma
    el acento cuando está elegida."""

    def __init__(self, titulo: str, detalle: str, parent: QWidget | None = None) -> None:
        super().__init__(titulo, parent)
        self.setObjectName("tarjeta")
        self.setAccessibleDescription(detalle)
        self.detalle = QLabel(detalle, self)
        self.detalle.setObjectName("tenue")
        self.detalle.setWordWrap(True)
        self.detalle.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setFixedHeight(96)
        self.setMinimumWidth(200)

    def hitButton(self, pos: QPoint) -> bool:
        return self.rect().contains(pos)

    def resizeEvent(self, evento: QResizeEvent) -> None:
        super().resizeEvent(evento)
        self.detalle.setGeometry(12, 34, self.width() - 24, self.height() - 42)


class TituloMenu(QWidgetAction):
    """Encabezado de un grupo dentro de un menú: se lee, no se elige."""

    def __init__(self, texto: str, parent: QObject) -> None:
        super().__init__(parent)
        self.setText(texto)
        etiqueta = QLabel(texto.upper())
        etiqueta.setObjectName("titulo_menu")
        self.setDefaultWidget(etiqueta)
        self.setEnabled(False)
