# SPDX-License-Identifier: GPL-3.0-or-later
"""Ventana emergente *Resolver no cumplimientos* del edificio (U7; muestra v3 con
*Resolver todo*, aprobada el 22/12/2026).

Lo que no cumple va agrupado por problema (misma lista y misma sección,
:func:`nervi.design.soluciones.grupos`). Para el grupo elegido muestra:

- *Qué pasa*, en palabras (:func:`causa_llana`), con el detalle técnico
  (verificaciones y artículos) en un desplegable;
- una miniplanta del piso con el grupo y lo que cambia (:class:`Miniplanta`);
- las soluciones como tarjetas (:class:`Tarjeta`): la sección nueva sobre la de
  antes, la relación, el hormigón que suma y la armadura, con la *recomendada* (la
  menor sección que cumple) marcada, y *A mano*.

Las soluciones se calculan en un hilo aparte (:class:`HiloSoluciones`): cada una
calcula y dimensiona el edificio entero con el motor, y aparecen a medida que
salen. *Aplicar* cambia la sección en un solo Ctrl+Z (excepción de la regla P6) y
pasa al problema siguiente, con un aviso que permite deshacer. *Resolver todo*
(:class:`HiloResolverTodo`, :func:`nervi.design.soluciones.resolver_todo`) aplica la
recomendada a cada grupo por rondas, también en un solo Ctrl+Z.
"""

from __future__ import annotations

import copy
import math
from typing import TYPE_CHECKING

from PySide6.QtCore import QPointF, QRectF, Qt, QThread, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QKeyEvent, QMouseEvent, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..design import soluciones
from ..design.proyecto import Verificacion
from . import estilo, iconos
from .diseno_edificio import DERECHA, nombres_pisos, texto_seccion, verificaciones_de

if TYPE_CHECKING:
    from ..design.edificio import DisenoEdificio
    from ..design.soluciones import Avance, Prueba, ResultadoTodo, Solucion
    from ..fisico import ModeloFisico
    from ..formato import Documento
    from .sesion import Sesion

#: Lo que se muestra de un grupo: ``(lista, ids)``.
Grupo = tuple[str, list[int]]


# --- Textos ---------------------------------------------------------------------------
def nombres(ns: list[str]) -> str:
    """«V102, V104 y V106», sin repetir (columnas de varios pisos con el mismo nombre)."""
    ns = list(dict.fromkeys(ns))
    if not ns:
        return ""
    return ns[0] if len(ns) == 1 else ", ".join(ns[:-1]) + " y " + ns[-1]


def causa_llana(lista: str, verificaciones: list[Verificacion]) -> tuple[str, str]:
    """``(qué no resiste, qué le falta)`` en palabras, a partir de las verificaciones
    que fallan."""
    malas = {v.nombre for v in verificaciones if v.relacion > 1}
    if lista == "columnas":
        return "la carga y los momentos que reciben", "más sección"
    partes: list[str] = []
    falta: list[str] = []
    if any(m.startswith("Flexión superior") for m in malas):
        partes.append("el momento sobre sus apoyos")
        falta.append("más altura")
    if any(m.startswith("Flexión inferior") for m in malas):
        partes.append("el momento en el centro del tramo")
        falta.append("más altura")
    if any(m.startswith("Cortante") for m in malas):
        partes.append("el corte cerca de los apoyos")
        falta.append("más ancho o estribos más juntos")
    return (
        " y ".join(partes) or "lo que les pide la norma",
        " o ".join(dict.fromkeys(falta)) or "más sección",
    )


def _tipo(lista: str, n: int) -> str:
    if lista == "vigas":
        return "viga" if n == 1 else "vigas"
    return "columna" if n == 1 else "columnas"


def _dim(b: float, h: float) -> str:
    return f"{b / 10:g}×{h / 10:g}"


def _rel(r: float | None) -> str:
    return "—" if r is None or math.isinf(r) else f"{r:.2f}".replace(".", ",")


def _color(x: str, alfa: float = 1.0) -> QColor:
    c = QColor(x)
    c.setAlphaF(alfa)
    return c


def _etiqueta(texto: str, nombre: str = "", ajustar: bool = False) -> QLabel:
    lbl = QLabel(texto)
    if nombre:
        lbl.setObjectName(nombre)
    lbl.setWordWrap(ajustar)
    return lbl


def _boton(texto: str, nombre: str) -> QPushButton:
    b = QPushButton(texto)
    b.setObjectName(nombre)
    return b


def _linea() -> QFrame:
    f = QFrame()
    f.setFixedHeight(1)
    f.setStyleSheet(f"background: {estilo.actual.borde};")
    return f


def _piso(mf: ModeloFisico, lista: str, i: int) -> int | None:
    """El piso del elemento: el de la viga o el de la cabeza del tramo de columna."""
    if lista == "vigas":
        return int(mf.elemento("vigas", i)["piso"])
    return int(mf.elemento("columnas", i)["hasta"])


def _verificaciones(
    r: DisenoEdificio, mf: ModeloFisico, lista: str, ids: list[int]
) -> list[Verificacion]:
    return [v for i in ids for v in verificaciones_de(r, lista, i, _piso(mf, lista, i))[1]]


