# SPDX-License-Identifier: GPL-3.0-or-later
"""Brújula de vistas del visor: un cubo de vistas (Idea 8, diseño aprobado el 01/12/2026).

Va abajo a la derecha del lienzo, en la vista de frente y en la 3D. Es un dibujo propio
de Nervi con los colores del tema (``estilo.py``), sobre una tarjeta cuadrada de fondo
``PANEL`` y borde ``BORDE``:

- **Cubo de vistas** proyectado con la cámara actual, con el rótulo de cada cara en
  mayúsculas (ARRIBA, FRENTE, DERECHA…). Cada cara tiene 9 zonas: el centro es la cara,
  las franjas son aristas y los cuadraditos esquinas (26 vistas). Clic en una zona: mirar
  desde ahí (``orientacion_pedida``). La zona bajo el mouse se resalta en todas las caras
  que la comparten y la de la vista actual va en acento.
- **Órbita:** arrastrar el cubo gira tipo plato (Z siempre arriba, ``giro_pedido``); si
  el puntero se movió más de 3 px es órbita, no clic.
- **Anillo** con N, E, S y O por fuera del cubo, que giran con la vista. Arrastrarlo gira
  solo en planta; clic en un punto cardinal gira en planta hasta dejarlo arriba.
- **Botones:** casita (vista inicial), ↺ ↻ (90° en planta), flechas a la cara vecina en
  una vista de cara y ⋯ (paralela o perspectiva, fijar y volver a la vista inicial,
  tamaño del cubo, mostrar anillo y flechas).
- Debajo, el nombre de la vista y los ángulos; abajo a la izquierda, el triedro X, Y, Z
  (X en ``NEGATIVO``, Y en ``OK``, Z en ``ACENTO``) que sigue la cámara.

Convención (la de :mod:`nervi.gui.camara3d`): X a la derecha, Y hacia el fondo, Z arriba;
el Frente mira desde −Y. Solo proyecta 8 vértices y 54 zonas por cuadro, sin recorrer el
modelo, por eso queda en Python (regla de rendimiento de ``AGENTS.md``).
"""

from __future__ import annotations

import math
import weakref
from itertools import product
from typing import ClassVar

import numpy as np
from numpy.typing import ArrayLike
from PySide6.QtCore import QEvent, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (
    QAction,
    QActionGroup,
    QColor,
    QFont,
    QFontMetricsF,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QPen,
    QPolygonF,
    QTransform,
    QWheelEvent,
)
from PySide6.QtWidgets import QMenu, QWidget

from . import ajustes, estilo, iconos
from .camara3d import VISTA_INICIAL, Camara3D, _normalizar, orientacion_de

#: Mitad del lado del cubo en píxeles para cada tamaño del menú ⋯.
TAMANOS = {"chico": 20.0, "mediano": 26.0, "grande": 33.0}
#: Fracción de la cara que ocupa su centro (el resto son franjas de arista y esquinas).
CENTRO = 0.6
#: Píxeles que tiene que moverse el puntero para que sea órbita y no clic.
UMBRAL_ARRASTRE = 3.0
#: Grados de giro por píxel arrastrado (como el visor).
GRADOS_POR_PIXEL = 0.4
#: Lado de los botones chicos de las esquinas de la tarjeta.
BOTON = 20
#: Alto de las dos líneas del nombre de la vista y los ángulos.
ALTO_ROTULO = 30

#: Caras: normal -> (nombre, derecha y arriba del rótulo vistos desde afuera).
CARAS: dict[tuple[int, int, int], tuple[str, tuple, tuple]] = {
    (0, 0, 1): ("Arriba", (1, 0, 0), (0, 1, 0)),
    (0, 0, -1): ("Abajo", (1, 0, 0), (0, -1, 0)),
    (0, -1, 0): ("Frente", (1, 0, 0), (0, 0, 1)),
    (0, 1, 0): ("Atrás", (-1, 0, 0), (0, 0, 1)),
    (1, 0, 0): ("Derecha", (0, 1, 0), (0, 0, 1)),
    (-1, 0, 0): ("Izquierda", (0, -1, 0), (0, 0, 1)),
}
#: Puntos cardinales: dirección del modelo (Y es el norte).
CARDINALES = {"N": (0, 1), "E": (1, 0), "S": (0, -1), "O": (-1, 0)}
#: Acimut que deja cada punto cardinal arriba, alineado con el eje vertical.
ACIMUT_CARDINAL = {"N": 0.0, "E": -90.0, "S": 180.0, "O": 90.0}
CLAVE_TAMANO = "visor/brujula_tamano"
CLAVE_ANILLO = "visor/brujula_anillo"
CLAVE_FLECHAS = "visor/brujula_flechas"
CLAVE_INICIAL = "visor/vista_inicial"
#: Íconos del catálogo de los botones de las esquinas.
ICONOS = {
    "inicio": "vista_inicial",
    "girar_izq": "girar_antihorario",
    "girar_der": "girar_horario",
    "menu": "mas_opciones",
}
AYUDA = "Clic: mirar desde ahí · arrastrar: girar"


