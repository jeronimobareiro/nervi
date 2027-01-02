# SPDX-License-Identifier: GPL-3.0-or-later
"""Dibujo con el mouse en la planta del edificio (#73 segunda parte, #31).

Herramientas: *Eje*, *Columna*, *Viga*, *Losa* y *Muro* (etapa Modelo) y *Carga
puntual*, *Carga lineal* y *Carga en zona* (etapa Cargas, U19), con enganche a puntos,
extremos, medios, cruces, ejes, líneas polares y grilla (``nervi.enganche``, en
Rust), Orto (F8), entrada de largo y ángulo junto al cursor y un Ctrl+Z por tramo.

- **Eje**: dos clics. Los ejes más verticales que horizontales se nombran con
  letras (A, B…) y los otros con números (1, 2…).
- **Columna**: un clic pone una columna del piso de abajo a este; arrastrar una
  ventana pone una en cada cruce de ejes de adentro que no tenga.
- **Viga** y **Muro**: tramos encadenados; Esc o Enter terminan. La viga se parte en
  cada columna por la que pasa.
- **Losa**: un clic dentro de un paño cerrado por vigas y muros crea la losa con su
  contorno (``nervi.enganche.pano_en``). Fuera de un paño, los clics dibujan el
  contorno a mano; un clic en el primer punto o Enter lo cierran.
- **Cargas en planta** (U19): la puntual con un clic, la lineal con dos (encadenadas,
  como un tabique) y la zona como una losa. Se reparten a vigas y muros
  (:mod:`nervi.reparto`).
- **Asignar destino** (C8, U11): el destino elegido en el panel va a la losa del clic,
  a las losas que toca una ventana o, con Mayús + clic, a todas las del piso; un
  Ctrl+Z por vez.

La geometría (enganche, paños, cruces y cortes) va en Rust; este módulo es la
interfaz: lee el mouse y el teclado, dibuja la vista previa y aplica los cambios con
:meth:`EstadoEdificio.aplicar`.
"""

from __future__ import annotations

import math
import string
from collections import Counter
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from itertools import pairwise
from typing import TYPE_CHECKING, TypeVar

from PySide6.QtCore import QEvent, QObject, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (
    QBrush,
    QColor,
    QDoubleValidator,
    QFont,
    QIcon,
    QKeyEvent,
    QPainter,
    QPen,
    QPixmap,
    QPolygonF,
)
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..enganche import TIPOS, Enganche, GeometriaPlanta, cruces, geometria_planta, pano_en, partir
from ..fisico import ModeloFisico
from ..formato.fisico import FIJOS, dimensiones, excentricidad
from ..generacion import contornos_losas, fijo_automatico, tramos_vigas
from . import ajustes, estilo, iconos
from .avisos import IconoAyuda
from .etapas import SIMBOLO_CASO, UNIDAD_CARGA
from .navegacion import METROS, Transformacion

if TYPE_CHECKING:
    from .edificio import EstadoEdificio, PlantaEdificio
    from .vista2d import Vista2D

#: Herramientas de la planta, con su ícono del catálogo y su nombre.
HERRAMIENTAS = {
    "seleccionar": ("seleccionar", "Seleccionar"),
    "ejes": ("ejes", "Eje"),
    "columnas": ("columnas", "Columna"),
    "vigas": ("vigas", "Viga"),
    "losas": ("losas", "Losa"),
    # Hueco en las losas del piso (#148): se dibuja como una losa.
    "huecos": ("abertura", "Hueco"),
    "muros": ("muros", "Muro"),
    # Generación automática (Idea 5, Modelo esencial): no se dibujan con el mouse.
    "grilla_ejes": ("grilla_ejes", "Grilla de ejes"),
    "vigas_auto": ("vigas_auto", "Vigas automáticas"),
    "losas_auto": ("losas_auto", "Losas automáticas"),
    # Editar lo elegido (Idea 5, M4 y M5): punto base y destino.
    "mover": ("mover", "Mover"),
    "copiar": ("copiar", "Copiar"),
    # Articular o volver continuo el extremo de una viga (U5): clic cerca de la punta.
    "articular": ("articulacion", "Articulación"),
    # Cargas en planta (U19), solo en la etapa Cargas: se reparten a vigas y muros.
    "carga_puntual": ("carga_puntual", "Carga puntual"),
    "carga_lineal": ("carga_lineal_losa", "Carga lineal"),
    "carga_zona": ("carga_zona", "Carga en zona"),
    # Destino (uso de los locales, C8, U11): clic en una losa, ventana sobre varias o
    # Mayús + clic para todo el piso.
    "asignar_destino": ("uso", "Asignar destino"),
}
#: Herramientas que dibujan un contorno cerrado: con un clic dentro de un paño o
#: vértice por vértice.
CERRADAS = ("losas", "huecos", "carga_zona")
#: Herramientas de cargas en planta (U19) y la forma de la carga que dibujan.
CARGAS_PLANTA = {"carga_puntual": "puntual", "carga_lineal": "lineal", "carga_zona": "zona"}
#: Casos de las cargas en planta: los de superficie, con su símbolo y su nombre.
CASOS_CARGA = {
    caso: (SIMBOLO_CASO[caso], nombre)
    for caso, nombre in (
        ("permanente", "Permanente"),
        ("sobrecarga", "Sobrecarga"),
        ("techo", "Techo"),
        ("nieve", "Nieve"),
    )
}
#: Valor con que arranca cada carga en planta nueva: kN, kN/m y kN/m².
VALOR_CARGA = {"puntual": 10.0, "lineal": 5.0, "zona": 2.0}
#: Herramientas de generación automática: muestran lo que agregarían y lo agregan
#: con un botón (o Enter), sin enganche ni clics en la planta.
AUTOMATICAS = ("grilla_ejes", "vigas_auto", "losas_auto")
#: Herramientas que actúan sobre lo elegido con un punto base y un destino.
TRANSFORMAR = ("mover", "copiar")
#: Listas que se mueven y se copian.
MOVIBLES = ("columnas", "vigas", "losas", "muros", "ejes", "huecos")
#: Lista del modelo cuyas opciones (sección, espesor) usa cada herramienta.
LISTA_DE = {"vigas_auto": "vigas", "losas_auto": "losas"}
#: Enganches que se prenden y apagan desde la barra, con su nombre. Todos menos Orto
#: van en la lista desplegable *Enganches* (Idea 2, U3); Orto queda como botón (F8).
ENGANCHES = {
    "grilla": "Grilla",
    "ejes": "Ejes",
    "extremos": "Extremos",
    "medio": "Medio",
    "cruces": "Cruces",
    "perpendicular": "Perpendicular",
    "sobre": "Sobre el elemento",
    "polar": "Polar",
    "guias": "Prolongaciones y cruce de guías",
    "orto": "Orto F8",
}
#: Paso de las líneas polares en grados (horizontal y vertical, como hasta ahora).
PASO_POLAR = 90.0
#: Tolerancia de captura en píxeles.
RADIO_PX = 10.0
#: Paso de la grilla de enganche en metros.
PASO_GRILLA_M = 0.5
#: Radio en píxeles del círculo de una articulación en la planta (U5).
RADIO_ROTULA = 5.0
#: Píxeles que hay que arrastrar con la herramienta Columna para que sea una ventana.
ARRASTRE_PX = 6.0
#: Secciones, material y espesores que se crean si el modelo no tiene.
SECCION_VIGA = ("V 20x50", 200.0, 500.0)
SECCION_COLUMNA = ("C 30x30", 300.0, 300.0)
MATERIAL = ("H-25", 25.0)
ESPESOR_LOSA = 120.0
ESPESOR_MURO = 200.0

Punto = tuple[float, float]


def _num(v: float) -> str:
    return f"{v:.2f}".replace("-", "−")


@dataclass
class OpcionesDibujo:
    """Lo que el usuario elige para dibujar; se recuerda entre sesiones."""

    enganches: dict[str, bool]
    #: Sección y material elegidos para cada lista (``None``: la de por omisión).
    seccion: dict[str, int | None]
    material: int | None = None
    espesor_losa: float = ESPESOR_LOSA
    espesor_muro: float = ESPESOR_MURO
    encadenar: bool = True
    partir_en_columnas: bool = True
    #: Punto fijo de las columnas nuevas (#144); ``None``: automático según los ejes
    #: extremos (:func:`nervi.generacion.fijo_automatico`).
    fijo: str | None = None
    #: Cargas en planta nuevas (U19): caso, valor de cada forma y, en la lineal, el
    #: valor al final (``None``: uniforme).
    caso_carga: str = "permanente"
    valor_carga: dict[str, float] = field(default_factory=lambda: dict(VALOR_CARGA))
    valor_fin: float | None = None

    #: Grupo de las preferencias donde se guardan los enganches.
    grupo: str = "dibujo"

    @classmethod
    def leer(cls, grupo: str = "dibujo", claves: Iterable[str] = ENGANCHES) -> OpcionesDibujo:
        cfg = ajustes.configuracion()
        enganches = {}
        for clave in claves:
            v = cfg.value(f"{grupo}/{clave}", clave != "orto")
            enganches[clave] = v if isinstance(v, bool) else str(v).lower() == "true"
        return cls(enganches, {"vigas": None, "columnas": None}, grupo=grupo)

    def guardar(self) -> None:
        cfg = ajustes.configuracion()
        for clave, v in self.enganches.items():
            cfg.setValue(f"{self.grupo}/{clave}", v)


