# SPDX-License-Identifier: GPL-3.0-or-later
"""Ventana emergente *Grilla de ejes* (Idea 5, M14).

Arma la grilla de ejes de replanteo en un paso: cantidad, separaciones y primer
nombre de los ejes verticales (letras) y horizontales (números), origen y vuelo.
Mientras se escribe, la planta muestra los ejes nuevos punteados
(:meth:`nervi.gui.dibujo.DibujoEdificio.mostrar_ejes`). *Aceptar* los agrega con
:meth:`nervi.fisico.ModeloFisico.agregar_grilla` en un solo Ctrl+Z; *Cancelar* no
cambia nada (patrón P3 de ``docs/interfaz.md``).
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QBoxLayout,
    QDialog,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ..generacion import ejes_grilla, letras
from . import estilo
from .edificio import _caja

if TYPE_CHECKING:
    from .dibujo import DibujoEdificio


def separaciones(texto: str, cantidad: int) -> list[float]:
    """Las separaciones entre ``cantidad`` ejes escritas en ``texto``: números separados
    por espacios, «;» o «·», con coma o punto decimal, y ``n*s`` para repetir. Un solo
    valor se repite en todos los vanos.

    >>> separaciones("4,5", 4)
    [4.5, 4.5, 4.5]
    >>> separaciones("3*4.5 2,5", 5)
    [4.5, 4.5, 4.5, 2.5]
    """
    vanos = cantidad - 1
    if vanos <= 0:
        return []
    valores: list[float] = []
    for parte in re.split(r"[\s;·]+", texto.strip()):
        if not parte:
            continue
        veces, _, valor = parte.rpartition("*")
        try:
            v = float(valor.replace(",", "."))
            n = int(veces) if veces else 1
        except ValueError:
            raise ValueError(f"«{parte}» no es una separación") from None
        valores += [v] * n
    if len(valores) == 1:
        valores *= vanos
    if len(valores) != vanos:
        raise ValueError(f"{cantidad} ejes tienen {vanos} separaciones, no {len(valores)}")
    return valores


def nombres(primero: str, cantidad: int) -> list[str] | None:
    """``cantidad`` nombres seguidos desde ``primero`` (letras o número); ``None`` si
    ``primero`` está vacío (los elige la grilla, salteando los usados)."""
    primero = primero.strip()
    if not primero:
        return None
    if primero.isdigit():
        return [str(int(primero) + k) for k in range(cantidad)]
    if primero.isalpha():
        todas = letras()
        for n in todas:
            if n == primero.upper():
                return [n] + [next(todas) for _ in range(cantidad - 1)]
    raise ValueError("el primer nombre es una letra (A, B…) o un número (1, 2…)")


class DialogoGrilla(QDialog):
    """Grilla de ejes en un paso, con vista previa en la planta."""

    def __init__(self, dibujo: DibujoEdificio, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.dibujo = dibujo
        self.estado = dibujo.estado
        mf = self.estado.modelo()
        self.unidad = mf.longitud
        self.setWindowTitle("Grilla de ejes")
        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(0, 0, 0, 0)
        raiz.setSpacing(0)
        cabecera = estilo.nombrado(QWidget(), "barra")
        cabecera.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        c = QHBoxLayout(cabecera)
        c.setContentsMargins(16, 10, 16, 10)
        c.addWidget(estilo.nombrado(QLabel("Grilla de ejes"), "titulo"))
        c.addStretch()
        raiz.addWidget(cabecera)

        medio = QVBoxLayout()
        medio.setContentsMargins(16, 14, 16, 14)
        medio.setSpacing(12)
        hay = len(mf.lista("ejes"))
        self.cant_x, self.sep_x, self.nom_x = self._direccion(medio, "Ejes verticales (letras)")
        self.cant_y, self.sep_y, self.nom_y = self._direccion(medio, "Ejes horizontales (números)")
        if not hay:
            self.nom_x.setPlaceholderText("A")
            self.nom_y.setPlaceholderText("1")
        f = QFormLayout()
        f.setHorizontalSpacing(14)
        f.setVerticalSpacing(8)
        self.origen_x, self.origen_y, self.vuelo = (self._largo() for _ in range(3))
        self.vuelo.setMinimum(0.0)
        self.vuelo.setValue(1.0 if self.unidad == "m" else 100.0 if self.unidad == "cm" else 1000.0)
        fila = QHBoxLayout()
        fila.addWidget(self.origen_x)
        fila.addWidget(self.origen_y)
        f.addRow("Origen (x, y)", fila)
        f.addRow("Vuelo", self.vuelo)
        medio.addWidget(_caja("Ubicación", f))
        self.lbl_error = estilo.nombrado(QLabel(), "aviso")
        self.lbl_error.setWordWrap(True)
        self.lbl_error.hide()
        medio.addWidget(self.lbl_error)
        raiz.addLayout(medio, 1)

        pie = estilo.nombrado(QWidget(), "pie_ajustes")
        pie.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        p = QHBoxLayout(pie)
        p.setContentsMargins(16, 10, 16, 10)
        self.lbl_resumen = estilo.nombrado(QLabel(), "tenue")
        p.addWidget(self.lbl_resumen)
        p.addStretch()
        cancelar = estilo.nombrado(QPushButton("Cancelar"), "fantasma")
        self.aceptar = estilo.nombrado(QPushButton("Aceptar"), "primario")
        cancelar.clicked.connect(self.reject)
        self.aceptar.clicked.connect(self._aplicar)
        p.addWidget(cancelar)
        p.addWidget(self.aceptar)
        raiz.addWidget(pie)
        for cant in (self.cant_x, self.cant_y):
            cant.valueChanged.connect(self._previa)
        for texto in (self.sep_x, self.sep_y, self.nom_x, self.nom_y):
            texto.textChanged.connect(self._previa)
        for largo in (self.origen_x, self.origen_y, self.vuelo):
            largo.valueChanged.connect(self._previa)
        self.finished.connect(lambda _: self.dibujo.mostrar_ejes([]))
        self._previa()

    def _largo(self) -> QDoubleSpinBox:
        s = QDoubleSpinBox(decimals=2, minimum=-1e6, maximum=1e6)
        s.setSuffix(f" {self.unidad}")
        return s

    def _direccion(self, capa: QBoxLayout, titulo: str) -> tuple[QSpinBox, QLineEdit, QLineEdit]:
        f = QFormLayout()
        f.setHorizontalSpacing(14)
        f.setVerticalSpacing(8)
        cantidad = QSpinBox(minimum=1, maximum=200, value=4)
        sep = QLineEdit("5" if self.unidad == "m" else "500" if self.unidad == "cm" else "5000")
        sep.setToolTip(
            "Separaciones entre ejes: un valor para todos, o uno por vano (4,5 3,25) "
            "y n*s para repetir"
        )
        nombre = QLineEdit()
        nombre.setPlaceholderText("Automático")
        nombre.setToolTip("Primer nombre; vacío: el siguiente libre")
        f.addRow("Cantidad", cantidad)
        f.addRow(f"Separaciones [{self.unidad}]", sep)
        f.addRow("Primer nombre", nombre)
        capa.addWidget(_caja(titulo, f))
        return cantidad, sep, nombre

    def opciones(self) -> dict:
        """Los argumentos de :meth:`~nervi.fisico.ModeloFisico.agregar_grilla`; lanza
        ``ValueError`` si algo no se entiende."""
        nx, ny = self.cant_x.value(), self.cant_y.value()
        return {
            "separaciones_x": separaciones(self.sep_x.text(), nx),
            "separaciones_y": separaciones(self.sep_y.text(), ny),
            "origen": (self.origen_x.value(), self.origen_y.value()),
            "vuelo": self.vuelo.value(),
            "nombres_x": nombres(self.nom_x.text(), nx),
            "nombres_y": nombres(self.nom_y.text(), ny),
        }

    def _previa(self) -> None:
        try:
            o = self.opciones()
            ejes = ejes_grilla(self.estado.modelo(), **o)
        except ValueError as e:
            self.dibujo.mostrar_ejes([])
            self.lbl_error.setText(f"✕ {e}")
            self.lbl_error.show()
            self.aceptar.setEnabled(False)
            self.lbl_resumen.clear()
            return
        self.lbl_error.hide()
        self.aceptar.setEnabled(True)
        self.dibujo.mostrar_ejes(ejes)
        nx = len(o["separaciones_x"]) + 1
        ny = len(o["separaciones_y"]) + 1
        self.lbl_resumen.setText(f"{nx + ny} ejes nuevos · un solo Ctrl+Z")

    def _aplicar(self) -> None:
        try:
            o = self.opciones()
        except ValueError:
            return
        if self.estado.aplicar(lambda mf: mf.agregar_grilla(**o), "Grilla de ejes"):
            self.accept()
