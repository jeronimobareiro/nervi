# SPDX-License-Identifier: GPL-3.0-or-later
"""Pestaña *Revisión de geometría* de las tablas del edificio (Idea 5: M32 y M33).

Lista los problemas que da :func:`nervi.revision_geometria.revisar` (nudos cercanos,
elementos superpuestos o muy cortos, columnas sin apoyo y losas sin cerrar), con un
botón *Ver* por fila que va al piso, elige el elemento, marca el punto en la planta y
lo acerca. En la esquina de la pestaña van la tolerancia y *Fusionar N nudos
cercanos*, que es un solo cambio (un Ctrl+Z).

La revisión se hace solo cuando la pestaña se ve y el modelo cambió desde la última:
en un edificio grande no pesa en cada edición.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QIcon, QShowEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDoubleSpinBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .. import revision_geometria as rg
from ..fisico import ModeloFisico
from . import estilo, iconos

if TYPE_CHECKING:
    from .edificio import EstadoEdificio

#: Íconos del catálogo que usa la pestaña: Fusionar, Ver y el aviso de cada fila.
ICONOS = ("fusionar", "encuadrar", "aviso")
#: Encabezados de la tabla; la última columna lleva el botón *Ver*.
COLUMNAS = ("Problema", "Elementos", "Detalle", "")


def _nombre(mf: ModeloFisico, lista: str, id: int) -> str:
    from .edificio import nombre_elemento

    try:
        return nombre_elemento(lista, mf.elemento(lista, id))
    except KeyError:
        return f"{lista} {id}"


def titulo(n: int | None) -> str:
    """Título de la pestaña: con la cantidad de problemas si se conoce y hay alguno."""
    return "Revisión de geometría" + (f" ({n})" if n else "")


class EsquinaRevision(QWidget):
    """Tolerancia y *Fusionar N nudos cercanos*, en la esquina de la barra de pestañas."""

    def __init__(self) -> None:
        super().__init__()
        capa = QHBoxLayout(self)
        capa.setContentsMargins(0, 2, 8, 2)
        capa.setSpacing(6)
        self.lbl_tol = estilo.nombrado(QLabel("Tolerancia"), "tenue")
        self.tolerancia = QDoubleSpinBox()
        self.tolerancia.setDecimals(3)
        self.tolerancia.setRange(0.0, 1e6)
        self.tolerancia.setKeyboardTracking(False)
        self.tolerancia.setFixedWidth(110)
        self.tolerancia.setToolTip("Puntos a menos de esta distancia se consideran el mismo nudo")
        self.fusionar = QPushButton()
        self.fusionar.setProperty("icono", "fusionar")
        self.fusionar.setToolTip(
            "Junta en un punto los nudos a menos de la tolerancia (Ctrl+Z lo deshace)"
        )
        capa.addWidget(self.lbl_tol)
        capa.addWidget(self.tolerancia)
        capa.addWidget(self.fusionar)

    def showEvent(self, evento: QShowEvent) -> None:
        super().showEvent(evento)
        escala = self.devicePixelRatioF()
        self.fusionar.setIcon(iconos.qicon("fusionar", estilo.actual, 16, escala))

    def poner_cantidad(self, n: int) -> None:
        self.fusionar.setText(
            f"Fusionar {n} nudo{'s' if n != 1 else ''} cercano{'s' if n != 1 else ''}"
        )
        self.fusionar.setEnabled(n > 0)


class PanelRevision(QWidget):
    """Tabla de problemas de geometría del edificio, con *Ver* por fila."""

    #: El número de problemas cambió (para el título de la pestaña).
    contado = Signal(int)
    #: Ver un problema: punto ``(x, y)`` de la planta a acercar.
    ver = Signal(float, float)

    #: Para :class:`~nervi.gui.edificio.TablasEdificio`, que identifica sus páginas así.
    lista = "revision"

    def __init__(self, estado: EstadoEdificio) -> None:
        super().__init__()
        self.estado = estado
        self.problemas: list[rg.Problema] = []
        #: El modelo (en JSON) de la última revisión; ``None``: hay que revisar.
        self._revisado: str | None = None
        self._tol_unidad: str | None = None
        self.esquina = EsquinaRevision()
        self.esquina.tolerancia.valueChanged.connect(self._tolerancia_cambiada)
        self.esquina.fusionar.clicked.connect(self.fusionar)
        self.tabla = QTableWidget(0, len(COLUMNAS))
        self.tabla.setHorizontalHeaderLabels(COLUMNAS)
        self.tabla.verticalHeader().hide()
        self.tabla.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tabla.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.tabla.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        cab = self.tabla.horizontalHeader()
        cab.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        cab.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        cab.setSectionResizeMode(3, QHeaderView.ResizeMode.Fixed)
        self.tabla.setColumnWidth(0, 220)
        self.tabla.setColumnWidth(1, 200)
        self.tabla.setColumnWidth(3, 40)
        self.tabla.cellDoubleClicked.connect(lambda fila, _c: self.ver_problema(fila))
        self.lbl_vacio = estilo.nombrado(QLabel("Sin problemas de geometría"), "tenue")
        self.lbl_vacio.setAlignment(Qt.AlignmentFlag.AlignCenter)
        capa = QVBoxLayout(self)
        capa.setContentsMargins(10, 6, 10, 6)
        capa.setSpacing(6)
        capa.addWidget(self.tabla)
        capa.addWidget(self.lbl_vacio)
        estado.cambiado.connect(self._modelo_cambiado)

    # -- revisión -----------------------------------------------------------------
    def _modelo_cambiado(self) -> None:
        if self.isVisible():
            self.actualizar()

    def showEvent(self, evento: QShowEvent) -> None:
        super().showEvent(evento)
        self.actualizar()

    def _tolerancia(self, mf: ModeloFisico) -> float:
        """La tolerancia del campo; al abrir o al cambiar de unidad, la de omisión."""
        if self._tol_unidad != mf.longitud:
            self._tol_unidad = mf.longitud
            campo = self.esquina.tolerancia
            campo.blockSignals(True)
            campo.setSuffix(f" {mf.longitud}")
            campo.setSingleStep(rg.tolerancia_por_omision(mf))
            campo.setValue(rg.tolerancia_por_omision(mf))
            campo.blockSignals(False)
        return self.esquina.tolerancia.value()

    def _tolerancia_cambiada(self) -> None:
        self._revisado = None
        self.actualizar()

    def actualizar(self, forzar: bool = False) -> None:
        """Revisa el modelo si cambió desde la última vez (o si ``forzar``)."""
        mf = self.estado.modelo()
        tol = self._tolerancia(mf)
        clave = f"{tol!r}|{mf.a_json()}"
        if clave == self._revisado and not forzar:
            return
        self._revisado = clave
        self.problemas = rg.revisar(mf, tol)
        self.esquina.poner_cantidad(rg.nudos_a_fusionar(mf, tol))
        self._llenar(mf)
        self.contado.emit(len(self.problemas))

    def _llenar(self, mf: ModeloFisico) -> None:
        escala = self.devicePixelRatioF()
        icono = QIcon(iconos.pixmap("aviso", estilo.AVISO_TEXTO, 14, escala))
        self.tabla.setRowCount(len(self.problemas))
        for fila, pr in enumerate(self.problemas):
            nombre = QTableWidgetItem(icono, pr.nombre)
            nombre.setForeground(QColor(estilo.AVISO_TEXTO))
            elementos = " · ".join(_nombre(mf, lista, id) for lista, id in pr.elementos)
            detalle = QTableWidgetItem(pr.detalle)
            detalle.setForeground(QColor(estilo.TEXTO_2))
            self.tabla.setItem(fila, 0, nombre)
            self.tabla.setItem(fila, 1, QTableWidgetItem(elementos))
            self.tabla.setItem(fila, 2, detalle)
            boton = estilo.nombrado(QToolButton(), "herramienta")
            boton.setProperty("icono", "encuadrar")
            boton.setIcon(iconos.qicon("encuadrar", estilo.actual, 16, escala))
            boton.setToolTip("Ver en la planta")
            boton.setAutoRaise(True)
            boton.clicked.connect(lambda _=False, f=fila: self.ver_problema(f))
            self.tabla.setCellWidget(fila, 3, boton)
        vacio = not self.problemas
        self.tabla.setVisible(not vacio)
        self.lbl_vacio.setVisible(vacio)

    def repintar(self) -> None:
        """Vuelve a armar las filas con los colores del tema actual."""
        self._llenar(self.estado.modelo())

    # -- acciones -------------------------------------------------------------------
    def ver_problema(self, fila: int) -> None:
        """Va al piso del problema, elige su primer elemento, marca el punto y lo acerca."""
        if not 0 <= fila < len(self.problemas):
            return
        pr = self.problemas[fila]
        self.tabla.selectRow(fila)
        if pr.piso is not None:
            self.estado.ir_a_piso(pr.piso)
        self.estado.marcar(pr.punto)
        lista, id = pr.elementos[0]
        self.estado.elegir(lista, id)
        self.ver.emit(float(pr.punto[0]), float(pr.punto[1]))

    def fusionar(self) -> None:
        tol = self.esquina.tolerancia.value()
        self.estado.aplicar(lambda mf: mf.fusionar_nudos(tol), "Fusionar nudos cercanos")
