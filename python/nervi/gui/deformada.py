# SPDX-License-Identifier: GPL-3.0-or-later
"""Ventana de deformada del edificio (Idea 13, diseño aprobado el 03/12/2026).

Ventana propia, separada del visor principal, para estudiar la deformada después del
cálculo, según la maqueta de la carpeta del proyecto ``gui/deformada/``:

- **Panel izquierdo:** el caso (casos de carga, combinaciones y modos con su
  período), la variable (``|U|``, ``Ux``, ``Uy``, ``Uz``, giro ``θz`` o deriva), la
  emulación (*Emular* o *Pausa*, ir al extremo, fase de 0 a 100 %, escala de la
  deformación, estructura sin deformar a trazos y marca del máximo) y la escala de
  color con sus valores y su unidad.
- **Vistas sincronizadas:** 3D (se orbita arrastrando), planta del nivel elegido y
  elevaciones de dos ejes, todas con el mismo caso, variable, fase y gradiente.
- **Gradiente por tramo de barra:** cada barra se muestrea en tramos iguales y cada
  tramo toma el color de su valor, con la escala multicolor habitual de los programas
  de estructuras (``estilo.ESCALA_DEFORMADA``, convención técnica P10).
- **Pie:** caso, máximo de la variable y deriva máxima con su piso (en los modos,
  «Forma modal normalizada») y *Exportar imagen*.

Todo lo que recorre barras y nudos (la elástica exacta en cada punto, los giros, las
variables, sus extremos y la deriva de cada columna) sale del motor en Rust
(:mod:`nervi.deformada`); acá solo se proyecta y se dibuja.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, TypeVar

import numpy as np
from PySide6.QtCore import QLineF, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QBrush,
    QCloseEvent,
    QColor,
    QFont,
    QIcon,
    QImage,
    QLinearGradient,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QPen,
    QPolygonF,
)
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QSlider,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from .. import MecanismoError, rotulos
from ..deformada import CON_SIGNO, Deformada3D
from ..fisico import ModeloFisico
from . import estilo, iconos
from .escena3d import ejes_portico

if TYPE_CHECKING:
    from .sesion import Sesion

_W = TypeVar("_W", bound=QWidget)

#: Íconos del catálogo que usa la ventana.
ICONOS = ("ventana_deformada", "reproducir", "pausa", "al_extremo", "exportar")
#: Variables en el orden de los botones: clave del motor y rótulo.
VARIABLES = (
    ("U", "|U|"),
    ("Ux", "Ux"),
    ("Uy", "Uy"),
    ("Uz", "Uz"),
    ("Rz", "Giro θz"),
    ("D", "Deriva"),
)
#: Tramos en que se muestrea cada barra (la maqueta usa 12).
TRAMOS = 12
#: Desplazamiento más grande dibujado, como fracción del tamaño del modelo, con que
#: se elige la escala automática (la misma que la deformada del visor principal).
ALTURA = 0.08
#: Escalas que ofrece el deslizador (redondas, como en los planos).
ESCALAS = (1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000, 10000, 20000, 50000)
#: Cuadros por segundo y duración de un ciclo de la emulación.
CUADROS_MS = 33
CICLO_S = 2.0
#: Niveles de color con que se agrupan los tramos para dibujarlos de una vez.
NIVELES_COLOR = 64


def colores_escala(t: np.ndarray) -> np.ndarray:
    """(n, 3) color RGB (0 a 255) de cada ``t`` en ``[0, 1]`` sobre
    ``estilo.ESCALA_DEFORMADA``, interpolando entre paradas equidistantes."""
    paradas = np.array(
        [[int(c[k : k + 2], 16) for k in (1, 3, 5)] for c in estilo.ESCALA_DEFORMADA],
        dtype=float,
    )
    pos = np.linspace(0.0, 1.0, len(paradas))
    t = np.clip(np.nan_to_num(np.asarray(t, dtype=float), nan=0.0), 0.0, 1.0)
    return np.column_stack([np.interp(t, pos, paradas[:, k]) for k in range(3)])


def escala_redonda(valor: float) -> int:
    """La escala de :data:`ESCALAS` más cercana (en proporción) a ``valor``."""
    if not math.isfinite(valor) or valor <= 0:
        return ESCALAS[0]
    return min(ESCALAS, key=lambda e: abs(math.log(e / valor)))


@dataclass(frozen=True)
class Opcion:
    """Una fila de la lista de casos: ``grupo`` (``"casos"``, ``"combinaciones"`` o
    ``"modos"``), nombre interno, rótulo y detalle (el período de un modo)."""

    grupo: str
    nombre: str
    rotulo: str
    detalle: str = ""
    modo: int = -1


@dataclass(frozen=True)
class Unidad:
    """Factor y sufijo con que se muestra una variable."""

    factor: float
    sufijo: str


class DatosDeformada:
    """Lo que la ventana necesita del proyecto, sin Qt: el modelo de cálculo, los
    resultados, los modos y la geometría para cada vista. Pide cada deformada al
    motor una sola vez."""

    GRUPOS = (("casos", "Casos de carga"), ("combinaciones", "Combinaciones"), ("modos", "Modos"))

    def __init__(self, sesion: Sesion) -> None:
        self.sesion = sesion
        self.mc = sesion.modelo_calculo()
        self.mf = ModeloFisico.desde_json(sesion.fisico or {})
        self.res = sesion.resultados_edificio
        self.modal = sesion.modal_edificio
        self.hora = sesion.hora_calculo_edificio
        self._cache: dict[str, Deformada3D] = {}
        arr = self.mc.modelo.arreglos()
        self.coords: np.ndarray = np.asarray(arr["coords"], dtype=float)
        self.conectividad: np.ndarray = np.asarray(arr["conectividad"], dtype=np.int64)
        self.apoyos: list[int] = list(self.mc.apoyos)
        largo = float(np.ptp(self.coords, axis=0).max()) if len(self.coords) else 1.0
        self.tamano = largo if largo > 0 else 1.0
        z = self.coords[self.conectividad]
        self._dz = np.abs(z[:, 1, 2] - z[:, 0, 2])
        self._horizontal = np.hypot(*(z[:, 1, :2] - z[:, 0, :2]).T)
        self.pisos = [
            (int(p["id"]), str(p["nombre"]), float(p["nivel"])) for p in self.mf.lista("pisos")
        ]
        self.ejes = {
            nombre: (normal, next(e for e in self.mf.lista("ejes") if str(e["nombre"]) == nombre))
            for nombre, normal in ejes_portico(self.mf).items()
        }
        metros = self.mc.longitud == "m"
        self.unidad_u = Unidad(1000.0, "mm") if metros else Unidad(1.0, self.mc.longitud)

    # -- casos -----------------------------------------------------------------------
    def opciones(self) -> list[Opcion]:
        salida: list[Opcion] = []
        if self.res is not None:
            for c in self.res.casos:
                nombre = rotulos.NOMBRES_CASO.get(c, "")
                salida.append(Opcion("casos", c, f"{c} · {nombre}" if nombre else c))
            propios = self.sesion.edificio.get("combinaciones") or ()
            rot = rotulos.combinaciones(
                {c: self.res.factores(c) for c in self.res.combinaciones}, propios
            )
            for c in self.res.combinaciones:
                salida.append(Opcion("combinaciones", c, rot[c].nombre, rot[c].corto))
        if self.modal is not None:
            for k, t in enumerate(self.modal.periodos):
                detalle = f"T {rotulos.coma(float(t), 2)} s"
                salida.append(Opcion("modos", f"Modo {k + 1}", f"Modo {k + 1}", detalle, k))
        return salida

    def deformada(self, opcion: Opcion) -> Deformada3D:
        if opcion.nombre not in self._cache:
            if opcion.grupo == "modos":
                if self.modal is None:
                    raise ValueError("no hay análisis modal")
                d = self.modal.deformada(opcion.modo, n_tramos=TRAMOS)
            else:
                if self.res is None:
                    raise ValueError("no hay resultados")
                d = self.res.deformada(opcion.nombre, n_tramos=TRAMOS)
            self._cache[opcion.nombre] = d
        return self._cache[opcion.nombre]

    def desplazamientos_nudos(self, opcion: Opcion) -> np.ndarray:
        """(n_nudos, 3) desplazamientos de los nudos (sin los maestros de los
        diafragmas) del caso, la combinación o el modo."""
        n = len(self.coords)
        if opcion.grupo == "modos" and self.modal is not None:
            return np.asarray(self.modal.modos[opcion.modo][:n, :3])
        if self.res is None:
            return np.zeros((n, 3))
        return np.asarray(self.res[opcion.nombre].desplazamientos[:n, :3])

    def escala_automatica(self, d: Deformada3D) -> int:
        """Escala redonda con que el mayor desplazamiento se ve como :data:`ALTURA` del
        tamaño del modelo."""
        e = d.extremo("U")
        if e is None or e[1] <= 0:
            return ESCALAS[0]
        return escala_redonda(ALTURA * self.tamano / e[1])

    # -- unidades --------------------------------------------------------------------
    def unidad(self, variable: str) -> Unidad:
        if variable == "Rz":
            return Unidad(1000.0, "mrad")
        if variable == "D":
            return Unidad(1000.0, "‰")
        return self.unidad_u

    def texto_valor(self, variable: str, valor: float) -> str:
        u = self.unidad(variable)
        v = valor * u.factor
        decimales = 1 if abs(v) >= 10 else (2 if abs(v) >= 1 else 3)
        return f"{rotulos.coma(v, decimales)} {u.sufijo}"

    # -- vistas ----------------------------------------------------------------------
    def barras_planta(self, nivel: float) -> np.ndarray:
        """Barras horizontales del nivel ``nivel`` (vigas y muros del piso)."""
        z = self.coords[self.conectividad][:, :, 2]
        tol = 1e-6 * self.tamano
        return np.flatnonzero((np.abs(z - nivel) <= tol).all(axis=1) & (self._dz <= tol))

    def barras_eje(self, nombre: str) -> np.ndarray:
        """Barras con los dos extremos en el plano vertical del eje ``nombre``."""
        normal, eje = self.ejes[nombre]
        origen = np.array([*eje["p1"], 0.0], dtype=float)
        d = (self.coords[self.conectividad] - origen) @ normal
        return np.flatnonzero((np.abs(d) <= 1e-6 * self.tamano).all(axis=1))

    def piso_de_barra(self, barra: int) -> str:
        """Nombre del piso donde termina (arriba) la barra ``barra``."""
        z = float(self.coords[self.conectividad[barra]][:, 2].max())
        tol = 1e-6 * self.tamano
        for _id, nombre, nivel in self.pisos:
            if abs(nivel - z) <= tol:
                return nombre
        return rotulos.nivel(z)

    def ejes_por_direccion(self) -> tuple[list[str], list[str]]:
        """Ejes paralelos a Y (normal en X, elevación XZ) y paralelos a X."""
        en_x: list[str] = []
        en_y: list[str] = []
        for nombre, (normal, _e) in self.ejes.items():
            (en_x if abs(normal[0]) >= abs(normal[1]) else en_y).append(nombre)
        return en_x, en_y


class Estado:
    """Lo que comparten las vistas: deformada, variable, fase y opciones de dibujo."""

    def __init__(self) -> None:
        self.deformada: Deformada3D | None = None
        #: (n_nudos, 3) desplazamientos de los nudos del mismo caso (para los nudos y
        #: los brazos rígidos).
        self.nudos: np.ndarray | None = None
        self.variable = "U"
        self.fase = 1.0
        self.escala = 1.0
        self.sin_deformar = True
        self.maximo = True
        self.modo = False  # un modo oscila de -1 a +1

    def t_color(self) -> np.ndarray:
        """(P,) posición de cada punto en la escala de color, ``[0, 1]``. La escala
        es la del caso entero; durante la emulación los colores siguen la amplitud."""
        d = self.deformada
        if d is None:
            return np.zeros(0)
        v = d.valor(self.variable) * self.fase
        e = d.extremo(self.variable)
        maximo = abs(e[1]) if e is not None else 0.0
        if maximo <= 0:
            return np.where(np.isnan(v), np.nan, 0.0 if self.variable not in CON_SIGNO else 0.5)
        if self.variable in CON_SIGNO:
            return 0.5 + 0.5 * v / maximo
        return np.abs(v) / maximo


class VistaDeformada(QWidget):
    """Una vista de la deformada: ``"3d"`` (axonométrica que se orbita arrastrando),
    ``"planta"`` (un nivel visto desde arriba) o ``"elevacion"`` (el plano de un eje)."""

    def __init__(self, tipo: str, datos: DatosDeformada, estado: Estado) -> None:
        super().__init__()
        self.tipo = tipo
        self.datos = datos
        self.estado = estado
        self.acimut = math.radians(-35.0)
        self.elevacion = math.radians(25.0)
        self.nivel = 0.0
        self.eje = ""
        self.rotulo = ""
        self._arrastre: QPointF | None = None
        #: La otra elevación: las dos se dibujan con la misma escala.
        self.companera: VistaDeformada | None = None
        self.setMinimumSize(200, 160)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)

    # -- geometría -------------------------------------------------------------------
    def barras(self) -> np.ndarray:
        if self.tipo == "planta":
            return self.datos.barras_planta(self.nivel)
        if self.tipo == "elevacion" and self.eje in self.datos.ejes:
            return self.datos.barras_eje(self.eje)
        return np.arange(len(self.datos.conectividad))

    def proyectar(self, p: np.ndarray) -> np.ndarray:
        """(n, 2) coordenadas de dibujo (x a la derecha, y hacia arriba) de ``p``."""
        if self.tipo == "planta":
            return p[:, :2].copy()
        if self.tipo == "elevacion" and self.eje in self.datos.ejes:
            normal = self.datos.ejes[self.eje][0]
            d = np.array([-normal[1], normal[0], 0.0])
            if d[0] < -1e-12 or (abs(d[0]) <= 1e-12 and d[1] < 0):
                d = -d  # siempre de izquierda a derecha según X o Y crecientes
            return np.column_stack([p @ d, p[:, 2]])
        ca, sa = math.cos(self.acimut), math.sin(self.acimut)
        ce, se = math.cos(self.elevacion), math.sin(self.elevacion)
        derecha = np.array([ca, sa, 0.0])
        arriba = np.array([-se * sa, se * ca, ce])
        return np.column_stack([p @ derecha, p @ arriba])

    # -- mouse: orbitar el 3D --------------------------------------------------------
    def mousePressEvent(self, e: QMouseEvent) -> None:
        if self.tipo == "3d":
            self._arrastre = e.position()

    def mouseMoveEvent(self, e: QMouseEvent) -> None:
        if self._arrastre is None:
            return
        d = e.position() - self._arrastre
        self._arrastre = e.position()
        self.acimut -= math.radians(d.x() * 0.4)
        self.elevacion = min(max(self.elevacion + math.radians(d.y() * 0.4), 0.0), math.pi / 2)
        self.update()

    def mouseReleaseEvent(self, e: QMouseEvent) -> None:
        self._arrastre = None

    def indices(self, barras: np.ndarray) -> np.ndarray:
        """Índices de los puntos de la deformada de ``barras``."""
        d = self.estado.deformada
        n = d.n_tramos + 1 if d is not None else 0
        return (barras[:, None] * n + np.arange(n)[None, :]).ravel()

    @staticmethod
    def _util(caja: QRectF) -> QRectF:
        return caja.adjusted(28, 34, -28, -24)

    def encuadre(
        self, caja: QRectF, b2: np.ndarray | None = None, m2: np.ndarray | None = None
    ) -> tuple[np.ndarray, np.ndarray, float]:
        """Mínimo, máximo y factor de escala con que la vista entra en ``caja``."""
        d = self.estado.deformada
        if b2 is None or m2 is None:
            barras = self.barras()
            if d is None or not len(barras):
                return np.zeros(2), np.ones(2), math.inf
            idx = self.indices(barras)
            base = d.posicion[idx]
            movido = base + (self.estado.escala * self.estado.fase) * d.desplazamiento[idx]
            b2, m2 = self.proyectar(base), self.proyectar(movido)
        todo = np.vstack([b2, m2])
        lo, hi = todo.min(axis=0), todo.max(axis=0)
        ancho = max(float(hi[0] - lo[0]), 1e-9)
        alto = max(float(hi[1] - lo[1]), 1e-9)
        util = self._util(caja)
        return lo, hi, min(util.width() / ancho, util.height() / alto)

    # -- dibujo ----------------------------------------------------------------------
    def paintEvent(self, evento: QPaintEvent) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.dibujar(p, QRectF(self.rect()))
        p.end()

    def dibujar(self, p: QPainter, caja: QRectF) -> None:
        t = estilo.actual
        p.fillRect(caja, QColor(t.panel))
        p.setPen(QColor(t.texto_2))
        fuente = QFont(self.font())
        fuente.setWeight(QFont.Weight.DemiBold)
        p.setFont(fuente)
        p.drawText(caja.adjusted(10, 6, -10, -6), Qt.AlignmentFlag.AlignLeft, self.rotulo)
        d = self.estado.deformada
        barras = self.barras()
        if d is None or not len(barras):
            return
        n = d.n_tramos + 1
        idx = self.indices(barras)
        base = d.posicion[idx]
        movido = base + (self.estado.escala * self.estado.fase) * d.desplazamiento[idx]
        b2, m2 = self.proyectar(base), self.proyectar(movido)
        lo, hi, f = self.encuadre(caja, b2, m2)
        if self.companera is not None:
            # Elevaciones lado a lado con la misma escala.
            f = min(f, self.companera.encuadre(QRectF(self.companera.rect()))[2])
        util = self._util(caja)
        cx = util.center().x() - f * 0.5 * float(lo[0] + hi[0])
        cy = util.center().y() + f * 0.5 * float(lo[1] + hi[1])

        def pantalla(q: np.ndarray) -> np.ndarray:
            return np.column_stack([cx + f * q[:, 0], cy - f * q[:, 1]])

        sb, sm = pantalla(b2).reshape(-1, n, 2), pantalla(m2).reshape(-1, n, 2)
        if self.estado.sin_deformar:
            pluma = QPen(QColor(t.texto_3), 1.0, Qt.PenStyle.DashLine)
            p.setPen(pluma)
            for linea in sb:
                p.drawLine(QPointF(*linea[0]), QPointF(*linea[-1]))
        # Tramos agrupados por color: una llamada de dibujo por nivel de color.
        tc = self.estado.t_color()[idx].reshape(-1, n)
        medio = 0.5 * (tc[:, :-1] + tc[:, 1:])
        sin_valor = np.isnan(medio)
        nivel = np.clip(
            np.round(np.nan_to_num(medio) * (NIVELES_COLOR - 1)), 0, NIVELES_COLOR - 1
        ).astype(np.int64)
        nivel[sin_valor] = -1
        rgb = colores_escala(np.arange(NIVELES_COLOR) / (NIVELES_COLOR - 1))
        a, b = sm[:, :-1].reshape(-1, 2), sm[:, 1:].reshape(-1, 2)
        nivel = nivel.ravel()
        for k in np.unique(nivel):
            color = QColor(t.texto_3) if k < 0 else QColor(*(int(c) for c in rgb[k]))
            p.setPen(QPen(color, 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            sel = np.flatnonzero(nivel == k)
            p.drawLines([QLineF(*a[s], *b[s]) for s in sel])
        # Brazos rígidos (del nudo a la cara) y nudos como cuadraditos, sobre la
        # deformada.
        u = self.estado.nudos
        if u is not None:
            con = self.datos.conectividad[barras]
            mov = self.datos.coords + (self.estado.escala * self.estado.fase) * u
            nudos_v = pantalla(self.proyectar(mov))
            p.setPen(QPen(QColor(t.estructura), 1.6))
            for extremo, columna in ((sm[:, 0], 0), (sm[:, -1], 1)):
                q = nudos_v[con[:, columna]]
                lejos = np.flatnonzero(np.hypot(*(q - extremo).T) > 0.5)
                p.drawLines([QLineF(*q[k], *extremo[k]) for k in lejos])
            p.setPen(QPen(QColor(t.estructura), 1.0))
            p.setBrush(QBrush(QColor(t.panel)))
            for x, y in nudos_v[np.unique(con)]:
                p.drawRect(QRectF(x - 2.5, y - 2.5, 5, 5))
        if self.tipo != "planta":
            self._apoyos(p, barras, pantalla)
        if self.estado.maximo:
            self._maximo(p, d, idx, pantalla(m2))

    def _apoyos(
        self, p: QPainter, barras: np.ndarray, pantalla: Callable[[np.ndarray], np.ndarray]
    ) -> None:
        """Triángulo bajo cada nudo apoyado de la vista (símbolo de apoyo, P10)."""
        nudos = set(self.datos.conectividad[barras].ravel().tolist()) & set(self.datos.apoyos)
        if not nudos:
            return
        lista = sorted(nudos)
        q = pantalla(self.proyectar(self.datos.coords[lista]))
        p.setPen(QPen(QColor(estilo.actual.estructura), 1.1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        for x, y in q:
            p.drawPolygon(QPolygonF([QPointF(x, y), QPointF(x - 6, y + 9), QPointF(x + 6, y + 9)]))

    def _maximo(self, p: QPainter, d: Deformada3D, idx: np.ndarray, puntos: np.ndarray) -> None:
        """Círculo y etiqueta del máximo, si su punto está en esta vista."""
        e = d.extremo(self.estado.variable)
        if e is None:
            return
        donde = np.flatnonzero(idx == e[0])
        if not len(donde):
            return
        x, y = puntos[donde[0]]
        t = estilo.actual
        p.setPen(QPen(QColor(t.negativo), 1.6))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(QPointF(x, y), 6, 6)
        var = self.estado.variable
        valor = e[1] * self.estado.fase
        texto = "máx " + self.datos.texto_valor(var, valor if var in CON_SIGNO else abs(valor))
        metrica = p.fontMetrics()
        w, h = metrica.horizontalAdvance(texto) + 12, metrica.height() + 4
        caja = QRectF(x + 10, y - 14 - h, w, h)
        if caja.right() > self.width() - 4:
            caja.moveRight(x - 10)
        if caja.top() < 4:
            caja.moveTop(y + 10)
        p.drawLine(QPointF(x, y), caja.center())
        p.setBrush(QBrush(QColor(t.panel)))
        p.drawRect(caja)
        p.drawText(caja, Qt.AlignmentFlag.AlignCenter, texto)


class EscalaColor(QWidget):
    """Barra de la escala de color con su mínimo, su valor medio, su máximo y la unidad."""

    def __init__(self) -> None:
        super().__init__()
        self.valores = ("0", "", "")
        self.titulo = ""
        self.setMinimumHeight(58)

    def poner(self, valores: tuple[str, str, str], titulo: str) -> None:
        self.valores, self.titulo = valores, titulo
        self.update()

    def paintEvent(self, evento: QPaintEvent) -> None:
        t = estilo.actual
        p = QPainter(self)
        barra = QRectF(0, 2, self.width(), 10)
        g = QLinearGradient(barra.topLeft(), barra.topRight())
        n = len(estilo.ESCALA_DEFORMADA)
        for k, c in enumerate(estilo.ESCALA_DEFORMADA):
            g.setColorAt(k / (n - 1), QColor(c))
        p.fillRect(barra, QBrush(g))
        p.setPen(QColor(t.texto_2))
        fila = QRectF(0, 16, self.width(), 18)
        p.drawText(fila, Qt.AlignmentFlag.AlignLeft, self.valores[0])
        p.drawText(fila, Qt.AlignmentFlag.AlignHCenter, self.valores[1])
        p.drawText(fila, Qt.AlignmentFlag.AlignRight, self.valores[2])
        p.setPen(QColor(t.texto_3))
        p.drawText(QRectF(0, 34, self.width(), 18), Qt.AlignmentFlag.AlignHCenter, self.titulo)
        p.end()


def _nombre(w: _W, nombre: str) -> _W:
    w.setObjectName(nombre)
    return w


class VentanaDeformada(QDialog):
    """La ventana de deformada (no modal: se mira junto con la ventana principal)."""

    cerrada = Signal()

    def __init__(
        self, sesion: Sesion, parent: QWidget | None = None, motivo_sin_modos: str = ""
    ) -> None:
        super().__init__(parent)
        self.motivo_sin_modos = motivo_sin_modos
        self.setWindowFlag(Qt.WindowType.Window)
        self.setWindowTitle("Deformada")
        self.setMinimumSize(980, 620)
        self.sesion = sesion
        self.datos = DatosDeformada(sesion)
        self.estado = Estado()
        self._opciones: list[Opcion] = []
        self._t = 0.0
        self.timer = QTimer(self)
        self.timer.setInterval(CUADROS_MS)
        self.timer.timeout.connect(self._cuadro)

        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(0, 0, 0, 0)
        raiz.setSpacing(0)
        raiz.addWidget(self._cabecera())
        cuerpo = QSplitter(Qt.Orientation.Horizontal)
        cuerpo.addWidget(self._panel())
        cuerpo.addWidget(self._vistas())
        cuerpo.setStretchFactor(1, 1)
        cuerpo.setSizes([300, 1100])
        raiz.addWidget(cuerpo, 1)
        raiz.addWidget(self._pie())
        self._llenar_casos()

    # -- armado ----------------------------------------------------------------------
    def _icono(self, clave: str, lado: int = 18) -> QIcon:
        return iconos.qicon(clave, estilo.actual, lado, self.devicePixelRatioF())

    def _icono_primario(self, clave: str) -> QIcon:
        """Ícono sobre el botón principal, en el color de su texto."""
        t = estilo.actual
        return QIcon(iconos.pixmap(clave, t.sobre_primario, 16, self.devicePixelRatioF()))

    def _cabecera(self) -> QWidget:
        cab = _nombre(QWidget(), "barra")
        cab.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        c = QHBoxLayout(cab)
        c.setContentsMargins(16, 10, 16, 10)
        icono = QLabel()
        icono.setPixmap(
            iconos.pixmap("ventana_deformada", estilo.actual.acento, 20, self.devicePixelRatioF())
        )
        c.addWidget(icono)
        c.addWidget(_nombre(QLabel("Deformada"), "titulo"))
        c.addSpacing(6)
        c.addWidget(_nombre(QLabel(self.sesion.titulo), "etiqueta"))
        hora = self.datos.hora
        texto = f"Resultados del cálculo de las {hora:%H:%M}" if hora is not None else "Resultados"
        self.lbl_hora = _nombre(QLabel(texto), "etiqueta")
        c.addWidget(self.lbl_hora)
        c.addStretch()
        return cab

    def _seccion(self, capa: QVBoxLayout, titulo: str) -> None:
        capa.addSpacing(6)
        capa.addWidget(_nombre(QLabel(titulo.upper()), "seccion"))

    def _panel(self) -> QWidget:
        panel = QWidget()
        capa = QVBoxLayout(panel)
        capa.setContentsMargins(16, 10, 12, 12)
        capa.setSpacing(6)
        self._seccion(capa, "Caso")
        self.lista = QListWidget()
        self.lista.setMinimumHeight(180)
        self.lista.currentRowChanged.connect(self._elegir_fila)
        capa.addWidget(self.lista, 1)

        self._seccion(capa, "Variable")
        grilla_w = _nombre(QWidget(), "grupo")
        grilla = QGridLayout(grilla_w)
        grilla.setContentsMargins(2, 2, 2, 2)
        grilla.setSpacing(2)
        self.grupo_variable = QButtonGroup(self)
        self.botones_variable: dict[str, QPushButton] = {}
        for k, (clave, rotulo) in enumerate(VARIABLES):
            b = _nombre(QPushButton(rotulo), "segmento")
            b.setCheckable(True)
            b.setChecked(clave == "U")
            b.clicked.connect(lambda _=False, c=clave: self.elegir_variable(c))
            self.grupo_variable.addButton(b)
            self.botones_variable[clave] = b
            grilla.addWidget(b, k // 3, k % 3)
        capa.addWidget(grilla_w)

        self._seccion(capa, "Emulación")
        fila = QHBoxLayout()
        self.b_emular = _nombre(QPushButton("Emular"), "primario")
        self.b_emular.setIcon(self._icono_primario("reproducir"))
        self.b_emular.setToolTip("Animar la deformada")
        self.b_emular.clicked.connect(self.alternar_emulacion)
        fila.addWidget(self.b_emular)
        self.b_extremo = _nombre(QPushButton(), "segmento")
        self.b_extremo.setIcon(self._icono("al_extremo"))
        self.b_extremo.setToolTip("Ir al extremo (fase 100 %)")
        self.b_extremo.setAccessibleName("Ir al extremo")
        self.b_extremo.clicked.connect(self.al_extremo)
        fila.addWidget(self.b_extremo)
        self.fase = QSlider(Qt.Orientation.Horizontal)
        self.fase.setRange(0, 100)
        self.fase.setValue(100)
        self.fase.setAccessibleName("Fase")
        self.fase.valueChanged.connect(self._fase_manual)
        fila.addWidget(self.fase, 1)
        self.lbl_fase = QLabel("100 %")
        self.lbl_fase.setMinimumWidth(42)
        fila.addWidget(self.lbl_fase)
        capa.addLayout(fila)
        fila = QHBoxLayout()
        fila.addWidget(QLabel("Escala"))
        self.escala = QSlider(Qt.Orientation.Horizontal)
        self.escala.setRange(0, len(ESCALAS) - 1)
        self.escala.setAccessibleName("Escala de la deformación")
        self.escala.valueChanged.connect(self._escala)
        fila.addWidget(self.escala, 1)
        self.lbl_escala = QLabel("× 1")
        self.lbl_escala.setMinimumWidth(56)
        self.lbl_escala.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        fila.addWidget(self.lbl_escala)
        capa.addLayout(fila)
        self.c_sin_deformar = QCheckBox("Estructura sin deformar")
        self.c_sin_deformar.setChecked(True)
        self.c_sin_deformar.toggled.connect(self._opciones_dibujo)
        self.c_maximo = QCheckBox("Marcar el máximo")
        self.c_maximo.setChecked(True)
        self.c_maximo.toggled.connect(self._opciones_dibujo)
        capa.addWidget(self.c_sin_deformar)
        capa.addWidget(self.c_maximo)

        self._seccion(capa, "Escala de color")
        self.barra_color = EscalaColor()
        capa.addWidget(self.barra_color)
        return panel

    def _vistas(self) -> QWidget:
        caja = QWidget()
        capa = QHBoxLayout(caja)
        capa.setContentsMargins(0, 0, 0, 0)
        capa.setSpacing(1)
        self.vista3d = VistaDeformada("3d", self.datos, self.estado)
        self.vista3d.rotulo = "3D"
        self.vista3d.setToolTip("Arrastrá para orbitar")
        derecha = QSplitter(Qt.Orientation.Vertical)
        # Planta del nivel elegido.
        arriba = QWidget()
        a = QVBoxLayout(arriba)
        a.setContentsMargins(0, 0, 0, 0)
        a.setSpacing(0)
        cabeza = QHBoxLayout()
        cabeza.setContentsMargins(10, 6, 10, 0)
        cabeza.addWidget(_nombre(QLabel("Planta"), "titulo"))
        self.combo_nivel = QComboBox()
        self.combo_nivel.setAccessibleName("Nivel de la planta")
        pisos = [x for x in self.datos.pisos if len(self.datos.barras_planta(x[2]))]
        for _id, nombre, nivel in pisos:
            self.combo_nivel.addItem(f"{nombre}  {rotulos.nivel(nivel)}", nivel)
        self.combo_nivel.setCurrentIndex(self.combo_nivel.count() - 1)
        self.combo_nivel.currentIndexChanged.connect(self._vistas_planas)
        cabeza.addWidget(self.combo_nivel)
        cabeza.addWidget(_nombre(QLabel("desplazamiento en planta"), "tenue"))
        cabeza.addStretch()
        a.addLayout(cabeza)
        self.planta = VistaDeformada("planta", self.datos, self.estado)
        a.addWidget(self.planta, 1)
        derecha.addWidget(arriba)
        # Elevaciones de dos ejes, lado a lado con la misma escala de color.
        abajo = QWidget()
        b = QVBoxLayout(abajo)
        b.setContentsMargins(0, 0, 0, 0)
        b.setSpacing(0)
        cabeza = QHBoxLayout()
        cabeza.setContentsMargins(10, 6, 10, 0)
        cabeza.addWidget(_nombre(QLabel("Elevaciones"), "titulo"))
        en_x, en_y = self.datos.ejes_por_direccion()
        self.combo_eje1, self.combo_eje2 = QComboBox(), QComboBox()
        for combo, nombres, otros in ((self.combo_eje1, en_x, en_y), (self.combo_eje2, en_y, en_x)):
            combo.setAccessibleName("Eje de la elevación")
            for n in [*nombres, *otros]:
                combo.addItem(f"Eje {n}", n)
            combo.currentIndexChanged.connect(self._vistas_planas)
            cabeza.addWidget(combo)
        cabeza.addStretch()
        b.addLayout(cabeza)
        fila = QHBoxLayout()
        fila.setSpacing(1)
        self.elev1 = VistaDeformada("elevacion", self.datos, self.estado)
        self.elev2 = VistaDeformada("elevacion", self.datos, self.estado)
        self.elev1.companera, self.elev2.companera = self.elev2, self.elev1
        fila.addWidget(self.elev1)
        fila.addWidget(self.elev2)
        b.addLayout(fila, 1)
        derecha.addWidget(abajo)
        capa.addWidget(self.vista3d, 3)
        capa.addWidget(derecha, 2)
        self._vistas_planas()
        return caja

    def _pie(self) -> QWidget:
        pie = _nombre(QWidget(), "pie_ajustes")
        pie.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        p = QHBoxLayout(pie)
        p.setContentsMargins(16, 10, 16, 10)
        self.lbl_resumen = QLabel()
        self.lbl_resumen.setTextFormat(Qt.TextFormat.RichText)
        p.addWidget(self.lbl_resumen)
        p.addStretch()
        self.b_exportar = QPushButton("Exportar imagen")
        self.b_exportar.setIcon(self._icono("exportar", 16))
        self.b_exportar.clicked.connect(lambda: self.exportar_imagen())
        p.addWidget(self.b_exportar)
        return pie

    # -- casos -----------------------------------------------------------------------
    def _llenar_casos(self) -> None:
        self.lista.blockSignals(True)
        self.lista.clear()
        self._opciones = self.datos.opciones()
        self._filas: list[int] = []  # fila de la lista -> índice de opción (-1: título)
        elegir = -1
        t = estilo.actual
        for grupo, titulo in DatosDeformada.GRUPOS:
            propias = [(k, o) for k, o in enumerate(self._opciones) if o.grupo == grupo]
            if not propias:
                continue
            item = QListWidgetItem(titulo)
            item.setFlags(Qt.ItemFlag.NoItemFlags)
            item.setForeground(QColor(t.texto_3))
            self.lista.addItem(item)
            self._filas.append(-1)
            for k, o in propias:
                texto = f"{o.rotulo}    {o.detalle}" if o.detalle else o.rotulo
                it = QListWidgetItem(texto)
                it.setToolTip(o.nombre)
                self.lista.addItem(it)
                self._filas.append(k)
                if o.nombre == self.sesion.combinacion or elegir < 0:
                    elegir = self.lista.count() - 1
        if self.motivo_sin_modos and not any(o.grupo == "modos" for o in self._opciones):
            for texto in ("Modos", f"No se pudieron calcular: {self.motivo_sin_modos}"):
                item = QListWidgetItem(texto)
                item.setFlags(Qt.ItemFlag.NoItemFlags)
                item.setForeground(QColor(t.texto_3 if texto == "Modos" else t.aviso_texto))
                item.setToolTip(texto)
                self.lista.addItem(item)
                self._filas.append(-1)
        self.lista.blockSignals(False)
        if elegir >= 0:
            self.lista.setCurrentRow(elegir)
        else:
            self.lbl_resumen.setText("No hay resultados: calculá el edificio")

    def opcion(self) -> Opcion | None:
        fila = self.lista.currentRow()
        if 0 <= fila < len(self._filas) and self._filas[fila] >= 0:
            return self._opciones[self._filas[fila]]
        return None

    def elegir(self, nombre: str) -> bool:
        """Elige el caso, la combinación o el modo ``nombre``."""
        for fila, k in enumerate(self._filas):
            if k >= 0 and self._opciones[k].nombre == nombre:
                self.lista.setCurrentRow(fila)
                return True
        return False

    def _elegir_fila(self, fila: int) -> None:
        o = self.opcion()
        if o is None:
            return
        d = self.datos.deformada(o)
        self.estado.deformada = d
        self.estado.nudos = self.datos.desplazamientos_nudos(o)
        self.estado.modo = o.grupo == "modos"
        self.escala.blockSignals(True)
        self.escala.setValue(ESCALAS.index(self.datos.escala_automatica(d)))
        self.escala.blockSignals(False)
        self._escala(self.escala.value())
        self.al_extremo()

    # -- controles -------------------------------------------------------------------
    def elegir_variable(self, clave: str) -> None:
        self.estado.variable = clave
        self.botones_variable[clave].setChecked(True)
        self._refrescar()

    def _escala(self, k: int) -> None:
        self.estado.escala = float(ESCALAS[k])
        self.lbl_escala.setText(f"× {ESCALAS[k]}")
        self._refrescar()

    def _opciones_dibujo(self) -> None:
        self.estado.sin_deformar = self.c_sin_deformar.isChecked()
        self.estado.maximo = self.c_maximo.isChecked()
        self._refrescar()

    def _fase_manual(self, valor: int) -> None:
        self.estado.fase = valor / 100.0
        self.lbl_fase.setText(f"{valor} %")
        self._refrescar()

    def al_extremo(self) -> None:
        self.detener()
        self.fase.blockSignals(True)
        self.fase.setValue(100)
        self.fase.blockSignals(False)
        self._fase_manual(100)

    def alternar_emulacion(self) -> None:
        if self.timer.isActive():
            self.detener()
        else:
            self._t = 0.0
            self.timer.start()
            self.b_emular.setText("Pausa")
            self.b_emular.setIcon(self._icono_primario("pausa"))

    def detener(self) -> None:
        self.timer.stop()
        self.b_emular.setText("Emular")
        self.b_emular.setIcon(self._icono_primario("reproducir"))

    def fase_en(self, t: float) -> float:
        """Fase de la emulación a los ``t`` segundos: un caso estático va de 0 a 1 y
        vuelve; un modo oscila entre -1 y +1."""
        angulo = 2.0 * math.pi * t / CICLO_S
        if self.estado.modo:
            return math.sin(angulo)
        return 0.5 - 0.5 * math.cos(angulo)

    def _cuadro(self) -> None:
        self._t += CUADROS_MS / 1000.0
        self.estado.fase = self.fase_en(self._t)
        self.fase.blockSignals(True)
        self.fase.setValue(round(100 * abs(self.estado.fase)))
        self.fase.blockSignals(False)
        self.lbl_fase.setText(f"{round(100 * self.estado.fase)} %")
        self._refrescar()

    def _vistas_planas(self) -> None:
        nivel = self.combo_nivel.currentData()
        self.planta.nivel = float(nivel) if nivel is not None else 0.0
        texto = self.combo_nivel.currentText().split("  ")[0]
        self.planta.rotulo = ""
        self.planta.setAccessibleName(f"Planta · {texto}")
        for vista, combo in ((self.elev1, self.combo_eje1), (self.elev2, self.combo_eje2)):
            vista.eje = str(combo.currentData() or "")
            if vista.eje:
                normal = self.datos.ejes[vista.eje][0]
                plano = "XZ" if abs(normal[1]) >= abs(normal[0]) else "YZ"
                vista.rotulo = f"Eje {vista.eje} ({plano})"
            vista.update()
        self.planta.update()

    # -- resultado -------------------------------------------------------------------
    def _refrescar(self) -> None:
        self._escala_color()
        self._resumen()
        for v in (self.vista3d, self.planta, self.elev1, self.elev2):
            v.update()

    def _escala_color(self) -> None:
        d, var = self.estado.deformada, self.estado.variable
        rotulo = dict(VARIABLES)[var]
        u = self.datos.unidad(var)
        titulo = f"{rotulo} [{u.sufijo}]"
        e = d.extremo(var) if d is not None else None
        if e is None:
            self.barra_color.poner(("—", "", "—"), titulo)
            return
        m = abs(e[1] * self.estado.fase)

        def v(x: float) -> str:
            return rotulos.coma(x * u.factor, 1 if abs(x * u.factor) >= 10 else 2)

        if var in CON_SIGNO:
            self.barra_color.poner((v(-m), v(0.0), v(m)), titulo)
        else:
            self.barra_color.poner((v(0.0), v(m / 2), v(m)), titulo)

    def _resumen(self) -> None:
        o, d, var = self.opcion(), self.estado.deformada, self.estado.variable
        if o is None or d is None:
            return
        partes = [f"Caso <b>{o.rotulo}</b>"]
        if o.grupo == "modos":
            partes.append("Forma modal normalizada")
        else:
            e = d.extremo(var)
            if e is not None:
                rotulo = dict(VARIABLES)[var]
                valor = e[1] if var in CON_SIGNO else abs(e[1])
                partes.append(f"Máx {rotulo} <b>{self.datos.texto_valor(var, valor)}</b>")
            dm = d.deriva_maxima()
            # Una deriva por debajo de 1/100 000 (cargas gravitatorias simétricas) es
            # redondeo: no se informa.
            if dm is not None and dm[1] > 1e-5:
                barra, deriva = dm
                partes.append(
                    f"Deriva máx <b>1/{round(1 / deriva)}</b> en {self.datos.piso_de_barra(barra)}"
                )
        self.lbl_resumen.setText("&nbsp;&nbsp;&nbsp;&nbsp;".join(partes))

    def imagen(self) -> QImage:
        """Las vistas tal como se ven, en una imagen (para exportar)."""
        vistas = self.findChild(QSplitter)
        segunda = vistas.widget(1) if vistas is not None else None
        objetivo: QWidget = segunda if segunda is not None else self
        escala = self.devicePixelRatioF()
        tam = objetivo.size()
        img = QImage(
            QSize(round(tam.width() * escala), round(tam.height() * escala)),
            QImage.Format.Format_ARGB32,
        )
        img.setDevicePixelRatio(escala)
        img.fill(QColor(estilo.actual.panel))
        objetivo.render(img)
        return img

    def exportar_imagen(self, ruta: str | None = None) -> str | None:
        """Guarda las vistas en PNG. Sin ``ruta``, la pide."""
        if ruta is None:
            ruta, _ = QFileDialog.getSaveFileName(
                self, "Exportar imagen", "deformada.png", "Imagen PNG (*.png)"
            )
            if not ruta:
                return None
        if not ruta.lower().endswith(".png"):
            ruta += ".png"
        # El formato sale de la extensión.
        if not self.imagen().save(ruta):
            from .avisos import aviso

            aviso(self, "No se pudo exportar la imagen", f"No se pudo escribir {ruta}.")
            return None
        return ruta

    def vigente(self) -> bool:
        """Si los resultados que muestra siguen siendo los del proyecto."""
        s = self.sesion
        return bool(s.edificio_al_dia) and s.resultados_edificio is self.datos.res

    def revisar_vigencia(self) -> None:
        """Se cierra si el proyecto ya no tiene los resultados que muestra (otro
        cálculo o un cambio del modelo), para no dejar a la vista una deformada vencida."""
        if not self.vigente():
            self.close()

    def closeEvent(self, evento: QCloseEvent) -> None:
        self.detener()
        self.cerrada.emit()
        super().closeEvent(evento)


def abrir(sesion: Sesion, parent: QWidget | None = None) -> VentanaDeformada:
    """Abre la ventana de deformada del edificio calculado. Calcula el análisis modal si
    falta, para ofrecer los modos; si no se puede, la ventana muestra los casos y las
    combinaciones y, en el lugar de los modos, el motivo."""
    motivo = ""
    if sesion.modal_edificio is None:
        try:
            sesion.calcular_modal_edificio()
        except (ValueError, MecanismoError) as e:
            motivo = str(e)
    v = VentanaDeformada(sesion, parent, motivo)
    v.show()
    return v