class EntradaNumerica(QFrame):
    """Largo y ángulo junto al cursor: se escribe y Enter fija el punto."""

    aceptada = Signal(float, object)  # largo, ángulo en grados o None
    cancelada = Signal()

    def __init__(self, padre: QWidget) -> None:
        super().__init__(padre)
        self.setObjectName("entrada_numerica")
        self._padre = padre
        capa = QGridLayout(self)
        capa.setContentsMargins(8, 6, 8, 6)
        capa.setHorizontalSpacing(8)
        capa.setVerticalSpacing(4)
        self.largo = QLineEdit()
        self.angulo = QLineEdit()
        for fila, (texto, campo) in enumerate((("Largo", self.largo), ("Ángulo", self.angulo))):
            capa.addWidget(estilo.nombrado(QLabel(texto), "tenue"), fila, 0)
            campo.setValidator(QDoubleValidator())
            campo.setAlignment(Qt.AlignmentFlag.AlignRight)
            campo.setFixedWidth(92)
            campo.installEventFilter(self)
            capa.addWidget(campo, fila, 1)
        QWidget.setTabOrder(self.largo, self.angulo)
        QWidget.setTabOrder(self.angulo, self.largo)
        self.hide()

    def mostrar(self, largo: float, angulo: float, unidad: str) -> None:
        """Muestra los valores de la vista previa como sugerencia."""
        self.largo.setPlaceholderText(f"{_num(largo)} {unidad}")
        self.angulo.setPlaceholderText(f"{_num(angulo)}°")

    def empezar(self, texto: str) -> None:
        self.largo.setText(texto)
        self.angulo.clear()
        self.show()
        self.raise_()
        self.largo.setFocus()

    def editando(self) -> bool:
        return self.isVisible() and (self.largo.hasFocus() or self.angulo.hasFocus())

    @staticmethod
    def _valor(campo: QLineEdit) -> float | None:
        try:
            return float(campo.text().replace(",", "."))
        except ValueError:
            return None

    def _aceptar(self) -> None:
        largo = self._valor(self.largo)
        if largo is None or largo <= 0:
            self.largo.setFocus()
            return
        self.aceptada.emit(largo, self._valor(self.angulo))
        self.terminar()

    def terminar(self) -> None:
        self.largo.clear()
        self.angulo.clear()
        self.hide()
        self._padre.setFocus()

    def eventFilter(self, objeto: QObject, evento: QEvent) -> bool:
        if evento.type() == evento.Type.KeyPress and isinstance(evento, QKeyEvent):
            if evento.key() == Qt.Key.Key_Escape:
                self.terminar()
                self.cancelada.emit()
                return True
            # Enter se usa acá: QLineEdit lo deja pasar a la planta, que terminaría el trazo.
            if evento.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self._aceptar()
                return True
        return super().eventFilter(objeto, evento)


_T = TypeVar("_T")


def _mas_usado(valores: Iterable[_T], por_omision: _T | None = None) -> _T | None:
    c = Counter(valores)
    return c.most_common(1)[0][0] if c else por_omision


class Dibujo(QObject):
    """Lo común de las herramientas de dibujo de un lienzo (la planta del edificio o
    la vista 2D del cálculo): enganche en cada movimiento, trazo en curso, Orto,
    entrada numérica y marca del enganche. La subclase dice qué herramientas hay, de
    dónde sale la geometría enganchable y qué se crea en cada punto (:meth:`fijar`)."""

    #: Cambió la herramienta o las opciones (la barra y el panel se actualizan).
    cambiado = Signal()

    #: Herramientas (clave -> ícono, nombre); la primera es Seleccionar.
    HERRAMIENTAS: dict[str, tuple[str, str]] = HERRAMIENTAS
    #: Herramientas que encadenan puntos (dibujan un trazo con cota).
    #: Herramienta cuyo trazo se cierra (se dibuja la línea al primer punto).
    CERRADO: str | tuple[str, ...] | None = None

    def __init__(self, lienzo: Vista2D | PlantaEdificio, opciones: OpcionesDibujo) -> None:
        super().__init__(lienzo)
        self.lienzo = lienzo
        self.herramienta = "seleccionar"
        self.opciones = opciones
        #: Puntos fijados del trazo en curso (modelo).
        self.puntos: list[Punto] = []
        #: Enganche bajo el cursor y su posición en pantalla.
        self.enganche: Enganche | None = None
        self.cursor: QPointF | None = None
        self._recientes: list[int] = []
        self._geometria: GeometriaPlanta | None = None
        self.entrada = EntradaNumerica(lienzo)
        self.entrada.aceptada.connect(self._numerico)
        self.entrada.cancelada.connect(lienzo.update)

    # -- a implementar ------------------------------------------------------------
    def _armar_geometria(self) -> GeometriaPlanta:  # pragma: no cover
        raise NotImplementedError

    def _unidad(self) -> str:  # pragma: no cover
        raise NotImplementedError

    def _nombre_origen(self, lista: str, id: int) -> str:  # pragma: no cover
        raise NotImplementedError

    def fijar(self, p: Punto) -> None:  # pragma: no cover
        raise NotImplementedError

    def _al_elegir(self, herramienta: str) -> None:
        """La subclase limpia la selección u otro estado al elegir una herramienta."""

    def _pintar_debajo(self, p: QPainter, t: Transformacion) -> None:
        """Vista previa propia de la herramienta, debajo del trazo."""

    # -- estado -------------------------------------------------------------------
    @property
    def activo(self) -> bool:
        return self.herramienta != "seleccionar"

    def elegir(self, herramienta: str) -> None:
        if herramienta not in self.HERRAMIENTAS:
            raise ValueError(f"herramienta {herramienta!r}; válidas {tuple(self.HERRAMIENTAS)}")
        self.herramienta = herramienta
        self.cancelar()
        self._al_elegir(herramienta)
        if self.herramienta != herramienta:
            return  # _al_elegir eligió otra (por ejemplo, Mover sin nada elegido)
        self.lienzo.setCursor(
            Qt.CursorShape.ArrowCursor
            if herramienta == "seleccionar"
            else Qt.CursorShape.CrossCursor
        )
        self.cambiado.emit()
        self.lienzo.update()

    def poner_enganche(self, clave: str, valor: bool) -> None:
        self.opciones.enganches[clave] = valor
        self.opciones.guardar()
        self._geometria = None
        self.cambiado.emit()
        self.lienzo.update()

    def cancelar(self) -> None:
        self.puntos.clear()
        self.entrada.terminar() if self.entrada.isVisible() else None
        self.lienzo.update()

    def _invalidar(self) -> None:
        self._geometria = None
        self._recientes.clear()

    def geometria(self) -> GeometriaPlanta:
        if self._geometria is None:
            self._geometria = self._armar_geometria()
        return self._geometria

    # -- enganche -------------------------------------------------------------------
    def enganchar(self, pos: QPointF) -> Enganche | None:
        t = self.lienzo.transformacion()
        if t is None:
            return None
        x, y = t.a_modelo(pos)
        o = self.opciones.enganches
        g = self.geometria()
        paso = PASO_GRILLA_M / METROS.get(self._unidad(), 1.0) if o["grilla"] else 0.0
        e = g.indice.enganchar(
            x,
            y,
            RADIO_PX / t.escala,
            anterior=self.puntos[-1] if self.puntos else None,
            puntos=o["extremos"],
            extremos=o["extremos"],
            perpendicular=o["perpendicular"],
            medios=o["medio"],
            cruces=o["cruces"],
            cerca=o["sobre"],
            # Orto se apoya en las líneas polares: con Orto prendido se siguen usando.
            paso_polar=PASO_POLAR if o["polar"] or o["orto"] else 0.0,
            orto=o["orto"],
            recientes=self._recientes if o["guias"] else (),
            paso_grilla=paso,
        )
        # Los segmentos que pasa el mouse sirven de guía de prolongación (FreeCAD).
        if e.tipo in ("extremo", "cerca", "medio") and e.elemento is not None:
            if e.elemento in self._recientes:
                self._recientes.remove(e.elemento)
            self._recientes.insert(0, e.elemento)
            del self._recientes[4:]
        return e

    # -- eventos que pasa el lienzo ---------------------------------------------------
    def mover(self, pos: QPointF) -> None:
        if not self.activo:
            return
        self.cursor = pos
        self.enganche = self.enganchar(pos)
        self._al_mover()
        if self.puntos and self.enganche is not None:
            largo, angulo = self._largo_angulo(self.puntos[-1], self.enganche.punto)
            self.entrada.mostrar(largo, angulo, self._unidad())
        self._ubicar_entrada()
        self.lienzo.update()

    def _al_mover(self) -> None:
        """La subclase actualiza su vista previa con :attr:`enganche`."""

    def salir(self) -> None:
        self.cursor = None
        self.enganche = None
        self.lienzo.update()

    def presionar(self, pos: QPointF) -> None:
        self.fijar_camara()
        self.mover(pos)
        if self.enganche is not None:
            self.fijar(self.enganche.punto)

    def fijar_camara(self) -> None:
        """Deja la vista donde está: sin esto, el encuadre automático seguiría al modelo
        que crece y el punto siguiente se movería bajo el cursor."""
        camara = self.lienzo.camara
        if not camara.activa:
            camara.vista = self.lienzo.vista_actual()

    def soltar(self, pos: QPointF) -> None:
        """La subclase usa el soltar para las ventanas."""

    def _enter(self) -> None:
        """Enter termina el trazo; la subclase puede cerrar algo antes."""
        self.cancelar()

    def tecla(self, evento: QKeyEvent) -> bool:
        """Teclas de las herramientas. Devuelve ``True`` si se usó la tecla."""
        if not self.activo:
            return False
        k = evento.key()
        if k == Qt.Key.Key_Escape:
            if self.puntos:
                self.cancelar()
            else:
                self.elegir("seleccionar")
            return True
        if k in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self._enter()
            return True
        if k == Qt.Key.Key_Backspace and self.puntos:
            self.puntos.pop()
            self.lienzo.update()
            return True
        if k == Qt.Key.Key_F8:
            self.poner_enganche("orto", not self.opciones.enganches["orto"])
            return True
        texto = evento.text()
        if self.puntos and texto and texto in string.digits + ".,-":
            self.entrada.empezar(texto)
            self._ubicar_entrada()
            return True
        return False

    def _ubicar_entrada(self) -> None:
        if self.cursor is None:
            return
        self.entrada.adjustSize()
        x = min(self.cursor.x() + 18, self.lienzo.width() - self.entrada.width() - 8)
        y = min(self.cursor.y() + 24, self.lienzo.height() - self.entrada.height() - 44)
        self.entrada.move(int(max(8, x)), int(max(8, y)))

    # -- geometría -------------------------------------------------------------------
    @staticmethod
    def _largo_angulo(a: Punto, b: Punto) -> tuple[float, float]:
        dx, dy = b[0] - a[0], b[1] - a[1]
        return math.hypot(dx, dy), math.degrees(math.atan2(dy, dx))

    def _numerico(self, largo: float, angulo: float | None) -> None:
        if not self.puntos:
            return
        a = self.puntos[-1]
        if angulo is None:
            if self.enganche is None:
                return
            _, angulo = self._largo_angulo(a, self.enganche.punto)
        r = math.radians(angulo)
        # Los múltiplos de 90° van exactos.
        c, s = math.cos(r), math.sin(r)
        if abs(angulo % 90.0) < 1e-12 or abs(angulo % 90.0 - 90.0) < 1e-12:
            c, s = round(c), round(s)
        self.fijar((a[0] + largo * c, a[1] + largo * s))

    # -- dibujo -----------------------------------------------------------------------
    def pintar(self, p: QPainter, t: Transformacion | None) -> None:
        if not self.activo or t is None:
            return
        acento = QColor(estilo.ACENTO)
        p.save()
        p.setFont(QFont(self.lienzo.font().family(), 8))
        self._pintar_debajo(p, t)
        e = self.enganche
        if self.puntos:
            p.setPen(QPen(acento, 1.6, Qt.PenStyle.DashLine))
            p.setBrush(Qt.BrushStyle.NoBrush)
            pts = [t.a_pantalla(*q) for q in self.puntos]
            for q0, q1 in pairwise(pts):
                p.drawLine(q0, q1)
            if e is not None:
                fin = t.a_pantalla(*e.punto)
                p.drawLine(pts[-1], fin)
                cerrado = self.CERRADO if isinstance(self.CERRADO, tuple) else (self.CERRADO,)
                if self.herramienta in cerrado and len(pts) >= 2:
                    p.setPen(QPen(acento, 1, Qt.PenStyle.DotLine))
                    p.drawLine(fin, pts[0])
                self._cota(p, pts[-1], fin)
        if e is not None and e.guia is not None:
            a, b = t.a_pantalla(*e.guia[0]), t.a_pantalla(*e.guia[1])
            p.setPen(QPen(acento, 1, Qt.PenStyle.DotLine))
            p.drawLine(a, b)
        if e is not None:
            self._marca(p, t.a_pantalla(*e.punto), e)
        p.restore()

    def _marca(self, p: QPainter, q: QPointF, e: Enganche) -> None:
        acento = QColor(estilo.ACENTO)
        p.setPen(QPen(acento, 1.4))
        p.setBrush(Qt.BrushStyle.NoBrush)
        # Cruz del cursor.
        p.drawLine(q + QPointF(-14, 0), q + QPointF(14, 0))
        p.drawLine(q + QPointF(0, -14), q + QPointF(0, 14))
        p.setPen(QPen(acento, 2))
        r = 6.0
        if e.tipo in ("punto", "extremo"):
            p.drawRect(QRectF(q.x() - r, q.y() - r, 2 * r, 2 * r))
        elif e.tipo == "medio":
            p.drawPolygon(
                QPolygonF([q + QPointF(0, -r - 1), q + QPointF(r + 1, r), q + QPointF(-r - 1, r)])
            )
        elif e.tipo in ("cruce", "cruce_guias"):
            p.drawLine(q + QPointF(-r, -r), q + QPointF(r, r))
            p.drawLine(q + QPointF(-r, r), q + QPointF(r, -r))
        elif e.tipo == "perpendicular":
            p.drawLine(q + QPointF(-r, r), q + QPointF(r, r))
            p.drawLine(q + QPointF(0, r), q + QPointF(0, -r))
        elif e.tipo == "cerca":
            p.drawPolygon(
                QPolygonF(
                    [q + QPointF(0, -r), q + QPointF(r, 0), q + QPointF(0, r), q + QPointF(-r, 0)]
                )
            )
        elif e.tipo in ("grilla", "polar", "prolongacion"):
            p.drawRect(QRectF(q.x() - 3.5, q.y() - 3.5, 7, 7))
        nombre = TIPOS.get(e.tipo, "")
        origen = self.geometria().origen(e)
        if origen is not None:
            nombre += " · " + self._nombre_origen(*origen)
        if nombre:
            _etiqueta(p, q + QPointF(12, -28), nombre)

    def _cota(self, p: QPainter, a: QPointF, b: QPointF) -> None:
        largo, angulo = self._largo_angulo(
            self.puntos[-1], self.enganche.punto if self.enganche else self.puntos[-1]
        )
        if largo <= 0:
            return
        _etiqueta(
            p, (a + b) / 2 + QPointF(10, 10), f"{_num(largo)} {self._unidad()} · {angulo:.0f}°"
        )


