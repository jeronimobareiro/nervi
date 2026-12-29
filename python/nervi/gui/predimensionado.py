# SPDX-License-Identifier: GPL-3.0-or-later
"""Predimensionado en la etapa Modelo (C8, U11; muestra aprobada el 28/12/2026 en
``gui/predimensionado/``).

Un botón de la barra contextual prende la capa de predimensionado en la planta: lo que
queda debajo de la mínima se pinta con el color de *no cumple* (``negativo``,
``docs/interfaz.md`` §3.1), lo que sobra en gris, y lo demás no cambia. La pestaña
*Predimensionado (N)* de las tablas lista las propuestas con una casilla (marcadas las
que faltan, sin marcar las que achican), cómo trabaja cada elemento, la mínima, la
propuesta y el artículo, con *Ver* como *Revisión de geometría*; debajo, los avisos
(destinos sin valor, vigas sin apoyo). *Aplicar propuestas (N)* aplica las marcadas en
un solo Ctrl+Z (:func:`nervi.predimensionado.aplicar`).

Las cuentas son de :mod:`nervi.predimensionado` (en Rust); este módulo las muestra.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QIcon, QShowEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QLabel,
    QTableWidget,
    QTableWidgetItem,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .. import rotulos
from ..fisico import ModeloFisico
from ..predimensionado import Predimensionado, aplicar
from . import estilo, iconos

if TYPE_CHECKING:
    from .edificio import EstadoEdificio

#: Encabezados de la tabla; la primera columna es la casilla y la última, *Ver*.
COLUMNAS = ("", "Elemento", "Tipo", "Cómo trabaja", "Actual", "Mínimo", "Propuesta", "Regla", "")
#: Cómo apoya un tramo, en palabras.
APOYOS = {
    "simple": "simple",
    "un_extremo_continuo": "un extremo continuo",
    "ambos_continuos": "continua",
    "voladizo": "voladizo",
}
#: Cómo trabaja una losa, en palabras.
TIPOS_LOSA = {
    "una_direccion": "1 dirección",
    "dos_direcciones": "2 direcciones",
    "voladizo": "voladizo",
}


def _cm(mm: float) -> str:
    return rotulos.coma(mm / 10.0, 0) if mm % 10 == 0 else rotulos.coma(mm / 10.0, 1)


def _medidas(b: float, h: float) -> str:
    return f"{_cm(b)}x{_cm(h)}"


@dataclass(frozen=True)
class Fila:
    """Una propuesta (o un aviso) de la pestaña y de la planta."""

    #: ``"losas"``, ``"vigas"``, ``"columnas"`` o ``""`` (aviso).
    lista: str
    id: int
    nombre: str
    tipo: str
    como: str
    actual: str
    minimo: str
    propuesta: str
    cita: str
    #: Debajo de la mínima (se marca para aplicar) o más grande que la propuesta.
    falta: bool = False
    sobra: bool = False
    #: Piso donde se la ve y punto de la planta para *Ver*.
    piso: int | None = None
    punto: tuple[float, float] | None = None
    #: Rótulo corto en la planta («e 120 < h mín 135 → 140»).
    rotulo: str = ""


def _centro(puntos: Sequence[Sequence[float]]) -> tuple[float, float]:
    xs = [float(q[0]) for q in puntos]
    ys = [float(q[1]) for q in puntos]
    return (sum(xs) / len(xs), sum(ys) / len(ys))


def filas(mf: ModeloFisico, pred: Predimensionado) -> list[Fila]:
    """Una fila por elemento que cambia con la propuesta (las que faltan primero) y,
    al final, los avisos."""
    from .edificio import nombre_elemento

    secciones = {s["id"]: s for s in mf.lista("secciones")}
    salida: list[Fila] = []
    for pl in pred.losas:
        if not pl.hecha:
            continue
        losa = mf.elemento("losas", pl.id)
        e = pl.actual
        falta = pl.espesor > e
        como = f"{TIPOS_LOSA.get(pl.tipo, pl.tipo)}, ℓn {rotulos.coma(pl.luz, 2)} m"
        rotulo = (
            f"e {e:g} < h mín {pl.h_minima:.0f} → {pl.espesor:g}"
            if falta
            else f"e {e:g} · h mín {pl.h_minima:.0f}"
        )
        salida.append(
            Fila(
                "losas",
                pl.id,
                nombre_elemento("losas", losa),
                "Losa",
                como,
                f"{e:g}",
                f"{pl.h_minima:.0f}",
                f"{pl.espesor:g}",
                pl.cita,
                falta=falta,
                piso=losa["piso"],
                punto=_centro(losa["contorno"]),
                rotulo=rotulo,
            )
        )
    for pv in pred.vigas:
        if not pv.hecha:
            continue
        v = mf.elemento("vigas", pv.id)
        b, h = pv.actual
        falta = pv.h > h
        como = f"{APOYOS.get(pv.apoyos, pv.apoyos)}, ℓ {rotulos.coma(pv.luz, 2)} m"
        salida.append(
            Fila(
                "vigas",
                pv.id,
                nombre_elemento("vigas", v),
                "Viga",
                como,
                _medidas(b, h),
                f"h {pv.h_minima:.0f}",
                _medidas(pv.b, pv.h),
                pv.cita,
                falta=falta,
                piso=v["piso"],
                punto=_centro([v["p1"], v["p2"]]),
                rotulo=(
                    f"{_medidas(b, h)} < h mín {pv.h_minima:.0f}"
                    if falta
                    else f"h mín {pv.h_minima:.0f}"
                ),
            )
        )
    for pc in pred.columnas:
        if not pc.tramos:
            continue
        c = mf.elemento("columnas", pc.id)
        s = secciones[c["seccion"]]
        lado_actual = float(s["d"]) if s["forma"] == "circular" else min(s["b"], s["h"])
        t = pc.tramos[0]  # el de abajo: el que más carga
        circular = pc.forma == "circular"
        actual = f"ø {_cm(lado_actual)}" if circular else _medidas(s["b"], s["h"])
        propuesta = f"ø {_cm(t.lado)}" if circular else _medidas(t.lado, t.lado)
        falta, sobra = t.lado > lado_actual, t.lado < lado_actual
        como = f"A trib. {rotulos.coma(t.area, 1)} m², Pu {t.pu:.0f} kN"
        rotulo = (
            f"{actual} < {propuesta}"
            if falta
            else f"{actual} · alcanza {propuesta}"
            if sobra
            else ""
        )
        salida.append(
            Fila(
                "columnas",
                pc.id,
                nombre_elemento("columnas", c),
                "Columna",
                como,
                actual,
                f"Ag {t.ag / 100:.0f} cm²",
                propuesta + (" ↓" if sobra else ""),
                pc.cita,
                falta=falta,
                sobra=sobra,
                piso=c["hasta"],
                punto=(float(c["punto"][0]), float(c["punto"][1])),
                rotulo=rotulo,
            )
        )
    cambian = [f for f in salida if f.falta or f.sobra]
    cambian.sort(key=lambda f: (not f.falta, ("losas", "vigas", "columnas").index(f.lista)))
    avisos = [Fila("", k, a, "", "", "", "", "", "") for k, a in enumerate(pred.avisos)]
    return cambian + avisos


def por_elemento(lista: list[Fila]) -> dict[tuple[str, int], Fila]:
    """Las filas de los elementos (no los avisos), por ``(lista, id)``; incluye solo
    las que la planta marca."""
    return {(f.lista, f.id): f for f in lista if f.lista}


def titulo(n: int | None) -> str:
    """Título de la pestaña: con la cantidad de filas si se conoce y hay alguna."""
    return "Predimensionado" + (f" ({n})" if n else "")


class PanelPredimensionado(QWidget):
    """Tabla de propuestas del predimensionado, con casilla y *Ver* por fila."""

    #: Cuántas filas tiene la pestaña (para su título).
    contado = Signal(int)
    #: Cuántas propuestas están marcadas (para *Aplicar propuestas (N)*).
    marcadas_cambiadas = Signal(int)
    #: Ver una propuesta: punto ``(x, y)`` de la planta a acercar.
    ver = Signal(float, float)

    #: Para :class:`~nervi.gui.edificio.TablasEdificio`, que identifica sus páginas así.
    lista = "predimensionado"

    def __init__(self, estado: EstadoEdificio) -> None:
        super().__init__()
        self.estado = estado
        self.filas: list[Fila] = []
        self._clave: object = None
        self.tabla = QTableWidget(0, len(COLUMNAS))
        self.tabla.setHorizontalHeaderLabels(COLUMNAS)
        self.tabla.verticalHeader().hide()
        self.tabla.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tabla.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.tabla.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        cab = self.tabla.horizontalHeader()
        cab.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        cab.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        cab.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        cab.setSectionResizeMode(len(COLUMNAS) - 1, QHeaderView.ResizeMode.Fixed)
        self.tabla.setColumnWidth(0, 32)
        self.tabla.setColumnWidth(1, 120)
        self.tabla.setColumnWidth(7, 220)
        self.tabla.setColumnWidth(len(COLUMNAS) - 1, 40)
        self.tabla.cellDoubleClicked.connect(lambda fila, _c: self.ver_fila(fila))
        self.tabla.itemChanged.connect(self._casilla)
        self.lbl_vacio = QLabel("Todo cumple el predimensionado")
        self.lbl_vacio.setObjectName("tenue")
        self.lbl_vacio.setAlignment(Qt.AlignmentFlag.AlignCenter)
        capa = QVBoxLayout(self)
        capa.setContentsMargins(10, 6, 10, 6)
        capa.setSpacing(6)
        capa.addWidget(self.tabla)
        capa.addWidget(self.lbl_vacio)
        estado.cambiado.connect(self._modelo_cambiado)

    def _modelo_cambiado(self) -> None:
        if self.isVisible() or self.estado.ver_predim:
            self.actualizar()

    def showEvent(self, evento: QShowEvent) -> None:
        super().showEvent(evento)
        self.actualizar()

    def actualizar(self) -> None:
        """Vuelve a armar las filas si el predimensionado cambió."""
        pred = self.estado.predimensionado()
        if pred is self._clave:
            return
        self._clave = pred
        mf = self.estado.modelo()
        self.filas = filas(mf, pred) if pred is not None else []
        self._llenar()
        self.contado.emit(len(self.filas))
        self.marcadas_cambiadas.emit(len(self.marcadas()))

    def _llenar(self) -> None:
        escala = self.devicePixelRatioF()
        aviso = QIcon(iconos.pixmap("aviso", estilo.actual.aviso_texto, 14, escala))
        self.tabla.blockSignals(True)
        self.tabla.setRowCount(len(self.filas))
        for k, f in enumerate(self.filas):
            casilla = QTableWidgetItem()
            if f.lista:
                casilla.setFlags(
                    Qt.ItemFlag.ItemIsEnabled
                    | Qt.ItemFlag.ItemIsUserCheckable
                    | Qt.ItemFlag.ItemIsSelectable
                )
                casilla.setCheckState(Qt.CheckState.Checked if f.falta else Qt.CheckState.Unchecked)
            else:
                casilla = QTableWidgetItem(aviso, "")
                casilla.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
            self.tabla.setItem(k, 0, casilla)
            textos = (f.nombre, f.tipo, f.como, f.actual, f.minimo, f.propuesta, f.cita)
            color = (
                estilo.actual.negativo
                if f.falta
                else estilo.actual.texto_3
                if f.sobra
                else estilo.actual.aviso_texto
                if not f.lista
                else estilo.actual.texto
            )
            for c, texto in enumerate(textos, start=1):
                item = QTableWidgetItem(texto)
                if c in (5, 6) or (not f.lista and c == 1):
                    item.setForeground(QColor(color))
                if c == 7:
                    item.setForeground(QColor(estilo.actual.acento))
                self.tabla.setItem(k, c, item)
            if f.lista or f.punto is not None:
                boton = QToolButton()
                boton.setObjectName("herramienta")
                boton.setProperty("icono", "encuadrar")
                boton.setIcon(iconos.qicon("encuadrar", estilo.actual, 16, escala))
                boton.setToolTip("Ver en la planta")
                boton.setAutoRaise(True)
                boton.clicked.connect(lambda _=False, fila=k: self.ver_fila(fila))
                self.tabla.setCellWidget(k, len(COLUMNAS) - 1, boton)
            else:
                self.tabla.removeCellWidget(k, len(COLUMNAS) - 1)
            # Un aviso ocupa la fila entera, después del ícono.
            ancho = len(COLUMNAS) - 1 if not f.lista else 1
            if self.tabla.columnSpan(k, 1) != ancho:
                self.tabla.setSpan(k, 1, 1, ancho)
        self.tabla.blockSignals(False)
        vacio = not self.filas
        self.tabla.setVisible(not vacio)
        self.lbl_vacio.setVisible(vacio)

    def repintar(self) -> None:
        """Vuelve a armar las filas con los colores del tema actual."""
        self._llenar()

    def _casilla(self, item: QTableWidgetItem) -> None:
        if item.column() == 0:
            self.marcadas_cambiadas.emit(len(self.marcadas()))

    def marcadas(self) -> list[tuple[str, int]]:
        """Los elementos ``(lista, id)`` con la casilla marcada."""
        salida = []
        for k, f in enumerate(self.filas):
            item = self.tabla.item(k, 0)
            if f.lista and item is not None and item.checkState() == Qt.CheckState.Checked:
                salida.append((f.lista, f.id))
        return salida

    def marcar(self, lista: str, id: int, marcada: bool) -> None:
        for k, f in enumerate(self.filas):
            if (f.lista, f.id) == (lista, id):
                item = self.tabla.item(k, 0)
                if item is not None:
                    item.setCheckState(
                        Qt.CheckState.Checked if marcada else Qt.CheckState.Unchecked
                    )

    def ver_fila(self, fila: int) -> None:
        """Va al piso del elemento, lo elige, marca el punto y lo acerca."""
        if not 0 <= fila < len(self.filas):
            return
        f = self.filas[fila]
        self.tabla.selectRow(fila)
        if not f.lista:
            return
        if f.piso is not None:
            self.estado.ir_a_piso(f.piso)
        if f.punto is not None:
            self.estado.marcar(f.punto)
        self.estado.elegir(f.lista, f.id)
        if f.punto is not None:
            self.ver.emit(*f.punto)

    def aplicar(self) -> bool:
        """Aplica las propuestas marcadas en un solo Ctrl+Z."""
        pred = self.estado.predimensionado()
        elegidas = self.marcadas()
        if pred is None or not elegidas:
            return False
        n = len(elegidas)
        return self.estado.aplicar(
            lambda mf: aplicar(mf, pred, solo=elegidas),
            f"Aplicar {n} propuesta{'s' * (n != 1)} del predimensionado",
        )
