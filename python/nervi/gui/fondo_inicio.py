# SPDX-License-Identifier: GPL-3.0-or-later
"""Fondo de la pantalla de inicio (diseño aprobado el 22/12/2026).

Detrás de la tarjeta se ve la interfaz de Nervi desenfocada y **quieta**; encima se
mueven solo un patrón diagonal del isotipo y tres luces, en un ciclo de 24 s. Para que
no gaste, todo lo que no cambia se dibuja una vez:

- **base**: la captura de la ventana desenfocada con su velo, la sombra de la tarjeta y,
  dentro de ella, la misma captura mucho más desenfocada (el vidrio);
- **tapa**: esa base con la transparencia que le falta a la máscara del patrón. Pintarla
  sobre el patrón da lo mismo que enmascararlo, sin una capa intermedia por cuadro;
- el patrón ya girado, que se traslada menos de una celda porque se repite;
- las tres luces.

Un cuadro son esos dibujos superpuestos. Las medidas son las de la maqueta, de
1376 × 820 px, llevadas al tamaño de la ventana.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from itertools import pairwise

import numpy as np
from PySide6.QtCore import QEasingCurve, QPointF, QRect, QRectF, Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QImage,
    QLinearGradient,
    QPainter,
    QPen,
    QPixmap,
    QPolygonF,
    QRadialGradient,
    QRegion,
    QTransform,
)

from . import estilo
from .pantalla_carga import TONOS_OSCURO, geometria_marca

#: Tamaño de la maqueta, en px.
ANCHO, ALTO = 1376, 820
#: Duración del ciclo, en s.
CICLO = 24.0
#: Desenfoque de la interfaz y del vidrio de la tarjeta (desvío estándar, en px).
DESENFOQUE, DESENFOQUE_VIDRIO = 5.0, 28.0
#: Saturación de la interfaz desenfocada y del vidrio.
SATURACION, SATURACION_VIDRIO = 1.15, 1.7
#: Celda del patrón (px), su giro (grados) y lo que se traslada en un ciclo, en celdas.
CELDA = (96, 112)
GIRO = -14.0
AVANCE = (2, -1)
#: Los dos isotipos de la celda: esquina y escala.
ISOTIPOS = ((14.0, 10.0, 1.1), (62.0, 66.0, 0.62))
#: La maqueta agranda la capa del patrón esto por lado, y la máscara sale de ese tamaño.
EXCESO = 460
MASCARA = (0.18, 0.62)
#: Desenfoque del borde de las luces, en px.
BORDE_LUZ = 70.0
RADIO = 6.0


@dataclass(frozen=True)
class Colores:
    """Colores del fondo en un tema (valores CSS ``rgba`` de la maqueta)."""

    velo: tuple[QColor, QColor]
    patron: QColor
    luz_azul: QColor
    luz_cian: QColor
    vidrio: QColor
    borde: QColor
    filo: QColor
    sombra: QColor


def _c(r: int, g: int, b: int, a: float) -> QColor:
    color = QColor(r, g, b)
    color.setAlphaF(a)
    return color


CLARO = Colores(
    velo=(_c(231, 238, 253, 0.50), _c(255, 255, 255, 0.18)),
    patron=_c(37, 99, 235, 0.20),
    luz_azul=_c(37, 99, 235, 0.30),
    luz_cian=_c(0, 184, 217, 0.28),
    vidrio=_c(255, 255, 255, 0.58),
    borde=_c(255, 255, 255, 0.85),
    filo=_c(255, 255, 255, 0.90),
    sombra=_c(30, 58, 138, 0.20),
)
OSCURO = Colores(
    velo=(_c(11, 19, 43, 0.50), _c(30, 58, 138, 0.28)),
    patron=_c(0, 229, 255, 0.17),
    luz_azul=_c(59, 130, 246, 0.40),
    luz_cian=_c(0, 229, 255, 0.22),
    # Más azul que el panel: la maqueta satura también las luces que pasan por detrás.
    vidrio=_c(10, 24, 66, 0.55),
    borde=_c(148, 197, 253, 0.22),
    filo=_c(0, 229, 255, 0.35),
    sombra=_c(0, 0, 0, 0.55),
)


@dataclass(frozen=True)
class Luz:
    """Una luz: su elipse en la maqueta y por dónde pasa (fracción del ciclo, dx, dy)."""

    caja: tuple[float, float, float, float]
    cian: bool
    opacidad: float
    camino: tuple[tuple[float, float, float], ...]


LUCES = (
    Luz(
        (-80, -60, 520, 420), False, 1.0, ((0, 0, 0), (0.35, 420, 120), (0.7, 180, 360), (1, 0, 0))
    ),
    Luz(
        (ANCHO - 400, ALTO - 340, 460, 460),
        True,
        1.0,
        ((0, 0, 0), (0.4, -480, -140), (0.75, -160, -380), (1, 0, 0)),
    ),
    Luz((ANCHO - 540, 40, 300, 260), False, 0.5, ((0, 0, 0), (0.5, -360, 420), (1, 0, 0))),
)
_SUAVE = QEasingCurve(QEasingCurve.Type.InOutSine)


def lugar_luz(luz: Luz, fase: float) -> tuple[float, float]:
    """Desplazamiento de ``luz`` en la ``fase`` (0 a 1) del ciclo, en px de la maqueta."""
    for (t0, x0, y0), (t1, x1, y1) in pairwise(luz.camino):
        if fase <= t1:
            s = _SUAVE.valueForProgress((fase - t0) / (t1 - t0))
            return x0 + (x1 - x0) * s, y0 + (y1 - y0) * s
    return 0.0, 0.0


def _promedio_movil(a: np.ndarray, desvio: float, eje: int) -> np.ndarray:
    """Desenfoque gaussiano de ``a`` a lo largo de ``eje``, con los bordes extendidos."""
    radio = max(1, math.ceil(3 * desvio))
    x = np.arange(-radio, radio + 1, dtype=np.float32)
    nucleo = np.exp(-0.5 * (x / desvio) ** 2)
    nucleo /= nucleo.sum()
    margen = [(0, 0)] * a.ndim
    margen[eje] = (radio, radio)
    extendida = np.pad(a, margen, mode="edge")
    n = a.shape[eje]
    salida = np.zeros_like(a)
    for k, peso in enumerate(nucleo):
        salida += peso * (extendida[k : k + n] if eje == 0 else extendida[:, k : k + n])
    return salida


def desenfocar(imagen: QImage, ancho: float, desvio: float, saturacion: float) -> QImage:
    """``imagen`` desenfocada. ``ancho`` es su ancho en px lógicos y ``desvio``, el del
    desenfoque en esos px. Se calcula achicada a la medida del desenfoque, donde no se
    pierde nada, y se agranda al pintarla."""
    reducida_a = max(8, round(ancho * min(1.0, 2.5 / desvio)))
    chica = imagen.scaledToWidth(reducida_a, Qt.TransformationMode.SmoothTransformation)
    chica = chica.convertToFormat(QImage.Format.Format_RGB32)
    h, w = chica.height(), chica.width()
    datos = np.frombuffer(chica.constBits(), dtype=np.uint8).reshape(h, chica.bytesPerLine())
    bgr = datos[:, : 4 * w].reshape(h, w, 4)[:, :, :3].astype(np.float32)
    s = desvio * w / ancho
    bgr = _promedio_movil(_promedio_movil(bgr, s, 0), s, 1)
    brillo = bgr @ np.array([0.072, 0.715, 0.213], dtype=np.float32)
    bgr = brillo[:, :, None] + saturacion * (bgr - brillo[:, :, None])
    salida = np.full((h, w, 4), 255, dtype=np.uint8)
    salida[:, :, :3] = np.clip(np.rint(bgr), 0, 255)
    return QImage(salida.tobytes(), w, h, 4 * w, QImage.Format.Format_RGB32).copy()


def caras_isotipo() -> list[tuple[QPolygonF, int]]:
    """Las caras del isotipo con su esquina en (0, 0) y su tono (0 a 2)."""
    marca = geometria_marca()
    if marca is None:
        return []
    x0, y0, _w, _h = marca.CAJA_ISOTIPO
    return [
        (QPolygonF([QPointF(x - x0, y - y0) for x, y in puntos]), tono)
        for puntos, tono in marca.ISOTIPO
    ]


def pintar_isotipo(p: QPainter, caja: QRectF, oscuro: bool) -> None:
    """El isotipo relleno dentro de ``caja``, con los tonos del tema."""
    marca = geometria_marca()
    if marca is None:
        return
    tonos = TONOS_OSCURO if oscuro else marca.TONOS_CLARO
    e = caja.height() / marca.CAJA_ISOTIPO[3]
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.translate(caja.topLeft())
    p.scale(e, e)
    p.setPen(Qt.PenStyle.NoPen)
    for poligono, tono in caras_isotipo():
        p.setBrush(QColor(tonos[tono]))
        p.drawPolygon(poligono)
    p.restore()


class Fondo:
    """El fondo armado para un tamaño de ventana, una tarjeta y un tema."""

    def __init__(self, captura: QPixmap, tarjeta: QRect, tema: estilo.Tema) -> None:
        self.escala = captura.devicePixelRatio()
        self.ancho = captura.width() / self.escala
        self.alto = captura.height() / self.escala
        self.tarjeta = QRectF(tarjeta)
        self.colores = OSCURO if tema.oscuro else CLARO
        #: px de la ventana por px de la maqueta: la llena, como en la maqueta.
        self.e = max(self.ancho / ANCHO, self.alto / ALTO)
        self.origen = QPointF((self.ancho - ANCHO * self.e) / 2, (self.alto - ALTO * self.e) / 2)
        todo = QRect(0, 0, math.ceil(self.ancho), math.ceil(self.alto))
        #: Dónde se ve el patrón: detrás del vidrio se pierde en el desenfoque.
        self.afuera = QRegion(todo) - QRegion(tarjeta)
        self.base = self._base(captura.toImage())
        self.tapa = self._tapa(self.base)
        self.patron = self._patron()
        self.luces = [self._luz(luz) for luz in LUCES]

    # --- Lo que se dibuja una vez -----------------------------------------------------
    def _lienzo(self, ancho: float, alto: float) -> QPixmap:
        pix = QPixmap(math.ceil(ancho * self.escala), math.ceil(alto * self.escala))
        pix.setDevicePixelRatio(self.escala)
        pix.fill(Qt.GlobalColor.transparent)
        return pix

    def _base(self, captura: QImage) -> QPixmap:
        todo = QRectF(0, 0, self.ancho, self.alto)
        base = QPixmap(captura.width(), captura.height())
        base.setDevicePixelRatio(self.escala)
        p = QPainter(base)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        interfaz = desenfocar(captura, self.ancho, DESENFOQUE, SATURACION)
        p.drawImage(todo, interfaz)
        velo = QLinearGradient(todo.topLeft(), todo.bottomRight())
        velo.setColorAt(0, self.colores.velo[0])
        velo.setColorAt(1, self.colores.velo[1])
        p.fillRect(todo, velo)
        p.end()
        #: La misma base sin la sombra ni el vidrio, para la salida.
        self.libre = base.copy()
        p.begin(base)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        self._sombra(p)
        # El vidrio: lo mismo que hay detrás, mucho más desenfocado.
        vidrio = desenfocar(captura, self.ancho, DESENFOQUE_VIDRIO, SATURACION_VIDRIO)
        e = vidrio.width() / self.ancho
        t = self.tarjeta
        p.drawImage(t, vidrio, QRectF(t.x() * e, t.y() * e, t.width() * e, t.height() * e))
        p.fillRect(t, velo)
        p.end()
        return base

    def _sombra(self, p: QPainter) -> None:
        """Sombra de la tarjeta, 30 px hacia abajo y difusa en 80 px."""
        capas = 20
        color = QColor(self.colores.sombra)
        color.setAlphaF(color.alphaF() / capas)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(color)
        for k in range(capas):
            m = 40 - 80 * k / (capas - 1)
            caja = self.tarjeta.adjusted(-m, -m + 30, m, m + 30)
            if caja.isValid():
                radio = max(RADIO, m + 40)
                p.drawRoundedRect(caja, radio, radio)

    def _tapa(self, base: QPixmap) -> QPixmap:
        """La base, opaca donde la máscara oculta el patrón y transparente donde lo deja."""
        tapa = self._lienzo(self.ancho, self.alto)
        p = QPainter(tapa)
        p.drawPixmap(0, 0, base)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationIn)
        degrade = QRadialGradient(0, 0, 1)
        degrade.setColorAt(MASCARA[0], QColor(0, 0, 0, 255))
        degrade.setColorAt(MASCARA[1], QColor(0, 0, 0, 0))
        # Elipse que llega a la esquina de la capa del patrón.
        p.translate(self.ancho / 2, self.alto / 2)
        p.rotate(GIRO)
        p.scale(
            (ANCHO / 2 + EXCESO) * math.sqrt(2) * self.e,
            (ALTO / 2 + EXCESO) * math.sqrt(2) * self.e,
        )
        p.fillRect(QRectF(-3, -3, 6, 6), degrade)
        p.end()
        return tapa

    def _celda(self) -> QPixmap:
        """Una celda del patrón, con los isotipos de contorno y su opacidad."""
        e = self.e * self.escala
        celda = QPixmap(round(CELDA[0] * e), round(CELDA[1] * e))
        celda.fill(Qt.GlobalColor.transparent)
        p = QPainter(celda)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.scale(celda.width() / CELDA[0], celda.height() / CELDA[1])
        opaco = QColor(self.colores.patron)
        opaco.setAlphaF(1.0)
        p.setPen(
            QPen(
                opaco, 1.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap, Qt.PenJoinStyle.RoundJoin
            )
        )
        for x, y, escala in ISOTIPOS:
            p.save()
            p.translate(x, y)
            p.scale(escala, escala)
            for poligono, _tono in caras_isotipo():
                p.drawPolygon(poligono)
            p.restore()
        # La opacidad va sobre el dibujo entero: los cruces de líneas no se cargan.
        p.resetTransform()
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationIn)
        p.fillRect(celda.rect(), QColor(0, 0, 0, self.colores.patron.alpha()))
        p.end()
        return celda

    def _margen(self) -> float:
        """Lo que se puede correr el patrón: menos que la diagonal de una celda."""
        return math.hypot(*CELDA) * self.e

    def _patron(self) -> QPixmap:
        m = self._margen()
        patron = self._lienzo(self.ancho + 2 * m, self.alto + 2 * m)
        celda = self._celda()
        p = QPainter(patron)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        pincel = QBrush(celda)
        giro = QTransform().translate(self.ancho / 2 + m, self.alto / 2 + m).rotate(GIRO)
        # De los px de la celda a los de la ventana.
        giro.scale(CELDA[0] * self.e / celda.width(), CELDA[1] * self.e / celda.height())
        pincel.setTransform(giro)
        p.fillRect(QRectF(0, 0, self.ancho + 2 * m, self.alto + 2 * m), pincel)
        p.end()
        return patron

    def _luz(self, luz: Luz) -> QPixmap:
        """Elipse de borde difuso: la opacidad de una elipse llena desenfocada."""
        _x, _y, w, h = luz.caja
        borde = 2.2 * BORDE_LUZ
        a, b = w / 2 + borde, h / 2 + borde
        pix = self._lienzo(2 * a * self.e, 2 * b * self.e)
        color = QColor(self.colores.luz_cian if luz.cian else self.colores.luz_azul)
        pleno = color.alphaF() * luz.opacidad
        degrade = QRadialGradient(0, 0, 1)
        radio = (w + h) / 4
        for k in range(33):
            r = k / 32
            t = (r * (radio + borde) - radio) / (BORDE_LUZ * math.sqrt(2))
            color.setAlphaF(pleno * 0.5 * math.erfc(t) if k < 32 else 0.0)
            degrade.setColorAt(r, color)
        p = QPainter(pix)
        p.scale(a * self.e, b * self.e)
        p.translate(1, 1)
        p.fillRect(QRectF(-1, -1, 2, 2), degrade)
        p.end()
        return pix

    # --- Un cuadro ----------------------------------------------------------------------
    def lugar_patron(self, fase: float) -> QPointF:
        """Dónde va el patrón en la ``fase`` del ciclo: el avance menos las celdas enteras."""
        x = (AVANCE[0] * fase) % 1.0 * CELDA[0] * self.e
        y = (AVANCE[1] * fase) % 1.0 * CELDA[1] * self.e
        a = math.radians(GIRO)
        m = self._margen()
        return QPointF(x * math.cos(a) - y * math.sin(a) - m, x * math.sin(a) + y * math.cos(a) - m)

    def _en_pixel(self, punto: QPointF) -> QPointF:
        s = self.escala
        return QPointF(round(punto.x() * s) / s, round(punto.y() * s) / s)

    def pintar(self, p: QPainter, fase: float, *, con_tarjeta: bool = True) -> None:
        """Pinta el cuadro de la ``fase`` (0 a 1) con el recorte que ya tenga ``p``.
        Sin tarjeta, en su lugar se ve la interfaz desenfocada (para la salida)."""
        p.save()
        p.drawPixmap(0, 0, self.base if con_tarjeta else self.libre)
        p.save()
        if con_tarjeta:
            p.setClipRegion(self.afuera, Qt.ClipOperation.IntersectClip)
        p.save()
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.drawPixmap(self.lugar_patron(fase), self.patron)
        p.restore()
        p.drawPixmap(0, 0, self.tapa if con_tarjeta else self._tapa(self.libre))
        p.restore()
        for luz, pix in zip(LUCES, self.luces, strict=True):
            dx, dy = lugar_luz(luz, fase)
            borde = 2.2 * BORDE_LUZ
            x = self.origen.x() + (luz.caja[0] - borde + dx) * self.e
            y = self.origen.y() + (luz.caja[1] - borde + dy) * self.e
            # En px enteros de la pantalla: con un borde tan difuso no se nota.
            p.drawPixmap(self._en_pixel(QPointF(x, y)), pix)
        if con_tarjeta:
            self._tarjeta(p)
        p.restore()

    def _tarjeta(self, p: QPainter) -> None:
        caja = self.tarjeta.adjusted(0.5, 0.5, -0.5, -0.5)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setBrush(self.colores.vidrio)
        p.setPen(QPen(self.colores.borde, 1))
        p.drawRoundedRect(caja, RADIO, RADIO)
        p.setPen(QPen(self.colores.filo, 1))
        p.drawLine(
            QPointF(caja.left() + RADIO, caja.top() + 1),
            QPointF(caja.right() - RADIO, caja.top() + 1),
        )