class DibujoEdificio(Dibujo):
    """Herramientas de dibujo de la planta del edificio. La planta le pasa el mouse,
    el teclado y el pintor; esta clase decide qué crear."""

    HERRAMIENTAS = HERRAMIENTAS
    CERRADO = CERRADAS

    def __init__(self, planta: PlantaEdificio, estado: EstadoEdificio) -> None:
        super().__init__(planta, OpcionesDibujo.leer())
        self.planta = planta
        self.estado = estado
        self._ventana: QPointF | None = None  # inicio de la ventana de columnas
        self._pano: list[Punto] | None = None  # paño bajo el cursor (herramienta Losa)
        #: Vista previa de la generación automática: tramos de viga o contornos de losa
        #: (``None``: hay que calcularla) y ejes de la grilla en edición.
        self._previa: list | None = None
        self.ejes_previos: list[tuple[str, Punto, Punto]] = []
        #: Elementos que mueve o copia la herramienta Mover o Copiar (M4, M5).
        self.origen: list[tuple[str, int]] = []
        #: Destino que asigna la herramienta Asignar destino (id; ``None``: quitarlo).
        self.destino: int | None = None
        #: Losa bajo el cursor con Asignar destino (para resaltarla).
        self.losa_bajo: int | None = None
        estado.cambiado.connect(self._invalidar)

    def _al_elegir(self, herramienta: str) -> None:
        self._previa = None
        self.ejes_previos = []
        self.origen = []
        if herramienta in TRANSFORMAR:
            # P1: actúa sobre lo elegido; sin nada elegido, se avisa y se vuelve.
            self.origen = [e for e in self.estado.elegidos if e[0] in MOVIBLES]
            if not self.origen:
                accion = "mover" if herramienta == "mover" else "copiar"
                self.estado.mensaje.emit(f"Elegí primero los elementos a {accion}")
                self.elegir("seleccionar")
        elif herramienta != "seleccionar":
            self.estado.elegir(None)

    def cancelar(self) -> None:
        self._ventana = None
        super().cancelar()

    def _invalidar(self) -> None:
        super()._invalidar()
        self._pano = None
        self._previa = None

    # -- generación automática (Idea 5: M14, M15, M16) ---------------------------------
    @property
    def automatica(self) -> bool:
        return self.herramienta in AUTOMATICAS

    def previa(self) -> list:
        """Lo que agregaría la herramienta automática activa en el piso que se ve:
        tramos ``(p1, p2)`` de viga o contornos de losa. Vacía en otra herramienta."""
        if self.herramienta not in ("vigas_auto", "losas_auto") or self.estado.piso is None:
            return []
        if self._previa is None:
            mf = self.estado.modelo()
            if self.herramienta == "vigas_auto":
                self._previa = tramos_vigas(mf, self.estado.piso, tol=self._tol(mf))
            else:
                self._previa = contornos_losas(mf, self.estado.piso, tol=self._tol(mf))
        return self._previa

    def agregar_automaticos(self) -> bool:
        """Agrega lo de la vista previa (un solo Ctrl+Z) y vuelve a Seleccionar."""
        h, piso = self.herramienta, self.estado.piso
        if h not in ("vigas_auto", "losas_auto"):
            return False
        if piso is None:
            self.estado.mensaje.emit("Agregá un piso antes de generar")
            return False
        if not self.previa():
            self.estado.mensaje.emit(
                "No hay vigas para agregar: ya hay viga entre todas las columnas de cada eje"
                if h == "vigas_auto"
                else "No hay losas para agregar: todos los paños cerrados ya tienen losa"
            )
            return False

        def cambio(mf: ModeloFisico) -> None:
            if h == "vigas_auto":
                mf.vigas_automaticas(
                    piso, self._seccion(mf, "vigas"), self._material(mf), tol=self._tol(mf)
                )
            else:
                mf.losas_automaticas(
                    piso, self.opciones.espesor_losa, self._material(mf), tol=self._tol(mf)
                )

        texto = "Vigas automáticas" if h == "vigas_auto" else "Losas automáticas"
        if self.estado.aplicar(cambio, texto):
            self.elegir("seleccionar")
            return True
        return False

    def mostrar_ejes(self, ejes: list[tuple[str, Punto, Punto]]) -> None:
        """Vista previa de la grilla de ejes que se está armando (ventana emergente)."""
        self.ejes_previos = list(ejes)
        self.lienzo.update()

    def mover(self, pos: QPointF) -> None:
        if self.automatica:
            return  # sin enganche: no se elige ningún punto
        if self.herramienta == "asignar_destino":
            # Sin enganche: se elige una losa, no un punto.
            self.cursor = pos
            self.losa_bajo = self.losa_en(pos)
            self.lienzo.update()
            return
        super().mover(pos)

    def tecla(self, evento: QKeyEvent) -> bool:
        if self.automatica and evento.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.agregar_automaticos()
            return True
        if self.activo and self.herramienta == "columnas" and evento.key() == Qt.Key.Key_Space:
            self.siguiente_fijo()
            return True
        return super().tecla(evento)

    def _armar_geometria(self) -> GeometriaPlanta:
        calco = (
            [(nombre, segs) for nombre, segs, _ in self.estado.calco_visible()]
            if self.planta.ver_calco
            else []
        )
        return geometria_planta(
            self.estado.modelo(),
            self.estado.piso,
            ejes=self.opciones.enganches["ejes"],
            calco=calco,
        )

    def _unidad(self) -> str:
        return self.estado.modelo().longitud

    def _nombre_origen(self, lista: str, id: int) -> str:
        if lista == "calco":
            return f"calco {self.geometria().capas_calco[id]}"
        return _nombre(self.estado.modelo(), lista, id)

    def _al_mover(self) -> None:
        self._pano = None
        if self.herramienta in CERRADAS and not self.puntos and self.enganche is not None:
            self._pano = self._pano_en(self.enganche.punto)

    def salir(self) -> None:
        self._pano = None
        super().salir()

    # -- articulaciones (U5) -----------------------------------------------------------
    def extremo_en(self, pos: QPointF) -> tuple[dict, int] | None:
        """La viga de la planta bajo ``pos`` (a menos de :data:`RADIO_PX` o dentro de su
        ancho) y su punta más cercana (1 o 2)."""
        t = self.planta.transformacion()
        if t is None or self.estado.piso is None:
            return None
        mf = self.estado.modelo()
        x, y = t.a_modelo(pos)
        mejor: tuple[float, dict, int] | None = None
        for v in mf.en_piso(self.estado.piso)["vigas"]:
            (x1, y1), (x2, y2) = v["p1"], v["p2"]
            dx, dy = x2 - x1, y2 - y1
            largo2 = dx * dx + dy * dy
            if largo2 == 0:
                continue
            s = max(0.0, min(1.0, ((x - x1) * dx + (y - y1) * dy) / largo2))
            d = math.hypot(x - x1 - s * dx, y - y1 - s * dy)
            if d * t.escala > RADIO_PX + 6 or (mejor is not None and d >= mejor[0]):
                continue
            mejor = (d, v, 1 if s < 0.5 else 2)
        return None if mejor is None else (mejor[1], mejor[2])

    def articular(self, viga: dict, k: int) -> bool:
        """Articula el extremo ``k`` de la viga o lo vuelve continuo (un Ctrl+Z)."""
        clave = f"articulada_p{k}"
        nuevo = None if viga.get(clave) else True
        accion = "Articular" if nuevo else "Hacer continuo"
        nombre = _nombre(self.estado.modelo(), "vigas", viga["id"])
        return self.estado.aplicar(
            lambda mf: mf.editar("vigas", viga["id"], **{clave: nuevo}),
            f"{accion} el extremo {k} de {nombre}",
        )

    def presionar(self, pos: QPointF) -> None:
        if self.automatica:
            return
        if self.herramienta == "asignar_destino":
            self.fijar_camara()
            self.cursor = pos
            self._ventana = pos
            return
        if self.herramienta == "articular":
            extremo = self.extremo_en(pos)
            if extremo is None:
                self.estado.mensaje.emit("Hacé clic sobre una viga, cerca de la punta")
            else:
                self.articular(*extremo)
            self.planta.update()
            return
        if self.herramienta == "columnas":
            self.fijar_camara()
            self.mover(pos)
            self._ventana = pos
            return
        super().presionar(pos)

    def soltar(self, pos: QPointF) -> None:
        if self.herramienta == "asignar_destino" and self._ventana is not None:
            inicio, self._ventana = self._ventana, None
            self.asignar_en(
                inicio,
                pos,
                bool(QApplication.keyboardModifiers() & Qt.KeyboardModifier.ShiftModifier),
            )
            return
        if self.herramienta != "columnas" or self._ventana is None:
            return
        inicio, self._ventana = self._ventana, None
        if math.hypot(pos.x() - inicio.x(), pos.y() - inicio.y()) >= ARRASTRE_PX:
            t = self.planta.transformacion()
            if t is not None:
                self.columnas_en_ventana(t.a_modelo(inicio), t.a_modelo(pos))
            return
        e = self.enganchar(pos)
        if e is not None:
            self.fijar(e.punto)

    def _enter(self) -> None:
        if self.herramienta in CERRADAS and len(self.puntos) >= 3:
            self._crear_cerrado(list(self.puntos))
        self.cancelar()

    def _pintar_debajo(self, p: QPainter, t: Transformacion) -> None:
        acento = QColor(estilo.ACENTO)
        if self.herramienta == "articular" and self.cursor is not None:
            extremo = self.extremo_en(self.cursor)
            if extremo is not None:
                mf = self.estado.modelo()
                q = punto_rotula(mf, self._piso(), *extremo, RADIO_ROTULA / t.escala)
                p.setPen(QPen(acento, 2))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawEllipse(t.a_pantalla(*q), RADIO_ROTULA + 2, RADIO_ROTULA + 2)
        if self.herramienta == "asignar_destino" and self.losa_bajo is not None:
            losa = self.estado.modelo().elemento("losas", self.losa_bajo)
            p.setPen(QPen(acento, 2.5))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPolygon(QPolygonF([t.a_pantalla(*q) for q in losa["contorno"]]))
        self._pintar_previa(p, t, acento)
        self._pintar_transformar(p, t, acento)
        self._pintar_columna_nueva(p, t, acento)
        if self._pano is not None:
            relleno = QColor(estilo.ACENTO)
            relleno.setAlphaF(0.12)
            p.setPen(QPen(acento, 1.5, Qt.PenStyle.DashLine))
            p.setBrush(relleno)
            p.drawPolygon(QPolygonF([t.a_pantalla(*q) for q in self._pano]))
        if self._ventana is not None and self.cursor is not None:
            p.setPen(QPen(acento, 1, Qt.PenStyle.DashLine))
            relleno = QColor(estilo.ACENTO)
            relleno.setAlphaF(0.08)
            p.setBrush(relleno)
            p.drawRect(QRectF(self._ventana, self.cursor).normalized())

    def _pintar_previa(self, p: QPainter, t: Transformacion, acento: QColor) -> None:
        """Lo que agregaría la generación automática, punteado en el acento."""
        if self.herramienta == "vigas_auto":
            p.setPen(QPen(acento, 4, Qt.PenStyle.DashLine, Qt.PenCapStyle.FlatCap))
            for a, b in self.previa():
                p.drawLine(t.a_pantalla(*a), t.a_pantalla(*b))
        elif self.herramienta == "losas_auto":
            relleno = QColor(estilo.ACENTO)
            relleno.setAlphaF(0.12)
            p.setPen(QPen(acento, 1.5, Qt.PenStyle.DashLine))
            p.setBrush(relleno)
            for c in self.previa():
                p.drawPolygon(QPolygonF([t.a_pantalla(*q) for q in c]))
        elif self.herramienta == "grilla_ejes":
            p.setPen(QPen(acento, 1.4, Qt.PenStyle.DashDotLine))
            p.setBrush(Qt.BrushStyle.NoBrush)
            for nombre, a, b in self.ejes_previos:
                qa, qb = t.a_pantalla(*a), t.a_pantalla(*b)
                p.drawLine(qa, qb)
                _etiqueta(p, qb + QPointF(6, -10), nombre)

    def _piso(self) -> int:
        """El piso de la planta. ``KeyError`` (como ``ModeloFisico.en_piso``) si no hay
        uno elegido."""
        piso = self.estado.piso
        if piso is None:
            raise KeyError("no hay un piso elegido")
        return piso

    def _apoyos(self, mf: ModeloFisico) -> list[tuple[Punto, Punto]]:
        en = mf.en_piso(self._piso())
        return [(tuple(e["p1"]), tuple(e["p2"])) for lista in ("vigas", "muros") for e in en[lista]]

    def _pano_en(self, p: Punto) -> list[Punto] | None:
        """El paño cerrado bajo ``p`` que la herramienta llenaría con un clic. Con
        *Hueco*, solo si ``p`` no cae en una losa: dentro de una losa el hueco se
        dibuja vértice por vértice (#148)."""
        mf = self.estado.modelo()
        if self.estado.piso is None:
            return None
        if self.herramienta == "huecos" and any(
            _dentro(p, losa["contorno"]) for losa in mf.en_piso(self.estado.piso)["losas"]
        ):
            return None
        return pano_en(self._apoyos(mf), p, self._tol(mf))

    @staticmethod
    def _tol(mf: ModeloFisico) -> float:
        return 1e-6 / METROS.get(mf.longitud, 1.0)

    # -- crear ----------------------------------------------------------------------
    def fijar(self, p: Punto) -> None:
        """Fija un punto del trazo con la herramienta activa."""
        h = self.herramienta
        if self.estado.piso is None:
            self.estado.mensaje.emit("Agregá un piso antes de dibujar")
            return
        if h in TRANSFORMAR:
            if not self.puntos:
                self.puntos.append(p)  # punto base
            elif not _cerca(p, self.puntos[0]):
                self._transformar(p[0] - self.puntos[0][0], p[1] - self.puntos[0][1])
        elif h == "columnas":
            self._crear_columnas([p])
        elif h == "carga_puntual":
            self._crear_carga(punto=p)
        elif h == "carga_lineal":
            if not self.puntos:
                self.puntos.append(p)
            elif not _cerca(p, self.puntos[-1]):
                if self._crear_carga(p1=self.puntos[-1], p2=p):
                    self.puntos = [p] if self.opciones.encadenar else []
        elif h in CERRADAS:
            if not self.puntos:
                pano = self._pano_en(p)
                if pano is not None:
                    self._crear_cerrado(pano)
                    return
            elif len(self.puntos) >= 3 and self._cerca_en_pantalla(p, self.puntos[0]):
                self._crear_cerrado(list(self.puntos))
                self.cancelar()
                return
            self.puntos.append(p)
        elif h in ("ejes", "vigas", "muros"):
            if not self.puntos:
                self.puntos.append(p)
            elif not _cerca(p, self.puntos[-1]):
                a = self.puntos[-1]
                ok = {
                    "ejes": self._crear_eje,
                    "vigas": self._crear_viga,
                    "muros": self._crear_muro,
                }[h](a, p)
                if ok and (h == "ejes" or not self.opciones.encadenar):
                    self.puntos.clear()
                elif ok:
                    self.puntos = [p]
        self.planta.update()

    def _transformar(self, dx: float, dy: float) -> bool:
        """Mueve (y vuelve a Seleccionar con lo movido elegido) o copia (y sigue, desde
        el mismo punto base, para hacer más copias) lo elegido en ``(dx, dy)``."""
        origen = list(self.origen)
        n = len(origen)
        if self.herramienta == "mover":
            texto = "Mover elemento" if n == 1 else f"Mover {n} elementos"
            if not self.estado.aplicar(lambda mf: mf.mover(origen, dx, dy), texto):
                return False
            self.elegir("seleccionar")
            self.estado.elegir_varios(origen)
            return True
        texto = "Copiar elemento" if n == 1 else f"Copiar {n} elementos"
        if not self.estado.aplicar(lambda mf: mf.copiar(origen, dx, dy), texto):
            return False
        self.estado.elegir_varios(origen)  # sigue copiando lo mismo
        self.origen = origen
        return True

    def formas_origen(self, mf: ModeloFisico) -> list[tuple[list[Punto], bool]]:
        """La forma en planta de cada elemento de :attr:`origen` y si es cerrada."""
        from ..seleccion import lado_columna

        secciones = {x["id"]: x for x in mf.lista("secciones")}
        formas: list[tuple[list[Punto], bool]] = []
        for lista, id in self.origen:
            try:
                el = mf.elemento(lista, id)
            except KeyError:
                continue
            if lista == "columnas":
                x, y = mf.centro_columna(id)
                m = lado_columna(secciones[el["seccion"]], mf.longitud)
                formas.append(
                    ([(x - m, y - m), (x + m, y - m), (x + m, y + m), (x - m, y + m)], True)
                )
            elif lista in ("losas", "huecos"):
                formas.append(([tuple(q) for q in el["contorno"]], True))
            else:
                formas.append(([tuple(el["p1"]), tuple(el["p2"])], False))
        return formas

    def _pintar_transformar(self, p: QPainter, t: Transformacion, acento: QColor) -> None:
        """Lo elegido en el lugar al que iría, a trazos en el acento (Mover y Copiar)."""
        if self.herramienta not in TRANSFORMAR or not self.puntos or self.cursor is None:
            return
        destino = self.enganche.punto if self.enganche is not None else t.a_modelo(self.cursor)
        dx, dy = destino[0] - self.puntos[0][0], destino[1] - self.puntos[0][1]
        relleno = QColor(estilo.ACENTO)
        relleno.setAlphaF(0.12)
        for forma, cerrada in self.formas_origen(self.estado.modelo()):
            pts = [t.a_pantalla(x + dx, y + dy) for x, y in forma]
            if cerrada:
                p.setPen(QPen(acento, 1.5, Qt.PenStyle.DashLine))
                p.setBrush(relleno)
                p.drawPolygon(QPolygonF(pts))
            else:
                p.setPen(QPen(acento, 3, Qt.PenStyle.DashLine, Qt.PenCapStyle.FlatCap))
                p.drawLine(pts[0], pts[1])

    def _cerca_en_pantalla(self, a: Punto, b: Punto) -> bool:
        t = self.planta.transformacion()
        if t is None:
            return _cerca(a, b)
        return math.hypot(a[0] - b[0], a[1] - b[1]) * t.escala <= RADIO_PX

    def _piso_abajo(self, mf: ModeloFisico) -> int | None:
        orden = [q["id"] for q in mf.pisos_ordenados()]
        k = orden.index(self.estado.piso)
        return orden[k - 1] if k > 0 else None

    def _material(self, mf: ModeloFisico) -> int:
        material = self.opciones.material
        if material is not None and material in {m["id"] for m in mf.lista("materiales")}:
            return material
        usados = [
            e["material"]
            for lista in ("vigas", "columnas", "losas", "muros")
            for e in mf.lista(lista)
        ]
        hormigones = [m["id"] for m in mf.lista("materiales") if m["tipo"] == "hormigon"]
        m = _mas_usado(usados) or (hormigones[0] if hormigones else None)
        if m is None:
            nombre, fc = MATERIAL
            m = mf.agregar_material(nombre, "hormigon", fc=fc)
        return m

    def _seccion(self, mf: ModeloFisico, lista: str) -> int:
        ids = {s["id"] for s in mf.lista("secciones")}
        elegida = self.opciones.seccion.get(lista)
        if elegida is not None and elegida in ids:
            return elegida
        s = _mas_usado(e["seccion"] for e in mf.lista(lista))
        if s is not None:
            return s
        nombre, b, h = SECCION_VIGA if lista == "vigas" else SECCION_COLUMNA
        for sec in mf.lista("secciones"):
            if sec["nombre"] == nombre:
                return sec["id"]
        return mf.agregar_seccion(nombre, "rectangular", b=b, h=h)

    def _crear_eje(self, a: Punto, b: Punto) -> bool:
        def cambio(mf: ModeloFisico) -> None:
            vertical = abs(b[0] - a[0]) < abs(b[1] - a[1])
            usados = {e["nombre"] for e in mf.lista("ejes")}
            if vertical:
                nombres = _letras()
            else:
                nombres = (str(k) for k in range(1, 10_000))
            nombre = next(n for n in nombres if n not in usados)
            # Los verticales de abajo hacia arriba y los horizontales de izquierda a
            # derecha: la burbuja va en p2, arriba o a la derecha.
            p1, p2 = (a, b) if (b[1] - a[1] if vertical else b[0] - a[0]) >= 0 else (b, a)
            mf.agregar_eje(nombre, p1, p2)

        return self.estado.aplicar(cambio, "Dibujar eje")

    def _crear_viga(self, a: Punto, b: Punto) -> bool:
        def cambio(mf: ModeloFisico) -> None:
            piso = self._piso()
            s, m = self._seccion(mf, "vigas"), self._material(mf)
            ts = [0.0, 1.0]
            if self.opciones.partir_en_columnas:
                cols = [c["punto"] for c in mf.en_piso(piso)["columnas"]]
                ts = [0.0, *partir((a, b), cols, self._tol(mf)), 1.0]
            for t0, t1 in pairwise(ts):
                mf.agregar_viga(piso, _en(a, b, t0), _en(a, b, t1), s, m)

        return self.estado.aplicar(cambio, "Dibujar viga")

    def _crear_muro(self, a: Punto, b: Punto) -> bool:
        def cambio(mf: ModeloFisico) -> None:
            piso = self._piso()
            abajo = self._piso_abajo(mf)
            if abajo is None:
                raise ValueError("Los muros van del piso de abajo a este: subí una planta")
            mf.agregar_muro(a, b, abajo, piso, self.opciones.espesor_muro, self._material(mf))

        return self.estado.aplicar(cambio, "Dibujar muro")

    def _crear_columnas(self, puntos: list[Punto]) -> bool:
        def cambio(mf: ModeloFisico) -> None:
            piso = self._piso()
            abajo = self._piso_abajo(mf)
            if abajo is None:
                raise ValueError("Las columnas van del piso de abajo a este: subí una planta")
            hay = [tuple(c["punto"]) for c in mf.en_piso(piso)["columnas"]]
            nuevos = [p for p in puntos if not any(_cerca(p, q) for q in hay)]
            if not nuevos:
                raise ValueError("Ya hay una columna ahí")
            s, m = self._seccion(mf, "columnas"), self._material(mf)
            for p in nuevos:
                mf.agregar_columna(p, abajo, piso, s, m, fijo=self.fijo_en(mf, p))

        texto = "Dibujar columna" if len(puntos) == 1 else "Columnas en los cruces de ejes"
        return self.estado.aplicar(cambio, texto)

    def fijo_en(self, mf: ModeloFisico, p: Punto) -> str:
        """Punto fijo de una columna nueva en ``p``: el elegido o, en automático, el
        que dan los ejes extremos (#144)."""
        return self.opciones.fijo or fijo_automatico(mf, p, tol=self._tol(mf))

    def siguiente_fijo(self) -> None:
        """Pasa al punto fijo siguiente (Espacio con la herramienta Columna):
        automático, centro, caras y esquinas, y de vuelta a automático."""
        orden: list[str | None] = [None, *FIJOS]
        self.opciones.fijo = orden[(orden.index(self.opciones.fijo) + 1) % len(orden)]
        self.cambiado.emit()
        self.lienzo.update()

    def _pintar_columna_nueva(self, p: QPainter, t: Transformacion, acento: QColor) -> None:
        """La columna que pondría un clic, punteada, con la marca de su punto fijo."""
        if self.herramienta != "columnas" or self.enganche is None or self._ventana is not None:
            return
        mf = self.estado.modelo()
        q = self.enganche.punto
        sid = self.opciones.seccion.get("columnas")
        secs = {s["id"]: s for s in mf.lista("secciones")}
        if sid in secs:
            b, h = dimensiones(secs[sid])
        else:
            usada = _mas_usado(e["seccion"] for e in mf.lista("columnas"))
            b, h = dimensiones(secs[usada]) if usada is not None else SECCION_COLUMNA[1:]
        mm = 1e-3 / METROS.get(mf.longitud, 1.0)
        ex, ey = excentricidad(self.fijo_en(mf, q), b * mm, h * mm, 0.0)
        c = t.a_pantalla(q[0] + ex, q[1] + ey)
        bx, hy = t.escala * b * mm, t.escala * h * mm
        relleno = QColor(estilo.ACENTO)
        relleno.setAlphaF(0.12)
        p.setPen(QPen(acento, 1.5, Qt.PenStyle.DashLine))
        p.setBrush(relleno)
        p.drawRect(QRectF(c.x() - bx / 2, c.y() - hy / 2, bx, hy))
        marca_fijo(p, t.a_pantalla(*q), acento)

    def columnas_en_ventana(self, a: Punto, b: Punto) -> bool:
        """Una columna en cada cruce de ejes dentro del rectángulo ``a``-``b``."""
        mf = self.estado.modelo()
        ejes = [(tuple(e["p1"]), tuple(e["p2"])) for e in mf.lista("ejes")]
        x0, x1 = sorted((a[0], b[0]))
        y0, y1 = sorted((a[1], b[1]))
        dentro = [p for p in cruces(ejes, self._tol(mf)) if x0 <= p[0] <= x1 and y0 <= p[1] <= y1]
        if not dentro:
            self.estado.mensaje.emit("No hay cruces de ejes dentro de la ventana")
            return False
        return self._crear_columnas(sorted(dentro, key=lambda p: (p[1], p[0])))

    def _crear_cerrado(self, contorno: list[Punto]) -> bool:
        """Losa, hueco o carga en zona (según la herramienta) con ``contorno``."""
        if self.herramienta == "huecos":
            return self._crear_hueco(contorno)
        if self.herramienta == "carga_zona":
            return self._crear_carga(contorno=contorno)
        return self._crear_losa(contorno)

    def _crear_carga(
        self,
        *,
        punto: Punto | None = None,
        p1: Punto | None = None,
        p2: Punto | None = None,
        contorno: Iterable[Punto] | None = None,
    ) -> bool:
        """Carga en planta (U19) con la geometría dada (``punto``, ``p1`` y ``p2`` o
        ``contorno``) y el caso y el valor del panel de la herramienta; un Ctrl+Z."""
        o = self.opciones
        forma = CARGAS_PLANTA[self.herramienta]
        fin = o.valor_fin if forma == "lineal" else None

        def cambio(mf: ModeloFisico) -> None:
            mf.agregar_carga(
                self._piso(),
                o.caso_carga,
                o.valor_carga[forma],
                punto=punto,
                p1=p1,
                p2=p2,
                contorno=contorno,
                valor_fin=fin,
            )

        nombre = HERRAMIENTAS[self.herramienta][1]
        return self.estado.aplicar(cambio, f"Dibujar {nombre[0].lower()}{nombre[1:]}")

    # -- destinos (C8, U11) -----------------------------------------------------------
    def losa_en(self, pos: QPointF) -> int | None:
        """La losa del piso que contiene el punto de pantalla ``pos``."""
        t = self.planta.transformacion()
        if t is None or self.estado.piso is None:
            return None
        q = t.a_modelo(pos)
        for losa in self.estado.modelo().en_piso(self.estado.piso)["losas"]:
            if _dentro(q, losa["contorno"]):
                return losa["id"]
        return None

    def losas_en_ventana(self, a: Punto, b: Punto) -> list[int]:
        """Las losas del piso que toca la ventana de esquinas ``a`` y ``b`` (su recuadro
        se cruza con el de la ventana)."""
        x0, x1 = sorted((a[0], b[0]))
        y0, y1 = sorted((a[1], b[1]))
        ids = []
        for losa in self.estado.modelo().en_piso(self._piso())["losas"]:
            xs = [q[0] for q in losa["contorno"]]
            ys = [q[1] for q in losa["contorno"]]
            if min(xs) <= x1 and max(xs) >= x0 and min(ys) <= y1 and max(ys) >= y0:
                ids.append(losa["id"])
        return ids

    def asignar_en(self, inicio: QPointF, fin: QPointF, todo_el_piso: bool = False) -> bool:
        """Asigna el destino elegido: con Mayús, a todo el piso; arrastrando, a las losas
        de la ventana; con un clic, a la losa del clic."""
        if self.estado.piso is None:
            return False
        if todo_el_piso:
            ids = [l["id"] for l in self.estado.modelo().en_piso(self.estado.piso)["losas"]]
        elif math.hypot(fin.x() - inicio.x(), fin.y() - inicio.y()) >= ARRASTRE_PX:
            t = self.planta.transformacion()
            ids = self.losas_en_ventana(t.a_modelo(inicio), t.a_modelo(fin)) if t else []
        else:
            losa = self.losa_en(fin)
            ids = [losa] if losa is not None else []
        if not ids:
            self.estado.mensaje.emit("Hacé clic dentro de una losa o arrastrá una ventana")
            return False
        return self.asignar_destino(ids, self.destino)

    def asignar_destino(self, losas: list[int], destino: int | None) -> bool:
        """Pone ``destino`` (``None``: lo quita) en las ``losas``; un solo Ctrl+Z."""
        mf = self.estado.modelo()
        cambian = [i for i in losas if mf.elemento("losas", i).get("destino") != destino]
        if not cambian:
            return False

        def cambio(mf: ModeloFisico) -> None:
            for i in cambian:
                mf.editar("losas", i, destino=destino)

        nombre = "quitar el destino" if destino is None else "asignar destino"
        n = len(cambian)
        return self.estado.aplicar(
            cambio, f"{nombre[0].upper()}{nombre[1:]} a {n} losa{'s' * (n != 1)}"
        )

    def _crear_hueco(self, contorno: list[Punto]) -> bool:
        def cambio(mf: ModeloFisico) -> None:
            mf.agregar_hueco(self._piso(), contorno)

        return self.estado.aplicar(cambio, "Dibujar hueco")

    def _crear_losa(self, contorno: list[Punto]) -> bool:
        def cambio(mf: ModeloFisico) -> None:
            piso = self._piso()
            mf.agregar_losa(piso, contorno, self.opciones.espesor_losa, self._material(mf))

        return self.estado.aplicar(cambio, "Dibujar losa")


