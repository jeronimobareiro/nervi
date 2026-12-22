# SPDX-License-Identifier: GPL-3.0-or-later
"""Ventana emergente *Armado de viga* (Idea 12, editor de armados).

Analiza y edita el armado de una viga del edificio, elemento por elemento, según la
maqueta aprobada el 02/12/2026 (``gui/armado/``, registrada en ``docs/interfaz.md``
zona 10):

1. **Cabecera**: ◀ ▶ y un desplegable para pasar de viga en viga, y los datos de la
   viga (piso y apoyos, sección y materiales, norma y envolvente).
2. **Herramientas**: Seleccionar, Positiva, Negativa, Montaje, Estribos, Refuerzo y
   Corte (se arrastra sobre el alzado para agregar una barra o una zona de estribos;
   Corte agrega una sección de control), Deshacer y Rehacer; a la derecha *Proponer
   armado* (el del diseño automático), *Optimizar acero* e *Igual a…*.
3. **Diagrama de momento**: la envolvente ``Mu`` y la capacidad ``φMn`` del armado,
   con los escalones (y las rampas del anclaje) de cada barra.
4. **Alzado** (escala vertical ×2): apoyos, barras con su marca, ganchos, estribos por
   zona y cortes. La barra elegida muestra tiradores para arrastrar sus extremos.
5. **Sección resultante** del corte elegido, con eje neutro y bloque comprimido.
6. **Tabla de barras** editable, ligada al alzado.
7. **Verificaciones** con todas las combinaciones; doble clic lleva el corte a donde
   manda esa verificación.
8. **Pie**: acero de la viga comparado con la propuesta automática; Cancelar, Aplicar
   y Aceptar.

Trabaja sobre copias (patrón P3): *Aplicar* y *Aceptar* guardan el armado de cada viga
cambiada en el módulo ``armados`` del ``.nrv`` (un Ctrl+Z por viga) y *Cancelar* no
cambia nada. Cada cambio se verifica al instante con el motor en Rust
(:mod:`nervi.design.armado`).

Se abre desde la etapa Dimensionamiento con el botón *Editar armado*
(:class:`ElegirArmado`): si hay una viga elegida se abre con ella; si no, la ventana
principal espera que se elija una en la planta o en 3D (cursor en cruz, la viga bajo el
cursor resaltada en la planta y "Elegí la viga a editar · Esc cancela" en la barra de
estado).
"""

from __future__ import annotations

import copy
import math
import re
from collections.abc import Callable, Sequence
from typing import TYPE_CHECKING, TypeVar

import numpy as np
from PySide6.QtCore import QEvent, QObject, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QKeyEvent,
    QKeySequence,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPaintEvent,
    QPen,
    QResizeEvent,
    QShortcut,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
    QComboBox,
    QDialog,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLayout,
    QMenu,
    QPushButton,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ..design import armado as ar
from ..design.aci318.materiales import DIAMETROS_COMERCIALES
from ..formato import FormatoError
from ..formato.diseno import DIAMETROS_ESTRIBO
from . import estilo, iconos

if TYPE_CHECKING:
    from .edificio import PlantaEdificio
    from .sesion import Sesion
    from .ventana import Ventana

#: Íconos del catálogo que usa la ventana y el botón que la abre (``docs/iconos.md``).
ICONOS = (
    "editar_armado",
    "hormigon",
    "seleccionar",
    "positiva",
    "negativa",
    "montaje",
    "estribos",
    "refuerzo",
    "cortar",
    "dimensionar",
    "optimizar",
    "copiar",
    "info",
)
#: Herramientas de la ventana: clave, nombre e ícono.
HERRAMIENTAS = (
    ("seleccionar", "Seleccionar", "seleccionar"),
    ("positiva", "Positiva", "positiva"),
    ("negativa", "Negativa", "negativa"),
    ("montaje", "Montaje", "montaje"),
    ("estribos", "Estribos", "estribos"),
    ("refuerzo", "Refuerzo", "refuerzo"),
    ("corte", "Corte", "cortar"),
)
#: Paso con que se ubican y arrastran los extremos de las barras, m.
PASO = 0.05
#: Largo mínimo de una barra o zona dibujada, m.
LARGO_MINIMO = 0.10
EXTREMOS = (
    ("recto", "recto"),
    ("gancho", "recto"),
    ("recto", "gancho"),
    ("gancho", "gancho"),
)
TEXTO_EXTREMOS = {
    ("recto", "recto"): "recta",
    ("gancho", "recto"): "gancho 90° · recta",
    ("recto", "gancho"): "recta · gancho 90°",
    ("gancho", "gancho"): "gancho 90°",
}
COLUMNAS = (
    "Marca",
    "Tipo",
    "Capa",
    "Cant.",
    "Ø",
    "Desde (m)",
    "Hasta (m)",
    "Largo",
    "Extremos",
    "Peso (kg)",
)


_W = TypeVar("_W", bound=QWidget)


def _nombrado(w: _W, nombre: str, marcable: bool = False) -> _W:
    """``w`` con su nombre de objeto (el estilo de ``estilo.py`` lo toma de ahí)."""
    w.setObjectName(nombre)
    if marcable and isinstance(w, QToolButton):
        w.setCheckable(True)
    return w


def _n(x: float, dec: int = 2) -> str:
    """Número con coma decimal."""
    return f"{x:.{dec}f}".replace(".", ",").replace("-", "−")


def _leer(texto: str) -> float:
    return float(texto.strip().replace(",", ".").replace("−", "-"))


def color_tipo(tipo: str) -> QColor:
    """Color de cada familia de armadura (convención de los planos de armado)."""
    if tipo in ("positiva", "refuerzo_inferior"):
        return QColor(estilo.actual.positivo)
    if tipo in ("negativa", "refuerzo_superior"):
        return QColor(estilo.actual.negativo)
    if tipo == "estribos":
        return QColor(estilo.actual.ok)
    return QColor(estilo.actual.texto_3)


def _redondear(x: float, paso: float = PASO) -> float:
    return round(round(x / paso) * paso, 4)


# --- Lo que edita la ventana, sin Qt ----------------------------------------------------


class EditorArmado:
    """El armado de una viga mientras se edita: copia de trabajo, deshacer y rehacer
    propios de la ventana y el resultado de la verificación al día."""

    def __init__(self, viga: ar.VigaArmable, armado: dict, propuesta: dict) -> None:
        self.viga = viga
        self.propuesta = propuesta
        self.armado = copy.deepcopy(armado)
        self.original = copy.deepcopy(armado)
        self._deshacer: list[dict] = []
        self._rehacer: list[dict] = []
        self.resultado = ar.verificar_armado(viga, self.armado)
        self.peso_propuesta = ar.verificar_armado(viga, propuesta).peso
        #: Elegido: ``("barra", índice)``, ``("estribo", índice)`` o ``None``.
        self.eleccion: tuple[str, int] | None = None
        self.cortes: list[tuple[str, float]] = cortes_iniciales(viga)
        self.corte = 0

    @property
    def cambiado(self) -> bool:
        return self.armado != self.original

    def cambiar(self, nuevo: dict) -> None:
        """Reemplaza el armado (se puede deshacer). Lanza ``FormatoError`` si no es
        válido; entonces no cambia nada."""
        r = ar.verificar_armado(self.viga, nuevo)
        self._deshacer.append(self.armado)
        self._rehacer.clear()
        self.armado = copy.deepcopy(nuevo)
        self.resultado = r
        self._ajustar_eleccion()

    def editar(self, cambio: Callable[[dict], None]) -> None:
        nuevo = copy.deepcopy(self.armado)
        cambio(nuevo)
        self.cambiar(nuevo)

    def deshacer(self) -> bool:
        if not self._deshacer:
            return False
        self._rehacer.append(self.armado)
        self.armado = self._deshacer.pop()
        self.resultado = ar.verificar_armado(self.viga, self.armado)
        self._ajustar_eleccion()
        return True

    def rehacer(self) -> bool:
        if not self._rehacer:
            return False
        self._deshacer.append(self.armado)
        self.armado = self._rehacer.pop()
        self.resultado = ar.verificar_armado(self.viga, self.armado)
        self._ajustar_eleccion()
        return True

    @property
    def puede_deshacer(self) -> bool:
        return bool(self._deshacer)

    @property
    def puede_rehacer(self) -> bool:
        return bool(self._rehacer)

    def _ajustar_eleccion(self) -> None:
        if self.eleccion is None:
            return
        tipo, k = self.eleccion
        lista = self.armado["barras" if tipo == "barra" else "estribos"]
        if k >= len(lista):
            self.eleccion = None

    def marca_libre(self, tipo: str) -> str:
        letra = {
            "positiva": "P",
            "negativa": "N",
            "montaje": "M",
            "refuerzo_inferior": "R",
            "refuerzo_superior": "R",
        }[tipo]
        usadas = {b["marca"] for b in self.armado["barras"]}
        k = 1
        while f"{letra}{k}" in usadas:
            k += 1
        return f"{letra}{k}"

    def agregar_barra(self, tipo: str, desde: float, hasta: float) -> None:
        """Agrega una barra del ``tipo`` de ``desde`` a ``hasta`` (m) con el diámetro
        más usado en esa cara y la elige."""
        cara = ar.CARA[tipo]
        usados = [b["diametro"] for b in self.armado["barras"] if ar.CARA[b["tipo"]] == cara]
        db = max(set(usados), key=usados.count) if usados else 12
        if tipo == "montaje":
            db = ar.DIAMETRO_MONTAJE
        barra = {
            "marca": self.marca_libre(tipo),
            "tipo": tipo,
            "cantidad": 2 if tipo in ("positiva", "negativa", "montaje") else 1,
            "diametro": int(db),
            "desde": _redondear(desde),
            "hasta": _redondear(hasta),
            "capa": 1,
            "extremos": ["recto", "recto"],
        }
        self.editar(lambda a: a["barras"].append(barra))
        self.eleccion = ("barra", len(self.armado["barras"]) - 1)

    def agregar_estribos(self, desde: float, hasta: float) -> None:
        """Agrega una zona de estribos (los de la zona vecina o los del criterio) y
        recorta las zonas que pisa."""
        v = self.viga
        vecina = next(
            (z for z in self.armado["estribos"] if z["desde"] <= desde <= z["hasta"]),
            self.armado["estribos"][0] if self.armado["estribos"] else None,
        )
        zona = {
            "desde": _redondear(desde),
            "hasta": _redondear(hasta),
            "diametro": int(vecina["diametro"]) if vecina else int(v.d_estribo),
            "ramas": int(vecina["ramas"]) if vecina else 2,
            "s": float(vecina["s"]) if vecina else 100.0,
        }

        def cambio(a: dict) -> None:
            a["estribos"] = recortar_zonas(a["estribos"], zona["desde"], zona["hasta"])
            a["estribos"].append(zona)
            a["estribos"].sort(key=lambda z: z["desde"])

        self.editar(cambio)
        self.eleccion = ("estribo", self.armado["estribos"].index(zona))

    def quitar(self) -> None:
        if self.eleccion is None:
            return
        tipo, k = self.eleccion
        clave = "barras" if tipo == "barra" else "estribos"
        self.editar(lambda a: a[clave].pop(k))
        self.eleccion = None

    def estacion(self, s: float) -> int:
        """Índice de la estación más cercana a ``s``."""
        return int(np.argmin(np.abs(self.viga.s - s)))


