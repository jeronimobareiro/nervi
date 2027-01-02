# SPDX-License-Identifier: GPL-3.0-or-later
"""Pantalla de carga al iniciar Nervi (Idea 4, diseño aprobado el 03/12/2026).

Ventana sin marco y translúcida, con la línea gráfica de la carátula de la memoria:

- Tarjeta de 640 × 380 px con esquinas de 10 px, borde de 1 px (``borde``), fondo
  ``panel`` al 86 % (claro) o al 84 % (oscuro) y una sombra suave. Fuera de ella todo
  es transparente.
- Rótulo alineado a la derecha, a 44 px del borde y a 104 px de arriba, con un ancho
  común de 190 px: sobretítulo en ``acento`` espaciado letra a letra para llenar ese
  ancho, logotipo recortado a su caja visible y la versión con la fecha.
- Pie: el paso actual con el contador «k / n», una barra de 3 px (``acento`` sobre
  ``presionado``) y la mención de la licencia.
- Triángulo de 21 isotipos (6 filas, la fila f con 6 − f) en la esquina superior
  izquierda, saliéndose de la tarjeta. Desde el inicio se ven como contornos tenues; con
  la carga, al llegar a la fracción f quedan completos round(f · 21), de a uno cada
  110 ms y por diagonales desde la esquina: un trazo ``acento`` en 0,45 s, el relleno en
  0,4 s a partir de los 0,4 s y luego el trazo se apaga en 0,3 s.

La geometría de la marca sale de :mod:`nervi.memoria.marca` (la misma de la carátula).
Especificación y maqueta: ``gui/pantalla-carga/`` de los archivos del proyecto.
"""

from __future__ import annotations

import datetime as _dt
import math
import time
from types import ModuleType

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetricsF,
    QGuiApplication,
    QPainter,
    QPainterPath,
    QPaintEvent,
    QPen,
    QPixmap,
    QPolygonF,
)
from PySide6.QtWidgets import QWidget

from . import estilo

# --- Medidas de la especificación (px) -------------------------------------------------
ANCHO, ALTO = 640, 380
RADIO = 10
#: Margen de la ventana alrededor de la tarjeta: arriba y a la izquierda entra el
#: triángulo de isotipos; abajo y a la derecha, la sombra.
MARGEN_IZQ, MARGEN_ARR, MARGEN_SOMBRA = 64, 88, 28
RO_DERECHA, RO_ARRIBA, RO_ANCHO = 44, 104, 190
#: Caja visible del logotipo en unidades del SVG (x0, x1, y0, y1).
CAJA_VISIBLE = (12.89, 165.67, 4.0, 60.0)
FILAS = 6
PASO_X, PASO_Y = 48, 56
ALTO_ISOTIPO = 30
PRIMERO = (-50, -76)
OPACIDAD = (0.95, 0.45)
#: Tiempos de la aparición, en segundos.
INTERVALO, TRAZO, RELLENO_DESDE, RELLENO, APAGADO = 0.110, 0.45, 0.40, 0.40, 0.30
#: Al terminar la carga, los isotipos que faltan entran más rápido.
INTERVALO_FINAL = 0.030
FUNDIDO = 0.20
SOBRETITULO = "ANÁLISIS Y DISEÑO ESTRUCTURAL"
LICENCIA = "Software libre de análisis y diseño estructural · GPL-3.0"
MESES = (
    "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre"
).split()
#: Tonos del isotipo (sombra, luz, frente) y tinta de la palabra en cada tema.
TONOS_OSCURO = ("#1E3A8A", "#00E5FF", "#3B82F6")
TINTA_OSCURO = "#E8F1FF"


def posiciones() -> list[tuple[int, int]]:
    """``(fila, columna)`` de los 21 isotipos en el orden en que aparecen: por diagonales
    desde la esquina superior izquierda."""
    celdas = [(f, c) for f in range(FILAS) for c in range(FILAS - f)]
    return sorted(celdas, key=lambda fc: (fc[0] + fc[1], fc[1]))


def completos(fraccion: float) -> int:
    """Isotipos completos al llegar a ``fraccion`` de la carga."""
    return round(max(0.0, min(1.0, fraccion)) * len(posiciones()))


def version() -> str:
    from importlib.metadata import PackageNotFoundError
    from importlib.metadata import version as _version

    try:
        return _version("nervi")
    except PackageNotFoundError:  # sin metadatos (por ejemplo, desde el código fuente)
        return "0.1.0"


def geometria_marca() -> ModuleType | None:
    """Geometría de la marca de la carátula, o ``None`` si falta ReportLab."""
    try:
        from ..memoria import marca
    except ImportError:
        return None
    return marca


