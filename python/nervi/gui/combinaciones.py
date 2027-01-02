# SPDX-License-Identifier: GPL-3.0-or-later
"""Ventana emergente *Combinaciones del edificio* (tarea U5, etapa Cargas).

Edita las combinaciones con que se calcula el edificio (``edificio.json`` →
``combinaciones``, ``docs/formato-nrv.md`` §4g), según la muestra aprobada el
22/12/2026 (carpeta del proyecto ``gui/vinculos-combinaciones/``):

- **Origen:** *De la norma* (las que genera la norma de cargas activa, de solo
  lectura) o *Propias* (reemplazan a las de la norma y se guardan con el proyecto).
- **Tabla:** nombre, estado (resistencia o servicio) y un factor por cada caso del
  edificio; una celda vacía no suma el caso.
- Agregar, Duplicar, Subir, Bajar, Quitar y *Traer las de la norma*.

Trabaja sobre una copia (patrón P3): *Aplicar* y *Aceptar* llevan todo al proyecto
como un solo Ctrl+Z (``Proyecto.editar_edificio``), *Cancelar* no cambia nada. Un
valor inválido deja el motivo en el pie y no cambia nada (P7). La masa del análisis
modal, que va en el mismo módulo, no se toca acá (U6).
"""

from __future__ import annotations

import copy
from collections.abc import Callable
from typing import TYPE_CHECKING, TypeVar

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .. import formato, normas
from ..formato.errores import FormatoError
from . import estilo, iconos
from .edificio import _caja

if TYPE_CHECKING:
    from PySide6.QtGui import QIcon

    from .sesion import Sesion

_W = TypeVar("_W", bound=QWidget)

#: Íconos del catálogo que usa la ventana (``docs/iconos.md``).
ICONOS = ("combinaciones", "norma", "tabla", "agregar", "copiar", "subir", "bajar", "borrar")
#: Estados de una combinación: valor del ``.nrv`` y nombre en la tabla.
ESTADOS = (("resistencia", "Resistencia"), ("servicio", "Servicio"))
#: Nombre de la combinación que agrega *Agregar* (con un número si ya está).
NUEVA = "Nueva combinación"


def _con_nombre(w: _W, nombre: str) -> _W:
    """``w`` con su nombre de objeto (el estilo de ``estilo.py`` lo usa)."""
    w.setObjectName(nombre)
    return w


def _numero(texto: str) -> float:
    return float(texto.strip().replace(",", ".").replace("−", "-"))


def _texto(v: float) -> str:
    return f"{v:g}".replace(".", ",")


def leer_filas(filas: list[tuple[str, str, dict[str, str]]]) -> list[dict]:
    """Las combinaciones de ``edificio.json`` a partir de lo escrito en la tabla: por
    fila, ``(nombre, estado, {caso: texto del factor})``. Una celda vacía no suma el
    caso. Lanza ``ValueError`` con el motivo y la fila si algo no vale.

    >>> leer_filas([("1,2D + 1,6L", "resistencia", {"D": "1,2", "L": "1.6", "S": ""})])
    [{'nombre': '1,2D + 1,6L', 'factores': {'D': 1.2, 'L': 1.6}}]
    """
    salida: list[dict] = []
    nombres: set[str] = set()
    for k, (nombre, estado, textos) in enumerate(filas, start=1):
        nombre = nombre.strip()
        donde = f"Fila {k}" + (f" «{nombre}»" if nombre else "")
        if not nombre:
            raise ValueError(f"{donde}: falta el nombre")
        if nombre in nombres:
            raise ValueError(f"{donde}: el nombre está repetido")
        if nombre in formato.edificio.CASOS:
            raise ValueError(f"{donde}: no puede llamarse como un caso")
        nombres.add(nombre)
        factores: dict[str, float] = {}
        for caso, texto in textos.items():
            if not texto.strip():
                continue
            try:
                factores[caso] = _numero(texto)
            except ValueError:
                raise ValueError(f"{donde}: el factor de {caso} no es un número") from None
        if not factores:
            raise ValueError(f"{donde}: falta al menos un factor")
        c: dict = {"nombre": nombre, "factores": factores}
        if estado != "resistencia":
            c["estado"] = estado
        salida.append(c)
    return salida