# --- Miniplanta -------------------------------------------------------------------------
class Miniplanta(QWidget):
    """La planta del piso del grupo: lo que no cumple en ``negativo``, lo que cambia
    con la solución elegida en ``acento`` y lo que dejaría de cumplir a trazos."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(300, 196)
        self.mf: ModeloFisico | None = None
        self.piso: int | None = None
        self.malos: set[tuple[str, int]] = set()
        self.cambia: set[tuple[str, int]] = set()
        self.nuevas: set[tuple[str, int]] = set()
        self.texto = ""

    def mostrar(
        self,
        mf: ModeloFisico,
        piso: int | None,
        malos: set[tuple[str, int]],
        cambia: set[tuple[str, int]] | None = None,
        nuevas: set[tuple[str, int]] | None = None,
        texto: str = "",
    ) -> None:
        self.mf, self.piso, self.malos = mf, piso, malos
        self.cambia, self.nuevas, self.texto = cambia or set(), nuevas or set(), texto
        self.update()

    def paintEvent(self, _e: QPaintEvent) -> None:
        t = estilo.actual
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(_color(t.borde), 1))
        p.setBrush(_color(t.campo))
        p.drawRoundedRect(QRectF(0.5, 0.5, self.width() - 1, self.height() - 1), 6, 6)
        mf, piso = self.mf, self.piso
        if mf is None or piso is None:
            p.end()
            return
        vigas = [v for v in mf.lista("vigas") if v["piso"] == piso]
        columnas = [c for c in mf.lista("columnas") if c["hasta"] == piso]
        xs = [float(q[0]) for v in vigas for q in (v["p1"], v["p2"])]
        ys = [float(q[1]) for v in vigas for q in (v["p1"], v["p2"])]
        xs += [float(c["punto"][0]) for c in columnas]
        ys += [float(c["punto"][1]) for c in columnas]
        f = QFont(self.font())
        f.setPointSizeF(7.5)
        p.setFont(f)
        p.setPen(_color(t.texto_3))
        p.drawText(
            QRectF(10, 6, self.width() - 20, 16),
            Qt.AlignmentFlag.AlignLeft,
            f"{nombres_pisos(mf).get(piso, '')} · planta",
        )
        if self.texto:
            p.setPen(_color(t.acento))
            p.drawText(
                QRectF(10, 6, self.width() - 20, 16), Qt.AlignmentFlag.AlignRight, self.texto
            )
        if not xs:
            p.end()
            return
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
        ancho, alto = max(x1 - x0, 1e-6), max(y1 - y0, 1e-6)
        esc = min((self.width() - 80) / ancho, (self.height() - 80) / alto)
        ox = (self.width() - ancho * esc) / 2
        oy = (self.height() - alto * esc) / 2 + 8

        def punto(x: float, y: float) -> QPointF:
            return QPointF(ox + (x - x0) * esc, oy + (y1 - y) * esc)

        for v in vigas:
            clave = ("vigas", int(v["id"]))
            trazo = Qt.PenStyle.SolidLine
            if clave in self.cambia:
                col, grosor = _color(t.acento), 5.0
            elif clave in self.malos:
                col, grosor = _color(t.negativo), 4.0
            elif clave in self.nuevas:
                col, grosor, trazo = _color(t.negativo), 3.0, Qt.PenStyle.DashLine
            else:
                col, grosor = _color(t.texto_3, 0.7), 2.0
            p.setPen(QPen(col, grosor, trazo, Qt.PenCapStyle.FlatCap))
            a, b = punto(*v["p1"]), punto(*v["p2"])
            p.drawLine(a, b)
            if clave in self.cambia or clave in self.malos or clave in self.nuevas:
                p.setPen(col)
                m = (a + b) / 2
                if abs(a.y() - b.y()) < abs(a.x() - b.x()):
                    caja = QRectF(m.x() - 40, m.y() - 18, 80, 14)
                    p.drawText(caja, Qt.AlignmentFlag.AlignCenter, str(v["nombre"]))
                else:
                    caja = QRectF(m.x() + 6, m.y() - 7, 50, 14)
                    p.drawText(caja, Qt.AlignmentFlag.AlignLeft, str(v["nombre"]))
        for c in columnas:
            clave = ("columnas", int(c["id"]))
            marcada = clave in self.cambia or clave in self.malos or clave in self.nuevas
            col = (
                _color(t.acento)
                if clave in self.cambia
                else _color(t.negativo)
                if marcada
                else _color(t.texto_2)
            )
            q = punto(*c["punto"])
            lado = 9.0 if marcada else 7.0
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(col)
            p.drawRect(QRectF(q.x() - lado / 2, q.y() - lado / 2, lado, lado))
            if marcada:
                p.setPen(col)
                caja = QRectF(q.x() + 7, q.y() + 2, 50, 14)
                p.drawText(caja, Qt.AlignmentFlag.AlignLeft, str(c["nombre"]))
        p.end()


# --- Tarjetas ---------------------------------------------------------------------------
class Tarjeta(QFrame):
    """Una solución: la sección nueva sobre la de antes (a trazos), si cumple y con
    qué relación, cuánto hormigón suma y la armadura. Sin solución todavía, muestra
    que se está calculando; con ``a_mano``, la opción de cambiarlo en Modelo."""

    elegida_cambio = Signal()

    def __init__(self, antes: tuple[float, float] | None, a_mano: bool = False) -> None:
        super().__init__()
        self.antes = antes
        self.a_mano = a_mano
        self.solucion: Solucion | None = None
        self.recomendada = False
        self.elegida = False
        self.armadura = ""
        self.setFixedSize(182, 214)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName("A mano" if a_mano else "Solución")

    @property
    def elegible(self) -> bool:
        """Se puede aplicar: cumple, o cumple pero hace fallar otro elemento."""
        if self.a_mano:
            return True
        s = self.solucion
        return s is not None and (s.cumple or (bool(s.nuevas_fallas) and _cambiados_cumplen(s)))

    def poner(self, s: Solucion, armadura: str) -> None:
        self.solucion, self.armadura = s, armadura
        self.setAccessibleName(f"Sección {_dim(s.b, s.h)}")
        self.update()

    def mousePressEvent(self, e: QMouseEvent) -> None:
        if e.button() == Qt.MouseButton.LeftButton and self.elegible:
            self.elegida_cambio.emit()

    def paintEvent(self, _e: QPaintEvent) -> None:
        t = estilo.actual
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(1, 1, self.width() - 2, self.height() - 2)
        s = self.solucion
        apagada = not self.a_mano and s is not None and not self.elegible
        trazo = Qt.PenStyle.DashLine if self.a_mano else Qt.PenStyle.SolidLine
        p.setPen(
            QPen(_color(t.acento if self.elegida else t.borde), 2 if self.elegida else 1, trazo)
        )
        p.setBrush(_color(t.acento_suave if self.elegida else t.panel))
        p.drawRoundedRect(r, 7, 7)
        f = QFont(self.font())
        ancho = self.width() - 28
        if self.a_mano:
            f.setPointSizeF(10.5)
            f.setBold(True)
            p.setFont(f)
            p.setPen(_color(t.texto))
            p.drawText(QRectF(14, 18, ancho, 22), Qt.AlignmentFlag.AlignLeft, "A mano")
            f.setBold(False)
            f.setPointSizeF(8.5)
            p.setFont(f)
            p.setPen(_color(t.texto_2))
            p.drawText(
                QRectF(14, 48, ancho, 140),
                Qt.TextFlag.TextWordWrap | Qt.AlignmentFlag.AlignLeft,
                "Otra sección, otro material u otra idea (una columna debajo, una losa más "
                "liviana). Abre el elemento en Modelo.",
            )
            p.end()
            return
        if s is None:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(_color(t.borde, 0.7))
            for k, (y, w) in enumerate(((22, 90), (60, 120), (140, 130), (160, 100), (180, 120))):
                p.drawRoundedRect(QRectF(14, y, w, 18 if k == 0 else 12), 3, 3)
            f.setPointSizeF(8)
            p.setFont(f)
            p.setPen(_color(t.texto_3))
            p.drawText(
                QRectF(14, 96, ancho, 30), Qt.AlignmentFlag.AlignCenter, "Calculando el edificio…"
            )
            p.end()
            return
        acento = t.texto_3 if apagada else t.acento
        f.setPointSizeF(12)
        f.setBold(True)
        p.setFont(f)
        p.setPen(_color(t.texto_3 if apagada else t.texto))
        p.drawText(
            QRectF(14, 12, 150, 24), Qt.AlignmentFlag.AlignLeft, f"{s.b / 10:g} × {s.h / 10:g}"
        )
        if self.recomendada:
            f.setPointSizeF(7.5)
            p.setFont(f)
            caja = QRectF(self.width() - 92, 15, 80, 17)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(_color(t.ok, 0.15))
            p.drawRoundedRect(caja, 8, 8)
            p.setPen(_color(t.ok))
            p.drawText(caja, Qt.AlignmentFlag.AlignCenter, "RECOMENDADA")
        f.setBold(False)
        f.setPointSizeF(8)
        p.setFont(f)
        p.setPen(_color(t.texto_3 if apagada else t.texto_2))
        if self.antes is not None:
            b0, h0 = self.antes
            cambios = []
            if s.h != h0:
                cambios.append(f"+{(s.h - h0) / 10:g} de alto")
            if s.b != b0:
                cambios.append(f"+{(s.b - b0) / 10:g} de ancho")
            texto = " · ".join(cambios)
            if len(cambios) == 1:
                texto = texto.replace(" de ", " cm de ")
            p.drawText(QRectF(14, 36, 160, 16), Qt.AlignmentFlag.AlignLeft, texto)
            # Sección nueva y la de antes, a la misma escala.
            esc: float = 0.11 if max(s.b, s.h) <= 800 else 88.0 / max(s.b, s.h)
            base = QPointF(52, 134)

            def caja_seccion(b: float, h: float) -> QRectF:
                return QRectF(base.x() - b * esc / 2, base.y() - h * esc, b * esc, h * esc)

            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(_color(acento, 0.16))
            p.drawRect(caja_seccion(s.b, s.h))
            p.setPen(QPen(_color(acento), 1.6))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(caja_seccion(s.b, s.h))
            p.setPen(QPen(_color(t.texto_3), 1, Qt.PenStyle.DashLine))
            p.drawRect(caja_seccion(b0, h0))
            f.setPointSizeF(7.5)
            p.setFont(f)
            for fila, (txt, col, estilo_linea) in enumerate(
                (
                    (f"ahora {_dim(s.b, s.h)}", acento, Qt.PenStyle.SolidLine),
                    (f"antes {_dim(b0, h0)}", t.texto_3, Qt.PenStyle.DashLine),
                )
            ):
                y0 = 100 + 16 * fila
                p.setPen(QPen(_color(col), 1.4, estilo_linea))
                p.drawLine(QPointF(92, y0 + 7), QPointF(104, y0 + 7))
                p.setPen(_color(col))
                p.drawText(QRectF(108, y0, 70, 14), Qt.AlignmentFlag.AlignLeft, txt)
        y = 146
        f.setPointSizeF(8.5)
        p.setFont(f)
        if s.cumple:
            p.setPen(_color(t.ok))
            estado = f"✓ Cumple · {_rel(s.relacion)}"
        elif self.elegible:
            p.setPen(_color(t.negativo))
            estado = "⚠ Hace fallar otro elemento"
        else:
            p.setPen(_color(t.texto_3))
            estado = "✕ No alcanza"
        p.drawText(QRectF(14, y, 160, 16), Qt.AlignmentFlag.AlignLeft, estado)
        barra = QRectF(14, y + 19, ancho, 5)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(_color(t.borde))
        p.drawRoundedRect(barra, 2.5, 2.5)
        if s.cumple and s.relacion is not None:
            p.setBrush(_color(t.ok))
            lleno = QRectF(barra.x(), barra.y(), barra.width() * min(s.relacion, 1.0), 5)
            p.drawRoundedRect(lleno, 2.5, 2.5)
        p.setPen(_color(t.texto_3 if apagada else t.texto_2))
        f.setPointSizeF(8)
        p.setFont(f)
        if self.antes is not None:
            extra = s.b * s.h / (self.antes[0] * self.antes[1]) - 1
            p.drawText(
                QRectF(14, y + 30, 160, 16), Qt.AlignmentFlag.AlignLeft, f"Hormigón +{extra:.0%}"
            )
        if self.elegible and self.armadura:
            p.drawText(QRectF(14, y + 46, 160, 16), Qt.AlignmentFlag.AlignLeft, self.armadura)
        p.end()


def _cambiados_cumplen(s: Solucion) -> bool:
    return all(d.estado == "cumple" for d in s.disenos)


def armadura(s: Solucion) -> str:
    """La armadura del primer elemento con la solución, en pocas palabras."""
    lista, i = s.elementos[0]
    if lista == "vigas":
        v = s.diseno.viga(i)
        if v is None or v.estado != "cumple":
            return ""
        sup = max((a.disposicion.As for a in v.apoyos if a.disposicion), default=0.0)
        inf = max((t.disposicion.As for t in v.tramos if t.disposicion), default=0.0)
        return f"Sup. {sup:.0f} · inf. {inf:.0f} mm²"
    c = s.diseno.columna(i)
    if c is None:
        return ""
    t = next((x for x in c.tramos if x.diseno is not None and x.estado == "cumple"), None)
    return t.diseno.seccion.descripcion.split(" (")[0] if t is not None and t.diseno else ""


# --- Filas de la lista ------------------------------------------------------------------
class FilaGrupo(QWidget):
    """Una fila de la lista de problemas: ícono, nombres y qué les falta."""

    def __init__(self, titulo: str, detalle: str, resuelto: bool = False) -> None:
        super().__init__()
        t = estilo.actual
        h = QHBoxLayout(self)
        h.setContentsMargins(10, 8, 10, 8)
        icono = QLabel()
        clave, color = ("ok", t.ok) if resuelto else ("aviso", t.negativo)
        icono.setPixmap(iconos.pixmap(clave, color, 16, self.devicePixelRatioF()))
        icono.setFixedWidth(22)
        icono.setAlignment(Qt.AlignmentFlag.AlignTop)
        h.addWidget(icono)
        c = QVBoxLayout()
        c.setSpacing(1)
        self.titulo = _etiqueta(titulo)
        self.titulo.setStyleSheet(f"font-weight: 600; color: {t.texto_2 if resuelto else t.texto};")
        c.addWidget(self.titulo)
        self.detalle = _etiqueta(detalle, ajustar=True)
        self.detalle.setStyleSheet(f"color: {t.texto_3 if resuelto else t.texto_2};")
        c.addWidget(self.detalle)
        h.addLayout(c, 1)


class FilaPaso(QFrame):
    """Una fila de *Resolver todo*: hecho, probando o sin solución."""

    def __init__(self, estado: str, titulo: str, detalle: str) -> None:
        super().__init__()
        t = estilo.actual
        h = QHBoxLayout(self)
        h.setContentsMargins(4, 10, 4, 10)
        icono = QLabel()
        clave, color = {
            "ok": ("ok", t.ok),
            "mal": ("aviso", t.negativo),
            "ahora": ("dimensionar", t.acento),
        }[estado]
        icono.setPixmap(iconos.pixmap(clave, color, 18, self.devicePixelRatioF()))
        icono.setFixedWidth(28)
        h.addWidget(icono)
        c = QVBoxLayout()
        c.setSpacing(2)
        self.titulo = _etiqueta(titulo)
        self.titulo.setStyleSheet("font-weight: 600;")
        c.addWidget(self.titulo)
        self.detalle = _etiqueta(detalle, ajustar=True)
        color_detalle = {"ok": t.texto_2, "mal": t.negativo, "ahora": t.acento}[estado]
        self.detalle.setStyleSheet(f"color: {color_detalle};")
        c.addWidget(self.detalle)
        h.addLayout(c, 1)


# --- Hilos ------------------------------------------------------------------------------
class HiloSoluciones(QThread):
    """Prueba las candidatas de una :class:`~nervi.design.soluciones.Prueba` fuera
    del hilo de la ventana y avisa cada una cuando sale."""

    una = Signal(int, object)
    error = Signal(str)

    def __init__(self, prueba: Prueba, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.prueba = prueba
        self.detener = False

    def run(self) -> None:
        try:
            for k, (b, h) in enumerate(self.prueba.candidatas()):
                if self.detener:
                    return
                self.una.emit(k, soluciones.probar(self.prueba, b, h))
        except (ValueError, KeyError) as e:
            self.error.emit(str(e))


class HiloResolverTodo(QThread):
    """Corre :func:`nervi.design.soluciones.resolver_todo` sobre una copia del
    documento y avisa el avance y el resultado."""

    avance = Signal(object)
    listo = Signal(object)
    error = Signal(str)

    def __init__(self, doc: Documento, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.doc = doc
        self.detener = False

    def run(self) -> None:
        try:
            r = soluciones.resolver_todo(self.doc, self.avance.emit, lambda: self.detener)
        except (ValueError, KeyError) as e:
            self.error.emit(str(e))
            return
        self.listo.emit(r)


# --- La ventana -------------------------------------------------------------------------
class DialogoResolver(QDialog):
    """Ventana emergente *Resolver no cumplimientos* (U7, muestra v3)."""

    #: Pide abrir el elemento en la etapa Modelo para cambiarlo a mano.
    ver_en_modelo = Signal(str, int)
    #: Pide elegir el elemento en la planta.
    ver_en_planta = Signal(str, int)
    #: Se aplicó algo; lleva el texto para la barra de estado.
    aplicada = Signal(str)

    PAGINA_PROBLEMAS, PAGINA_TODO, PAGINA_LISTO = 0, 1, 2

    def __init__(self, sesion: Sesion, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.sesion = sesion
        self.grupos: list[Grupo] = []
        self.soluciones: list[Solucion | None] = []
        self.tarjetas: list[Tarjeta] = []
        self.elegida: Tarjeta | None = None
        self.prueba: Prueba | None = None
        self.resueltos: list[tuple[str, str]] = []
        self._hilos: list[QThread] = []
        self._hilo: HiloSoluciones | None = None
        self._todo: HiloResolverTodo | None = None
        self._antes_todo = 0
        self._total = 0
        self._deshacer_texto = ""
        self.setWindowTitle("Resolver no cumplimientos")
        self.resize(1100, 600)
        capa = QVBoxLayout(self)
        capa.setContentsMargins(0, 0, 0, 0)
        capa.setSpacing(0)
        capa.addWidget(self._cabecera())
        capa.addWidget(_linea())
        self.paginas = QStackedWidget()
        self.paginas.addWidget(self._pagina_problemas())
        self.paginas.addWidget(self._pagina_todo())
        self.paginas.addWidget(self._pagina_listo())
        capa.addWidget(self.paginas, 1)
        capa.addWidget(_linea())
        capa.addLayout(self._pie())
        self.actualizar()

    # -- armado --------------------------------------------------------------------------
    def _cabecera(self) -> QWidget:
        cab = QFrame()
        cab.setObjectName("barra")
        h = QHBoxLayout(cab)
        h.setContentsMargins(18, 12, 18, 12)
        self.icono = QLabel()
        h.addWidget(self.icono)
        self.lbl_titulo = _etiqueta("Resolver no cumplimientos", "titulo")
        h.addWidget(self.lbl_titulo)
        self.lbl_norma = _etiqueta(self._norma(), "tenue")
        h.addWidget(self.lbl_norma)
        h.addStretch(1)
        self.lbl_avance = _etiqueta("", "tenue")
        h.addWidget(self.lbl_avance)
        self.barra_avance = _BarraAvance()
        h.addWidget(self.barra_avance)
        h.addSpacing(10)
        self.b_todo = _boton("  Resolver todo", "")
        escala = self.devicePixelRatioF()
        self.b_todo.setIcon(QIcon(iconos.pixmap("dimensionar", estilo.actual.texto, 16, escala)))
        self.b_todo.setToolTip("Aplica la solución recomendada a cada problema, recalcula y repite")
        self.b_todo.clicked.connect(self.resolver_todo)
        h.addWidget(self.b_todo)
        return cab

    def _pagina_problemas(self) -> QWidget:
        w = QWidget()
        medio = QHBoxLayout(w)
        medio.setContentsMargins(14, 14, 18, 10)
        medio.setSpacing(16)
        izq = QVBoxLayout()
        izq.setSpacing(4)
        izq.addWidget(_etiqueta("PROBLEMAS", "seccion"))
        self.lista = QListWidget()
        self.lista.setFixedWidth(260)
        self.lista.setFrameShape(QFrame.Shape.NoFrame)
        self.lista.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.lista.currentRowChanged.connect(self._fila_elegida)
        izq.addWidget(self.lista, 1)
        self.aviso_deshacer = QFrame()
        self.aviso_deshacer.setObjectName("tarjeta")
        ha = QHBoxLayout(self.aviso_deshacer)
        ha.setContentsMargins(10, 8, 10, 8)
        self.lbl_deshacer = _etiqueta("", "tenue", ajustar=True)
        ha.addWidget(self.lbl_deshacer, 1)
        self.b_deshacer = _boton("Deshacer", "fantasma")
        self.b_deshacer.clicked.connect(self.deshacer)
        ha.addWidget(self.b_deshacer)
        self.aviso_deshacer.setFixedWidth(260)
        self.aviso_deshacer.hide()
        izq.addWidget(self.aviso_deshacer)
        medio.addLayout(izq)
        sep = QFrame()
        sep.setFixedWidth(1)
        sep.setStyleSheet(f"background: {estilo.actual.borde};")
        medio.addWidget(sep)

        der = QVBoxLayout()
        der.setSpacing(8)
        arriba = QHBoxLayout()
        arriba.setSpacing(16)
        txt = QVBoxLayout()
        txt.setSpacing(6)
        txt.addWidget(_etiqueta("QUÉ PASA", "seccion"))
        self.lbl_que = _etiqueta("", ajustar=True)
        self.lbl_que.setStyleSheet("font-size: 12pt; font-weight: 600;")
        txt.addWidget(self.lbl_que)
        self.lbl_falta = _etiqueta("", ajustar=True)
        txt.addWidget(self.lbl_falta)
        self.lbl_juntos = _etiqueta("", "tenue", ajustar=True)
        txt.addWidget(self.lbl_juntos)
        self.b_detalle = _boton("", "enlace")
        self.b_detalle.setFlat(True)
        self.b_detalle.setStyleSheet(
            f"text-align: left; color: {estilo.actual.acento}; border: none; padding: 0;"
        )
        self.b_detalle.clicked.connect(self._detalle)
        txt.addWidget(self.b_detalle, 0, Qt.AlignmentFlag.AlignLeft)
        txt.addStretch(1)
        arriba.addLayout(txt, 1)
        self.planta = Miniplanta()
        arriba.addWidget(self.planta, 0, Qt.AlignmentFlag.AlignTop)
        der.addLayout(arriba)
        self.tabla = QTableWidget(0, 4)
        self.tabla.setHorizontalHeaderLabels(
            ("Elemento · verificación", "Solicitación / resistencia", "Relación", "Artículo")
        )
        self.tabla.verticalHeader().setVisible(False)
        self.tabla.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.tabla.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        cabecera = self.tabla.horizontalHeader()
        cabecera.setSectionResizeMode(cabecera.ResizeMode.ResizeToContents)
        cabecera.setStretchLastSection(True)
        self.tabla.setMaximumHeight(150)
        self.tabla.hide()
        der.addWidget(self.tabla)
        cab_s = QHBoxLayout()
        cab_s.addWidget(_etiqueta("SOLUCIONES", "seccion"))
        cab_s.addWidget(
            _etiqueta("cada una calculada y dimensionada con el edificio entero", "tenue")
        )
        cab_s.addStretch(1)
        self.lbl_probando = _etiqueta("")
        self.lbl_probando.setStyleSheet(f"color: {estilo.actual.acento};")
        cab_s.addWidget(self.lbl_probando)
        der.addLayout(cab_s)
        self.capa_tarjetas = QHBoxLayout()
        self.capa_tarjetas.setSpacing(10)
        self.capa_tarjetas.addStretch(1)
        der.addLayout(self.capa_tarjetas)
        self.lbl_error = _etiqueta("", "aviso", ajustar=True)
        self.lbl_error.hide()
        der.addWidget(self.lbl_error)
        der.addStretch(1)
        medio.addLayout(der, 1)
        return w

    def _pagina_todo(self) -> QWidget:
        w = QWidget()
        cuerpo = QHBoxLayout(w)
        cuerpo.setContentsMargins(24, 18, 24, 12)
        cuerpo.setSpacing(28)
        izq = QVBoxLayout()
        izq.setSpacing(6)
        self.lbl_todo = _etiqueta("")
        self.lbl_todo.setStyleSheet("font-size: 15pt; font-weight: 600;")
        izq.addWidget(self.lbl_todo)
        self.lbl_todo_nota = _etiqueta("", ajustar=True)
        izq.addWidget(self.lbl_todo_nota)
        izq.addSpacing(10)
        self.capa_pasos = QVBoxLayout()
        self.capa_pasos.setSpacing(0)
        izq.addLayout(self.capa_pasos)
        izq.addStretch(1)
        cuerpo.addLayout(izq, 3)
        der = QVBoxLayout()
        der.addWidget(_etiqueta("EN LA PLANTA", "seccion"))
        self.planta_todo = Miniplanta()
        self.planta_todo.setFixedSize(320, 210)
        der.addWidget(self.planta_todo)
        t = estilo.actual
        ley = QLabel(
            f"<span style='color:{t.acento}'>■</span> cambió &nbsp;&nbsp; "
            f"<span style='color:{t.negativo}'>■</span> sigue sin cumplir"
        )
        ley.setObjectName("tenue")
        der.addWidget(ley)
        der.addStretch(1)
        cuerpo.addLayout(der, 2)
        return w

    def _pagina_listo(self) -> QWidget:
        w = QWidget()
        c = QVBoxLayout(w)
        c.setContentsMargins(40, 60, 40, 40)
        icono = QLabel()
        icono.setPixmap(iconos.pixmap("ok", estilo.actual.ok, 44, self.devicePixelRatioF()))
        icono.setAlignment(Qt.AlignmentFlag.AlignCenter)
        c.addWidget(icono)
        c.addSpacing(10)
        titulo = _etiqueta("Todo cumple")
        titulo.setStyleSheet("font-size: 15pt; font-weight: 600;")
        titulo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        c.addWidget(titulo)
        c.addSpacing(6)
        self.lbl_listo = _etiqueta("", ajustar=True)
        self.lbl_listo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        c.addWidget(self.lbl_listo)
        c.addSpacing(18)
        self.capa_listo = QVBoxLayout()
        c.addLayout(self.capa_listo)
        c.addSpacing(8)
        nota = _etiqueta("Cada cambio se deshace con Ctrl+Z.", "tenue")
        nota.setAlignment(Qt.AlignmentFlag.AlignCenter)
        c.addWidget(nota)
        c.addStretch(1)
        return w

    def _pie(self) -> QHBoxLayout:
        pie = QHBoxLayout()
        pie.setContentsMargins(18, 10, 18, 12)
        self.lbl_pie = _etiqueta("Enter aplica · Esc cierra · ↑↓ cambia de problema", "tenue")
        pie.addWidget(self.lbl_pie)
        pie.addStretch(1)
        self.b_planta = _boton("Ver en la planta", "fantasma")
        self.b_planta.clicked.connect(self._ver_en_planta)
        pie.addWidget(self.b_planta)
        self.b_deshacer_todo = _boton("Deshacer todo", "fantasma")
        self.b_deshacer_todo.clicked.connect(self.deshacer)
        pie.addWidget(self.b_deshacer_todo)
        self.b_detener = _boton("Detener", "fantasma")
        self.b_detener.clicked.connect(self.detener)
        pie.addWidget(self.b_detener)
        self.b_cerrar = _boton("Cerrar", "fantasma")
        self.b_cerrar.clicked.connect(self.reject)
        pie.addWidget(self.b_cerrar)
        self.b_aplicar = _boton("Aplicar", "primario")
        self.b_aplicar.setDefault(True)
        self.b_aplicar.clicked.connect(self.aplicar)
        pie.addWidget(self.b_aplicar)
        return pie

    # -- datos ---------------------------------------------------------------------------
    def _mf(self) -> ModeloFisico:
        from ..fisico import ModeloFisico

        return ModeloFisico.desde_json(self.sesion.fisico or {})

    def _norma(self) -> str:
        from ..design import proyecto

        # Solo la sigla ("ACI 318-19"): el título completo no entra en la cabecera.
        return proyecto.norma_hormigon(self.sesion.diseno).titulo.split(" · ")[0]

    def _diseno(self) -> DisenoEdificio | None:
        s = self.sesion
        return s.diseno_edificio if s.diseno_edificio_al_dia else None

    def _nombres(self, r: DisenoEdificio, lista: str, ids: list[int]) -> str:
        return nombres([d.nombre for i in ids if (d := r.elemento(lista, i)) is not None])

    def _pendientes(self) -> int:
        r = self._diseno()
        return len(set(r.no_cumplen)) if r is not None else 0

    def _poner_avance(self) -> None:
        quedan = self._pendientes()
        self._total = max(self._total, quedan)
        hechos = self._total - quedan
        self.lbl_avance.setText(f"Resueltos {hechos} de {self._total}" if self._total else "")
        self.barra_avance.poner(hechos, self._total)
        t = estilo.actual
        clave, color = ("aviso", t.negativo) if quedan else ("ok", t.ok)
        self.icono.setPixmap(iconos.pixmap(clave, color, 18, self.devicePixelRatioF()))

    def actualizar(self) -> None:
        """Vuelve a armar la lista de problemas y elige el primero."""
        self._parar_busqueda()
        r = self._diseno()
        self._poner_avance()
        self.grupos = soluciones.grupos(self._mf(), r) if r is not None else []
        if r is None or not self.grupos:
            self._listo()
            return
        self.paginas.setCurrentIndex(self.PAGINA_PROBLEMAS)
        self._botones()
        mf = self._mf()
        self.lista.blockSignals(True)
        self.lista.clear()
        for titulo, detalle in self.resueltos:
            item = QListWidgetItem()
            item.setFlags(Qt.ItemFlag.NoItemFlags)
            fila = FilaGrupo(titulo, detalle, resuelto=True)
            item.setSizeHint(fila.sizeHint())
            self.lista.addItem(item)
            self.lista.setItemWidget(item, fila)
        for lista, ids in self.grupos:
            sec = soluciones.seccion_de(mf, r, lista, ids[0])
            _que, falta = causa_llana(lista, _verificaciones(r, mf, lista, ids))
            detalle = (
                f"{len(ids)} {_tipo(lista, len(ids))} {texto_seccion(sec)} · les falta {falta}"
            )
            if len(ids) == 1:
                detalle = detalle.replace("les falta", "le falta")
            item = QListWidgetItem()
            fila = FilaGrupo(self._nombres(r, lista, ids), detalle)
            item.setSizeHint(fila.sizeHint())
            self.lista.addItem(item)
            self.lista.setItemWidget(item, fila)
        self.lista.blockSignals(False)
        self.lista.setCurrentRow(len(self.resueltos))

    def grupo_elegido(self) -> Grupo | None:
        k = self.lista.currentRow() - len(self.resueltos)
        return self.grupos[k] if 0 <= k < len(self.grupos) else None

    def elegido(self) -> tuple[str, int] | None:
        """El primer elemento del grupo elegido."""
        g = self.grupo_elegido()
        return (g[0], g[1][0]) if g is not None else None

    def _fila_elegida(self, _fila: int) -> None:
        g = self.grupo_elegido()
        r = self._diseno()
        if g is None or r is None:
            return
        lista, ids = g
        mf = self._mf()
        verifs = _verificaciones(r, mf, lista, ids)
        que, falta = causa_llana(lista, verifs)
        uno = len(ids) == 1
        articulo = {
            ("vigas", True): "La viga",
            ("vigas", False): "Las vigas",
            ("columnas", True): "La columna",
            ("columnas", False): "Las columnas",
        }[(lista, uno)]
        verbo = "resiste" if uno else "resisten"
        self.lbl_que.setText(f"{articulo} {self._nombres(r, lista, ids)} no {verbo} {que}.")
        sec = soluciones.seccion_de(mf, r, lista, ids[0])
        peor = max((v.relacion for v in verifs if not math.isinf(v.relacion)), default=None)
        if peor is not None and peor > 1:
            trabajo = (
                f"trabaja{'' if uno else 'n'} al {peor:.0%} de lo que resiste{'' if uno else 'n'}"
            )
        else:
            trabajo = "no hay armadura que alcance"
        self.lbl_falta.setText(
            f"Con su sección de {texto_seccion(sec)} {trabajo}: "
            f"le{'' if uno else 's'} falta {falta}."
        )
        self.lbl_juntos.setText(
            "" if uno else "Tienen la misma sección y el mismo problema: se resuelven juntos."
        )
        self._llenar_detalle(r, mf, lista, ids)
        self.planta.mostrar(mf, _piso(mf, lista, ids[0]), {(lista, i) for i in ids})
        self.lbl_error.hide()
        self._buscar(lista, ids, sec)

    def _llenar_detalle(
        self, r: DisenoEdificio, mf: ModeloFisico, lista: str, ids: list[int]
    ) -> None:
        filas: list[tuple[str, str, str, str]] = []
        for i in ids:
            nombre, verifs, mensajes = verificaciones_de(r, lista, i, _piso(mf, lista, i))
            malas = [v for v in verifs if v.relacion > 1]
            for v in malas:
                sol = (
                    "sin armadura que alcance"
                    if math.isinf(v.relacion)
                    else f"{abs(v.solicitacion):.4g} / {v.resistencia:.4g} {v.unidad}"
                )
                rel = "sin solución" if math.isinf(v.relacion) else _rel(v.relacion)
                filas.append((f"{nombre} · {v.nombre}", sol, rel, v.articulo))
            if not malas:
                filas += [(nombre, m.split(":")[0], "sin solución", "—") for m in mensajes[:1]]
        self.tabla.setRowCount(len(filas))
        for k, fila in enumerate(filas):
            for j, texto in enumerate(fila):
                item = QTableWidgetItem(texto)
                if j == 2:
                    item.setForeground(QColor(estilo.actual.negativo))
                    item.setTextAlignment(DERECHA)
                self.tabla.setItem(k, j, item)
        self._poner_detalle(self.tabla.isVisible() and not self.tabla.isHidden())

    def _detalle(self) -> None:
        self._poner_detalle(self.tabla.isHidden())

    def _poner_detalle(self, abierto: bool) -> None:
        self.tabla.setVisible(abierto)
        flecha = "▾" if abierto else "▸"
        self.b_detalle.setText(f"{flecha} Detalle técnico (verificaciones y artículos)")

    # -- soluciones ----------------------------------------------------------------------
    def _parar_busqueda(self) -> None:
        if self._hilo is not None:
            self._hilo.detener = True
            self._hilo = None

    def _buscar(self, lista: str, ids: list[int], sec: dict) -> None:
        self._parar_busqueda()
        for t in self.tarjetas:
            self.capa_tarjetas.removeWidget(t)
            t.hide()
            t.deleteLater()
        self.tarjetas = []
        self.elegida = None
        antes = (float(sec["b"]), float(sec["h"])) if sec["forma"] == "rectangular" else None
        try:
            self.prueba = soluciones.preparar(self.sesion, lista, ids[0], ids[1:])
        except ValueError as e:
            self.prueba = None
            self._error(f"No se pudieron calcular soluciones: {e}")
            return
        candidatas = self.prueba.candidatas()
        self.soluciones = [None] * len(candidatas)
        for k in range(len(candidatas)):
            t = Tarjeta(antes)
            t.elegida_cambio.connect(lambda k=k: self._elegir_tarjeta(k))
            self.capa_tarjetas.insertWidget(k, t)
            self.tarjetas.append(t)
        mano = Tarjeta(antes, a_mano=True)
        mano.elegida_cambio.connect(lambda: self._elegir_tarjeta(len(self.tarjetas) - 1))
        self.capa_tarjetas.insertWidget(len(candidatas), mano)
        self.tarjetas.append(mano)
        if not candidatas:
            self._fin_busqueda()
            return
        self.lbl_probando.setText(f"Probando 1 de {len(candidatas)}…")
        hilo = HiloSoluciones(self.prueba, self)
        hilo.una.connect(lambda k, s, h=hilo: self._una(h, k, s))
        hilo.error.connect(lambda texto, h=hilo: self._error_hilo(h, texto))
        hilo.finished.connect(lambda h=hilo: self._hilo_terminado(h))
        self._hilo = hilo
        self._hilos.append(hilo)
        self._botones()
        hilo.start()

    def _una(self, hilo: HiloSoluciones, k: int, s: Solucion) -> None:
        if hilo is not self._hilo:
            return
        self.soluciones[k] = s
        self.tarjetas[k].poner(s, armadura(s))
        n = len(self.soluciones)
        listas = sum(x is not None for x in self.soluciones)
        if listas < n:
            self.lbl_probando.setText(f"Probando {listas + 1} de {n}…")
        else:
            self._hilo = None
            self._fin_busqueda()

    def _error_hilo(self, hilo: HiloSoluciones, texto: str) -> None:
        if hilo is self._hilo:
            self._hilo = None
            self._error(f"No se pudieron calcular soluciones: {texto}")
            self._fin_busqueda()

    def _hilo_terminado(self, hilo: QThread) -> None:
        if hilo in self._hilos:
            self._hilos.remove(hilo)
        hilo.deleteLater()

    def _error(self, texto: str) -> None:
        self.lbl_error.setText(texto)
        self.lbl_error.show()

    def _fin_busqueda(self) -> None:
        self.lbl_probando.setText("")
        hechas = [s for s in self.soluciones if s is not None]
        mejor = soluciones.recomendada(hechas)
        for t in self.tarjetas:
            t.recomendada = t.solucion is not None and t.solucion is mejor
            t.update()
        k = next((k for k, t in enumerate(self.tarjetas) if t.recomendada), len(self.tarjetas) - 1)
        self._elegir_tarjeta(k)

    def _elegir_tarjeta(self, k: int) -> None:
        if not 0 <= k < len(self.tarjetas):
            return
        for j, t in enumerate(self.tarjetas):
            t.elegida = j == k
            t.update()
        self.elegida = self.tarjetas[k]
        g = self.grupo_elegido()
        r = self._diseno()
        if g is not None and r is not None:
            lista, ids = g
            mf = self._mf()
            malos = {(lista, i) for i in ids}
            s = self.elegida.solucion
            if s is not None and not self.elegida.a_mano:
                self.planta.mostrar(
                    mf,
                    _piso(mf, lista, ids[0]),
                    set(),
                    malos,
                    set(s.nuevas_fallas),
                    f"pasa{'' if len(ids) == 1 else 'n'} a {_dim(s.b, s.h)}",
                )
            else:
                self.planta.mostrar(mf, _piso(mf, lista, ids[0]), malos)
        self._botones()

    def _botones(self) -> None:
        pagina = self.paginas.currentIndex()
        problemas = pagina == self.PAGINA_PROBLEMAS
        corriendo = self._todo is not None
        self.b_todo.setVisible(problemas and bool(self.grupos) and not corriendo)
        self.b_planta.setVisible(problemas)
        self.b_detener.setVisible(pagina == self.PAGINA_TODO and corriendo)
        self.b_deshacer_todo.setVisible(
            pagina == self.PAGINA_TODO and not corriendo and bool(self._deshacer_texto)
        )
        self.b_cerrar.setVisible(not corriendo)
        self.lbl_pie.setVisible(problemas)
        if pagina == self.PAGINA_LISTO:
            self.b_aplicar.setText("Cerrar")
            self.b_aplicar.setEnabled(True)
            self.b_cerrar.hide()
            return
        if pagina == self.PAGINA_TODO:
            quedan = self._pendientes()
            self.b_aplicar.setVisible(not corriendo)
            self.b_aplicar.setText(f"Revisar los {quedan} que quedan" if quedan else "Cerrar")
            self.b_aplicar.setEnabled(True)
            return
        self.b_aplicar.setVisible(True)
        e = self.elegida
        g = self.grupo_elegido()
        r = self._diseno()
        if e is None or g is None or r is None:
            self.b_aplicar.setText("Aplicar")
            self.b_aplicar.setEnabled(False)
            return
        if e.a_mano:
            self.b_aplicar.setText("Abrir en Modelo")
        elif e.solucion is not None:
            s = e.solucion
            nombres_g = self._nombres(r, *g)
            verbo = "Aplicar" if s.cumple else "Aplicar igual"
            self.b_aplicar.setText(f"{verbo} {_dim(s.b, s.h)} a {nombres_g}")
        self.b_aplicar.setEnabled(True)

    # -- acciones ------------------------------------------------------------------------
    def keyPressEvent(self, e: QKeyEvent) -> None:
        if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and self.b_aplicar.isEnabled():
            self.aplicar()
            return
        super().keyPressEvent(e)

    def aplicar(self) -> bool:
        """El botón principal: aplica la solución elegida (un Ctrl+Z) y pasa al
        problema siguiente; *A mano* abre el elemento en Modelo. En *Resolver todo*,
        vuelve a los problemas que quedan; con todo resuelto, cierra."""
        pagina = self.paginas.currentIndex()
        if pagina == self.PAGINA_LISTO or (pagina == self.PAGINA_TODO and not self._pendientes()):
            self.accept()
            return True
        if pagina == self.PAGINA_TODO:
            self._deshacer_texto = ""
            self.lbl_titulo.setText("Resolver no cumplimientos")
            self.actualizar()
            return True
        e, g, r = self.elegida, self.grupo_elegido(), self._diseno()
        if e is None or g is None or r is None:
            return False
        lista, ids = g
        if e.a_mano:
            self.ver_en_modelo.emit(lista, ids[0])
            self.accept()
            return True
        s = e.solucion
        if s is None:
            return False
        sec = soluciones.seccion_de(self._mf(), r, lista, ids[0])
        nombres_g = self._nombres(r, lista, ids)
        try:
            self.sesion.aplicar_solucion(s)
        except (ValueError, KeyError) as err:
            self._error(f"No se pudo aplicar: {err}")
            return False
        cambio = f"{texto_seccion(sec)} → {_dim(s.b, s.h)}"
        self.resueltos.append((nombres_g, f"Resuelto · {cambio}"))
        self._deshacer_texto = f"✓ {nombres_g} pasaron a {_dim(s.b, s.h)}."
        self.lbl_deshacer.setText(self._deshacer_texto)
        self.aviso_deshacer.show()
        quedan = self._pendientes()
        self.aplicada.emit(
            f"Sección {_dim(s.b, s.h)} en {nombres_g} · "
            + ("todo cumple" if quedan == 0 else f"{quedan} no cumplen")
        )
        self.actualizar()
        return True

    def deshacer(self) -> None:
        """Deshace lo último que aplicó esta ventana (una solución o *Resolver todo*)
        y dimensiona de nuevo."""
        if not self._deshacer_texto:
            return
        self.sesion.deshacer()
        self.sesion.disenar_edificio()
        self.lbl_titulo.setText("Resolver no cumplimientos")
        if self.paginas.currentIndex() != self.PAGINA_TODO and self.resueltos:
            self.resueltos.pop()
        self._deshacer_texto = ""
        self.aviso_deshacer.hide()
        self.aplicada.emit("Se deshizo el último cambio de sección")
        self.actualizar()

    def _ver_en_planta(self) -> None:
        el = self.elegido()
        if el is not None:
            self.ver_en_planta.emit(*el)

    def _listo(self) -> None:
        self.paginas.setCurrentIndex(self.PAGINA_LISTO)
        while self.capa_listo.count():
            item = self.capa_listo.takeAt(0)
            w = item.widget() if item is not None else None
            if w is not None:
                w.deleteLater()
        if self.resueltos:
            n = len(self.resueltos)
            self.lbl_listo.setText(
                f"Con {n} cambio{'s' if n > 1 else ''} de sección se resolvieron los "
                f"{self._total} elementos. El edificio quedó calculado y dimensionado de nuevo."
            )
        else:
            self.lbl_listo.setText("No queda nada que resolver.")
        for titulo, detalle in self.resueltos:
            lbl = _etiqueta(f"✓  {titulo}  ·  {detalle.replace('Resuelto · ', '')}")
            lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.capa_listo.addWidget(lbl)
        self.aviso_deshacer.hide()
        self._botones()

    # -- Resolver todo -------------------------------------------------------------------
    def resolver_todo(self) -> None:
        """Aplica la recomendada a cada problema por rondas, en un hilo aparte."""
        r = self._diseno()
        if r is None or self._todo is not None:
            return
        self._parar_busqueda()
        self._antes_todo = self._pendientes()
        self.paginas.setCurrentIndex(self.PAGINA_TODO)
        self.lbl_titulo.setText("Resolver todo")
        self.lbl_todo.setText("Resolviendo…")
        self.lbl_todo_nota.setText(
            "Aplica la recomendada a cada problema y recalcula el edificio después de cada "
            "cambio. Si un cambio hace fallar otro elemento, ese elemento entra en la ronda "
            "siguiente."
        )
        self.lbl_todo_nota.setObjectName("tenue")
        self._limpiar_pasos()
        mf = self._mf()
        piso = self._piso_planta(mf, r)
        self.planta_todo.mostrar(mf, piso, set(r.no_cumplen))
        hilo = HiloResolverTodo(copy.deepcopy(self.sesion.doc), self)
        hilo.avance.connect(self._avance_todo)
        hilo.listo.connect(self._fin_todo)
        hilo.error.connect(self._error_todo)
        hilo.finished.connect(lambda h=hilo: self._hilo_terminado(h))
        self._todo = hilo
        self._hilos.append(hilo)
        self._botones()
        hilo.start()

    def _piso_planta(self, mf: ModeloFisico, r: DisenoEdificio) -> int | None:
        """El piso con más elementos que no cumplen, para la miniplanta."""
        cuenta: dict[int, int] = {}
        for lista, i in r.no_cumplen:
            p = _piso(mf, lista, i)
            if p is not None:
                cuenta[p] = cuenta.get(p, 0) + 1
        return max(cuenta, key=lambda p: cuenta[p]) if cuenta else None

    def detener(self) -> None:
        if self._todo is not None:
            self._todo.detener = True
            self.lbl_todo.setText("Deteniendo…")

    def _limpiar_pasos(self) -> None:
        while self.capa_pasos.count():
            item = self.capa_pasos.takeAt(0)
            w = item.widget() if item is not None else None
            if w is not None:
                w.deleteLater()

    def _texto_paso(self, r: DisenoEdificio, paso: soluciones.PasoTodo) -> tuple[str, str, str]:
        lista = paso.elementos[0][0]
        ids = [i for _l, i in paso.elementos]
        titulo = f"{len(ids)} {_tipo(lista, len(ids))} · {self._nombres(r, lista, ids)}"
        if paso.despues is None:
            probadas = nombres([_dim(b, h) for b, h in paso.probadas])
            return (
                "mal",
                titulo,
                f"Ninguna de las secciones probadas alcanza ({probadas}). Hace falta otra "
                "idea: más sección, una columna intermedia o menos carga.",
            )
        antes = _dim(*paso.antes) if paso.antes else "?"
        return (
            "ok",
            titulo,
            f"{antes} → {_dim(*paso.despues)} · cumple con {_rel(paso.relacion)}",
        )

    def _avance_todo(self, a: Avance) -> None:
        r = self.sesion.diseno_edificio
        if r is None:
            return
        self._limpiar_pasos()
        for paso in a.pasos:
            self.capa_pasos.addWidget(FilaPaso(*self._texto_paso(r, paso)))
        lista = a.elementos[0][0]
        ids = [i for _l, i in a.elementos]
        titulo = f"{len(ids)} {_tipo(lista, len(ids))} · {self._nombres(r, lista, ids)}"
        self.capa_pasos.addWidget(
            FilaPaso("ahora", titulo, f"Probando {a.candidata + 1} de {a.candidatas} secciones…")
        )
        self.lbl_todo.setText(f"Resolviendo… · ronda {a.ronda}")

    def _fin_todo(self, res: ResultadoTodo) -> None:
        self._todo = None
        r0 = self.sesion.diseno_edificio
        try:
            self.sesion.aplicar_resolver_todo(res)
        except (ValueError, KeyError) as e:
            self._error_todo(f"No se pudo aplicar: {e}")
            return
        r = self.sesion.diseno_edificio
        if r is None or r0 is None:
            return
        self._limpiar_pasos()
        for paso in sorted(res.pasos, key=lambda x: x.despues is None):
            self.capa_pasos.addWidget(FilaPaso(*self._texto_paso(r0, paso)))
        quedan = self._pendientes()
        hechos = self._antes_todo - quedan
        self._total = max(self._total, self._antes_todo)
        self._deshacer_texto = "Resolver todo" if res.cambios else ""
        detenido = " (detenido)" if res.detenido else ""
        self.lbl_todo.setText(f"Se resolvieron {max(hechos, 0)} de {self._antes_todo}{detenido}")
        self.lbl_todo_nota.setText(
            "Nervi aplicó la solución recomendada a cada problema y recalculó el edificio "
            "después de cada cambio. Lo que no tuvo solución entre las secciones probadas "
            "quedó como estaba. Todo se deshace con un solo Ctrl+Z."
        )
        mf = self._mf()
        cambiados = {e for p in res.cambios for e in p.elementos}
        piso = self._piso_planta(mf, r) or next((_piso(mf, *e) for e in sorted(cambiados)), None)
        self.planta_todo.mostrar(
            mf, piso, set(r.no_cumplen), cambiados, None, "cambió" if cambiados else ""
        )
        self._poner_avance()
        self.lbl_titulo.setText("Resolver todo")
        n = len(res.cambios)
        self.aplicada.emit(
            f"Resolver todo: {n} cambio{'s' if n != 1 else ''} de sección · "
            + ("todo cumple" if quedan == 0 else f"{quedan} no cumplen")
        )
        self._botones()

    def _error_todo(self, texto: str) -> None:
        self._todo = None
        self.lbl_todo.setText("No se pudo terminar")
        self.lbl_todo_nota.setText(texto)
        self._botones()

    def done(self, resultado: int) -> None:
        """Al cerrar, detiene los hilos y espera que terminen."""
        self._parar_busqueda()
        if self._todo is not None:
            self._todo.detener = True
        for h in list(self._hilos):
            if isinstance(h, (HiloSoluciones, HiloResolverTodo)):
                h.detener = True
            h.wait()
        super().done(resultado)

    def esperar(self) -> None:
        """Espera que terminen los cálculos en curso (para pruebas y capturas)."""
        from PySide6.QtWidgets import QApplication

        while self._hilos:
            for h in list(self._hilos):
                h.wait()
            QApplication.processEvents()


class _BarraAvance(QWidget):
    """Barra fina de *Resueltos N de M*."""

    def __init__(self) -> None:
        super().__init__()
        self.setFixedSize(140, 6)
        self.hechos, self.total = 0, 0

    def poner(self, hechos: int, total: int) -> None:
        self.hechos, self.total = hechos, total
        self.setVisible(total > 0)
        self.update()

    def paintEvent(self, _e: QPaintEvent) -> None:
        t = estilo.actual
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(_color(t.borde))
        p.drawRoundedRect(QRectF(0, 0, self.width(), 6), 3, 3)
        if self.total and self.hechos:
            p.setBrush(_color(t.ok))
            p.drawRoundedRect(QRectF(0, 0, self.width() * self.hechos / self.total, 6), 3, 3)
        p.end()