def columna_en(mf: ModeloFisico, piso: int, punto: Punto) -> dict | None:
    """La columna que pasa por ``punto`` en la planta del piso ``piso`` (llega a él,
    arranca en él o lo atraviesa), o ``None``."""
    nivel = mf.nivel(piso)
    tol = 1e-9 * max(1.0, math.hypot(*punto))
    for c in mf.lista("columnas"):
        if mf.nivel(c["desde"]) <= nivel <= mf.nivel(c["hasta"]) and (
            math.dist(c["punto"], punto) <= tol
        ):
            return c
    return None


def punto_rotula(mf: ModeloFisico, piso: int, viga: dict, k: int, radio: float) -> Punto:
    """Dónde va el círculo de la articulación del extremo ``k`` (1 o 2) de la viga, en
    unidades del modelo: junto a la cara de la columna donde apoya esa punta (o en la
    punta si no hay columna), a ``radio`` de la cara, sin pasar de la mitad de la viga."""
    (x1, y1), (x2, y2) = viga["p1"], viga["p2"]
    largo = math.hypot(x2 - x1, y2 - y1)
    x, y = (x1, y1) if k == 1 else (x2, y2)
    if largo == 0:
        return (x, y)
    signo = 1.0 if k == 1 else -1.0
    ux, uy = signo * (x2 - x1) / largo, signo * (y2 - y1) / largo
    cara = 0.0
    c = columna_en(mf, piso, (x, y))
    if c is not None:
        sec = mf.elemento("secciones", mf.seccion_columna(c["id"], piso))
        mayor = max(sec.get("b", 0.0), sec.get("h", 0.0), sec.get("d", 0.0))
        cara = mayor / {"mm": 1.0, "cm": 10.0, "m": 1000.0}[mf.longitud] / 2
    d = min(cara + radio, largo / 2)
    return (x + ux * d, y + uy * d)