def nombre_zona(direccion: tuple[int, int, int]) -> str:
    """«Frente», «Arista Frente · Derecha» o «Esquina Arriba · Frente · Derecha»."""
    caras = [CARAS[c][0] for c in _caras_de(direccion)]
    if len(caras) == 1:
        return caras[0]
    return ("Arista " if len(caras) == 2 else "Esquina ") + " · ".join(caras)


def _caras_de(direccion: tuple[int, int, int]) -> list[tuple[int, int, int]]:
    """Caras que toca una zona, en el orden Arriba/Abajo, Frente/Atrás, Derecha/Izquierda."""
    salida = []
    for k in (2, 1, 0):
        if direccion[k]:
            v = [0, 0, 0]
            v[k] = direccion[k]
            salida.append((v[0], v[1], v[2]))
    return salida


def zonas() -> list[tuple[tuple[int, int, int], tuple[int, int, int], int, int]]:
    """``(cara, dirección, i, j)`` de las 54 zonas (9 por cara); ``i``, ``j`` en −1, 0,
    1 a lo largo de la derecha y el arriba de la cara. Hay 26 direcciones distintas."""
    salida = []
    for normal, (_n, der, arr) in CARAS.items():
        for i, j in product((-1, 0, 1), repeat=2):
            x, y, z = (int(normal[k] + i * der[k] + j * arr[k]) for k in range(3))
            salida.append((normal, (x, y, z), i, j))
    return salida


ZONAS = zonas()
_LIMITES = {-1: (-1.0, -CENTRO), 0: (-CENTRO, CENTRO), 1: (CENTRO, 1.0)}


def direccion_de(camara: Camara3D) -> np.ndarray:
    """Dirección del modelo hacia quien mira."""
    return camara.ejes()[2]


def zona_actual(camara: Camara3D, tolerancia: float = 0.5) -> tuple[int, int, int] | None:
    """La zona del cubo desde la que mira la cámara (a ``tolerancia`` grados), o ``None``
    en una vista libre."""
    n = direccion_de(camara)
    coseno = math.cos(math.radians(tolerancia))
    for d in {z[1] for z in ZONAS}:
        v = np.asarray(d, float)
        if float(n @ v) / float(np.linalg.norm(v)) >= coseno:
            return d
    return None


