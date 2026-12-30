# SPDX-License-Identifier: GPL-3.0-or-later
"""Etapa *Memoria* (U10): capítulos, páginas y carátula de la memoria de cálculo.

Diseño aprobado el 22/12/2026 con la muestra ``gui/memoria-edificio/`` de los archivos
del proyecto. La etapa no calcula nada propio: arma la memoria con
:meth:`nervi.proyecto.Proyecto.memoria` (que calcula y dimensiona si hace falta), la
guarda en un PDF temporal y muestra sus páginas.

- **Árbol** (:class:`ArbolCapitulos`): los capítulos con una casilla que los incluye o
  los quita del PDF (se guarda en ``proyecto.json`` → ``memoria.excluir``) y sus
  subcapítulos; un clic lleva a su página.
- **Lienzo** (:class:`VistaPaginas`): las páginas del PDF, rasterizadas con
  ``pypdfium2`` (Apache-2.0 / BSD-3-Clause), con la del capítulo elegido marcada.
- **Propiedades** (:class:`PanelMemoria`): los datos de la carátula, los mismos de
  *Configuración del proyecto › Datos del proyecto*, y el estado de la memoria.
"""

from __future__ import annotations

import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, TypeVar

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QFormLayout,
    QFrame,
    QLabel,
    QLineEdit,
    QScrollArea,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .. import formato
from . import estilo

if TYPE_CHECKING:
    from .sesion import Sesion

#: Ancho de una página en el lienzo, en píxeles lógicos.
ANCHO_PAGINA = 520
#: Rol de los ítems del árbol con la clave del capítulo y el título a buscar en el PDF.
_CLAVE = Qt.ItemDataRole.UserRole
_TITULO = Qt.ItemDataRole.UserRole + 1


_W = TypeVar("_W", bound=QWidget)


def _con_nombre(w: _W, nombre: str) -> _W:
    """``w`` con su ``objectName`` (el estilo de ``estilo.qss`` lo toma de ahí)."""
    w.setObjectName(nombre)
    return w


@dataclass
class Generada:
    """Una memoria guardada en un PDF temporal: sus páginas y dónde empieza cada
    capítulo (título sin número → página, desde 0)."""

    ruta: Path
    paginas: int
    capitulos: dict[str, int]
    no_cumplen: list[str]
    normas: list[str]


def generar(sesion: Sesion, carpeta: Path) -> Generada:
    """Arma la memoria del proyecto (sin los capítulos quitados), la guarda en
    ``carpeta`` y lee su índice. Lanza lo mismo que
    :meth:`~nervi.proyecto.Proyecto.memoria` y ``ImportError`` si falta ReportLab o
    pypdfium2."""
    import pypdfium2

    doc = sesion.memoria()
    ruta = doc.guardar_pdf(carpeta / "memoria.pdf")
    pdf = pypdfium2.PdfDocument(str(ruta))
    try:
        capitulos: dict[str, int] = {}
        for marca in pdf.get_toc():
            destino = marca.get_dest()
            if destino is None:
                continue
            titulo = marca.get_title().split(". ", 1)[-1]
            capitulos.setdefault(titulo, destino.get_index())
        paginas = len(pdf)
    finally:
        pdf.close()
    no_cumplen: list[str] = []
    d = sesion.diseno_edificio if sesion.es_edificio else None
    if d is not None and "dimensionamiento" not in sesion.capitulos_excluidos:
        no_cumplen = [x.nombre for x in d.vigas if x.estado == "no cumple"]
        no_cumplen += [x.nombre for x in d.columnas if x.estado == "no cumple"]
    return Generada(Path(ruta), paginas, capitulos, no_cumplen, list(doc.normas))


def rasterizar(ruta: Path, ancho: int, escala: float) -> list[QImage]:
    """Las páginas del PDF como imágenes de ``ancho`` píxeles lógicos."""
    import pypdfium2

    pdf = pypdfium2.PdfDocument(str(ruta))
    imagenes = []
    try:
        for pagina in pdf:
            factor = ancho * escala / pagina.get_width()
            mapa = pagina.render(scale=factor, rev_byteorder=True)
            arr = mapa.to_numpy()
            alto, largo = arr.shape[:2]
            formato_qt = (
                QImage.Format.Format_RGBA8888 if arr.shape[2] == 4 else QImage.Format.Format_RGB888
            )
            img = QImage(arr.data, largo, alto, arr.strides[0], formato_qt).copy()
            img.setDevicePixelRatio(escala)
            imagenes.append(img)
            pagina.close()
    finally:
        pdf.close()
    return imagenes