def _etiqueta(p: QPainter, izq: QPointF, texto: str) -> None:
    fm = p.fontMetrics()
    r = QRectF(izq.x(), izq.y(), fm.horizontalAdvance(texto) + 14, 20)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(estilo.ACENTO))
    p.drawRoundedRect(r, 4, 4)
    p.setPen(QColor(estilo.actual.sobre_acento))
    p.drawText(r, Qt.AlignmentFlag.AlignCenter, texto)


def _nombre(mf: ModeloFisico, lista: str, id: int) -> str:
    from .edificio import nombre_elemento

    try:
        el = mf.elemento(lista, id)
    except KeyError:
        return ""
    return el.get("nombre") or nombre_elemento(lista, el)


def _letras() -> Iterator[str]:
    """A, B, …, Z, AA, AB, …"""
    for n in range(1, 4):
        for k in range(26**n):
            s = ""
            for _ in range(n):
                k, r = divmod(k, 26)
                s = string.ascii_uppercase[r] + s
            yield s


def _en(a: Punto, b: Punto, t: float) -> Punto:
    if t == 0.0:
        return a
    if t == 1.0:
        return b
    return (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]))


def _dentro(p: Punto, poligono: Sequence[Punto]) -> bool:
    """¿Está ``p`` dentro del polígono? (regla par-impar)."""
    adentro = False
    n = len(poligono)
    for k in range(n):
        (xa, ya), (xb, yb) = poligono[k], poligono[(k + 1) % n]
        if (ya > p[1]) != (yb > p[1]) and p[0] < xa + (p[1] - ya) / (yb - ya) * (xb - xa):
            adentro = not adentro
    return adentro