class Brujula(QWidget):
    """Cubo de vistas. ``camara`` se actualiza con :meth:`mostrar`.

    Señales: ``orientacion_pedida(acimut, elevación)`` (clic: ir a esa vista con una
    transición y encuadrar), ``giro_pedido(acimut, elevación)`` (órbita: girar sin mover
    el encuadre) y ``proyeccion_pedida(perspectiva)``."""

    orientacion_pedida = Signal(float, float)
    giro_pedido = Signal(float, float)
    proyeccion_pedida = Signal(bool)

    #: Todas las brújulas abiertas: el menú ⋯ cambia el tamaño o el anillo en todas.
    _todas: ClassVar[weakref.WeakSet] = weakref.WeakSet()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.camara = Camara3D(0.0, 0.0, (0.0, 0.0, 0.0), 1.0)
        self._encima: tuple | None = None  # ("zona", dir) | ("cardinal", "N") | ("boton", clave)
        self._presion: QPointF | None = None
        self._arrastre: str | None = None  # "cubo" | "anillo"
        self._ultimo: QPointF | None = None
        self._angulos: tuple[float, float] = (0.0, 0.0)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(AYUDA)
        self.setAccessibleName("Brújula de vistas")
        Brujula._todas.add(self)
        self.aplicar_ajustes()

    # --- Ajustes del menú ⋯ ------------------------------------------------------------
    @staticmethod
    def _leer(clave: str, defecto: object) -> object:
        valor = ajustes.configuracion().value(clave, defecto)
        if isinstance(defecto, bool):
            return valor in (True, "true", "1", 1)
        return valor

    @classmethod
    def vista_inicial(cls) -> tuple[float, float]:
        valor = cls._leer(CLAVE_INICIAL, "")
        try:
            a, e = (float(x) for x in str(valor).split(","))
            return a, max(-90.0, min(90.0, e))
        except ValueError:
            return VISTA_INICIAL

    def aplicar_ajustes(self) -> None:
        tam = str(self._leer(CLAVE_TAMANO, "mediano"))
        self.tamano = tam if tam in TAMANOS else "mediano"
        self.mitad = TAMANOS[self.tamano]
        self.con_anillo = bool(self._leer(CLAVE_ANILLO, True))
        self.con_flechas = bool(self._leer(CLAVE_FLECHAS, True))
        # Radio del anillo: por fuera del cubo en cualquier giro (media diagonal = a·√3).
        self.radio = self.mitad * math.sqrt(3) + 9
        lado = round(2 * self.radio + 2 * (BOTON + 6))
        self.setFixedSize(lado, lado + ALTO_ROTULO)
        self.acomodar()
        self.update()

    @classmethod
    def _guardar(cls, clave: str, valor: object) -> None:
        ajustes.configuracion().setValue(clave, valor)
        for b in list(cls._todas):
            b.aplicar_ajustes()

    # --- Geometría ---------------------------------------------------------------------
    def centro(self) -> QPointF:
        return QPointF(self.width() / 2, BOTON + 6 + self.radio)

    def _proyectar(self, v: ArrayLike) -> QPointF:
        d, u, _ = self.camara.ejes()
        c = self.centro()
        v = np.asarray(v, float) * self.mitad
        return QPointF(c.x() + float(v @ d), c.y() - float(v @ u))

    def _visible(self, normal: tuple[int, int, int]) -> bool:
        return float(np.asarray(normal, float) @ direccion_de(self.camara)) > 1e-6

    def _poligono_zona(self, normal: tuple[int, int, int], i: int, j: int) -> QPolygonF:
        _n, der, arr = CARAS[normal]
        (a0, a1), (b0, b1) = _LIMITES[i], _LIMITES[j]
        n, r, s = (np.asarray(x, float) for x in (normal, der, arr))
        esquinas = ((a0, b0), (a1, b0), (a1, b1), (a0, b1))
        return QPolygonF([self._proyectar(n + a * r + b * s) for a, b in esquinas])

    def _cardinales(self) -> dict[str, QPointF]:
        """Posición de cada punto cardinal sobre el anillo: gira solo con el acimut."""
        a = math.radians(self.camara.acimut)
        c = self.centro()
        salida = {}
        for clave, (x, y) in CARDINALES.items():
            # Dirección horizontal del modelo en la pantalla, vista en planta.
            px = x * math.cos(a) + y * math.sin(a)
            py = -x * math.sin(a) + y * math.cos(a)
            salida[clave] = QPointF(c.x() + self.radio * px, c.y() - self.radio * py)
        return salida

    def _botones(self) -> dict[str, QRectF]:
        w, alto = float(self.width()), float(self.height() - ALTO_ROTULO)
        m = 4.0
        return {
            "inicio": QRectF(m, m, BOTON, BOTON),
            "girar_izq": QRectF(w - m - BOTON, m, BOTON, BOTON),
            "girar_der": QRectF(w - m - BOTON, m + BOTON + 2, BOTON, BOTON),
            "menu": QRectF(w - m - BOTON, alto - m - BOTON, BOTON, BOTON),
        }

    def _flechas(self) -> dict[str, QPointF]:
        """Flechas a la cara vecina, solo en una vista de cara."""
        if not self.con_flechas:
            return {}
        zona = zona_actual(self.camara)
        if zona is None or sum(map(abs, zona)) != 1:
            return {}
        c = self.centro()
        r = self.mitad + 11
        return {
            "arriba": QPointF(c.x(), c.y() - r),
            "abajo": QPointF(c.x(), c.y() + r),
            "izquierda": QPointF(c.x() - r, c.y()),
            "derecha": QPointF(c.x() + r, c.y()),
        }

    # --- Qué hay bajo el mouse ---------------------------------------------------------
    def elemento_en(self, pos: QPointF) -> tuple | None:
        for clave, r in self._botones().items():
            if r.contains(pos):
                return ("boton", clave)
        for clave, q in self._flechas().items():
            if (q.x() - pos.x()) ** 2 + (q.y() - pos.y()) ** 2 <= 49:
                return ("flecha", clave)
        if self.con_anillo:
            for clave, q in self._cardinales().items():
                if abs(q.x() - pos.x()) <= 8 and abs(q.y() - pos.y()) <= 8:
                    return ("cardinal", clave)
        for normal, d, i, j in ZONAS:
            if self._visible(normal) and self._poligono_zona(normal, i, j).containsPoint(
                pos, Qt.FillRule.OddEvenFill
            ):
                return ("zona", d)
        if self.con_anillo:
            c = self.centro()
            dist = math.hypot(pos.x() - c.x(), pos.y() - c.y())
            if abs(dist - self.radio) <= 7:
                return ("anillo", None)
        return None

    def ayuda(self, elemento: tuple | None) -> str:
        if elemento is None:
            return AYUDA
        tipo, clave = elemento
        if tipo == "zona":
            return nombre_zona(clave)
        if tipo == "cardinal":
            nombres = {"N": "Norte", "E": "Este", "S": "Sur", "O": "Oeste"}
            return f"{nombres[clave]} arriba (gira en planta)"
        if tipo == "anillo":
            return "Arrastrar: girar en planta"
        if tipo == "flecha":
            return f"Cara de {clave}"
        return {
            "inicio": "Vista inicial (Inicio)",
            "girar_izq": "Girar 90° a la izquierda",
            "girar_der": "Girar 90° a la derecha",
            "menu": "Más opciones",
        }[clave]

    # --- Acciones ----------------------------------------------------------------------
    def mostrar(self, camara: Camara3D) -> None:
        self.camara = camara
        self.update()

    def acomodar(self, margen_abajo: int = 48) -> None:
        """Abajo a la derecha del widget padre, sobre la barra de coordenadas."""
        p = self.parentWidget()
        if p is not None:
            self.move(p.width() - self.width() - 10, p.height() - self.height() - margen_abajo)

    def ir_a_zona(self, direccion: tuple[int, int, int]) -> None:
        self.orientacion_pedida.emit(*orientacion_de(direccion, self.camara.acimut))

    def _accion(self, elemento: tuple) -> None:
        tipo, clave = elemento
        c = self.camara
        if tipo == "zona":
            self.ir_a_zona(clave)
        elif tipo == "cardinal":
            self.orientacion_pedida.emit(ACIMUT_CARDINAL[clave], c.elevacion)
        elif tipo == "flecha":
            d, u, _ = c.ejes()
            v = {"arriba": u, "abajo": -u, "derecha": d, "izquierda": -d}[clave]
            x, y, z = (round(float(w)) for w in v)
            self.ir_a_zona((x, y, z))
        elif clave == "inicio":
            self.orientacion_pedida.emit(*self.vista_inicial())
        elif clave in ("girar_izq", "girar_der"):
            paso = 90.0 if clave == "girar_izq" else -90.0
            self.orientacion_pedida.emit(_normalizar(c.acimut + paso), c.elevacion)
        elif clave == "menu":
            r = self._botones()["menu"]
            self.menu().popup(self.mapToGlobal(r.bottomLeft().toPoint()))

    def menu(self) -> QMenu:
        menu = QMenu(self)
        grupo = QActionGroup(menu)
        for texto, perspectiva in (("Paralela", False), ("Perspectiva", True)):
            a = QAction(texto, menu)
            a.setCheckable(True)
            a.setChecked(self.camara.perspectiva == perspectiva)
            a.triggered.connect(lambda _=False, p=perspectiva: self.proyeccion_pedida.emit(p))
            grupo.addAction(a)
            menu.addAction(a)
        menu.addSeparator()
        fijar = menu.addAction("Fijar la vista actual como inicial")
        fijar.triggered.connect(
            lambda: self._guardar(
                CLAVE_INICIAL, f"{self.camara.acimut:.6f},{self.camara.elevacion:.6f}"
            )
        )
        volver = menu.addAction("Volver a la inicial")
        volver.triggered.connect(lambda: self.orientacion_pedida.emit(*self.vista_inicial()))
        menu.addSeparator()
        tamano = menu.addMenu("Tamaño del cubo")
        grupo_t = QActionGroup(tamano)
        for clave in TAMANOS:
            a = QAction(clave.capitalize(), tamano)
            a.setCheckable(True)
            a.setChecked(clave == self.tamano)
            a.triggered.connect(lambda _=False, c=clave: self._guardar(CLAVE_TAMANO, c))
            grupo_t.addAction(a)
            tamano.addAction(a)
        for texto, clave, valor in (
            ("Mostrar anillo", CLAVE_ANILLO, self.con_anillo),
            ("Mostrar flechas", CLAVE_FLECHAS, self.con_flechas),
        ):
            a = menu.addAction(texto)
            a.setCheckable(True)
            a.setChecked(valor)
            a.triggered.connect(lambda v, c=clave: self._guardar(c, bool(v)))
        return menu

    # --- Eventos ----------------------------------------------------------------------
    def mouseMoveEvent(self, evento: QMouseEvent) -> None:
        pos = evento.position()
        if self._presion is not None:
            if self._arrastre is None and (
                abs(pos.x() - self._presion.x()) + abs(pos.y() - self._presion.y())
                > UMBRAL_ARRASTRE
            ):
                tipo = self._encima[0] if self._encima else None
                self._arrastre = "anillo" if tipo in ("anillo", "cardinal") else "cubo"
                self._angulos = (self.camara.acimut, self.camara.elevacion)
                self._ultimo = self._presion
            if self._arrastre is not None:
                self._arrastrar(pos)
            return
        elemento = self.elemento_en(pos)
        if elemento != self._encima:
            self._encima = elemento
            self.setToolTip(self.ayuda(elemento))
            self.update()

    def _arrastrar(self, pos: QPointF) -> None:
        ultimo = self._ultimo
        if ultimo is None:  # no pasa: el arrastre empieza donde se apretó
            raise RuntimeError("arrastre sin punto de partida")
        a, e = self._angulos
        if self._arrastre == "cubo":
            dx, dy = pos.x() - ultimo.x(), pos.y() - ultimo.y()
            a = _normalizar(a - dx * GRADOS_POR_PIXEL)
            e = min(90.0, max(-90.0, e + dy * GRADOS_POR_PIXEL))
        else:
            c = self.centro()
            antes = math.atan2(ultimo.x() - c.x(), c.y() - ultimo.y())
            ahora = math.atan2(pos.x() - c.x(), c.y() - pos.y())
            a = _normalizar(a + math.degrees(ahora - antes))
        self._angulos = (a, e)
        self._ultimo = pos
        self.giro_pedido.emit(a, e)

    def leaveEvent(self, evento: QEvent) -> None:
        self._encima = None
        self.update()
        super().leaveEvent(evento)

    def mousePressEvent(self, evento: QMouseEvent) -> None:
        if evento.button() == Qt.MouseButton.LeftButton:
            self._presion = evento.position()
            self._arrastre = None
            self._encima = self.elemento_en(self._presion)
        evento.accept()

    def mouseReleaseEvent(self, evento: QMouseEvent) -> None:
        if evento.button() == Qt.MouseButton.LeftButton and self._presion is not None:
            arrastre, self._presion, self._arrastre = self._arrastre, None, None
            if arrastre is None:
                elemento = self.elemento_en(evento.position())
                if elemento is not None and elemento[0] != "anillo":
                    self._accion(elemento)
        evento.accept()

    def mouseDoubleClickEvent(self, evento: QMouseEvent) -> None:
        evento.accept()

    def wheelEvent(self, evento: QWheelEvent) -> None:
        evento.accept()

    # --- Dibujo -----------------------------------------------------------------------
    def paintEvent(self, _evento: QPaintEvent) -> None:
        t = estilo.actual
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        # Tarjeta cuadrada: tapa el lienzo también sobre el visor de VTK.
        p.setPen(QPen(QColor(t.borde), 1))
        p.setBrush(QColor(t.panel))
        p.drawRect(QRectF(0.5, 0.5, self.width() - 1, self.height() - 1))
        if self.con_anillo:
            self._anillo(p, t)
        self._cubo(p, t)
        self._dibujar_flechas(p, t)
        self._dibujar_botones(p, t)
        self._triedro(p, t)
        self._rotulo(p, t)
        p.end()

    def _anillo(self, p: QPainter, t: estilo.Tema) -> None:
        c = self.centro()
        encima = self._encima and self._encima[0] in ("anillo", "cardinal")
        p.setPen(QPen(QColor(t.acento if encima else t.borde_fuerte), 4 if encima else 3))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(c, self.radio, self.radio)
        f = QFont(self.font())
        f.setPixelSize(9)
        f.setBold(True)
        p.setFont(f)
        for clave, q in self._cardinales().items():
            r = QRectF(q.x() - 7, q.y() - 7, 14, 14)
            resaltado = self._encima == ("cardinal", clave)
            p.setPen(QPen(QColor(t.acento if resaltado else t.borde), 1))
            p.setBrush(QColor(t.panel))
            p.drawRect(r)
            p.setPen(QColor(t.acento if clave == "N" or resaltado else t.texto_2))
            p.drawText(r, Qt.AlignmentFlag.AlignCenter, clave)

    def _cubo(self, p: QPainter, t: estilo.Tema) -> None:
        actual = zona_actual(self.camara)
        encima = self._encima[1] if self._encima and self._encima[0] == "zona" else None
        visibles = [n for n in CARAS if self._visible(n)]
        # Fondo de cada cara y las zonas resaltadas.
        for normal in visibles:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(t.fondo))
            p.drawPolygon(self._cara(normal))
            for n, d, i, j in ZONAS:
                if n != normal or d not in (actual, encima):
                    continue
                color = QColor(t.acento)
                color.setAlphaF(0.28 if d == encima else 0.18)
                p.setBrush(color)
                p.drawPolygon(self._poligono_zona(n, i, j))
        # Rótulos rectos y centrados en cada cara, proyectados con ella.
        f = QFont(self.font())
        f.setPixelSize(12)
        f.setWeight(QFont.Weight.DemiBold)
        f.setLetterSpacing(QFont.SpacingType.PercentageSpacing, 108)
        for normal in visibles:
            # Una cara muy de canto no lleva rótulo (se leería deformado).
            if float(np.asarray(normal, float) @ direccion_de(self.camara)) < 0.2:
                continue
            nombre, der, arr = CARAS[normal]
            vn, vr, vs = (np.asarray(x, float) for x in (normal, der, arr))
            esquinas = ((-1, 1), (1, 1), (1, -1), (-1, -1))
            destino = QPolygonF([self._proyectar(vn + a * vr + b * vs) for a, b in esquinas])
            origen = QPolygonF([QPointF(0, 0), QPointF(100, 0), QPointF(100, 100), QPointF(0, 100)])
            trans = QTransform()
            if not QTransform.quadToQuad(origen, destino, trans):
                continue
            p.save()
            p.setTransform(trans, True)
            escala = 100 / (2 * self.mitad)
            f2 = QFont(f)
            tam = min(12, 0.5 * self.mitad) * escala
            f2.setPixelSize(max(6, round(tam)))
            # Que el rótulo entre en el centro de la cara (DERECHA, IZQUIERDA).
            ancho = QFontMetricsF(f2).horizontalAdvance(nombre.upper())
            if ancho > 100 * CENTRO * 1.15:
                f2.setPixelSize(max(6, round(tam * 100 * CENTRO * 1.15 / ancho)))
            p.setFont(f2)
            p.setPen(QColor(t.acento if actual == normal else t.texto_2))
            p.drawText(QRectF(0, 0, 100, 100), Qt.AlignmentFlag.AlignCenter, nombre.upper())
            p.restore()
        # Aristas del cubo y de las zonas: finas, en borde.
        for normal in visibles:
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(t.borde), 0.8))
            for k in (-CENTRO, CENTRO):
                for a0, a1, b0, b1 in ((k, k, -1, 1), (-1, 1, k, k)):
                    _n, der, arr = CARAS[normal]
                    vn, vr, vs = (np.asarray(x, float) for x in (normal, der, arr))
                    p.drawLine(
                        self._proyectar(vn + a0 * vr + b0 * vs),
                        self._proyectar(vn + a1 * vr + b1 * vs),
                    )
            p.setPen(QPen(QColor(t.borde_fuerte), 1.2))
            p.drawPolygon(self._cara(normal))

    def _cara(self, normal: tuple[int, int, int]) -> QPolygonF:
        _n, der, arr = CARAS[normal]
        n, r, s = (np.asarray(x, float) for x in (normal, der, arr))
        return QPolygonF(
            [self._proyectar(n + a * r + b * s) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        )

    def _dibujar_flechas(self, p: QPainter, t: estilo.Tema) -> None:
        giros = {"arriba": 0, "derecha": 90, "abajo": 180, "izquierda": 270}
        for clave, q in self._flechas().items():
            color = QColor(t.acento if self._encima == ("flecha", clave) else t.texto_3)
            p.save()
            p.translate(q)
            p.rotate(giros[clave])
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(color)
            p.drawPolygon(QPolygonF([QPointF(0, -4.5), QPointF(5, 3.5), QPointF(-5, 3.5)]))
            p.restore()

    def _dibujar_botones(self, p: QPainter, t: estilo.Tema) -> None:
        dpr = self.devicePixelRatioF()
        for clave, r in self._botones().items():
            encima = self._encima == ("boton", clave)
            p.setPen(QPen(QColor(t.acento if encima else t.borde), 1))
            p.setBrush(QColor(t.hover if encima else t.panel))
            p.drawRect(r.adjusted(0.5, 0.5, -0.5, -0.5))
            color = t.acento if encima else t.texto_2
            pix = iconos.pixmap(ICONOS[clave], color, 14, dpr)
            p.drawPixmap(QPointF(r.x() + 3, r.y() + 3), pix)

    def _triedro(self, p: QPainter, t: estilo.Tema) -> None:
        alto = self.height() - ALTO_ROTULO
        o = QPointF(19.0, alto - 15.0)
        d, u, n = self.camara.ejes()
        colores = {"X": t.negativo, "Y": t.ok, "Z": t.acento}
        f = QFont(self.font())
        f.setPixelSize(8)
        f.setBold(True)
        p.setFont(f)
        ejes = sorted(range(3), key=lambda k: n[k])  # el más lejano primero
        for k in ejes:
            v = np.zeros(3)
            v[k] = 1.0
            q = QPointF(o.x() + 11 * float(v @ d), o.y() - 11 * float(v @ u))
            color = QColor(colores["XYZ"[k]])
            p.setPen(QPen(color, 1.4))
            p.drawLine(o, q)
            fin = QPointF(o.x() + 15 * float(v @ d), o.y() - 15 * float(v @ u))
            p.drawText(
                QRectF(fin.x() - 5, fin.y() - 5, 10, 10), Qt.AlignmentFlag.AlignCenter, "XYZ"[k]
            )

    def _rotulo(self, p: QPainter, t: estilo.Tema) -> None:
        zona = zona_actual(self.camara)
        nombre = nombre_zona(zona) if zona else "Vista libre"
        angulos = f"{_normalizar(self.camara.acimut):.0f}° · {self.camara.elevacion:.0f}°"
        y = self.height() - ALTO_ROTULO
        ancho = self.width() - 8
        f = QFont(self.font())
        f.setPixelSize(10)
        f.setWeight(QFont.Weight.DemiBold)
        p.setFont(f)
        p.setPen(QColor(t.texto))
        if p.fontMetrics().horizontalAdvance(nombre) > ancho and zona:
            # Sin «Arista» ni «Esquina» si no entra (la ayuda emergente lo dice entero).
            nombre = " · ".join(CARAS[c][0] for c in _caras_de(zona))
        texto = p.fontMetrics().elidedText(nombre, Qt.TextElideMode.ElideRight, ancho)
        p.drawText(QRectF(4, y, ancho, 14), Qt.AlignmentFlag.AlignCenter, texto)
        f.setWeight(QFont.Weight.Normal)
        p.setFont(f)
        p.setPen(QColor(t.texto_3))
        p.drawText(QRectF(4, y + 13, ancho, 14), Qt.AlignmentFlag.AlignCenter, angulos)