class ArbolCapitulos(QWidget):
    """Capítulos de la memoria con su casilla y sus subcapítulos."""

    #: Clave del capítulo y título a mostrar (capítulo o subcapítulo).
    ir_a = Signal(str)
    #: Las claves de los capítulos que quedaron sin marcar.
    excluidos_cambiados = Signal(list)

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("panel")
        capa = QVBoxLayout(self)
        capa.setContentsMargins(8, 8, 8, 8)
        capa.setSpacing(6)
        capa.addWidget(_con_nombre(QLabel("CAPÍTULOS"), "seccion"))
        self.arbol = QTreeWidget()
        self.arbol.setHeaderHidden(True)
        self.arbol.setIndentation(14)
        self.arbol.setAccessibleName("Capítulos de la memoria")
        self.arbol.itemChanged.connect(self._cambio)
        self.arbol.itemClicked.connect(self._clic)
        capa.addWidget(self.arbol, 1)
        nota = _con_nombre(
            QLabel("La casilla incluye o quita el capítulo del PDF. Clic: ir a su página."),
            "tenue",
        )
        nota.setWordWrap(True)
        capa.addWidget(nota)
        self._llenando = False

    def poner(self, capitulos: list[tuple[str, str, list[str]]], excluidos: list[str]) -> None:
        self._llenando = True
        self.arbol.clear()
        portada = QTreeWidgetItem(["Carátula, normativa e índice"])
        portada.setData(0, _TITULO, "")
        self.arbol.addTopLevelItem(portada)
        for n, (clave, titulo, hijos) in enumerate(capitulos, start=1):
            it = QTreeWidgetItem([f"{n}. {titulo}"])
            it.setData(0, _CLAVE, clave)
            it.setData(0, _TITULO, titulo)
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            it.setCheckState(
                0, Qt.CheckState.Unchecked if clave in excluidos else Qt.CheckState.Checked
            )
            f = it.font(0)
            f.setBold(True)
            it.setFont(0, f)
            for hijo in hijos:
                h = QTreeWidgetItem([hijo])
                h.setData(0, _TITULO, hijo)
                it.addChild(h)
            self.arbol.addTopLevelItem(it)
        self.arbol.expandAll()
        self._llenando = False

    def excluidos(self) -> list[str]:
        salida = []
        for k in range(self.arbol.topLevelItemCount()):
            it = self.arbol.topLevelItem(k)
            if it is None:
                continue
            clave = it.data(0, _CLAVE)
            if clave and it.checkState(0) == Qt.CheckState.Unchecked:
                salida.append(str(clave))
        return salida

    def _cambio(self, item: QTreeWidgetItem, _columna: int) -> None:
        if self._llenando or not item.data(0, _CLAVE):
            return
        incluido = item.checkState(0) == Qt.CheckState.Checked
        for k in range(item.childCount()):
            hijo = item.child(k)
            if hijo is not None:
                hijo.setDisabled(not incluido)
        self.excluidos_cambiados.emit(self.excluidos())

    def _clic(self, item: QTreeWidgetItem, _columna: int) -> None:
        self.ir_a.emit(str(item.data(0, _TITULO) or ""))


class VistaPaginas(QScrollArea):
    """Las páginas del PDF una debajo de otra, con la elegida marcada."""

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("paginas")
        self.setWidgetResizable(True)
        self.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self._hojas = _con_nombre(QWidget(), "paginas")
        self._capa = QVBoxLayout(self._hojas)
        self._capa.setContentsMargins(24, 24, 24, 24)
        self._capa.setSpacing(10)
        self._capa.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
        self.setWidget(self._hojas)
        self._paginas: list[QLabel] = []
        self.mensaje("La memoria se arma al entrar en la etapa.")

    def mensaje(self, texto: str) -> None:
        self._vaciar()
        lbl = _con_nombre(QLabel(texto), "tenue")
        lbl.setWordWrap(True)
        lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._capa.addWidget(lbl)

    def _vaciar(self) -> None:
        while self._capa.count():
            elemento = self._capa.takeAt(0)
            w = elemento.widget() if elemento is not None else None
            if w is not None:
                w.deleteLater()
        self._paginas = []

    def poner(self, imagenes: list[QImage]) -> None:
        self._vaciar()
        for n, img in enumerate(imagenes, start=1):
            hoja = _con_nombre(QLabel(), "pagina")
            hoja.setPixmap(QPixmap.fromImage(img))
            hoja.setFixedSize(
                QSize(
                    round(img.width() / img.devicePixelRatio()) + 4,
                    round(img.height() / img.devicePixelRatio()) + 4,
                )
            )
            hoja.setAlignment(Qt.AlignmentFlag.AlignCenter)
            hoja.setAccessibleName(f"Página {n} de {len(imagenes)}")
            self._capa.addWidget(hoja, 0, Qt.AlignmentFlag.AlignHCenter)
            pie = _con_nombre(QLabel(f"Página {n} de {len(imagenes)}"), "tenue")
            pie.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self._capa.addWidget(pie, 0, Qt.AlignmentFlag.AlignHCenter)
            self._paginas.append(hoja)
        self.marcar(-1)

    @property
    def cantidad(self) -> int:
        return len(self._paginas)

    def marcar(self, pagina: int) -> None:
        """Marca la página ``pagina`` (desde 0; -1 ninguna) y la muestra."""
        borde = estilo.actual.acento
        for k, hoja in enumerate(self._paginas):
            color = borde if k == pagina else "transparent"
            hoja.setStyleSheet(f"QLabel#pagina {{ border: 2px solid {color}; background: white; }}")
        if 0 <= pagina < len(self._paginas):
            QTimer.singleShot(
                0, lambda: self.verticalScrollBar().setValue(self._paginas[pagina].y() - 12)
            )