#: Punto fijo -> (ícono del catálogo, nombre), en el orden de los desplegables (#144).
NOMBRES_FIJO: dict[str, tuple[str, str]] = {
    "centro": ("fijo_centro", "Centro"),
    "x-": ("fijo_xm", "Cara X−"),
    "x+": ("fijo_xp", "Cara X+"),
    "y-": ("fijo_ym", "Cara Y−"),
    "y+": ("fijo_yp", "Cara Y+"),
    "x-y-": ("fijo_xm_ym", "Esquina X− Y−"),
    "x+y-": ("fijo_xp_ym", "Esquina X+ Y−"),
    "x-y+": ("fijo_xm_yp", "Esquina X− Y+"),
    "x+y+": ("fijo_xp_yp", "Esquina X+ Y+"),
}


def llenar_fijos(combo: QComboBox, automatico: bool = False) -> None:
    """Opciones del desplegable *Punto fijo*, con su ícono (P8). ``automatico`` suma
    primero la opción *Automático* (dato ``None``)."""
    combo.clear()
    if automatico:
        combo.addItem(iconos.qicon("fijo_auto", estilo.actual, 16), "Automático", None)
    for clave, (icono, nombre) in NOMBRES_FIJO.items():
        combo.addItem(iconos.qicon(icono, estilo.actual, 16), nombre, clave)