def recortar_zonas(zonas: list[dict], desde: float, hasta: float) -> list[dict]:
    """Las zonas de estribos sin la parte que cae entre ``desde`` y ``hasta``."""
    salida = []
    for z in zonas:
        if z["hasta"] <= desde or z["desde"] >= hasta:
            salida.append(z)
            continue
        if z["desde"] < desde - 1e-9:
            salida.append({**z, "hasta": desde})
        if z["hasta"] > hasta + 1e-9:
            salida.append({**z, "desde": hasta})
    return salida


def cortes_iniciales(viga: ar.VigaArmable) -> list[tuple[str, float]]:
    """Secciones de control al abrir: el máximo momento positivo de cada tramo y el
    negativo de cada apoyo interior, con su nombre (A–A, B–B…)."""
    puntos: list[float] = []
    nudos = [a.s for a in viga.apoyos]
    for k in range(len(nudos) - 1):
        sel = np.flatnonzero((viga.s > nudos[k]) & (viga.s < nudos[k + 1]))
        if sel.size:
            puntos.append(float(viga.s[sel[np.argmax(viga.Mz_max[sel])]]))
    for k in range(1, len(nudos) - 1):
        a = viga.apoyos[k]
        sel = np.flatnonzero(np.abs(viga.s - a.s) <= max(a.brazo_antes, a.brazo_despues) + 1e-6)
        puntos.append(float(viga.s[sel[np.argmin(viga.Mz_min[sel])]]) if sel.size else a.s)
    puntos.sort()
    return [(f"{chr(65 + k)}–{chr(65 + k)}", s) for k, s in enumerate(puntos[:26])]


def describir_corte(viga: ar.VigaArmable, s: float) -> str:
    """``tramo 1`` o ``apoyo C2`` según dónde cae ``s``."""
    for a in viga.apoyos:
        if a.s - a.brazo_antes - 0.02 <= s <= a.s + a.brazo_despues + 0.02:
            return f"apoyo {a.nombre}"
    nudos = [a.s for a in viga.apoyos]
    for k in range(len(nudos) - 1):
        if nudos[k] <= s <= nudos[k + 1]:
            return f"tramo {k + 1}"
    return "voladizo"


def resumen_cara(barras: list[ar.BarraEnSeccion], arriba: bool, h: float) -> str:
    grupos: dict[float, int] = {}
    for b in barras:
        if (b.y > h / 2) == arriba:
            grupos[b.diametro] = grupos.get(b.diametro, 0) + 1
    return " + ".join(f"{n}Ø{d:g}" for d, n in sorted(grupos.items(), reverse=True)) or "—"


# --- Escala horizontal común del diagrama y el alzado ------------------------------------


class Escala:
    """Pasa de la abscisa de la viga (m) a píxeles y vuelta, igual en el diagrama y el
    alzado."""

    MARGEN = 46

    def __init__(self, editor: EditorArmado) -> None:
        self.editor = editor
        self.ancho = 800.0

    @property
    def rango(self) -> tuple[float, float]:
        v = self.editor.viga
        ini, fin = ar._extremos_viga(v)
        return min(ini, v.apoyos[0].s - v.apoyos[0].brazo_despues) - 0.05, max(
            fin, v.apoyos[-1].s + v.apoyos[-1].brazo_antes
        ) + 0.05

    @property
    def px_por_m(self) -> float:
        a, b = self.rango
        return max(self.ancho - 2 * self.MARGEN, 10.0) / max(b - a, 1e-6)

    def x(self, s: float) -> float:
        return self.MARGEN + (s - self.rango[0]) * self.px_por_m

    def s(self, x: float) -> float:
        return self.rango[0] + (x - self.MARGEN) / self.px_por_m


# --- Diagrama de momento -------------------------------------------------------------------


class DiagramaMomento(QWidget):
    """Envolvente ``Mu`` (positivo hacia abajo, del lado traccionado) y la capacidad
    ``φMn`` del armado: punteada azul la positiva y naranja la negativa."""

    def __init__(self, editor: EditorArmado, escala: Escala) -> None:
        super().__init__()
        self.editor, self.escala = editor, escala
        self.setMinimumHeight(170)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def resizeEvent(self, evento: QResizeEvent) -> None:
        self.escala.ancho = self.width()
        super().resizeEvent(evento)

    def paintEvent(self, _evento: QPaintEvent) -> None:
        e, esc = self.editor, self.escala
        v, r = e.viga, e.resultado
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        h = self.height()
        top, bot = 18.0, h - 18.0
        maximo = max(
            float(np.max(np.abs(v.Mz_max), initial=0.0)),
            float(np.max(np.abs(v.Mz_min), initial=0.0)),
            float(np.max(r.phi_mn_pos, initial=0.0)),
            float(np.max(r.phi_mn_neg, initial=0.0)),
            1.0,
        )
        neg_max = max(
            float(np.max(-v.Mz_min, initial=0.0)), float(np.max(r.phi_mn_neg, initial=0.0))
        )
        pos_max = max(
            float(np.max(v.Mz_max, initial=0.0)), float(np.max(r.phi_mn_pos, initial=0.0))
        )
        total = max(neg_max + pos_max, maximo * 0.2)
        y0 = top + (bot - top) * (neg_max / total if total > 0 else 0.5)
        k = (bot - top) / total if total > 0 else 1.0

        def y(m: float) -> float:
            return y0 + m * k  # positivo hacia abajo

        xs = [esc.x(float(s)) for s in v.s]
        # Eje.
        p.setPen(QPen(QColor(estilo.actual.borde), 1))
        p.drawLine(QPointF(xs[0], y0), QPointF(xs[-1], y0))
        # Envolvente rellena.
        relleno = QColor(estilo.actual.acento)
        relleno.setAlpha(28)
        for serie in (np.maximum(v.Mz_max, 0.0), np.minimum(v.Mz_min, 0.0)):
            camino = QPainterPath(QPointF(xs[0], y0))
            for xx, m in zip(xs, serie, strict=True):
                camino.lineTo(xx, y(float(m)))
            camino.lineTo(xs[-1], y0)
            camino.closeSubpath()
            p.fillPath(camino, relleno)
        p.setPen(QPen(QColor(estilo.actual.texto_2), 1.3))
        for serie in (v.Mz_max, v.Mz_min):
            camino = QPainterPath(QPointF(xs[0], y(float(serie[0]))))
            for xx, m in zip(xs[1:], serie[1:], strict=True):
                camino.lineTo(xx, y(float(m)))
            p.drawPath(camino)
        # Capacidad φMn.
        for serie, signo, color in (
            (r.phi_mn_pos, 1.0, estilo.actual.positivo),
            (r.phi_mn_neg, -1.0, estilo.actual.negativo),
        ):
            pen = QPen(QColor(color), 1.5, Qt.PenStyle.DashLine)
            p.setPen(pen)
            camino = QPainterPath(QPointF(xs[0], y(signo * float(serie[0]))))
            for xx, m in zip(xs[1:], serie[1:], strict=True):
                camino.lineTo(xx, y(signo * float(m)))
            p.drawPath(camino)
        # Rótulos de los extremos.
        p.setFont(_letra(self, -1))
        if pos_max > 0:
            kmax = int(np.argmax(v.Mz_max))
            p.setPen(QColor(estilo.actual.texto))
            p.drawText(
                QPointF(xs[kmax] + 4, y(float(v.Mz_max[kmax])) + 12),
                f"+{_n(float(v.Mz_max[kmax]), 1)}",
            )
        if neg_max > 0:
            kmin = int(np.argmin(v.Mz_min))
            p.setPen(QColor(estilo.actual.texto))
            p.drawText(
                QPointF(xs[kmin] + 4, y(float(v.Mz_min[kmin])) - 4), _n(float(v.Mz_min[kmin]), 1)
            )
        # Corte elegido.
        if e.cortes:
            xc = esc.x(e.cortes[e.corte][1])
            p.setPen(QPen(QColor(estilo.actual.acento), 1, Qt.PenStyle.DashLine))
            p.drawLine(QPointF(xc, top - 8), QPointF(xc, bot + 8))
        p.end()