class PanelMemoria(QWidget):
    """Propiedades de la etapa: datos de la carátula y estado de la memoria."""

    def __init__(self, sesion: Sesion) -> None:
        super().__init__()
        self.setObjectName("panel")
        self.sesion = sesion
        capa = QVBoxLayout(self)
        capa.setContentsMargins(14, 12, 14, 12)
        capa.setSpacing(8)
        capa.addWidget(_con_nombre(QLabel("CARÁTULA"), "seccion"))
        caja = _con_nombre(QFrame(), "caja_ajustes")
        form = QFormLayout(caja)
        form.setContentsMargins(10, 10, 10, 10)
        self.campos: dict[str, QLineEdit] = {}
        for clave, etiqueta in formato.proyecto.CAMPOS.items():
            campo = QLineEdit()
            campo.setMaxLength(formato.proyecto.MAX_CARACTERES)
            campo.setPlaceholderText("—")
            campo.setAccessibleName(etiqueta)
            campo.editingFinished.connect(self._guardar)
            form.addRow(etiqueta, campo)
            self.campos[clave] = campo
        capa.addWidget(caja)
        capa.addWidget(_con_nombre(QLabel("ESTADO"), "seccion"))
        caja = _con_nombre(QFrame(), "caja_ajustes")
        self.form_estado = QFormLayout(caja)
        self.form_estado.setContentsMargins(10, 10, 10, 10)
        self.lbl_estado = QLabel()
        self.lbl_estado.setWordWrap(True)
        self.lbl_no_cumplen = QLabel()
        self.lbl_no_cumplen.setWordWrap(True)
        self.lbl_normas = QLabel()
        self.lbl_normas.setWordWrap(True)
        self.lbl_paginas = QLabel()
        self.form_estado.addRow(self.lbl_estado)
        self.form_estado.addRow(self.lbl_no_cumplen)
        self.form_estado.addRow("Normas", self.lbl_normas)
        self.form_estado.addRow("Páginas", self.lbl_paginas)
        capa.addWidget(caja)
        self.aviso = _con_nombre(QLabel(), "aviso")
        self.aviso.setWordWrap(True)
        capa.addWidget(self.aviso)
        capa.addStretch()
        self.cargar()

    def cargar(self) -> None:
        datos = self.sesion.proyecto["datos"]
        for clave, campo in self.campos.items():
            if not campo.hasFocus():
                campo.setText(datos.get(clave, ""))

    def _guardar(self) -> None:
        nuevo = dict(self.sesion.proyecto)
        datos = {k: c.text().strip() for k, c in self.campos.items() if c.text().strip()}
        if datos == self.sesion.proyecto["datos"]:
            return
        nuevo["datos"] = datos
        self.sesion.editar_proyecto(nuevo)

    def poner_estado(self, g: Generada | None, error: str = "") -> None:
        t = estilo.actual
        if g is None:
            self.lbl_estado.setText(f"✕ {error}" if error else "Sin generar")
            self.lbl_estado.setStyleSheet(f"color: {t.negativo if error else t.texto_3};")
            self.lbl_no_cumplen.hide()
            self.lbl_normas.setText("—")
            self.lbl_paginas.setText("—")
            self.aviso.hide()
            return
        self.lbl_estado.setText("✓ Memoria al día con el cálculo y el dimensionamiento")
        self.lbl_estado.setStyleSheet(f"color: {t.ok};")
        n = len(g.no_cumplen)
        self.lbl_no_cumplen.setVisible(n > 0)
        if n:
            self.lbl_no_cumplen.setText(
                f"{n} elemento{'s' if n > 1 else ''} no cumple{'n' if n > 1 else ''} "
                f"({', '.join(g.no_cumplen)}): la memoria lo{'s' if n > 1 else ''} "
                "marca en rojo"
            )
            self.lbl_no_cumplen.setStyleSheet(f"color: {t.negativo};")
        self.lbl_normas.setText(" · ".join(x.split(" · ")[0] for x in g.normas) or "—")
        self.lbl_paginas.setText(str(g.paginas))
        experimental = self.sesion.es_edificio and (
            "dimensionamiento" not in self.sesion.capitulos_excluidos
        )
        self.aviso.setVisible(experimental)
        self.aviso.setText(
            "⚠  Dimensionamiento experimental: la memoria lo dice en la carátula y en su capítulo."
        )