def marca_fijo(p: QPainter, c: QPointF, color: QColor, r: float = 6.0) -> None:
    """Marca del punto fijo de una columna (#144): círculo con cruz, en ``color``."""
    p.setPen(QPen(color, 1.6))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawEllipse(c, r, r)
    p.drawLine(QPointF(c.x() - r - 4, c.y()), QPointF(c.x() + r + 4, c.y()))
    p.drawLine(QPointF(c.x(), c.y() - r - 4), QPointF(c.x(), c.y() + r + 4))


def _cerca(a: Punto, b: Punto, tol: float = 1e-9) -> bool:
    return abs(a[0] - b[0]) <= tol and abs(a[1] - b[1]) <= tol


TITULOS_NUEVO = {
    "ejes": "NUEVO EJE",
    "columnas": "NUEVA COLUMNA",
    "vigas": "NUEVA VIGA",
    "losas": "NUEVA LOSA",
    "huecos": "NUEVO HUECO",
    "muros": "NUEVO MURO",
    "grilla_ejes": "GRILLA DE EJES",
    "vigas_auto": "VIGAS AUTOMÁTICAS",
    "losas_auto": "LOSAS AUTOMÁTICAS",
    "mover": "MOVER",
    "copiar": "COPIAR",
    "articular": "ARTICULACIÓN",
    "carga_puntual": "CARGA PUNTUAL",
    "carga_lineal": "CARGA LINEAL",
    "carga_zona": "CARGA EN ZONA",
    "asignar_destino": "ASIGNAR DESTINO",
}
AYUDAS = {
    "ejes": "Clic en el primer punto y en el segundo. Los ejes verticales se nombran "
    "con letras y los horizontales con números.",
    "columnas": "Clic donde va la columna, o arrastrá una ventana para poner una en "
    "cada cruce de ejes. Van del piso de abajo a este. Punto fijo: el punto de la "
    "sección que queda en el clic; en automático, las de borde van por la cara "
    "exterior y las de esquina por la esquina. Espacio cambia de punto fijo.",
    "vigas": "Clic en cada punto; escribí el largo y Enter para fijarlo. Esc o clic "
    "derecho terminan. Cada tramo se deshace con Ctrl+Z.",
    "losas": "Clic dentro de un paño cerrado por vigas y muros. Fuera de un paño, "
    "clic en cada vértice y en el primero (o Enter) para cerrar.",
    "muros": "Clic en cada punto; van del piso de abajo a este. Esc o clic derecho terminan.",
    "huecos": "Clic dentro de un paño sin losa cerrado por vigas y muros para que todo "
    "el paño sea hueco. Dentro de una losa, clic en cada vértice y en el primero (o "
    "Enter) para cerrar. El hueco descuenta área, peso y cargas de las losas que toca.",
    "grilla_ejes": "Cantidad, separaciones y nombres de los ejes en la ventana emergente; "
    "la planta muestra los ejes nuevos. Aceptar los agrega con un solo Ctrl+Z.",
    "vigas_auto": "Una viga sobre cada eje entre columnas seguidas del piso, donde falta. "
    "La planta muestra las vigas nuevas punteadas; Agregar (o Enter) las agrega con un "
    "solo Ctrl+Z. Esc cancela.",
    "losas_auto": "Una losa en cada paño cerrado por vigas y muros que no tiene losa. La "
    "planta muestra las losas nuevas; Agregar (o Enter) las agrega con un solo Ctrl+Z. "
    "Esc cancela.",
    "mover": "Mueve lo elegido: clic en el punto base y en el destino, o escribí la "
    "distancia y Enter. Engancha como al dibujar; un solo Ctrl+Z. Esc cancela.",
    "copiar": "Copia lo elegido: clic en el punto base y en cada destino (una copia por "
    "clic, desde el mismo punto base). Cada copia se deshace con Ctrl+Z; Esc termina.",
    "articular": "Clic sobre una viga, cerca de la punta: la articula o la vuelve "
    "continua. La rótula se marca con un círculo hueco en la cara de la columna. Cada "
    "clic se deshace con Ctrl+Z; Esc termina.",
    "carga_puntual": "Clic donde va la fuerza. Sobre una viga o un muro la recibe ese "
    "elemento; sobre una losa va al borde apoyado más cercano, como la carga de la losa. "
    "Cada carga se deshace con Ctrl+Z; Esc termina.",
    "carga_lineal": "Clic en el inicio y en el fin, como un tabique; escribí el largo y "
    "Enter para fijarlo. Sobre una viga o un muro la recibe entera; sobre una losa, cada "
    "tramo va al borde apoyado más cercano. Esc o clic derecho terminan.",
    "carga_zona": "Clic dentro de un paño cerrado por vigas y muros para cargarlo entero, "
    "o clic en cada vértice y en el primero (o Enter) para cerrar. Se suma a la carga de "
    "la losa y se reparte a sus bordes apoyados.",
    "asignar_destino": "Elegí el destino en la lista y hacé clic en una losa; arrastrá una "
    "ventana para las losas que toca o Mayús + clic para todo el piso. La losa toma la "
    "sobrecarga del destino. El valor de cada destino lo das vos (tabla Destinos): la "
    "norma de cargas se cita, no se copia. Cada asignación es un Ctrl+Z; Esc termina.",
}


def _muestra_color(color: str, escala: float) -> QIcon:
    """Cuadradito rayado del color de un destino, como su losa en la planta."""
    lado = 14
    px = QPixmap(int(lado * escala), int(lado * escala))
    px.setDevicePixelRatio(escala)
    px.fill(Qt.GlobalColor.transparent)
    p = QPainter(px)
    c = QColor(color)
    fondo = QColor(c)
    fondo.setAlphaF(0.18)
    p.fillRect(QRectF(1, 2, lado - 2, lado - 4), fondo)
    p.setBrush(QBrush(c, Qt.BrushStyle.BDiagPattern))
    p.setPen(QPen(c, 1.2))
    p.drawRect(QRectF(1, 2, lado - 2, lado - 4))
    p.end()
    return QIcon(px)


def _numero_texto(v: float) -> str:
    return f"{v:.2f}".replace(".", ",")


def _leer_numero(texto: str) -> float | None:
    """Número escrito con coma o punto decimal; ``None`` si está vacío."""
    texto = texto.strip().replace(",", ".")
    if not texto:
        return None
    v = float(texto)
    if not math.isfinite(v):
        raise ValueError(f"valor {texto!r}")
    return v


def _campo_numero(marcador: str = "") -> tuple[QLineEdit, QWidget, QLabel]:
    """Campo de número alineado a la derecha con su unidad al lado (P7)."""
    caja = QWidget()
    h = QHBoxLayout(caja)
    h.setContentsMargins(0, 0, 0, 0)
    h.setSpacing(6)
    campo = QLineEdit()
    campo.setAlignment(Qt.AlignmentFlag.AlignRight)
    campo.setPlaceholderText(marcador)
    campo.setFixedWidth(70)
    unidad = estilo.nombrado(QLabel(), "tenue")
    h.addWidget(campo)
    h.addWidget(unidad)
    h.addStretch()
    return campo, caja, unidad