def _letra(w: QWidget, delta: float = 0.0, negrita: bool = False) -> QFont:
    f = QFont(w.font())
    f.setPointSizeF(max(f.pointSizeF() + delta, 6.0))
    f.setBold(negrita)
    return f


# --- Alzado editable ---------------------------------------------------------------------


class Alzado(QWidget):
    """Alzado de la viga con su armado. Con *Seleccionar* un clic elige una barra o
    una zona de estribos y los tiradores mueven sus extremos; con una herramienta de
    armadura, arrastrar dibuja una barra o una zona nueva; con *Corte*, un clic agrega
    una sección de control."""

    cambiado = Signal()
    elegido = Signal()
    cortes_cambiados = Signal()

    def __init__(self, editor: EditorArmado, escala: Escala) -> None:
        super().__init__()
        self.editor, self.escala = editor, escala
        self.herramienta = "seleccionar"
        self.setMinimumHeight(250)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self._arrastre: tuple[str, float, float] | None = None  # (qué, s inicial, s actual)
        self._carriles: dict[int, int] = {}

    # -- geometría -------------------------------------------------------------------
    def _y_viga(self) -> tuple[float, float]:
        """Bordes de arriba y de abajo de la viga, px (escala vertical ×2)."""
        v = self.editor.viga
        alto = min(max(v.h / 1000.0 * self.escala.px_por_m * 2.0, 70.0), self.height() - 120.0)
        y_arriba = 40.0
        return y_arriba, y_arriba + max(alto, 40.0)

    def _calcular_carriles(self) -> None:
        """Reparte las barras de cada cara y capa en carriles para que no se tapen."""
        self._carriles.clear()
        barras = self.editor.armado["barras"]
        for cara in (0, 1):
            for capa in (1, 2):
                indices = sorted(
                    (
                        k
                        for k, b in enumerate(barras)
                        if ar.CARA[b["tipo"]] == cara and b["capa"] == capa
                    ),
                    key=lambda k: (barras[k]["desde"], barras[k]["hasta"]),
                )
                fin_carril: list[float] = []
                for k in indices:
                    b = barras[k]
                    for c, fin in enumerate(fin_carril):
                        if b["desde"] >= fin + 0.05:
                            fin_carril[c] = b["hasta"]
                            self._carriles[k] = c + (capa - 1) * 3
                            break
                    else:
                        fin_carril.append(b["hasta"])
                        self._carriles[k] = len(fin_carril) - 1 + (capa - 1) * 3

    def y_barra(self, k: int) -> float:
        b = self.editor.armado["barras"][k]
        ya, yb = self._y_viga()
        carril = self._carriles.get(k, 0)
        if ar.CARA[b["tipo"]] == 0:
            return yb - 7 - 6 * carril
        return ya + 7 + 6 * carril

    # -- dibujo ----------------------------------------------------------------------
    def resizeEvent(self, evento: QResizeEvent) -> None:
        self.escala.ancho = self.width()
        super().resizeEvent(evento)

    def paintEvent(self, _evento: QPaintEvent) -> None:
        self._calcular_carriles()
        e, esc, v = self.editor, self.escala, self.editor.viga
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        ya, yb = self._y_viga()
        ini, fin = ar._extremos_viga(v)
        x0 = esc.x(min(ini, v.apoyos[0].s - v.apoyos[0].brazo_despues))
        x1 = esc.x(max(fin, v.apoyos[-1].s + v.apoyos[-1].brazo_antes))
        # Apoyos.
        gris = QColor(estilo.actual.texto_3)
        gris.setAlpha(40)
        p.setFont(_letra(self, -1.5))
        for a in v.apoyos:
            if a.brazo_antes + a.brazo_despues <= 0:
                p.setPen(QPen(QColor(estilo.actual.texto_3), 1, Qt.PenStyle.DashLine))
                p.drawLine(QPointF(esc.x(a.s), ya - 14), QPointF(esc.x(a.s), yb + 14))
            else:
                r = QRectF(
                    QPointF(esc.x(a.s - a.brazo_antes), ya - 16),
                    QPointF(esc.x(a.s + a.brazo_despues), yb + 16),
                )
                p.fillRect(r, gris)
                p.setPen(QPen(QColor(estilo.actual.texto_3), 1))
                p.drawRect(r)
            p.setPen(QColor(estilo.actual.texto_3))
            p.drawText(QPointF(esc.x(a.s) - 8, ya - 20), a.nombre)
        # Contorno de la viga.
        p.setPen(QPen(QColor(estilo.actual.estructura), 1.4))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(QRectF(QPointF(x0, ya), QPointF(x1, yb)))
        # Estribos.
        for k, z in enumerate(e.armado["estribos"]):
            elegida = e.eleccion == ("estribo", k)
            color = QColor(estilo.actual.ok)
            p.setPen(QPen(color, 2.0 if elegida else 1.0))
            n = ar.cantidad_estribos(z)
            paso_px = z["s"] / 1000.0 * esc.px_por_m
            cada = max(1, math.ceil(3.0 / max(paso_px, 1e-9)))
            for i in range(0, n, cada):
                xx = esc.x(z["desde"] + i * z["s"] / 1000.0)
                p.drawLine(QPointF(xx, ya + 3), QPointF(xx, yb - 3))
            if elegida:
                self._tiradores(p, esc.x(z["desde"]), esc.x(z["hasta"]), (ya + yb) / 2)
        # Barras.
        for k, b in enumerate(e.armado["barras"]):
            elegida = e.eleccion == ("barra", k)
            color = color_tipo(b["tipo"])
            refuerzo = b["tipo"].startswith("refuerzo")
            grosor = 1.6 if refuerzo else 2.4
            pen = QPen(color, grosor + (1.4 if elegida else 0.0))
            if b["tipo"] == "montaje":
                pen.setStyle(Qt.PenStyle.DashLine)
            p.setPen(pen)
            yy = self.y_barra(k)
            xa, xb = esc.x(b["desde"]), esc.x(b["hasta"])
            p.drawLine(QPointF(xa, yy), QPointF(xb, yy))
            abajo = ar.CARA[b["tipo"]] == 0
            gancho = -10 if abajo else 10
            for extremo, xx in zip(b["extremos"], (xa, xb), strict=True):
                if extremo == "gancho":
                    p.drawLine(QPointF(xx, yy), QPointF(xx, yy + gancho))
            p.setFont(_letra(self, -1.5, elegida))
            p.setPen(color)
            texto = f"{b['marca']} · {b['cantidad']}Ø{b['diametro']:g}"
            ty = yy - 3 if not abajo else yy + 11
            if abajo and self._carriles.get(k, 0) > 0:
                ty = yy - 3
            p.drawText(QPointF((xa + xb) / 2 - 24, ty), texto)
            if elegida:
                self._tiradores(p, xa, xb, yy)
        # Cortes.
        for i, (nombre, s) in enumerate(e.cortes):
            activo = i == e.corte
            color = QColor(estilo.actual.acento if activo else estilo.actual.texto_3)
            p.setPen(QPen(color, 1.2 if activo else 1.0, Qt.PenStyle.DashLine))
            xx = esc.x(s)
            p.drawLine(QPointF(xx, ya - 26), QPointF(xx, yb + 26))
            p.setFont(_letra(self, -1, activo))
            p.setPen(color)
            p.drawText(QPointF(xx + 3, yb + 26), nombre)
        # Cotas de los tramos y zonas de estribos.
        yc = yb + 46
        p.setFont(_letra(self, -1.5))
        p.setPen(QPen(QColor(estilo.actual.texto_3), 1))
        nudos = [a.s for a in v.apoyos]
        p.drawLine(QPointF(esc.x(nudos[0]), yc), QPointF(esc.x(nudos[-1]), yc))
        for k, sn in enumerate(nudos):
            p.drawLine(QPointF(esc.x(sn), yc - 4), QPointF(esc.x(sn), yc + 4))
            if k:
                medio = esc.x((nudos[k - 1] + sn) / 2)
                p.drawText(QPointF(medio - 12, yc - 4), _n(sn - nudos[k - 1]))
        p.setPen(QColor(estilo.actual.ok))
        for z in e.armado["estribos"]:
            medio = esc.x((z["desde"] + z["hasta"]) / 2)
            p.drawText(QPointF(medio - 26, yc + 16), f"eØ{z['diametro']:g} c/{_n(z['s'] / 10, 0)}")
        # Vista previa de lo que se dibuja.
        if self._arrastre is not None and self._arrastre[0] == "nuevo":
            _, s0, s1 = self._arrastre
            color = color_tipo(self._tipo_nuevo(None) or "estribos")
            p.setPen(QPen(color, 2.0, Qt.PenStyle.DashLine))
            yy = (ya + yb) / 2
            p.drawLine(QPointF(esc.x(s0), yy), QPointF(esc.x(s1), yy))
            p.setPen(color)
            p.drawText(QPointF(esc.x(s1) + 4, yy - 4), _n(abs(s1 - s0)))
        p.end()

    def _tiradores(self, p: QPainter, xa: float, xb: float, yy: float) -> None:
        p.setPen(QPen(QColor(estilo.actual.acento), 1.4))
        p.setBrush(QColor(estilo.actual.panel))
        for xx in (xa, xb):
            p.drawRect(QRectF(xx - 4.5, yy - 4.5, 9, 9))
        p.setBrush(Qt.BrushStyle.NoBrush)

    # -- ratón ------------------------------------------------------------------------
    def _tipo_nuevo(self, y: float | None) -> str | None:
        h = self.herramienta
        if h in ("positiva", "negativa", "montaje"):
            return h
        if h == "refuerzo":
            if y is None:
                return "refuerzo_inferior"
            ya, yb = self._y_viga()
            return "refuerzo_superior" if y < (ya + yb) / 2 else "refuerzo_inferior"
        return None

    def _tirador_en(self, pos: QPointF) -> str | None:
        e = self.editor
        if e.eleccion is None:
            return None
        tipo, k = e.eleccion
        if tipo == "barra":
            b = e.armado["barras"][k]
            yy = self.y_barra(k)
        else:
            b = e.armado["estribos"][k]
            ya, yb = self._y_viga()
            yy = (ya + yb) / 2
        for clave, s in (("desde", b["desde"]), ("hasta", b["hasta"])):
            if abs(pos.x() - self.escala.x(s)) <= 6 and abs(pos.y() - yy) <= 7:
                return clave
        return None

    def elemento_en(self, pos: QPointF) -> tuple[str, int] | None:
        e = self.editor
        s = self.escala.s(pos.x())
        mejor: tuple[float, tuple[str, int]] | None = None
        for k, b in enumerate(e.armado["barras"]):
            if b["desde"] - 0.05 <= s <= b["hasta"] + 0.05:
                d = abs(pos.y() - self.y_barra(k))
                if d <= 5 and (mejor is None or d < mejor[0]):
                    mejor = (d, ("barra", k))
        if mejor is not None:
            return mejor[1]
        ya, yb = self._y_viga()
        if ya < pos.y() < yb:
            for k, z in enumerate(e.armado["estribos"]):
                if z["desde"] <= s <= z["hasta"]:
                    return ("estribo", k)
        return None

    def mousePressEvent(self, evento: QMouseEvent) -> None:
        if evento.button() != Qt.MouseButton.LeftButton:
            return
        self.setFocus()
        pos = evento.position()
        s = self.escala.s(pos.x())
        if self.herramienta == "corte":
            e = self.editor
            nombre = _nombre_corte(e.cortes)
            e.cortes.append((nombre, s))
            e.corte = len(e.cortes) - 1
            self.cortes_cambiados.emit()
            return
        if self.herramienta != "seleccionar":
            self._arrastre = ("nuevo", _redondear(s), _redondear(s))
            self._tipo_presionado = self._tipo_nuevo(pos.y())
            self.update()
            return
        tirador = self._tirador_en(pos)
        if tirador is not None:
            self._arrastre = (tirador, s, s)
            return
        self.editor.eleccion = self.elemento_en(pos)
        self.elegido.emit()
        self.update()

    def mouseMoveEvent(self, evento: QMouseEvent) -> None:
        pos = evento.position()
        if self._arrastre is not None:
            que, s0, _ = self._arrastre
            self._arrastre = (que, s0, _redondear(self.escala.s(pos.x())))
            self.update()
            return
        self.setCursor(
            Qt.CursorShape.SizeHorCursor if self._tirador_en(pos) else Qt.CursorShape.ArrowCursor
        )

    def mouseReleaseEvent(self, evento: QMouseEvent) -> None:
        if self._arrastre is None or evento.button() != Qt.MouseButton.LeftButton:
            return
        que, s0, s1 = self._arrastre
        self._arrastre = None
        e = self.editor
        try:
            if que == "nuevo":
                a, b = sorted((s0, s1))
                if b - a >= LARGO_MINIMO:
                    if self.herramienta == "estribos":
                        e.agregar_estribos(a, b)
                    else:
                        tipo = getattr(self, "_tipo_presionado", None) or "positiva"
                        e.agregar_barra(tipo, a, b)
            elif e.eleccion is not None and abs(s1 - s0) > 1e-9:
                tipo, k = e.eleccion
                clave = "barras" if tipo == "barra" else "estribos"
                nuevo = _redondear(s1)

                def mover(arm: dict) -> None:
                    el = arm[clave][k]
                    el[que] = nuevo
                    if el["hasta"] - el["desde"] < LARGO_MINIMO:
                        raise ValueError("el largo mínimo es 0,10 m")

                e.editar(mover)
        except (FormatoError, ValueError):
            pass  # el cambio no era válido: el armado queda como estaba
        self.cambiado.emit()
        self.update()

    def keyPressEvent(self, evento: QKeyEvent) -> None:
        if evento.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace) and self.editor.eleccion:
            self.editor.quitar()
            self.cambiado.emit()
            return
        super().keyPressEvent(evento)