class EtapaMemoria:
    """Los tres paneles de la etapa y la memoria generada. La ventana los pone en sus
    zonas y llama a :meth:`actualizar` al entrar en la etapa."""

    def __init__(self, sesion: Sesion) -> None:
        self.sesion = sesion
        self.arbol = ArbolCapitulos()
        self.paginas = VistaPaginas()
        self.panel = PanelMemoria(sesion)
        self.generada: Generada | None = None
        self.al_dia = False
        #: La etapa se ve: si el proyecto cambia, la memoria se arma de nuevo sola.
        self.activa = False
        self._refrescar = QTimer(singleShot=True, interval=400)
        self._refrescar.timeout.connect(self._refresco)
        self._carpeta = tempfile.TemporaryDirectory(prefix="nervi-memoria-")
        self.arbol.excluidos_cambiados.connect(self._excluir)
        self.arbol.ir_a.connect(self.ir_a)
        for senal in (
            sesion.resultados_cambiados,
            sesion.diseno_cambiado,
            sesion.dinamica_cambiada,
            sesion.fisico_cambiado,
            sesion.modelo_cambiado,
            sesion.memoria_cambiada,
        ):
            senal.connect(self.vencer)
        sesion.memoria_cambiada.connect(self.panel.cargar)

    def vencer(self) -> None:
        """La memoria generada ya no corresponde al proyecto."""
        self.al_dia = False
        if self.activa:
            self._refrescar.start()

    def _refresco(self) -> None:
        if self.activa and not self.al_dia:
            self.actualizar(self.paginas.isVisible())

    def _excluir(self, excluidos: list[str]) -> None:
        self.sesion.excluir_capitulos(excluidos)

    def actualizar(self, visible: bool = True) -> bool:
        """Arma la memoria si cambió algo y muestra sus páginas. Devuelve ``False`` si
        no se pudo (el motivo queda en el lienzo y en Propiedades)."""
        self.arbol.poner(self.sesion.capitulos_memoria(), self.sesion.capitulos_excluidos)
        self.panel.cargar()
        if self.al_dia and self.generada is not None:
            return True
        self.paginas.mensaje("Armando la memoria…")
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            self.generada = generar(self.sesion, Path(self._carpeta.name))
            escala = self.paginas.devicePixelRatioF() if visible else 1.0
            self.paginas.poner(rasterizar(self.generada.ruta, ANCHO_PAGINA, escala))
        except ImportError as e:
            self._fallo(f"Falta un componente para la memoria: {e}")
            return False
        except (ValueError, OSError) as e:
            self._fallo(f"No se pudo armar la memoria: {e}")
            return False
        finally:
            QApplication.restoreOverrideCursor()
        self.al_dia = True
        self.panel.poner_estado(self.generada)
        return True

    def _fallo(self, texto: str) -> None:
        self.generada = None
        self.al_dia = False
        self.paginas.mensaje(texto)
        self.panel.poner_estado(None, texto)

    def ir_a(self, titulo: str) -> None:
        g = self.generada
        if g is None:
            return
        pagina = 0 if not titulo else g.capitulos.get(titulo)
        if pagina is None:
            # Capítulos con la norma en el título (dimensionamiento).
            pagina = next((p for t, p in g.capitulos.items() if t.startswith(titulo)), None)
        if pagina is not None:
            self.paginas.marcar(pagina)

    def cerrar(self) -> None:
        self._carpeta.cleanup()