class DialogoCombinaciones(QDialog):
    """Ventana *Combinaciones del edificio* sobre una copia (patrón P3)."""

    #: Las combinaciones cambiaron en el proyecto (con el texto para la barra de estado).
    aplicada = Signal(str)

    def __init__(self, sesion: Sesion, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.sesion = sesion
        self.norma = normas.activas(sesion.diseno)["cargas"].id
        self.cita = normas.cita_caso(self.norma, "combinaciones")
        self.de_norma = sesion.combinaciones_norma_edificio()
        propias = sesion.edificio.get("combinaciones")
        self.origen = "norma" if propias is None else "propias"
        #: Las propias en edición: ``(nombre, estado, factores)``.
        self.propias: list[tuple[str, str, dict[str, float]]] = [
            (c["nombre"], c.get("estado", "resistencia"), dict(c["factores"]))
            for c in (propias or [])
        ]
        usados = {caso for _, _, f in self.propias for caso in f}
        self.casos = list(sesion.casos_edificio())
        self.casos += [c for c in formato.edificio.CASOS if c in usados and c not in self.casos]
        # El sismo de diseño (E) tiene su columna si el edificio lo tiene o si se usa.
        if sesion.sismo is not None or formato.edificio.CASO_SISMO in usados:
            self.casos.append(formato.edificio.CASO_SISMO)
        self.setWindowTitle("Combinaciones del edificio")
        self.setMinimumSize(760, 520)
        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(0, 0, 0, 0)
        raiz.setSpacing(0)
        raiz.addWidget(self._cabecera())
        cuerpo = QVBoxLayout()
        cuerpo.setContentsMargins(16, 14, 16, 14)
        cuerpo.setSpacing(10)
        cuerpo.addWidget(self._origen())
        cuerpo.addLayout(self._barra())
        self.tabla = QTableWidget(0, 2 + len(self.casos))
        self.tabla.setHorizontalHeaderLabels(["Nombre", "Estado", *self.casos])
        self.tabla.verticalHeader().setVisible(False)
        self.tabla.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.tabla.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        cabeza = self.tabla.horizontalHeader()
        cabeza.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        cabeza.setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        self.tabla.setColumnWidth(1, 124)
        for j in range(2, 2 + len(self.casos)):
            cabeza.setSectionResizeMode(j, QHeaderView.ResizeMode.Fixed)
            self.tabla.setColumnWidth(j, 58)
        self.tabla.itemSelectionChanged.connect(self._botones)
        cuerpo.addWidget(self.tabla, 1)
        raiz.addLayout(cuerpo, 1)
        raiz.addWidget(self._pie())
        self._llenar()

    # -- armado -------------------------------------------------------------------
    def _icono(self, clave: str) -> QIcon:
        return iconos.qicon(clave, estilo.actual, 16, self.devicePixelRatioF())

    def _cabecera(self) -> QWidget:
        cab = _con_nombre(QWidget(), "barra")
        cab.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        c = QHBoxLayout(cab)
        c.setContentsMargins(16, 10, 16, 10)
        icono = QLabel()
        icono.setPixmap(
            iconos.pixmap("combinaciones", estilo.actual.acento, 20, self.devicePixelRatioF())
        )
        c.addWidget(icono)
        c.addWidget(_con_nombre(QLabel("Combinaciones del edificio"), "titulo"))
        c.addWidget(_con_nombre(QLabel(f"Casos: {', '.join(self.casos)}"), "etiqueta"))
        c.addStretch()
        return cab

    def _origen(self) -> QWidget:
        capa = QVBoxLayout()
        fila = QHBoxLayout()
        grupo = _con_nombre(QWidget(), "grupo")
        g = QHBoxLayout(grupo)
        g.setContentsMargins(2, 2, 2, 2)
        g.setSpacing(2)
        self.b_norma = _con_nombre(
            QPushButton(f"De la norma · {self.norma} {self.cita}".strip()), "segmento"
        )
        self.b_propias = _con_nombre(QPushButton("Propias"), "segmento")
        for b, clave, origen in (
            (self.b_norma, "norma", "norma"),
            (self.b_propias, "tabla", "propias"),
        ):
            b.setCheckable(True)
            b.setAutoExclusive(True)
            b.setIcon(self._icono(clave))
            b.clicked.connect(lambda _=False, o=origen: self.poner_origen(o))
            g.addWidget(b)
        fila.addWidget(grupo)
        fila.addStretch()
        capa.addLayout(fila)
        self.lbl_origen = _con_nombre(QLabel(), "tenue")
        self.lbl_origen.setWordWrap(True)
        capa.addWidget(self.lbl_origen)
        return _caja("Origen", capa)

    def _barra(self) -> QHBoxLayout:
        barra = QHBoxLayout()
        barra.setSpacing(4)
        self.b_agregar = self._boton("agregar", "Agregar una combinación", self.agregar)
        self.b_duplicar = self._boton("copiar", "Duplicar la elegida", self.duplicar)
        self.b_subir = self._boton("subir", "Subir la elegida", lambda: self.mover(-1))
        self.b_bajar = self._boton("bajar", "Bajar la elegida", lambda: self.mover(1))
        self.b_quitar = self._boton("borrar", "Quitar la elegida", self.quitar)
        for b in (self.b_agregar, self.b_duplicar, self.b_subir, self.b_bajar, self.b_quitar):
            barra.addWidget(b)
        barra.addSpacing(10)
        self.b_traer = QPushButton("Traer las de la norma")
        self.b_traer.setIcon(self._icono("norma"))
        self.b_traer.setToolTip(
            f"Agrega al final las {len(self.de_norma)} combinaciones de {self.norma}, "
            "para partir de ellas"
        )
        self.b_traer.clicked.connect(self.traer_norma)
        barra.addWidget(self.b_traer)
        barra.addStretch()
        barra.addWidget(_con_nombre(QLabel("Factor de cada caso; vacío no lo suma"), "tenue"))
        return barra

    def _boton(self, icono: str, ayuda: str, accion: Callable[[], object]) -> QPushButton:
        b = _con_nombre(QPushButton(), "segmento")
        b.setIcon(self._icono(icono))
        b.setToolTip(ayuda)
        b.setAccessibleName(ayuda)
        b.clicked.connect(accion)
        return b

    def _pie(self) -> QWidget:
        pie = _con_nombre(QWidget(), "pie_ajustes")
        pie.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        p = QHBoxLayout(pie)
        p.setContentsMargins(16, 10, 16, 10)
        p.addWidget(
            _con_nombre(
                QLabel("Enter acepta · Esc cancela · Ctrl+Z deshace todo el cambio"), "tenue"
            )
        )
        p.addStretch()
        self.lbl_error = _con_nombre(QLabel(), "aviso")
        self.lbl_error.setWordWrap(True)
        self.lbl_error.hide()
        p.addWidget(self.lbl_error)
        p.addSpacing(8)
        cancelar = _con_nombre(QPushButton("Cancelar"), "fantasma")
        self.b_aplicar = QPushButton("Aplicar")
        self.b_aceptar = _con_nombre(QPushButton("Aceptar"), "primario")
        self.b_aceptar.setDefault(True)
        cancelar.clicked.connect(self.reject)
        self.b_aplicar.clicked.connect(self.aplicar)
        self.b_aceptar.clicked.connect(self.aceptar)
        for b in (cancelar, self.b_aplicar, self.b_aceptar):
            p.addWidget(b)
        return pie

    # -- tabla ----------------------------------------------------------------------
    def _llenar(self, elegir: int | None = None) -> None:
        """Pone en la tabla las combinaciones del origen elegido."""
        norma = self.origen == "norma"
        self.b_norma.setChecked(norma)
        self.b_propias.setChecked(not norma)
        self.lbl_origen.setText(
            f"Las genera {self.norma} con los casos del edificio; no se editan. Para "
            "cambiarlas, elegí «Propias»."
            if norma
            else "Propias: reemplazan a las de la norma y se guardan con el proyecto. "
            "Volver a «De la norma» las descarta (con Ctrl+Z se recuperan)."
        )
        filas = [(n, "resistencia", f) for n, f in self.de_norma.items()] if norma else self.propias
        # Qt borra los desplegables reemplazados más tarde (deleteLater): se ocultan ya
        # para que no queden encima de los nuevos hasta entonces.
        for i in range(self.tabla.rowCount()):
            viejo = self.tabla.cellWidget(i, 1)
            if viejo is not None:
                viejo.hide()
        self.tabla.setRowCount(len(filas))
        tenue = estilo.actual.texto_3
        for i, (nombre, estado, factores) in enumerate(filas):
            item = QTableWidgetItem(nombre)
            self.tabla.setItem(i, 0, item)
            combo = QComboBox()
            for valor, texto in ESTADOS:
                combo.addItem(texto, valor)
            combo.setCurrentIndex(combo.findData(estado))
            combo.setEnabled(not norma)
            self.tabla.setCellWidget(i, 1, combo)
            for j, caso in enumerate(self.casos, start=2):
                v = factores.get(caso)
                celda = QTableWidgetItem("" if v is None else _texto(v))
                celda.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.tabla.setItem(i, j, celda)
            if norma:
                for j in range(self.tabla.columnCount()):
                    fija = self.tabla.item(i, j)
                    if fija is not None:
                        fija.setFlags(fija.flags() & ~Qt.ItemFlag.ItemIsEditable)
                        fija.setForeground(QColor(tenue))
        if elegir is not None and 0 <= elegir < len(filas):
            self.tabla.selectRow(elegir)
        self._botones()
        self._error("")

    def _leer_tabla(self) -> list[tuple[str, str, dict[str, str]]]:
        filas = []
        for i in range(self.tabla.rowCount()):
            nombre = self.tabla.item(i, 0)
            combo = self.tabla.cellWidget(i, 1)
            textos = {}
            for j, caso in enumerate(self.casos, start=2):
                celda = self.tabla.item(i, j)
                textos[caso] = celda.text() if celda is not None else ""
            estado = combo.currentData() if isinstance(combo, QComboBox) else "resistencia"
            filas.append((nombre.text() if nombre is not None else "", estado, textos))
        return filas

    def _guardar_tabla(self) -> bool:
        """Lleva lo escrito en la tabla a :attr:`propias`; ``False`` (con el motivo en
        el pie) si algo no vale."""
        if self.origen == "norma":
            return True
        try:
            leidas = leer_filas(self._leer_tabla())
        except ValueError as e:
            self._error(str(e))
            return False
        self.propias = [
            (c["nombre"], c.get("estado", "resistencia"), c["factores"]) for c in leidas
        ]
        return True

    def _crudas(self) -> list[tuple[str, str, dict[str, float]]]:
        """Las filas de la tabla sin validar (para reordenar sin perder lo escrito)."""
        salida = []
        for nombre, estado, textos in self._leer_tabla():
            factores = {}
            for caso, texto in textos.items():
                try:
                    factores[caso] = _numero(texto)
                except ValueError:
                    continue
            salida.append((nombre, estado, factores))
        return salida

    def _elegida(self) -> int | None:
        filas = self.tabla.selectionModel().selectedRows()
        return filas[0].row() if filas else None

    def _botones(self) -> None:
        editable = self.origen == "propias"
        k = self._elegida()
        n = self.tabla.rowCount()
        self.b_agregar.setEnabled(editable)
        self.b_traer.setEnabled(editable)
        self.b_duplicar.setEnabled(editable and k is not None)
        self.b_quitar.setEnabled(editable and k is not None)
        self.b_subir.setEnabled(editable and k is not None and k > 0)
        self.b_bajar.setEnabled(editable and k is not None and k < n - 1)

    def _error(self, texto: str) -> None:
        self.lbl_error.setText(texto)
        self.lbl_error.setVisible(bool(texto))

    def _nombre_libre(self, base: str) -> str:
        usados = {n for n, _, _ in self.propias}
        if base not in usados:
            return base
        k = 2
        while f"{base} ({k})" in usados:
            k += 1
        return f"{base} ({k})"

    # -- acciones -------------------------------------------------------------------
    def poner_origen(self, origen: str) -> None:
        if origen == self.origen:
            return
        if self.origen == "propias":
            self.propias = self._crudas()
        self.origen = origen
        if origen == "propias" and not self.propias:
            # Se parte de las de la norma, que es lo que se venía usando.
            self.propias = [(n, "resistencia", dict(f)) for n, f in self.de_norma.items()]
        self._llenar()

    def agregar(self) -> None:
        self.propias = self._crudas()
        self.propias.append((self._nombre_libre(NUEVA), "resistencia", {}))
        self._llenar(len(self.propias) - 1)
        nueva = self.tabla.item(len(self.propias) - 1, 0)
        if nueva is not None:
            self.tabla.editItem(nueva)

    def duplicar(self) -> None:
        k = self._elegida()
        if k is None:
            return
        self.propias = self._crudas()
        nombre, estado, factores = self.propias[k]
        copia = (self._nombre_libre(f"{nombre} (copia)"), estado, dict(factores))
        self.propias.insert(k + 1, copia)
        self._llenar(k + 1)

    def mover(self, paso: int) -> None:
        k = self._elegida()
        if k is None or not 0 <= k + paso < self.tabla.rowCount():
            return
        self.propias = self._crudas()
        self.propias[k], self.propias[k + paso] = self.propias[k + paso], self.propias[k]
        self._llenar(k + paso)

    def quitar(self) -> None:
        k = self._elegida()
        if k is None:
            return
        self.propias = self._crudas()
        del self.propias[k]
        self._llenar(min(k, len(self.propias) - 1))

    def traer_norma(self) -> None:
        self.propias = self._crudas()
        for n, f in self.de_norma.items():
            self.propias.append((self._nombre_libre(n), "resistencia", dict(f)))
        self._llenar(len(self.propias) - 1)

    def nuevo_edificio(self) -> dict | None:
        """``edificio.json`` con las combinaciones de la ventana (y la masa modal que
        ya tenía), o ``None`` si queda sin datos propios. Lanza ``ValueError`` si algo
        de la tabla no vale."""
        if not self._guardar_tabla():
            raise ValueError(self.lbl_error.text())
        nuevo = copy.deepcopy(self.sesion.edificio)
        if self.origen == "norma":
            nuevo.pop("combinaciones", None)
        else:
            nuevo["combinaciones"] = [
                {"nombre": n, "factores": dict(f), **({} if e == "resistencia" else {"estado": e})}
                for n, e, f in self.propias
            ]
        return nuevo or None

    def aplicar(self) -> bool:
        """Lleva las combinaciones al proyecto (un Ctrl+Z). ``False`` si algo no vale."""
        try:
            nuevo = self.nuevo_edificio()
        except ValueError:
            return False
        if nuevo == (self.sesion.doc.edificio or None):
            return True
        try:
            self.sesion.editar_edificio(nuevo, "Editar las combinaciones del edificio")
        except FormatoError as e:
            self._error(str(e))
            return False
        n = len(self.sesion.combinaciones_edificio())
        origen = f"de {self.norma}" if self.origen == "norma" else "propias"
        self.aplicada.emit(f"Combinaciones del edificio: {n} {origen}")
        return True

    def aceptar(self) -> None:
        if self.aplicar():
            self.accept()


def abrir(sesion: Sesion, parent: QWidget | None = None) -> DialogoCombinaciones:
    """Abre la ventana *Combinaciones del edificio* (no modal para la planta)."""
    d = DialogoCombinaciones(sesion, parent)
    d.open()
    return d
