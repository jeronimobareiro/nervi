# SPDX-License-Identifier: GPL-3.0-or-later
"""Pantalla de inicio (propuesta K, aprobada el 22/12/2026).

Se superpone a la ventana al abrir Nervi y con *Archivo › Nuevo proyecto*: tipo de
proyecto, normas y unidades antes de empezar, *Abrir*, *Desde un DXF*, los proyectos
recientes y los ejemplos. No se cierra con Esc ni con un clic afuera; si había un
proyecto abierto, *Volver al proyecto* la cierra sin tocarlo.

El fondo (:mod:`nervi.gui.fondo_inicio`) se mueve despacio y se detiene solo: al
cerrar, con la ventana minimizada, con otro programa adelante o si el sistema pide
reducir las animaciones. La velocidad de cuadros se adapta a lo que tarda cada uno para
no pasar de :data:`GASTO` de un procesador.

Al elegir, la tarjeta se desvanece, el isotipo viaja a su lugar en la barra y la
interfaz se enfoca (0,8 s). La pantalla no crea ni abre nada: avisa con señales y la
ventana hace el trabajo y después llama a :meth:`PantallaInicio.entrar`.
"""

from __future__ import annotations

import datetime as _dt
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import (
    QEasingCurve,
    QEvent,
    QObject,
    QPoint,
    QPointF,
    QRect,
    QRectF,
    QSize,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import (
    QAction,
    QColor,
    QGuiApplication,
    QPainter,
    QPaintEvent,
    QPixmap,
    QRegion,
    QResizeEvent,
)
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDockWidget,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QScrollArea,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .. import formato, normas
from . import ajustes, estilo, iconos
from .controles import TarjetaOpcion
from .fondo_inicio import CICLO, Fondo, pintar_isotipo
from .marco import BotonesVentana
from .pantalla_carga import version

ANCHO_TARJETA = 840
#: Lo que queda libre alrededor de la tarjeta en una ventana chica, en px.
MARGEN = 16
#: Alto de la franja de arriba, con los botones de la ventana, en px.
ALTO_FRANJA = 40
#: Hasta dónde llega la sombra alrededor de la tarjeta, en px.
SOMBRA = 60
MAX_RECIENTES = 3
#: Zonas invisibles que Qt pone sobre las divisiones entre paneles para arrastrarlas.
AGARRE = "qt_qmainwindow_extended_splitter"
#: Parte de un procesador que puede usar el fondo, y los cuadros por segundo que alcanzan.
GASTO = 0.12
CUADROS_MAX, CUADROS_MIN = 20, 8
#: Cada cuántos cuadros se repinta la tarjeta.
CUADROS_TARJETA = 4
#: Tamaño del isotipo de la tarjeta, en px.
LOGO = QSize(38, 54)

#: Tiempos de la salida, en ms: (desde, duración).
SALE_TARJETA = (0, 260)
VIAJA_LOGO = (140, 560)
ENFOCA = (300, 460)
SALIDA = 800
SALIDA_REDUCIDA = 150

#: Tipos de proyecto: clave, título, explicación e ícono del catálogo.
TIPOS = (
    (
        "edificio",
        "Edificio",
        "Pisos, ejes, columnas, vigas, losas y muros. El modelo de cálculo se genera solo.",
        "plantas",
    ),
    (
        "barras",
        "Estructura de barras",
        "Pórticos, cerchas y vigas continuas con nudos, barras y apoyos.",
        "barras",
    ),
)
#: Ejemplos: clave, nombre e ícono.
EJEMPLOS = (
    ("edificio", "Edificio de 4 pisos", "plantas"),
    ("portico", "Pórtico simple", "barras"),
)
ICONO_TIPO = {clave: icono for clave, _titulo, _detalle, icono in TIPOS}


@dataclass(frozen=True)
class ProyectoNuevo:
    """Lo elegido para empezar un proyecto."""

    tipo: str
    norma_cargas: str
    norma_hormigon: str
    longitud: str
    fuerza: str = "kN"

    def documento(self) -> formato.Documento:
        """Un proyecto vacío con esas normas y unidades."""
        doc = formato.Documento.nuevo(self.tipo)
        elegidas = {"cargas": self.norma_cargas, "hormigon": self.norma_hormigon}
        if any(normas.POR_DEFECTO[f] != n for f, n in elegidas.items()):
            doc.diseno = formato.diseno.nuevo()
            doc.diseno["normas"] = {**normas.POR_DEFECTO, **elegidas}
        if self.tipo == "edificio":
            doc.fisico = formato.fisico.nuevo(self.longitud)
        else:
            doc.modelo["unidades"] = {"fuerza": self.fuerza, "longitud": self.longitud}
        return doc


def unidades(tipo: str) -> list[tuple[str, tuple[str, str]]]:
    """Unidades que se pueden elegir: texto y ``(longitud, fuerza)``. Un edificio se
    calcula siempre en kN y MPa."""
    longitudes = ("m", "cm", "mm")
    if tipo == "edificio":
        return [(f"{x} · kN · MPa", (x, "kN")) for x in longitudes]
    return [(f"{x} · {f}", (x, f)) for x in longitudes for f in ("kN", "tf", "kgf", "N")]


def cuando(momento: _dt.datetime, ahora: _dt.datetime) -> str:
    """Fecha corta de un proyecto reciente: ``hoy 15:10``, ``ayer``, ``15/12``."""
    dias = (ahora.date() - momento.date()).days
    if dias == 0:
        return f"hoy {momento:%H:%M}"
    if dias == 1:
        return "ayer"
    return f"{momento:%d/%m}" if momento.year == ahora.year else f"{momento:%d/%m/%Y}"


def movimiento_reducido() -> bool:
    """True si el sistema operativo pide reducir las animaciones."""
    pistas = QGuiApplication.styleHints()
    accesibilidad = getattr(pistas, "accessibility", None)  # Qt 6.10
    if accesibilidad is not None and hasattr(accesibilidad(), "motionPreference"):  # Qt 6.11
        return bool(accesibilidad().motionPreference() == Qt.MotionPreference.ReducedMotion)
    if sys.platform == "win32":
        import ctypes

        SPI_GETCLIENTAREAANIMATION = 0x1042
        activas = ctypes.c_int(1)
        if ctypes.windll.user32.SystemParametersInfoW(
            SPI_GETCLIENTAREAANIMATION, 0, ctypes.byref(activas), 0
        ):
            return activas.value == 0
    return False


def _curva(x1: float, y1: float, x2: float, y2: float) -> QEasingCurve:
    curva = QEasingCurve(QEasingCurve.Type.BezierSpline)
    curva.addCubicBezierSegment(QPointF(x1, y1), QPointF(x2, y2), QPointF(1, 1))
    return curva


_NORMAL = _curva(0.2, 0.0, 0.0, 1.0)
_VIAJE = _curva(0.45, 0.0, 0.1, 1.0)


def _avance(ms: float, tramo: tuple[int, int], curva: QEasingCurve) -> float:
    desde, duracion = tramo
    return curva.valueForProgress(max(0.0, min(1.0, (ms - desde) / duracion)))


class FilaInicio(QPushButton):
    """Un renglón de *Recientes* o *Ejemplos*: ícono, nombre y, a la derecha, la fecha."""

    def __init__(self, texto: str, icono: str, dato: str = "") -> None:
        super().__init__(texto)
        self.setObjectName("fila_inicio")
        self.setAutoDefault(True)
        self.icono = icono
        capa = QHBoxLayout(self)
        capa.setContentsMargins(12, 0, 12, 0)
        self.dato = QLabel(dato)
        self.dato.setObjectName("tenue")
        self.dato.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        capa.addStretch()
        capa.addWidget(self.dato)


class PantallaInicio(QWidget):
    """La pantalla de inicio, superpuesta a ``ventana``."""

    crear = Signal(object)  # ProyectoNuevo
    abrir = Signal()
    abrir_dxf = Signal(object)  # ProyectoNuevo
    reciente = Signal(str)
    ejemplo = Signal(str)
    volver = Signal()
    preferencias = Signal()
    ayuda = Signal()
    cerrada = Signal()

    def __init__(
        self,
        ventana: QMainWindow,
        *,
        con_proyecto: bool,
        destino: Callable[[], QRect],
        botones: BotonesVentana | None = None,
    ) -> None:
        """``con_proyecto``: hay un proyecto al que volver. ``destino`` da el lugar del
        isotipo en la barra, en coordenadas de ``ventana``. ``botones``: minimizar,
        maximizar y cerrar, si la ventana usa la barra de título de Nervi."""
        super().__init__(ventana)
        self.ventana = ventana
        self.destino = destino
        self.botones = botones
        self.setObjectName("inicio")
        self.setAccessibleName("Inicio de Nervi")
        # Tapa todo: así Qt no vuelve a pintar la interfaz de abajo en cada cuadro.
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        self.fondo: Fondo | None = None
        self.fase = 0.0
        self._cuadro = 0
        self.quieta = movimiento_reducido()
        self._ultimo = 0.0
        #: Salida: momento en que empezó, la interfaz nítida, el fondo y la tarjeta.
        self._salida: tuple[float, QPixmap, QPixmap, QPixmap] | None = None
        self._caja = QRect()
        self._logo_desde = QRectF()
        self._logo_hasta = QRectF()

        self.franja = QWidget(self)
        self.franja.setFixedHeight(ALTO_FRANJA)
        f = QHBoxLayout(self.franja)
        f.setContentsMargins(0, 0, 0, 0)
        f.addStretch()
        if botones is not None:
            f.addWidget(botones)
        self.tarjeta = QScrollArea(self)
        self.tarjeta.setObjectName("tarjeta_inicio")
        self.tarjeta.setFrameShape(QFrame.Shape.NoFrame)
        self.tarjeta.setWidgetResizable(True)
        self.contenido = self._contenido(con_proyecto)
        self.tarjeta.setWidget(self.contenido)
        self._iconos()

        self._reloj = QTimer(self)
        self._reloj.timeout.connect(self._mover)
        self._armar = QTimer(self)
        self._armar.setSingleShot(True)
        self._armar.timeout.connect(self.armar_fondo)
        ventana.installEventFilter(self)
        #: Atajos de la interfaz que quedaron en silencio, con el contexto que tenían.
        self._atajos: list[tuple[QAction, Qt.ShortcutContext]] = []
        self._callar_atajos()
        self._acomodar()

    # --- Contenido de la tarjeta --------------------------------------------------------
    def _contenido(self, con_proyecto: bool) -> QWidget:
        w = QWidget()
        w.setObjectName("contenido_inicio")
        capa = QVBoxLayout(w)
        capa.setContentsMargins(34, 28, 34, 26)
        capa.setSpacing(0)
        capa.addLayout(self._encabezado(con_proyecto))
        capa.addSpacing(20)
        capa.addWidget(self._titulo("¿Qué vas a calcular?"))
        capa.addSpacing(8)

        fila = QHBoxLayout()
        fila.setSpacing(12)
        self.tipos: dict[str, TarjetaOpcion] = {}
        for clave, titulo, detalle, _icono in TIPOS:
            t = TarjetaOpcion(titulo, detalle)
            t.setIconSize(QSize(22, 22))
            t.toggled.connect(self._cambiar_tipo)
            self.tipos[clave] = t
            fila.addWidget(t, 1)
        capa.addLayout(fila)
        capa.addSpacing(14)

        grilla = QGridLayout()
        grilla.setHorizontalSpacing(12)
        grilla.setVerticalSpacing(4)
        self.norma_cargas = ajustes.combo_normas("cargas", 120)
        self.norma_hormigon = ajustes.combo_normas("hormigon", 120)
        self.unidades = QComboBox()
        self.unidades.setMinimumWidth(120)
        for combo, familia in ((self.norma_cargas, "cargas"), (self.norma_hormigon, "hormigon")):
            combo.setCurrentIndex(max(0, combo.findData(normas.POR_DEFECTO[familia])))
        for k, (rotulo, combo) in enumerate(
            (
                ("Norma de cargas", self.norma_cargas),
                ("Hormigón", self.norma_hormigon),
                ("Unidades", self.unidades),
            )
        ):
            etiqueta = QLabel(rotulo.upper())
            etiqueta.setObjectName("seccion")
            combo.setAccessibleName(rotulo)
            grilla.addWidget(etiqueta, 0, k)
            grilla.addWidget(combo, 1, k)
            grilla.setColumnStretch(k, 1)
        capa.addLayout(grilla)
        capa.addSpacing(16)

        fila = QHBoxLayout()
        fila.setSpacing(8)
        self.b_crear = self._boton("Crear proyecto", lambda: self.crear.emit(self.elegido()))
        self.b_crear.setObjectName("primario")
        self.b_abrir = self._boton("Abrir", self.abrir.emit)
        self.b_dxf = self._boton("Desde un DXF", lambda: self.abrir_dxf.emit(self.elegido()))
        for b in (self.b_crear, self.b_abrir, self.b_dxf):
            fila.addWidget(b)
        fila.addStretch()
        capa.addLayout(fila)
        capa.addSpacing(18)

        fila = QHBoxLayout()
        fila.setSpacing(16)
        self.filas_recientes = self._recientes()
        self.filas_ejemplos: list[FilaInicio] = []
        for clave, nombre, icono in EJEMPLOS:
            ejemplo = FilaInicio(nombre, icono)
            ejemplo.clicked.connect(lambda _=False, c=clave: self.ejemplo.emit(c))
            self.filas_ejemplos.append(ejemplo)
        vacio = "Todavía no hay proyectos recientes"
        fila.addLayout(self._lista("Recientes", self.filas_recientes, vacio), 7)
        fila.addLayout(self._lista("Ejemplos", self.filas_ejemplos), 5)
        capa.addLayout(fila)
        capa.addStretch()
        self.tipos["edificio"].setChecked(True)
        return w

    def _encabezado(self, con_proyecto: bool) -> QHBoxLayout:
        fila = QHBoxLayout()
        fila.setSpacing(14)
        self.logo = QLabel()
        self.logo.setFixedSize(LOGO)
        fila.addWidget(self.logo)
        textos = QVBoxLayout()
        textos.setSpacing(0)
        nombre = QLabel("Nervi")
        nombre.setObjectName("nombre_inicio")
        detalle = QLabel(
            f"Cálculo y dimensionamiento de estructuras · versión preliminar {version()}"
        )
        detalle.setObjectName("tenue")
        textos.addStretch()
        textos.addWidget(nombre)
        textos.addWidget(detalle)
        textos.addStretch()
        fila.addLayout(textos, 1)
        self.b_volver = self._boton("Volver al proyecto", self.volver.emit)
        self.b_volver.setVisible(con_proyecto)
        fila.addWidget(self.b_volver)
        self.b_preferencias = self._herramienta("Preferencias", self.preferencias.emit)
        self.b_ayuda = self._herramienta("Primeros pasos", self.ayuda.emit)
        fila.addWidget(self.b_preferencias)
        fila.addWidget(self.b_ayuda)
        return fila

    @staticmethod
    def _titulo(texto: str) -> QLabel:
        titulo = QLabel(texto)
        titulo.setObjectName("titulo")
        return titulo

    @staticmethod
    def _boton(texto: str, funcion: Callable[[], None]) -> QPushButton:
        b = QPushButton(texto)
        b.setAutoDefault(True)
        b.clicked.connect(lambda _=False: funcion())
        return b

    @staticmethod
    def _herramienta(nombre: str, funcion: Callable[[], None]) -> QToolButton:
        b = QToolButton()
        b.setToolTip(nombre)
        b.setAccessibleName(nombre)
        b.clicked.connect(lambda _=False: funcion())
        return b

    def _recientes(self) -> list[FilaInicio]:
        filas: list[FilaInicio] = []
        ahora = _dt.datetime.now()
        for ruta in ajustes.recientes():
            if len(filas) == MAX_RECIENTES:
                break
            try:
                tipo = formato.tipo_de_archivo(ruta)
                momento = _dt.datetime.fromtimestamp(Path(ruta).stat().st_mtime)
            except (formato.FormatoError, OSError):
                continue  # dañado o borrado recién: no se ofrece
            fila = FilaInicio(Path(ruta).name, ICONO_TIPO[tipo], cuando(momento, ahora))
            fila.setToolTip(ruta)
            fila.clicked.connect(lambda _=False, r=ruta: self.reciente.emit(r))
            filas.append(fila)
        return filas

    def _lista(self, titulo: str, filas: list[FilaInicio], vacio: str = "") -> QVBoxLayout:
        capa = QVBoxLayout()
        capa.setSpacing(0)
        capa.addWidget(self._titulo(titulo))
        capa.addSpacing(6)
        for fila in filas:
            fila.setProperty("ultima", fila is filas[-1])
            capa.addWidget(fila)
        if not filas:
            nota = QLabel(vacio)
            nota.setObjectName("tenue")
            capa.addWidget(nota)
        capa.addStretch()
        return capa

    def _iconos(self) -> None:
        """Íconos y logo con los colores del tema."""
        t = estilo.actual
        escala = self.ventana.devicePixelRatioF()
        for clave, tarjeta in self.tipos.items():
            tarjeta.setIcon(iconos.qicon(ICONO_TIPO[clave], t, 22, escala))
        self.b_crear.setIcon(iconos.pixmap("nuevo", t.sobre_primario, 16, escala))
        for b, clave in (
            (self.b_abrir, "abrir"),
            (self.b_dxf, "importar"),
            (self.b_preferencias, "preferencias"),
            (self.b_ayuda, "ayuda"),
        ):
            b.setIcon(iconos.qicon(clave, t, 16, escala))
        for fila in (*self.filas_recientes, *self.filas_ejemplos):
            fila.setIcon(iconos.qicon(fila.icono, t, 16, escala))
        pix = QPixmap(round(LOGO.width() * escala), round(LOGO.height() * escala))
        pix.setDevicePixelRatio(escala)
        pix.fill(Qt.GlobalColor.transparent)
        p = QPainter(pix)
        pintar_isotipo(p, QRectF(QPointF(0, 0), LOGO), t.oscuro)
        p.end()
        self.logo.setPixmap(pix)

    # --- Lo elegido ----------------------------------------------------------------------
    def tipo(self) -> str:
        return next(clave for clave, t in self.tipos.items() if t.isChecked())

    def _cambiar_tipo(self, elegido: bool) -> None:
        if not elegido:
            return
        antes = self.unidades.currentData()
        self.unidades.clear()
        for texto, dato in unidades(self.tipo()):
            self.unidades.addItem(texto, dato)
        opciones = [self.unidades.itemData(k) for k in range(self.unidades.count())]
        self.unidades.setCurrentIndex(opciones.index(antes) if antes in opciones else 0)

    def elegido(self) -> ProyectoNuevo:
        longitud, fuerza = self.unidades.currentData()
        return ProyectoNuevo(
            self.tipo(),
            str(self.norma_cargas.currentData()),
            str(self.norma_hormigon.currentData()),
            longitud,
            fuerza,
        )

    # --- Lugar y foco ----------------------------------------------------------------------
    def _acomodar(self) -> None:
        self.setGeometry(self.ventana.contentsRect())
        self.franja.setGeometry(0, 0, self.width(), ALTO_FRANJA)
        ancho = min(ANCHO_TARJETA, self.width() - 2 * MARGEN)
        pedido = max(self.contenido.sizeHint().height(), self.contenido.heightForWidth(ancho))
        alto = min(pedido, self.height() - 2 * ALTO_FRANJA)
        self.tarjeta.setGeometry(
            (self.width() - ancho) // 2, (self.height() - alto) // 2, ancho, max(alto, 80)
        )

    def resizeEvent(self, evento: QResizeEvent) -> None:
        super().resizeEvent(evento)
        self._acomodar()
        self._armar.start(0 if self.fondo is None else 120)

    def eventFilter(self, objeto: QObject, evento: QEvent) -> bool:
        tipo = evento.type()
        if objeto is self.ventana and tipo in (QEvent.Type.Resize, QEvent.Type.WindowStateChange):
            self._acomodar()
            self.raise_()
        return False

    def _callar_atajos(self) -> None:
        """Los atajos de la interfaz que está detrás no hacen nada mientras tanto: quedan
        atados a que la ventana misma tenga el foco, que está en la tarjeta."""
        for a in self.ventana.findChildren(QAction):
            if (
                not a.shortcut().isEmpty()
                and a.shortcutContext() != Qt.ShortcutContext.WidgetShortcut
            ):
                self._atajos.append((a, a.shortcutContext()))
                a.setShortcutContext(Qt.ShortcutContext.WidgetShortcut)

    def _reponer_atajos(self) -> None:
        for a, contexto in self._atajos:
            a.setShortcutContext(contexto)
        self._atajos.clear()

    def focusNextPrevChild(self, siguiente: bool) -> bool:
        """Tab recorre la tarjeta sin salir a la interfaz de atrás."""
        controles = [
            w
            for w in self.contenido.findChildren(QWidget)
            if w.isVisibleTo(self) and w.isEnabled() and w.focusPolicy() & Qt.FocusPolicy.TabFocus
        ]
        if not controles:
            return False
        actual = QApplication.focusWidget()
        k = controles.index(actual) if actual in controles else -1
        w = controles[(k + (1 if siguiente else -1)) % len(controles)]
        motivo = Qt.FocusReason.TabFocusReason if siguiente else Qt.FocusReason.BacktabFocusReason
        w.setFocus(motivo)
        self.tarjeta.ensureWidgetVisible(w)
        return True

    def mostrar(self) -> None:
        self.show()
        self.raise_()
        self.b_crear.setFocus()

    # --- Fondo en movimiento -----------------------------------------------------------------
    def capturar(self) -> QPixmap:
        """La interfaz que está detrás, como se ve ahora."""
        escala = self.ventana.devicePixelRatioF()
        pix = QPixmap(round(self.width() * escala), round(self.height() * escala))
        pix.setDevicePixelRatio(escala)
        # La ventana sola, con las divisiones entre paneles, y encima sus partes.
        fondo = QWidget.RenderFlag.DrawWindowBackground
        self.ventana.render(pix, -self.pos(), renderFlags=fondo)
        for w in self.ventana.children():
            if not isinstance(w, QWidget) or w is self or w.isWindow() or not w.isVisible():
                continue
            if w.objectName() == AGARRE:
                continue
            w.render(pix, w.pos() - self.pos())
        return pix

    def armar_fondo(self) -> None:
        """(Re)hace el fondo: al mostrarse y al cambiar el tamaño o el tema."""
        if self._salida is not None or not self.isVisible() or self.width() < 8:
            return
        self.fondo = Fondo(self.capturar(), self.tarjeta.geometry(), estilo.actual)
        self.update()
        if not self.quieta:
            self._ultimo = time.monotonic()
            self._reloj.start(round(1000 / CUADROS_MAX))

    def repintar(self) -> None:
        """Toma el tema nuevo."""
        self._iconos()
        if self.botones is not None:
            self.botones.actualizar_iconos()
        self._acomodar()
        self._armar.start(0)

    def _se_ve(self) -> bool:
        activa = QGuiApplication.applicationState() == Qt.ApplicationState.ApplicationActive
        return activa and self.isVisible() and not self.ventana.isMinimized()

    def _mover(self) -> None:
        if self._salida is not None:
            self.update()
            if self._ms() >= self.duracion():
                self.cerrar()
            return
        ahora = time.monotonic()
        pasado, self._ultimo = ahora - self._ultimo, ahora
        if self._se_ve():
            self.fase = (self.fase + pasado / CICLO) % 1.0
            # Detrás del vidrio solo pasan las luces, muy difusas: la tarjeta, con sus
            # controles, se repinta uno de cada tantos cuadros.
            self._cuadro = (self._cuadro + 1) % CUADROS_TARJETA
            zona = QRegion(self.rect())
            if self._cuadro:
                zona -= QRegion(self.tarjeta.geometry())
            self.repaint(zona)
            costo = 1000 * (time.monotonic() - ahora)
            pausa = max(1000 / CUADROS_MAX, min(1000 / CUADROS_MIN, costo / GASTO))
            self._reloj.setInterval(round(pausa))

    # --- Salida ---------------------------------------------------------------------------------
    def duracion(self) -> int:
        return SALIDA_REDUCIDA if self.quieta else SALIDA

    def _ms(self) -> float:
        return 0.0 if self._salida is None else 1000 * (time.monotonic() - self._salida[0])

    def entrar(self) -> None:
        """La ventana ya tiene su proyecto: muestra la salida y se cierra."""
        if self._salida is not None:
            return
        if self.fondo is None or not self.isVisible():
            self.cerrar()
            return
        self._reloj.stop()
        QTimer.singleShot(0, self._salir)  # antes, la interfaz termina de acomodarse

    def _salir(self) -> None:
        if self.fondo is None or self._salida is not None:
            return
        nitida = self.capturar()
        self._logo_desde = QRectF(self.logo.mapTo(self, QPoint(0, 0)), LOGO)
        self._logo_hasta = QRectF(self.destino().translated(-self.pos()))
        self._borrar_logo(nitida)
        escala = nitida.devicePixelRatio()
        fondo = QPixmap(nitida.size())
        fondo.setDevicePixelRatio(escala)
        p = QPainter(fondo)
        self.fondo.pintar(p, self.fase, con_tarjeta=False)
        p.end()
        self.logo.clear()
        # La tarjeta con su sombra, para que se vayan juntas.
        caja = self.tarjeta.geometry().adjusted(-SOMBRA, -SOMBRA, SOMBRA, SOMBRA + 30)
        self._caja = caja.intersected(self.rect())
        entera = QPixmap(nitida.size())
        entera.setDevicePixelRatio(escala)
        p = QPainter(entera)
        self.fondo.pintar(p, self.fase)
        p.translate(self.tarjeta.pos())
        self.tarjeta.render(p, QPoint(0, 0), renderFlags=QWidget.RenderFlag.DrawChildren)
        p.end()
        c = self._caja
        tarjeta = entera.copy(
            QRect(
                round(c.x() * escala),
                round(c.y() * escala),
                round(c.width() * escala),
                round(c.height() * escala),
            )
        )
        self.tarjeta.hide()
        self.franja.hide()
        self._salida = (time.monotonic(), nitida, fondo, tarjeta)
        self._reloj.start(16)
        self.update()

    def _borrar_logo(self, nitida: QPixmap) -> None:
        """Deja vacío el lugar del isotipo en la barra hasta que llega el que viaja."""
        if self.quieta:
            return
        s = nitida.devicePixelRatio()
        caja = self._logo_hasta.adjusted(-1, -1, 1, 1)
        zona = QRect(round((caja.left() - 2) * s), round(caja.top() * s), 1, 1)
        color = nitida.copy(zona).toImage().pixelColor(0, 0)
        p = QPainter(nitida)
        p.fillRect(caja, color)
        p.end()

    def cerrar(self) -> None:
        self._reloj.stop()
        self._armar.stop()
        self.ventana.removeEventFilter(self)
        self._reponer_atajos()
        self.hide()
        self.fondo = None
        self._salida = None
        self.cerrada.emit()
        self.deleteLater()

    # --- Dibujo -----------------------------------------------------------------------------------
    def paintEvent(self, evento: QPaintEvent) -> None:
        p = QPainter(self)
        if self._salida is not None:
            self._pintar_salida(p, *self._salida[1:])
        elif self.fondo is None:
            p.fillRect(self.rect(), QColor(estilo.actual.fondo))
        else:
            p.setClipRegion(evento.region())
            self.fondo.pintar(p, self.fase)
        p.end()

    def _pintar_salida(
        self, p: QPainter, nitida: QPixmap, fondo: QPixmap, tarjeta: QPixmap
    ) -> None:
        ms = self._ms()
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.drawPixmap(0, 0, nitida)
        todo = (0, self.duracion())
        lineal = QEasingCurve(QEasingCurve.Type.Linear)
        enfocado = _avance(ms, todo, lineal) if self.quieta else _avance(ms, ENFOCA, _NORMAL)
        ida = _avance(ms, todo, lineal) if self.quieta else _avance(ms, SALE_TARJETA, _NORMAL)
        p.setOpacity(1 - enfocado)
        p.drawPixmap(0, 0, fondo)
        if ida < 1:
            caja = QRectF(self._caja)
            encoge = 0.0 if self.quieta else 0.015 * ida
            dx, dy = caja.width() * encoge, caja.height() * encoge
            p.setOpacity(1 - ida)
            p.drawPixmap(caja.adjusted(dx, dy, -dx, -dy), tarjeta, QRectF(tarjeta.rect()))
        if self.quieta:
            return
        p.setOpacity(1.0)
        v = _avance(ms, VIAJA_LOGO, _VIAJE)
        a, b = self._logo_desde, self._logo_hasta
        caja = QRectF(
            a.x() + (b.x() - a.x()) * v,
            a.y() + (b.y() - a.y()) * v,
            a.width() + (b.width() - a.width()) * v,
            a.height() + (b.height() - a.height()) * v,
        )
        pintar_isotipo(p, caja, estilo.actual.oscuro)


def ocultar_flotantes(ventana: QMainWindow) -> list[QDockWidget]:
    """Esconde los paneles sueltos, que taparían la pantalla de inicio, y los devuelve."""
    sueltos = [d for d in ventana.findChildren(QDockWidget) if d.isFloating() and d.isVisible()]
    for d in sueltos:
        d.hide()
    return sueltos