class PanelHerramienta(QWidget):
    """Opciones de la herramienta de dibujo activa, en el lugar de Propiedades."""

    def __init__(self, dibujo: DibujoEdificio) -> None:
        super().__init__()
        self.setObjectName("panel")
        self.dibujo = dibujo
        capa = QVBoxLayout(self)
        capa.setContentsMargins(14, 12, 14, 12)
        capa.setSpacing(8)
        self.lbl_tipo = estilo.nombrado(QLabel(), "seccion")
        # Título del panel con el ícono de ayuda: la ayuda de la herramienta se lee al
        # pasar el mouse, sin texto escrito (fila 8 de docs/interfaz.md §3.1).
        cabecera = QHBoxLayout()
        cabecera.setContentsMargins(0, 0, 0, 0)
        cabecera.addWidget(self.lbl_tipo)
        cabecera.addStretch()
        self.ayuda = IconoAyuda()
        cabecera.addWidget(self.ayuda)
        capa.addLayout(cabecera)
        self.form = QFormLayout()
        self.form.setHorizontalSpacing(12)
        self.form.setVerticalSpacing(6)
        capa.addLayout(self.form)
        self.seccion = QComboBox()
        self.material = QComboBox()
        self.espesor = QDoubleSpinBox(decimals=0, minimum=50, maximum=2000, singleStep=10)
        self.espesor.setSuffix(" mm")
        self.seccion.setToolTip("Automática: la más usada en el modelo, o una nueva si no hay")
        self.material.setToolTip("Automático: el más usado en el modelo, o H-25 si no hay")
        self.form.addRow("Sección", self.seccion)
        self.form.addRow("Material", self.material)
        self.form.addRow("Espesor", self.espesor)
        self.fijo = QComboBox()
        self.fijo.setToolTip(
            "Punto de la sección que queda en el clic (Espacio lo cambia). Automático: "
            "las de borde por la cara exterior y las de esquina por la esquina, según "
            "los ejes extremos"
        )
        llenar_fijos(self.fijo, automatico=True)
        self.form.addRow("Punto fijo", self.fijo)
        # Cargas en planta (U19): caso y valor (en la lineal, al inicio y al fin).
        self.caso = QComboBox()
        for clave, (simbolo, nombre) in CASOS_CARGA.items():
            self.caso.addItem(f"{simbolo}   {nombre}", clave)
        self.caso.setToolTip("Caso de carga de la carga nueva")
        self.form.addRow("Caso", self.caso)
        self.valor, self.caja_valor, self.unidad = _campo_numero()
        self.valor_fin, self.caja_fin, self.unidad_fin = _campo_numero("= inicio")
        self.valor_fin.setToolTip("Vacío: la carga es uniforme")
        self.form.addRow("q", self.caja_valor)
        self.form.addRow("q fin", self.caja_fin)
        # Asignar destino (C8, U11): la lista de destinos del proyecto con su valor y,
        # debajo, los del catálogo de la norma de cargas que todavía no están.
        self.lista_destinos = QListWidget()
        self.lista_destinos.setToolTip("Destino que se asigna con el clic")
        self.lista_destinos.setMaximumHeight(180)
        self.lista_destinos.currentRowChanged.connect(self._elegir_destino)
        capa.addWidget(self.lista_destinos)
        self.agregar_destino = QComboBox()
        self.agregar_destino.setToolTip(
            "Suma un destino del catálogo de la norma de cargas, con el valor de tu "
            "biblioteca si ya lo cargaste"
        )
        self.agregar_destino.activated.connect(self._agregar_destino)
        capa.addWidget(self.agregar_destino)
        # Solo con Asignar destino; ocultos de entrada para no agrandar el panel.
        self.lista_destinos.hide()
        self.agregar_destino.hide()
        self.lbl_cuenta = estilo.nombrado(QLabel(), "tenue")
        capa.addWidget(self.lbl_cuenta)
        self.encadenar = QCheckBox("Encadenar tramos")
        self.partir = QCheckBox("Partir en cada columna")
        capa.addWidget(self.encadenar)
        capa.addWidget(self.partir)
        # Generación automática: cuántos se agregan y el botón que los agrega.
        self.agregar = estilo.nombrado(QPushButton(), "primario")
        self.agregar.clicked.connect(dibujo.agregar_automaticos)
        capa.addWidget(self.agregar)
        capa.addStretch()
        self.setMinimumWidth(240)
        self.seccion.activated.connect(self._elegir_seccion)
        self.material.activated.connect(self._elegir_material)
        self.espesor.valueChanged.connect(self._elegir_espesor)
        self.fijo.activated.connect(
            lambda i: setattr(dibujo.opciones, "fijo", self.fijo.itemData(i))
        )
        self.encadenar.toggled.connect(lambda v: setattr(dibujo.opciones, "encadenar", v))
        self.partir.toggled.connect(lambda v: setattr(dibujo.opciones, "partir_en_columnas", v))
        self.caso.activated.connect(
            lambda i: setattr(dibujo.opciones, "caso_carga", self.caso.itemData(i))
        )
        self.valor.editingFinished.connect(self._elegir_valor)
        self.valor_fin.editingFinished.connect(self._elegir_valor_fin)
        dibujo.cambiado.connect(self.actualizar)
        dibujo.estado.cambiado.connect(self.actualizar)
        self.actualizar()

    def actualizar(self) -> None:
        h = self.dibujo.herramienta
        if h == "seleccionar":
            return
        lista = LISTA_DE.get(h, h)
        o = self.dibujo.opciones
        mf = self.dibujo.estado.modelo()
        self.lbl_tipo.setText(TITULOS_NUEVO[h])
        self.ayuda.ayuda(AYUDAS[h])
        self.seccion.blockSignals(True)
        self.seccion.clear()
        self.seccion.addItem("Automática", None)
        for s in mf.lista("secciones"):
            self.seccion.addItem(s["nombre"], s["id"])
        self.seccion.setCurrentIndex(max(self.seccion.findData(o.seccion.get(lista)), 0))
        self.seccion.blockSignals(False)
        self.material.blockSignals(True)
        self.material.clear()
        self.material.addItem("Automático", None)
        for m in mf.lista("materiales"):
            self.material.addItem(m["nombre"], m["id"])
        self.material.setCurrentIndex(max(self.material.findData(o.material), 0))
        self.material.blockSignals(False)
        self.espesor.blockSignals(True)
        self.espesor.setValue(o.espesor_losa if lista == "losas" else o.espesor_muro)
        self.espesor.blockSignals(False)
        self.form.setRowVisible(self.seccion, lista in ("vigas", "columnas"))
        carga = CARGAS_PLANTA.get(h)
        self.form.setRowVisible(
            self.material,
            h
            not in (
                *("ejes", "grilla_ejes", "huecos", "articular", "asignar_destino"),
                *TRANSFORMAR,
                *CARGAS_PLANTA,
            ),
        )
        self.form.setRowVisible(self.caso, carga is not None)
        self.form.setRowVisible(self.caja_valor, carga is not None)
        self.form.setRowVisible(self.caja_fin, carga == "lineal")
        if carga is not None:
            self.caso.setCurrentIndex(max(self.caso.findData(o.caso_carga), 0))
            self.valor.setText(_numero_texto(o.valor_carga[carga]))
            self.unidad.setText(UNIDAD_CARGA[carga])
            etiqueta = self.form.labelForField(self.caja_valor)
            if isinstance(etiqueta, QLabel):
                etiqueta.setText(
                    "q inicio" if carga == "lineal" else "P" if carga == "puntual" else "q"
                )
            fin = o.valor_fin
            self.valor_fin.setText("" if fin is None else _numero_texto(fin))
            self.unidad_fin.setText(UNIDAD_CARGA[carga])
        self.form.setRowVisible(self.espesor, lista in ("losas", "muros"))
        self.form.setRowVisible(self.fijo, lista == "columnas")
        self.fijo.setCurrentIndex(max(self.fijo.findData(o.fijo), 0))
        n_origen = len(self.dibujo.origen)
        self.lbl_cuenta.setVisible(h in TRANSFORMAR)
        plural = "" if n_origen == 1 else "s"
        self.lbl_cuenta.setText(f"{n_origen} elemento{plural} elegido{plural}")
        n = len(self.dibujo.previa())
        self.agregar.setVisible(h in ("vigas_auto", "losas_auto"))
        self.agregar.setEnabled(n > 0)
        self.agregar.setText(
            f"Agregar {n} {'viga' if lista == 'vigas' else 'losa'}{'' if n == 1 else 's'}"
        )
        self.encadenar.setVisible(h in ("vigas", "muros", "carga_lineal"))
        self.encadenar.setChecked(o.encadenar)
        es_destino = h == "asignar_destino"
        self.lista_destinos.setVisible(es_destino)
        self.agregar_destino.setVisible(es_destino)
        if es_destino:
            self._llenar_destinos(mf)
        self.partir.setVisible(h == "vigas")
        self.partir.setChecked(o.partir_en_columnas)

    def _llenar_destinos(self, mf: ModeloFisico) -> None:
        from .. import usos
        from . import destinos

        lista = self.lista_destinos
        lista.blockSignals(True)
        lista.clear()
        escala = self.devicePixelRatioF()
        for d in mf.lista("destinos"):
            item = QListWidgetItem(f"{d['nombre']}\t{destinos.texto_valor(d)}")
            item.setData(Qt.ItemDataRole.UserRole, d["id"])
            item.setIcon(_muestra_color(destinos.color(mf, d["id"]), escala))
            if "valor" not in d:
                item.setForeground(QColor(estilo.AVISO_TEXTO))
                item.setToolTip("Sin valor: la losa toma la sobrecarga de su piso")
            lista.addItem(item)
        quitar = QListWidgetItem(destinos.SIN_DESTINO + "  Sin destino propio (el del piso)")
        quitar.setData(Qt.ItemDataRole.UserRole, None)
        lista.addItem(quitar)
        fila = next(
            (
                k
                for k in range(lista.count())
                if lista.item(k).data(Qt.ItemDataRole.UserRole) == self.dibujo.destino
            ),
            lista.count() - 1,
        )
        if self.dibujo.destino is None and mf.lista("destinos"):
            fila = 0
            self.dibujo.destino = lista.item(0).data(Qt.ItemDataRole.UserRole)
        lista.setCurrentRow(fila)
        lista.blockSignals(False)
        norma = self.dibujo.estado.norma_cargas()
        claves = {d.get("clave") for d in mf.lista("destinos")}
        combo = self.agregar_destino
        combo.blockSignals(True)
        combo.clear()
        combo.addItem(f"Agregar destino de {norma}…", None)
        for destino in usos.catalogo(norma):
            if destino.clave not in claves:
                combo.addItem(destino.nombre, destino.clave)
        combo.setCurrentIndex(0)
        combo.blockSignals(False)

    def _elegir_destino(self, fila: int) -> None:
        if fila >= 0:
            self.dibujo.destino = self.lista_destinos.item(fila).data(Qt.ItemDataRole.UserRole)

    def _agregar_destino(self, i: int) -> None:
        from . import destinos

        clave = self.agregar_destino.itemData(i)
        if clave is None:
            return
        estado = self.dibujo.estado
        nuevo: list[int] = []

        def cambio(mf: ModeloFisico) -> None:
            nuevo.append(destinos.agregar_del_catalogo(mf, clave, estado.norma_cargas()))

        if estado.aplicar(cambio, "Agregar destino"):
            self.dibujo.destino = nuevo[0]
            self.actualizar()

    def _elegir_valor(self) -> None:
        carga = CARGAS_PLANTA.get(self.dibujo.herramienta)
        if carga is None:
            return
        o = self.dibujo.opciones
        try:
            v = _leer_numero(self.valor.text())
        except ValueError:
            v = None
        if v is None or v < 0:
            self.valor.setText(_numero_texto(o.valor_carga[carga]))
            return
        o.valor_carga[carga] = v

    def _elegir_valor_fin(self) -> None:
        o = self.dibujo.opciones
        texto = self.valor_fin.text().strip()
        try:
            v = _leer_numero(texto) if texto else None
        except ValueError:
            v = o.valor_fin
        if v is not None and v < 0:
            v = o.valor_fin
        o.valor_fin = v
        self.valor_fin.setText("" if v is None else _numero_texto(v))

    def _elegir_seccion(self, i: int) -> None:
        h = self.dibujo.herramienta
        self.dibujo.opciones.seccion[LISTA_DE.get(h, h)] = self.seccion.itemData(i)

    def _elegir_material(self, i: int) -> None:
        self.dibujo.opciones.material = self.material.itemData(i)

    def _elegir_espesor(self, v: float) -> None:
        if LISTA_DE.get(self.dibujo.herramienta, self.dibujo.herramienta) == "losas":
            self.dibujo.opciones.espesor_losa = v
        else:
            self.dibujo.opciones.espesor_muro = v