def _trazado_palabra(marca: ModuleType) -> QPainterPath:
    camino = QPainterPath()
    camino.setFillRule(Qt.FillRule.WindingFill)
    for sub in marca._PALABRA:
        for seg in sub:
            if seg[0] == "M":
                camino.moveTo(*seg[1])
            elif seg[0] == "L":
                camino.lineTo(*seg[1])
            else:
                camino.quadTo(QPointF(*seg[1]), QPointF(*seg[2]))
        camino.closeSubpath()
    return camino


class PantallaCarga(QWidget):
    """Pantalla de carga. Uso::

    pantalla = PantallaCarga(["Iniciando la interfaz", ...])
    pantalla.show()
    pantalla.paso(0)        # muestra el paso y avanza la carga
    ...
    pantalla.terminar(ventana)
    """

    def __init__(self, pasos: list[str], tema: estilo.Tema | None = None) -> None:
        super().__init__(
            None,
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.SplashScreen
            | Qt.WindowType.WindowStaysOnTopHint,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setAccessibleName("Nervi se está abriendo")
        self.tema = tema or estilo.actual
        self.pasos = list(pasos)
        self.k = 0  # pasos terminados
        self.texto = self.pasos[0] if self.pasos else ""
        self.marca = geometria_marca()
        self._palabra = _trazado_palabra(self.marca) if self.marca else None
        self._celdas = posiciones()
        #: Momento en que empezó a dibujarse cada isotipo (None: todavía no).
        self._inicio: list[float | None] = [None] * len(self._celdas)
        self._t0 = time.monotonic()
        self._terminando: float | None = None
        self._ventana: QWidget | None = None
        self._pix: dict[float, QPixmap] = {}
        self._opacidad = 1.0
        self.setFixedSize(ANCHO + MARGEN_IZQ + MARGEN_SOMBRA, ALTO + MARGEN_ARR + MARGEN_SOMBRA)
        self._reloj = QTimer(self)
        self._reloj.setInterval(16)
        self._reloj.timeout.connect(self._avanzar)
        self._reloj.start()
        self._centrar()

    # --- Carga -------------------------------------------------------------------------
    def _centrar(self) -> None:
        pantalla = QGuiApplication.primaryScreen()
        if pantalla is None:
            return
        g = pantalla.availableGeometry()
        # La tarjeta (no la ventana con sus márgenes) queda centrada.
        x = g.x() + (g.width() - ANCHO) // 2 - MARGEN_IZQ
        y = g.y() + (g.height() - ALTO) // 2 - MARGEN_ARR
        self.move(x, y)

    def fraccion(self) -> float:
        return self.k / len(self.pasos) if self.pasos else 1.0

    def paso(self, k: int, texto: str | None = None) -> None:
        """Empieza el paso ``k`` (desde 0): muestra su texto y da por hechos los
        anteriores. Procesa los eventos para que se vea la animación."""
        self.k = min(k, len(self.pasos))
        if texto is not None:
            self.texto = texto
        elif k < len(self.pasos):
            self.texto = self.pasos[k]
        self._avanzar()
        QGuiApplication.processEvents()

    def terminar(self, ventana: QWidget | None = None) -> None:
        """La carga terminó: completa los isotipos que faltan (más rápido), se funde y
        se cierra. ``ventana`` pasa al frente al cerrarse."""
        self.k = len(self.pasos)
        self.texto = "Listo"
        self._ventana = ventana
        self._terminando = time.monotonic()
        self._avanzar()

    def _lanzar(self, ahora: float) -> None:
        """Arranca los isotipos que la carga ya alcanzó, respetando el intervalo."""
        objetivo = len(self._celdas) if self._terminando else completos(self.fraccion())
        intervalo = INTERVALO_FINAL if self._terminando else INTERVALO
        lanzados = [t for t in self._inicio if t is not None]
        for i in range(len(self._celdas)):
            if i >= objetivo:
                break
            if self._inicio[i] is None:
                ultimo = max(lanzados) if lanzados else -math.inf
                if ahora - ultimo < intervalo:
                    break
                self._inicio[i] = ahora
                lanzados.append(ahora)

    def _avanzar(self) -> None:
        ahora = time.monotonic()
        self._lanzar(ahora)
        inicios = [t for t in self._inicio if t is not None]
        if self._terminando is not None and len(inicios) == len(self._inicio):
            fin = max(inicios) + RELLENO_DESDE + RELLENO
            if ahora >= fin + FUNDIDO:
                self._cerrar()
                return
            # Fundido pintado (no con setWindowOpacity, que Wayland no admite).
            self._opacidad = max(0.0, 1 - (ahora - fin) / FUNDIDO) if ahora > fin else 1.0
        self.update()

    def _cerrar(self) -> None:
        self._reloj.stop()
        self.close()
        if self._ventana is not None:
            self._ventana.raise_()
            self._ventana.activateWindow()

    # --- Dibujo -----------------------------------------------------------------------
    def paintEvent(self, _evento: QPaintEvent) -> None:
        t = self.tema
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.translate(MARGEN_IZQ, MARGEN_ARR)
        p.setOpacity(self._opacidad)
        self._tarjeta(p, t)
        self._rotulo(p, t)
        self._pie(p, t)
        self._isotipos(p, t)
        p.end()

    def _tarjeta(self, p: QPainter, t: estilo.Tema) -> None:
        caja = QRectF(0.5, 0.5, ANCHO - 1, ALTO - 1)
        # Sombra suave: capas que se agrandan y se desvanecen, un poco hacia abajo.
        p.setPen(Qt.PenStyle.NoPen)
        capas = 14
        for k in range(capas, 0, -1):
            sombra = QColor(0, 0, 0)
            sombra.setAlphaF((0.10 if t.oscuro else 0.05) * (1 - k / (capas + 1)) ** 2)
            p.setBrush(sombra)
            p.drawRoundedRect(caja.adjusted(-k, -k + 8, k, k + 8), RADIO + k, RADIO + k)
        fondo = QColor(t.panel)
        fondo.setAlphaF(0.84 if t.oscuro else 0.86)
        p.setBrush(fondo)
        p.setPen(QPen(QColor(t.borde), 1))
        p.drawRoundedRect(caja, RADIO, RADIO)

    def _fuente(self, px: float, peso: QFont.Weight = QFont.Weight.Normal) -> QFont:
        f = QFont(self.font())
        # Medidas en píxeles de la especificación (admite medios píxeles).
        f.setPointSizeF(px * 72 / max(self.logicalDpiY(), 1))
        f.setWeight(peso)
        return f

    def _rotulo(self, p: QPainter, t: estilo.Tema) -> None:
        x0 = ANCHO - RO_DERECHA - RO_ANCHO
        # Sobretítulo espaciado letra a letra para ocupar justo el ancho común.
        f = self._fuente(9.5, QFont.Weight.Bold)
        natural = QFontMetricsF(f).horizontalAdvance(SOBRETITULO)
        extra = (RO_ANCHO - natural) / (len(SOBRETITULO) - 1)
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, extra)
        p.setFont(f)
        p.setPen(QColor(t.acento))
        p.drawText(
            QRectF(x0, RO_ARRIBA - 4, RO_ANCHO + 20, 16),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            SOBRETITULO,
        )
        # Logotipo recortado a su caja visible, de 190 px de ancho.
        arriba = RO_ARRIBA + 20
        alto_logo = self._logotipo(p, t, QPointF(x0, arriba))
        # Versión a la izquierda y fecha a la derecha, con los mismos bordes.
        y = arriba + alto_logo + 12
        p.setFont(self._fuente(11.5))
        p.setPen(QColor(t.texto_3))
        hoy = _dt.date.today()
        caja = QRectF(x0, y, RO_ANCHO, 16)
        p.drawText(
            caja, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, f"Versión {version()}"
        )
        p.drawText(
            caja,
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            f"{MESES[hoy.month - 1]} de {hoy.year}",
        )

    def _tonos(self, t: estilo.Tema) -> tuple[tuple[str, str, str], str]:
        """Tonos de la carátula en el tema claro; isotipo oscuro (cian) en el oscuro."""
        if t.oscuro:
            return TONOS_OSCURO, TINTA_OSCURO
        if self.marca is None:  # no pasa: sin la marca no se dibuja el isotipo
            raise RuntimeError("sin ReportLab no hay tonos de la marca")
        return self.marca.TONOS_CLARO, self.marca.TINTA_MARCA

    def _logotipo(self, p: QPainter, t: estilo.Tema, origen: QPointF) -> float:
        x0, x1, y0, y1 = CAJA_VISIBLE
        e = RO_ANCHO / (x1 - x0)
        if self.marca is None or self._palabra is None:
            p.setFont(self._fuente(48, QFont.Weight.Bold))
            p.setPen(QColor(t.texto))
            p.drawText(
                QRectF(origen.x(), origen.y(), RO_ANCHO, 60), Qt.AlignmentFlag.AlignRight, "Nervi"
            )
            return 60.0
        tonos, tinta = self._tonos(t)
        p.save()
        p.translate(origen)
        p.scale(e, e)
        p.translate(-x0, -y0)
        p.setPen(Qt.PenStyle.NoPen)
        for puntos, tono in self.marca.ISOTIPO:
            p.setBrush(QColor(tonos[tono]))
            p.drawPolygon(QPolygonF([QPointF(*q) for q in puntos]))
        p.setBrush(QColor(tinta))
        p.drawPath(self._palabra)
        p.restore()
        return (y1 - y0) * e

    def _pie(self, p: QPainter, t: estilo.Tema) -> None:
        izq, ancho = RO_DERECHA, ANCHO - 2 * RO_DERECHA
        p.setFont(self._fuente(12.5))
        p.setPen(QColor(t.texto_2))
        caja = QRectF(izq, 290, ancho, 20)
        p.drawText(caja, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, self.texto)
        p.setPen(QColor(t.texto_3))
        p.drawText(
            caja,
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            f"{self.k} / {len(self.pasos)}",
        )
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(t.presionado))
        p.drawRect(QRectF(izq, 316, ancho, 3))
        p.setBrush(QColor(t.acento))
        p.drawRect(QRectF(izq, 316, ancho * self.fraccion(), 3))
        p.setFont(self._fuente(11))
        p.setPen(QColor(t.texto_3))
        p.drawText(
            QRectF(izq, 332, ancho, 18),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            LICENCIA,
        )

    # --- Triángulo de isotipos ---------------------------------------------------------
    def _lugar(self, fila: int, col: int) -> QPointF:
        return QPointF(PRIMERO[0] + col * PASO_X, PRIMERO[1] + fila * PASO_Y)

    def _caras(self) -> list[tuple[QPolygonF, int]]:
        """Caras del isotipo de 30 px de alto, con su esquina en (0, 0)."""
        if self.marca is None:
            return []
        x0, y0, _w, h = self.marca.CAJA_ISOTIPO
        e = ALTO_ISOTIPO / h
        return [
            (QPolygonF([QPointF((x - x0) * e, (y - y0) * e) for x, y in puntos]), tono)
            for puntos, tono in self.marca.ISOTIPO
        ]

    def _contorno(self) -> QPainterPath:
        camino = QPainterPath()
        for poligono, _tono in self._caras():
            camino.addPolygon(poligono)
            camino.closeSubpath()
        return camino

    def _relleno(self, t: estilo.Tema) -> QPixmap:
        """El isotipo relleno, dibujado una vez: se pinta como grupo con su opacidad,
        así no se ven las caras superpuestas."""
        dpr = self.devicePixelRatioF()
        if dpr not in self._pix:
            pix = QPixmap(round(32 * dpr), round(32 * dpr))
            pix.setDevicePixelRatio(dpr)
            pix.fill(Qt.GlobalColor.transparent)
            q = QPainter(pix)
            q.setRenderHint(QPainter.RenderHint.Antialiasing)
            q.setPen(Qt.PenStyle.NoPen)
            tonos, _ = self._tonos(t)
            for poligono, tono in self._caras():
                q.setBrush(QColor(tonos[tono]))
                q.drawPolygon(poligono)
            q.end()
            self._pix[dpr] = pix
        return self._pix[dpr]

    def _isotipos(self, p: QPainter, t: estilo.Tema) -> None:
        if self.marca is None:
            return
        ahora = time.monotonic()
        contorno = self._contorno()
        largo = max(contorno.length(), 1.0)
        relleno = self._relleno(t)
        tenue = QColor(t.texto_3)
        tenue.setAlphaF(0.45)
        for i, (fila, col) in enumerate(self._celdas):
            o = self._lugar(fila, col)
            opacidad = OPACIDAD[0] - (OPACIDAD[0] - OPACIDAD[1]) * (fila + col) / (FILAS - 1)
            p.save()
            p.translate(o)
            inicio = self._inicio[i]
            tau = -1.0 if inicio is None else ahora - inicio
            # Relleno (entra de los 0,4 s a los 0,8 s).
            entra = max(0.0, min(1.0, (tau - RELLENO_DESDE) / RELLENO))
            if entra < 1:
                p.setOpacity(self._opacidad)
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(QPen(tenue, 0.8))
                p.drawPath(contorno)
            if entra > 0:
                p.setOpacity(self._opacidad * opacidad * entra)
                p.drawPixmap(QPointF(0, 0), relleno)
            # Trazo azul que dibuja el isotipo en 0,45 s y se apaga en 0,3 s.
            if tau >= 0:
                avance = min(1.0, tau / TRAZO)
                fin_trazo = RELLENO_DESDE + RELLENO
                alfa = 1.0 if tau < fin_trazo else max(0.0, 1 - (tau - fin_trazo) / APAGADO)
                if alfa > 0:
                    p.setOpacity(self._opacidad * alfa)
                    pluma = QPen(QColor(t.acento), 1.1)
                    pluma.setCapStyle(Qt.PenCapStyle.FlatCap)
                    if avance < 1:
                        # Guion tan largo como lo ya trazado, en unidades del ancho.
                        w = pluma.widthF()
                        pluma.setDashPattern([max(avance * largo / w, 0.01), largo / w + 1])
                    p.setPen(pluma)
                    p.setBrush(Qt.BrushStyle.NoBrush)
                    p.drawPath(contorno)
            p.restore()