def _nombre_corte(cortes: list[tuple[str, float]]) -> str:
    usados = {n for n, _ in cortes}
    for k in range(26):
        n = f"{chr(65 + k)}–{chr(65 + k)}"
        if n not in usados:
            return n
    return f"{len(cortes) + 1}"


# --- Sección resultante ---------------------------------------------------------------------


class Seccion(QWidget):
    """La sección del corte elegido con sus barras, estribo, recubrimiento, eje neutro y
    bloque comprimido."""

    def __init__(self, editor: EditorArmado) -> None:
        super().__init__()
        self.editor = editor
        self.setMinimumSize(260, 260)

    def paintEvent(self, _evento: QPaintEvent) -> None:
        e = self.editor
        if not e.cortes:
            return
        v, r = e.viga, e.resultado
        s = e.cortes[e.corte][1]
        k = e.estacion(s)
        barras = ar.barras_en(v, e.armado, s)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        escala = min((w - 150) / v.b, (h - 40) / v.h)
        bx, by = 40.0, 14.0
        ancho, alto = v.b * escala, v.h * escala

        def pt(x_mm: float, y_mm: float) -> QPointF:
            return QPointF(bx + x_mm * escala, by + alto - y_mm * escala)

        # Hormigón.
        p.setPen(QPen(QColor(estilo.actual.estructura), 1.4))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(QRectF(bx, by, ancho, alto))
        # Bloque comprimido y eje neutro del sentido que manda en el corte.
        mu_pos, mu_neg = float(v.Mz_max[k]), float(-v.Mz_min[k])
        rel_pos = mu_pos / r.phi_mn_pos[k] if r.phi_mn_pos[k] > 0 and mu_pos > 0 else 0.0
        rel_neg = mu_neg / r.phi_mn_neg[k] if r.phi_mn_neg[k] > 0 and mu_neg > 0 else 0.0
        positivo = rel_pos >= rel_neg
        c = float(r.c_pos[k] if positivo else r.c_neg[k])
        if c > 0 and math.isfinite(c):
            b1 = 0.85 if v.fc <= 28 else max(0.65, 0.85 - 0.05 * (v.fc - 28) / 7)
            a = min(b1 * c, v.h)
            bloque = QColor(estilo.actual.acento)
            bloque.setAlpha(30)
            if positivo:
                p.fillRect(QRectF(pt(0, v.h), pt(v.b, v.h - a)), bloque)
                yn = v.h - c
            else:
                p.fillRect(QRectF(pt(0, a), pt(v.b, 0)), bloque)
                yn = c
            p.setPen(QPen(QColor(estilo.actual.acento), 1, Qt.PenStyle.DashLine))
            p.drawLine(QPointF(bx - 10, pt(0, yn).y()), QPointF(bx + ancho + 10, pt(0, yn).y()))
            p.setFont(_letra(self, -1.5))
            p.drawText(QPointF(bx + ancho + 12, pt(0, yn).y() + 4), f"c = {_n(c / 10, 1)} cm")
        # Estribo.
        zona = next((z for z in e.armado["estribos"] if z["desde"] <= s <= z["hasta"]), None)
        rec = v.recubrimiento
        if zona is not None:
            de = float(zona["diametro"])
            p.setPen(QPen(QColor(estilo.actual.ok), max(de * escala * 0.6, 1.2)))
            p.drawRoundedRect(
                QRectF(pt(rec + de / 2, v.h - rec - de / 2), pt(v.b - rec - de / 2, rec + de / 2)),
                3,
                3,
            )
        # Barras.
        for b in barras:
            color = color_tipo(b.tipo)
            p.setPen(QPen(color, 1.2))
            p.setBrush(QBrush(color) if b.desarrollo >= 1.0 - 1e-9 else Qt.BrushStyle.NoBrush)
            rr = max(b.diametro / 2 * escala, 2.5)
            p.drawEllipse(pt(b.x, b.y), rr, rr)
        p.setBrush(Qt.BrushStyle.NoBrush)
        # Rótulos.
        p.setFont(_letra(self, -1.5))
        xr = bx + ancho + 12
        p.setPen(QColor(estilo.actual.negativo))
        p.drawText(QPointF(xr, by + 14), resumen_cara(barras, True, v.h))
        p.setPen(QColor(estilo.actual.positivo))
        p.drawText(QPointF(xr, by + alto - 4), resumen_cara(barras, False, v.h))
        p.setPen(QColor(estilo.actual.ok))
        if zona is not None:
            p.drawText(
                QPointF(xr, by + alto / 2 - 10), f"eØ{zona['diametro']:g} c/{_n(zona['s'] / 10, 0)}"
            )
        p.setPen(QColor(estilo.actual.texto_3))
        p.drawText(QPointF(xr, by + alto / 2 + 6), f"rec. {_n(rec / 10, 1)} cm")
        p.drawText(QPointF(bx + ancho / 2 - 10, by + alto + 16), _n(v.b / 10, 0))
        p.save()
        p.translate(bx - 14, by + alto / 2 + 8)
        p.rotate(-90)
        p.drawText(QPointF(0, 0), _n(v.h / 10, 0))
        p.restore()
        p.end()


# --- Ventana ---------------------------------------------------------------------------------


class DialogoArmado(QDialog):
    """Ventana *Armado de viga* (patrón P3: trabaja sobre copias)."""

    #: Se guardó al menos un armado (para las pruebas y para quien la abre).
    aplicada = Signal()

    def __init__(self, sesion: Sesion, id: int, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.sesion = sesion
        self.setWindowTitle("Armado de viga")
        self.setMinimumSize(1180, 760)
        d = sesion.diseno_edificio
        #: Vigas que se pueden armar, en el orden del modelo.
        self.vigas: list[int] = (
            [v.id for v in d.vigas if v.estado != "pendiente"] if d is not None else []
        )
        if id not in self.vigas:
            self.vigas.append(id)
        self.editores: dict[int, EditorArmado] = {}
        self.id = id
        self._llenando = False
        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(0, 0, 0, 0)
        raiz.setSpacing(0)
        raiz.addWidget(self._cabecera())
        raiz.addWidget(self._herramientas())
        self.cuerpo = QWidget()
        raiz.addWidget(self.cuerpo, 1)
        raiz.addWidget(self._pie())
        self._armar_cuerpo()
        self.ir_a(id)
        for tecla, accion in (
            (QKeySequence.StandardKey.Undo, self.deshacer),
            (QKeySequence.StandardKey.Redo, self.rehacer),
        ):
            QShortcut(tecla, self, accion)

    # -- armado de la ventana ---------------------------------------------------------
    def _cabecera(self) -> QWidget:
        cab = _nombrado(QWidget(), "barra")
        cab.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        c = QHBoxLayout(cab)
        c.setContentsMargins(16, 10, 16, 10)
        icono = QLabel()
        icono.setPixmap(
            iconos.pixmap("hormigon", estilo.actual.acento, 20, self.devicePixelRatioF())
        )
        c.addWidget(icono)
        c.addWidget(_nombrado(QLabel("Armado de viga"), "titulo"))
        self.b_anterior = QPushButton("◀")
        self.b_anterior.setToolTip("Viga anterior")
        self.b_anterior.clicked.connect(lambda: self._mover(-1))
        self.combo = QComboBox()
        self.combo.setMinimumWidth(170)
        self.combo.setAccessibleName("Viga")
        self.b_siguiente = QPushButton("▶")
        self.b_siguiente.setToolTip("Viga siguiente")
        self.b_siguiente.clicked.connect(lambda: self._mover(1))
        mf_vigas: dict[int, dict] = {
            v["id"]: v for v in (self.sesion.fisico or {}).get("vigas", [])
        }
        pisos = {p["id"]: p["nombre"] for p in (self.sesion.fisico or {}).get("pisos", [])}
        for i in self.vigas:
            v = mf_vigas.get(i, {})
            self.combo.addItem(f"{v.get('nombre') or f'V{i}'} · {pisos.get(v.get('piso'), '')}", i)
        self.combo.activated.connect(lambda k: self.ir_a(self.combo.itemData(k)))
        for w in (self.b_anterior, self.combo, self.b_siguiente):
            c.addWidget(w)
        self.chip_lugar = _nombrado(QLabel(), "tenue")
        self.chip_seccion = _nombrado(QLabel(), "tenue")
        self.chip_norma = _nombrado(QLabel(), "tenue")
        for chip in (self.chip_lugar, self.chip_seccion, self.chip_norma):
            c.addSpacing(8)
            c.addWidget(chip)
        c.addStretch()
        return cab

    def _herramientas(self) -> QWidget:
        barra = QWidget()
        h = QHBoxLayout(barra)
        h.setContentsMargins(14, 8, 14, 8)
        h.setSpacing(4)
        self.grupo = QButtonGroup(self)
        self.grupo.setExclusive(True)
        self.botones: dict[str, QToolButton] = {}
        for clave, nombre, icono in HERRAMIENTAS:
            b = _nombrado(QToolButton(), "segmento", marcable=True)
            b.setText(nombre)
            b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            b.setIcon(iconos.qicon(icono, estilo.actual, 18, self.devicePixelRatioF()))
            b.setToolTip(nombre)
            b.setAccessibleName(nombre)
            b.clicked.connect(lambda _=False, k=clave: self.elegir_herramienta(k))
            self.grupo.addButton(b)
            self.botones[clave] = b
            h.addWidget(b)
        self.botones["seleccionar"].setChecked(True)
        h.addSpacing(8)
        self.b_deshacer = QToolButton()
        self.b_deshacer.setIcon(
            iconos.qicon("deshacer", estilo.actual, 18, self.devicePixelRatioF())
        )
        self.b_deshacer.setToolTip("Deshacer (Ctrl+Z)")
        self.b_deshacer.clicked.connect(self.deshacer)
        self.b_rehacer = QToolButton()
        self.b_rehacer.setIcon(iconos.qicon("rehacer", estilo.actual, 18, self.devicePixelRatioF()))
        self.b_rehacer.setToolTip("Rehacer (Ctrl+Y)")
        self.b_rehacer.clicked.connect(self.rehacer)
        h.addWidget(self.b_deshacer)
        h.addWidget(self.b_rehacer)
        h.addStretch()
        self.b_proponer = QPushButton("Proponer armado")
        self.b_proponer.setIcon(
            iconos.qicon("dimensionar", estilo.actual, 16, self.devicePixelRatioF())
        )
        self.b_proponer.setToolTip("Volver al armado que propone el diseño automático")
        self.b_proponer.clicked.connect(self.proponer)
        self.b_optimizar = QPushButton("Optimizar acero")
        self.b_optimizar.setIcon(
            iconos.qicon("optimizar", estilo.actual, 16, self.devicePixelRatioF())
        )
        self.b_optimizar.setToolTip(
            "Menos acero sin mover las barras: baja cantidades y diámetros y acorta los extremos"
        )
        self.b_optimizar.clicked.connect(self.optimizar)
        self.b_igual = QPushButton("Igual a…")
        self.b_igual.setIcon(iconos.qicon("copiar", estilo.actual, 16, self.devicePixelRatioF()))
        self.menu_igual = QMenu(self.b_igual)
        self.b_igual.setMenu(self.menu_igual)
        for w in (self.b_proponer, self.b_optimizar, self.b_igual):
            h.addWidget(w)
        return barra

    def _armar_cuerpo(self) -> None:
        g = QGridLayout(self.cuerpo)
        g.setContentsMargins(16, 10, 16, 10)
        g.setHorizontalSpacing(18)
        g.setVerticalSpacing(8)
        self._izq = QVBoxLayout()
        self._izq.setSpacing(4)
        self._izq.addWidget(
            _nombrado(QLabel("MOMENTO · DEMANDA Mu Y CAPACIDAD φMn (kN·m)"), "seccion")
        )
        self._hueco_diagrama = QVBoxLayout()
        self._izq.addLayout(self._hueco_diagrama, 4)
        self._izq.addWidget(_nombrado(QLabel("ALZADO · ARMADO (escala vertical ×2)"), "seccion"))
        self._hueco_alzado = QVBoxLayout()
        self._izq.addLayout(self._hueco_alzado, 5)
        leyenda = _nombrado(
            QLabel(
                f'<span style="color:{estilo.actual.positivo}">━</span> Positiva&nbsp;&nbsp; '
                f'<span style="color:{estilo.actual.negativo}">━</span> Negativa&nbsp;&nbsp; '
                f'<span style="color:{estilo.actual.texto_3}">╍</span> Montaje&nbsp;&nbsp; '
                f'<span style="color:{estilo.actual.ok}">━</span> Estribos&nbsp;&nbsp; '
                "─ Mu (envolvente)&nbsp;&nbsp; ╌ φMn (capacidad del armado)"
            ),
            "tenue",
        )
        self._izq.addWidget(leyenda)
        g.addLayout(self._izq, 0, 0)
        der = QVBoxLayout()
        der.setSpacing(6)
        der.addWidget(_nombrado(QLabel("SECCIÓN RESULTANTE"), "seccion"))
        self.fila_cortes = QHBoxLayout()
        self.fila_cortes.setSpacing(0)
        der.addLayout(self.fila_cortes)
        self._hueco_seccion = QVBoxLayout()
        der.addLayout(self._hueco_seccion, 1)
        self.datos_seccion = QGridLayout()
        self.datos_seccion.setVerticalSpacing(2)
        der.addLayout(self.datos_seccion)
        g.addLayout(der, 0, 1)
        abajo_izq = QVBoxLayout()
        abajo_izq.addWidget(_nombrado(QLabel("BARRAS DE LA VIGA"), "seccion"))
        self.tabla = QTableWidget(0, len(COLUMNAS))
        self.tabla.setHorizontalHeaderLabels(COLUMNAS)
        self.tabla.verticalHeader().hide()
        self.tabla.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.tabla.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        cab = self.tabla.horizontalHeader()
        cab.setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        for col, ancho in ((1, 118), (4, 74), (8, 150)):
            cab.setSectionResizeMode(col, QHeaderView.ResizeMode.Fixed)
            self.tabla.setColumnWidth(col, ancho)
        self.tabla.itemChanged.connect(self._tabla_editada)
        self.tabla.itemSelectionChanged.connect(self._tabla_elegida)
        abajo_izq.addWidget(self.tabla)
        g.addLayout(abajo_izq, 1, 0)
        abajo_der = QVBoxLayout()
        abajo_der.addWidget(
            _nombrado(QLabel("VERIFICACIONES · TODAS LAS COMBINACIONES"), "seccion")
        )
        self.verif = QTableWidget(0, 4)
        self.verif.horizontalHeader().hide()
        self.verif.verticalHeader().hide()
        self.verif.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.verif.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.verif.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.verif.horizontalHeader().setSectionResizeMode(
            1, QHeaderView.ResizeMode.ResizeToContents
        )
        self.verif.cellDoubleClicked.connect(self._ir_a_verificacion)
        abajo_der.addWidget(self.verif)
        g.addLayout(abajo_der, 1, 1)
        g.setColumnStretch(0, 3)
        g.setColumnStretch(1, 2)
        g.setRowStretch(0, 3)
        g.setRowStretch(1, 2)

    def _pie(self) -> QWidget:
        pie = _nombrado(QWidget(), "pie_ajustes")
        pie.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        p = QHBoxLayout(pie)
        p.setContentsMargins(16, 10, 16, 10)
        info = QLabel()
        info.setPixmap(iconos.pixmap("info", estilo.actual.acento, 16, self.devicePixelRatioF()))
        p.addWidget(info)
        self.lbl_acero = _nombrado(QLabel(), "tenue")
        p.addWidget(self.lbl_acero)
        p.addStretch()
        self.lbl_error = _nombrado(QLabel(), "aviso")
        self.lbl_error.hide()
        p.addWidget(self.lbl_error)
        cancelar = _nombrado(QPushButton("Cancelar"), "fantasma")
        self.b_aplicar = QPushButton("Aplicar")
        self.b_aceptar = _nombrado(QPushButton("Aceptar"), "primario")
        cancelar.clicked.connect(self.reject)
        self.b_aplicar.clicked.connect(self.aplicar)
        self.b_aceptar.clicked.connect(self.aceptar)
        for w in (cancelar, self.b_aplicar, self.b_aceptar):
            p.addWidget(w)
        return pie

    # -- viga actual --------------------------------------------------------------------
    @property
    def editor(self) -> EditorArmado:
        return self.editores[self.id]

    def _editor_de(self, id: int) -> EditorArmado:
        if id not in self.editores:
            viga = self.sesion.viga_armable(id)
            propuesta = self.sesion.armado_propuesto(id)
            guardado = self.sesion.armado_viga(id)
            armado = (
                {"barras": guardado["barras"], "estribos": guardado["estribos"]}
                if guardado is not None
                else propuesta
            )
            self.editores[id] = EditorArmado(viga, armado, propuesta)
        return self.editores[id]

    def ir_a(self, id: int) -> None:
        """Muestra la viga ``id`` (lo editado en las otras se conserva hasta Aplicar)."""
        self._editor_de(id)
        self.id = id
        self.combo.setCurrentIndex(self.vigas.index(id))
        k = self.vigas.index(id)
        self.b_anterior.setEnabled(k > 0)
        self.b_siguiente.setEnabled(k < len(self.vigas) - 1)
        e = self.editor
        v = e.viga
        self.chip_lugar.setText(f"{v.piso} · apoyos {'–'.join(a.nombre for a in v.apoyos)}")
        self.chip_seccion.setText(
            f"{_n(v.b / 10, 0)} × {_n(v.h / 10, 0)} · f'c {v.fc:g} · fy {v.fy:g} MPa"
        )
        self.chip_norma.setText(f"{v.norma} · envolvente de las combinaciones")
        # Widgets de dibujo nuevos para la viga (comparten la escala).
        self.escala = Escala(e)
        for hueco in (self._hueco_diagrama, self._hueco_alzado, self._hueco_seccion):
            _vaciar(hueco)
        self.diagrama = DiagramaMomento(e, self.escala)
        self.alzado = Alzado(e, self.escala)
        self.alzado.herramienta = self._herramienta_actual()
        self.alzado.cambiado.connect(self.refrescar)
        self.alzado.elegido.connect(self._elegido_en_alzado)
        self.alzado.cortes_cambiados.connect(self._refrescar_cortes)
        self.seccion = Seccion(e)
        self._hueco_diagrama.addWidget(self.diagrama)
        self._hueco_alzado.addWidget(self.alzado)
        self._hueco_seccion.addWidget(self.seccion)
        self._llenar_igual()
        self.refrescar()

    def _mover(self, paso: int) -> None:
        k = self.vigas.index(self.id) + paso
        if 0 <= k < len(self.vigas):
            self.ir_a(self.vigas[k])

    def _herramienta_actual(self) -> str:
        return next((k for k, b in self.botones.items() if b.isChecked()), "seleccionar")

    def elegir_herramienta(self, clave: str) -> None:
        self.botones[clave].setChecked(True)
        self.alzado.herramienta = clave
        self.alzado.setCursor(
            Qt.CursorShape.ArrowCursor if clave == "seleccionar" else Qt.CursorShape.CrossCursor
        )

    def keyPressEvent(self, evento: QKeyEvent) -> None:
        # Esc vuelve a Seleccionar; con Seleccionar, cierra (Cancelar).
        if evento.key() == Qt.Key.Key_Escape and self._herramienta_actual() != "seleccionar":
            self.elegir_herramienta("seleccionar")
            return
        super().keyPressEvent(evento)

    # -- acciones -----------------------------------------------------------------------
    def _aviso(self, texto: str = "") -> None:
        self.lbl_error.setText(f"✕ {texto}" if texto else "")
        self.lbl_error.setVisible(bool(texto))

    def deshacer(self) -> None:
        if self.editor.deshacer():
            self.refrescar()

    def rehacer(self) -> None:
        if self.editor.rehacer():
            self.refrescar()

    def proponer(self) -> None:
        e = self.editor
        if e.armado != e.propuesta:
            e.cambiar(e.propuesta)
        self.refrescar()

    def optimizar(self) -> None:
        e = self.editor
        if not e.resultado.cumple:
            self._aviso("El armado no cumple: primero hacelo cumplir y después optimizalo.")
            return
        nuevo = ar.optimizar_armado(e.viga, e.armado)
        antes = e.resultado.peso
        if nuevo != e.armado:
            e.cambiar(nuevo)
        self.refrescar()
        self._aviso("")
        self.lbl_acero.setText(
            self.lbl_acero.text() + f" · optimizado: −{_n(antes - e.resultado.peso, 1)} kg"
        )

    def _llenar_igual(self) -> None:
        self.menu_igual.clear()
        mf_vigas: dict[int, dict] = {
            v["id"]: v for v in (self.sesion.fisico or {}).get("vigas", [])
        }
        for i in self.vigas:
            if i == self.id:
                continue
            nombre = mf_vigas.get(i, {}).get("nombre") or f"V{i}"
            self.menu_igual.addAction(nombre, lambda i=i: self.igual_a(i))
        self.b_igual.setEnabled(not self.menu_igual.isEmpty())

    def igual_a(self, otro: int) -> None:
        """Copia el armado de la viga ``otro`` (tramo por tramo, en proporción)."""
        try:
            fuente = self._editor_de(otro)
            nuevo = ar.igual_a(fuente.viga, fuente.armado, self.editor.viga)
            self.editor.cambiar(nuevo)
        except (ValueError, FormatoError) as err:
            texto = str(err)
            self._aviso(texto[:1].upper() + texto[1:] + ".")
            return
        self._aviso("")
        self.refrescar()

    def aplicar(self) -> bool:
        """Guarda en el proyecto el armado de cada viga cambiada (un Ctrl+Z por viga).
        Un armado igual a la propuesta automática se guarda como «sin armado propio»."""
        hubo = False
        for id, e in self.editores.items():
            if not e.cambiado:
                continue
            armado = None if e.armado == e.propuesta else e.armado
            nombre = e.viga.nombre
            self.sesion.editar_armado(id, armado, f"Editar armado de {nombre}")
            e.original = copy.deepcopy(e.armado)
            hubo = True
        if hubo:
            self.aplicada.emit()
        self.refrescar()
        return hubo

    def aceptar(self) -> None:
        self.aplicar()
        self.accept()

    # -- refresco -------------------------------------------------------------------------
    def refrescar(self) -> None:
        e = self.editor
        self.b_deshacer.setEnabled(e.puede_deshacer)
        self.b_rehacer.setEnabled(e.puede_rehacer)
        self.b_aplicar.setEnabled(any(x.cambiado for x in self.editores.values()))
        r = e.resultado
        kgm3 = r.peso / r.volumen if r.volumen > 0 else 0.0
        self.lbl_acero.setText(
            f"Cada cambio se verifica al instante. Acero de la viga: <b>{_n(r.peso, 1)} kg · "
            f"{_n(kgm3, 0)} kg/m³</b> (propuesta automática: {_n(e.peso_propuesta, 1)} kg)"
        )
        self._llenar_tabla()
        self._llenar_verificaciones()
        self._refrescar_cortes()
        self.diagrama.update()
        self.alzado.update()

    def _refrescar_cortes(self) -> None:
        e = self.editor
        _vaciar(self.fila_cortes)
        for i, (nombre, s) in enumerate(e.cortes):
            b = _nombrado(QToolButton(), "segmento", marcable=True)
            b.setText(f"{nombre} · {describir_corte(e.viga, s)}")
            b.setChecked(i == e.corte)
            b.setToolTip(f"s = {_n(s)} m · clic derecho lo quita")
            b.clicked.connect(lambda _=False, i=i: self._elegir_corte(i))
            b.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            b.customContextMenuRequested.connect(lambda _p, i=i: self._quitar_corte(i))
            self.fila_cortes.addWidget(b)
        mas = _nombrado(QToolButton(), "segmento")
        mas.setText("+ corte")
        mas.setToolTip("Agregar una sección de control: elegí Corte y hacé clic en el alzado")
        mas.clicked.connect(lambda: self.elegir_herramienta("corte"))
        self.fila_cortes.addWidget(mas)
        self.fila_cortes.addStretch()
        self._llenar_datos_seccion()
        self.seccion.update()
        self.diagrama.update()
        self.alzado.update()

    def _elegir_corte(self, i: int) -> None:
        self.editor.corte = i
        self._refrescar_cortes()

    def _quitar_corte(self, i: int) -> None:
        e = self.editor
        if len(e.cortes) <= 1:
            return
        e.cortes.pop(i)
        e.corte = min(e.corte, len(e.cortes) - 1)
        self._refrescar_cortes()

    def _llenar_datos_seccion(self) -> None:
        g = self.datos_seccion
        _vaciar(g)
        e = self.editor
        if not e.cortes:
            return
        v, r = e.viga, e.resultado
        k = e.estacion(e.cortes[e.corte][1])
        mu_pos, mu_neg = float(v.Mz_max[k]), float(-v.Mz_min[k])
        rel_pos = (
            mu_pos / r.phi_mn_pos[k]
            if mu_pos > 0 and r.phi_mn_pos[k] > 0
            else (math.inf if mu_pos > 1e-9 else 0.0)
        )
        rel_neg = (
            mu_neg / r.phi_mn_neg[k]
            if mu_neg > 0 and r.phi_mn_neg[k] > 0
            else (math.inf if mu_neg > 1e-9 else 0.0)
        )
        if rel_neg >= rel_pos:
            mu, phi, rel = mu_neg, float(r.phi_mn_neg[k]), rel_neg
            d = float(r.d_sup[k])
        else:
            mu, phi, rel = mu_pos, float(r.phi_mn_pos[k]), rel_pos
            d = float(r.d_inf[k])
        filas = [
            (
                "As superior",
                f"{_n(r.as_sup[k] / 100, 2)} cm² · "
                f"ρ {_n(100 * r.as_sup[k] / (v.b * max(r.d_sup[k], 1)), 2)} %",
            ),
            (
                "As inferior",
                f"{_n(r.as_inf[k] / 100, 2)} cm² · "
                f"ρ {_n(100 * r.as_inf[k] / (v.b * max(r.d_inf[k], 1)), 2)} %",
            ),
            ("d", f"{_n(d / 10, 1)} cm" if d > 0 else "—"),
            ("Mu / φMn", f"{_n(mu, 1)} / {_n(phi, 1)} kN·m"),
        ]
        for fila, (a, b) in enumerate(filas):
            g.addWidget(_nombrado(QLabel(a), "tenue"), fila, 0)
            lbl = QLabel(b)
            lbl.setAlignment(Qt.AlignmentFlag.AlignRight)
            g.addWidget(lbl, fila, 1)
        cumple = rel <= 1.0 + 1e-9
        estado = QLabel(
            f"{_n(rel, 2) if math.isfinite(rel) else '∞'} · {'cumple' if cumple else 'no cumple'}"
        )
        estado.setAlignment(Qt.AlignmentFlag.AlignRight)
        estado.setStyleSheet(
            f"color: {estilo.actual.ok if cumple else estilo.actual.negativo}; font-weight: 600;"
        )
        g.addWidget(_nombrado(QLabel("Aprovechamiento"), "tenue"), len(filas), 0)
        g.addWidget(estado, len(filas), 1)

    def _llenar_tabla(self) -> None:
        e = self.editor
        self._llenando = True
        t = self.tabla
        barras, zonas = e.armado["barras"], e.armado["estribos"]
        t.clearContents()
        t.setRowCount(0)
        t.setRowCount(len(barras) + len(zonas))
        for fila, b in enumerate(barras):
            largo = b["hasta"] - b["desde"] + ar.extra_gancho(b)
            peso = b["cantidad"] * largo * ar.peso_lineal(b["diametro"])
            valores = (
                b["marca"],
                ar.NOMBRES_TIPO[b["tipo"]],
                str(b["capa"]),
                str(b["cantidad"]),
                f"Ø{b['diametro']:g}",
                _n(b["desde"]),
                _n(b["hasta"]),
                _n(largo),
                TEXTO_EXTREMOS[tuple(b["extremos"])],
                _n(peso, 1),
            )
            self._fila(fila, valores, color_tipo(b["tipo"]), editables=(0, 2, 3, 4, 5, 6))
            self._combo(fila, 1, list(ar.NOMBRES_TIPO.values()), ar.NOMBRES_TIPO[b["tipo"]])
            self._combo(
                fila, 8, list(TEXTO_EXTREMOS.values()), TEXTO_EXTREMOS[tuple(b["extremos"])]
            )
            self._combo(fila, 4, [f"Ø{d}" for d in DIAMETROS_COMERCIALES], f"Ø{b['diametro']:g}")
        for j, z in enumerate(zonas):
            fila = len(barras) + j
            n = ar.cantidad_estribos(z)
            c_u = ar.largo_estribo(e.viga, z)
            peso = n * c_u * ar.peso_lineal(z["diametro"])
            valores = (
                f"E{j + 1}",
                "Estribos",
                "—",
                str(n),
                f"Ø{z['diametro']:g}",
                _n(z["desde"]),
                _n(z["hasta"]),
                f"{_n(c_u)} c/u",
                f"c/{_n(z['s'] / 10, 1)} · {z['ramas']} ramas",
                _n(peso, 1),
            )
            self._fila(fila, valores, color_tipo("estribos"), editables=(5, 6, 8))
            self._combo(fila, 4, [f"Ø{d}" for d in DIAMETROS_ESTRIBO], f"Ø{z['diametro']:g}")
        if e.eleccion is not None:
            tipo, k = e.eleccion
            t.selectRow(k if tipo == "barra" else len(barras) + k)
        else:
            t.clearSelection()
        self._llenando = False

    def _fila(
        self, fila: int, valores: Sequence[str], color: QColor, editables: tuple[int, ...]
    ) -> None:
        for col, texto in enumerate(valores):
            it = QTableWidgetItem(texto)
            if col not in editables:
                it.setFlags(it.flags() & ~Qt.ItemFlag.ItemIsEditable)
            if col >= 2:
                it.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            if col == 0:
                it.setForeground(color)
                f = it.font()
                f.setBold(True)
                it.setFont(f)
            self.tabla.setItem(fila, col, it)

    def _combo(self, fila: int, col: int, opciones: list[str], actual: str) -> None:
        c = QComboBox()
        c.addItems(opciones)
        c.setCurrentText(actual)
        c.currentTextChanged.connect(lambda texto, f=fila, k=col: self._combo_cambiado(f, k, texto))
        self.tabla.setCellWidget(fila, col, c)

    def _combo_cambiado(self, fila: int, col: int, texto: str) -> None:
        if self._llenando:
            return
        e = self.editor
        nb = len(e.armado["barras"])

        def cambio(a: dict) -> None:
            if fila < nb:
                b = a["barras"][fila]
                if col == 1:
                    b["tipo"] = next(k for k, v in ar.NOMBRES_TIPO.items() if v == texto)
                elif col == 4:
                    b["diametro"] = int(texto.lstrip("Ø"))
                elif col == 8:
                    b["extremos"] = list(next(k for k, v in TEXTO_EXTREMOS.items() if v == texto))
            else:
                a["estribos"][fila - nb]["diametro"] = int(texto.lstrip("Ø"))

        self._editar(cambio)

    def _tabla_editada(self, it: QTableWidgetItem) -> None:
        if self._llenando:
            return
        e = self.editor
        fila, col, texto = it.row(), it.column(), it.text()
        nb = len(e.armado["barras"])

        def cambio(a: dict) -> None:
            if fila < nb:
                b = a["barras"][fila]
                if col == 0:
                    b["marca"] = texto.strip()
                elif col == 2:
                    b["capa"] = int(texto)
                elif col == 3:
                    b["cantidad"] = int(texto)
                elif col == 5:
                    b["desde"] = _leer(texto)
                elif col == 6:
                    b["hasta"] = _leer(texto)
            else:
                z = a["estribos"][fila - nb]
                if col == 5:
                    z["desde"] = _leer(texto)
                elif col == 6:
                    z["hasta"] = _leer(texto)
                elif col == 8:
                    sep = re.search(r"c/\s*([\d.,]+)", texto)
                    ramas = re.search(r"(\d+)\s*r", texto)
                    if sep:
                        z["s"] = _leer(sep.group(1)) * 10.0
                    if ramas:
                        z["ramas"] = int(ramas.group(1))

        self._editar(cambio)

    def _editar(self, cambio: Callable[[dict], None]) -> None:
        try:
            self.editor.editar(cambio)
            self._aviso("")
        except (ValueError, FormatoError) as err:
            texto = str(err)
            self._aviso(f"No se pudo cambiar: {texto}.")
        self.refrescar()

    def _tabla_elegida(self) -> None:
        if self._llenando:
            return
        filas = self.tabla.selectionModel().selectedRows()
        e = self.editor
        if not filas:
            e.eleccion = None
        else:
            f = filas[0].row()
            nb = len(e.armado["barras"])
            e.eleccion = ("barra", f) if f < nb else ("estribo", f - nb)
        self.alzado.update()

    def _elegido_en_alzado(self) -> None:
        self._llenando = True
        e = self.editor
        if e.eleccion is None:
            self.tabla.clearSelection()
        else:
            tipo, k = e.eleccion
            self.tabla.selectRow(k if tipo == "barra" else len(e.armado["barras"]) + k)
        self._llenando = False

    def _llenar_verificaciones(self) -> None:
        r = self.editor.resultado
        t = self.verif
        t.setRowCount(len(r.verificaciones))
        for fila, v in enumerate(r.verificaciones):
            rel = v.relacion
            dec = 4 if v.unidad in ("", "mm²/mm") else 1
            detalle = f"{_n(v.solicitacion, dec)} ≤ {_n(v.resistencia, dec)} {v.unidad}"
            celdas = (
                v.nombre,
                detalle,
                _n(rel, 2) if math.isfinite(rel) else "∞",
                "✓" if v.cumple else "✕",
            )
            for col, texto in enumerate(celdas):
                it = QTableWidgetItem(texto)
                it.setToolTip(
                    f"{v.articulo} · en s = {_n(r.abscisas[fila])} m · "
                    "doble clic lleva el corte ahí"
                )
                if col >= 2:
                    it.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                if col == 3:
                    it.setForeground(
                        QColor(estilo.actual.ok if v.cumple else estilo.actual.negativo)
                    )
                if col == 1:
                    it.setForeground(QColor(estilo.actual.texto_3))
                t.setItem(fila, col, it)

    def _ir_a_verificacion(self, fila: int, _col: int) -> None:
        """Lleva el corte elegido a donde manda la verificación de la ``fila``."""
        e = self.editor
        s = self.editor.resultado.abscisas[fila]
        nombre = "X–X"
        e.cortes = [c for c in e.cortes if c[0] != nombre] + [(nombre, s)]
        e.corte = len(e.cortes) - 1
        self._refrescar_cortes()


def _vaciar(capa: QLayout) -> None:
    """Saca y borra los controles de un layout (sin dejarlos sueltos hasta que se
    borren)."""
    while capa.count():
        item = capa.takeAt(0)
        w = item.widget() if item is not None else None
        if w is not None:
            w.hide()
            w.setParent(None)
            w.deleteLater()


def abrir_armado(sesion: Sesion, id: int, parent: QWidget | None = None) -> DialogoArmado | None:
    """Abre la ventana con la viga ``id``. Devuelve ``None`` (y no abre nada) si la viga
    no se puede armar; el motivo lo avisa quien llama."""
    dlg = DialogoArmado(sesion, id, parent)
    dlg.open()
    return dlg


# --- Elegir la viga desde la ventana principal ------------------------------------------------


class _Resaltado(QWidget):
    """Capa transparente sobre la planta que resalta la viga bajo el cursor mientras
    se espera la elección."""

    def __init__(self, planta: PlantaEdificio) -> None:
        super().__init__(planta)
        self.planta = planta
        self.viga: int | None = None
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setGeometry(planta.rect())

    def paintEvent(self, _evento: QPaintEvent) -> None:
        if self.viga is None:
            return
        t = self.planta.transformacion()
        if t is None:
            return
        try:
            v = self.planta.estado.modelo().elemento("vigas", self.viga)
        except KeyError:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        color = QColor(estilo.actual.acento)
        color.setAlpha(140)
        p.setPen(QPen(color, 7, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(t.a_pantalla(*v["p1"]), t.a_pantalla(*v["p2"]))
        p.end()


class ElegirArmado(QObject):
    """Botón *Editar armado* de la etapa Dimensionamiento (Idea 12): abre la ventana
    con la viga elegida o espera que se elija una en la planta o en 3D."""

    TEXTO_ESPERA = "Elegí la viga a editar · Esc cancela"

    def __init__(self, ventana: Ventana) -> None:
        super().__init__(ventana)
        self.ventana = ventana
        self.esperando = False
        self._resaltado: _Resaltado | None = None
        self._esc = QShortcut(QKeySequence(Qt.Key.Key_Escape), ventana)
        self._esc.setEnabled(False)
        self._esc.activated.connect(self.cancelar)
        ventana.edificio.cambiado.connect(self._eleccion_cambiada)
        self.dialogo: DialogoArmado | None = None

    def iniciar(self) -> None:
        """Con una viga elegida abre la ventana; si no, espera la elección."""
        el = self.ventana.edificio.eleccion
        if el is not None and el[0] == "vigas":
            self.abrir(el[1])
            return
        self.esperando = True
        self._esc.setEnabled(True)
        self.ventana.statusBar().showMessage(self.TEXTO_ESPERA)
        planta = self.ventana.planta
        planta.setCursor(Qt.CursorShape.CrossCursor)
        self._resaltado = _Resaltado(planta)
        self._resaltado.show()
        planta.setMouseTracking(True)
        planta.installEventFilter(self)
        v3 = getattr(self.ventana, "vista3d", None)
        lienzo = getattr(v3, "lienzo", None)
        if lienzo is not None:
            lienzo.setCursor(Qt.CursorShape.CrossCursor)

    def cancelar(self) -> None:
        if not self.esperando:
            return
        self.esperando = False
        self._esc.setEnabled(False)
        self.ventana.statusBar().clearMessage()
        planta = self.ventana.planta
        planta.unsetCursor()
        planta.removeEventFilter(self)
        if self._resaltado is not None:
            self._resaltado.deleteLater()
            self._resaltado = None
        v3 = getattr(self.ventana, "vista3d", None)
        lienzo = getattr(v3, "lienzo", None)
        if lienzo is not None:
            lienzo.unsetCursor()

    def eventFilter(self, obj: QObject, evento: QEvent) -> bool:
        if self.esperando and obj is self.ventana.planta and self._resaltado is not None:
            if isinstance(evento, QMouseEvent) and evento.type() == QEvent.Type.MouseMove:
                el = self.ventana.planta.elemento_en(evento.position())
                viga = el[1] if el is not None and el[0] == "vigas" else None
                if viga != self._resaltado.viga:
                    self._resaltado.viga = viga
                    self._resaltado.update()
            elif evento.type() == QEvent.Type.Resize:
                self._resaltado.setGeometry(self.ventana.planta.rect())
        return False

    def _eleccion_cambiada(self) -> None:
        if not self.esperando:
            return
        el = self.ventana.edificio.eleccion
        if el is not None and el[0] == "vigas":
            self.cancelar()
            self.abrir(el[1])

    def abrir(self, id: int) -> DialogoArmado | None:
        """Abre la ventana con la viga ``id``; si no se puede armar, avisa en la barra
        de estado (como un dato que no se puede usar, tabla §3.1)."""
        from . import avisos

        try:
            self.dialogo = abrir_armado(self.ventana.sesion, id, self.ventana)
        except ValueError as e:
            texto = str(e)
            avisos.aviso(
                self.ventana, "No se puede editar el armado", texto[:1].upper() + texto[1:] + "."
            )
            return None
        return self.dialogo
