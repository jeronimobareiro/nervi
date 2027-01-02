# SPDX-License-Identifier: GPL-3.0-or-later
"""Diálogos de *Archivo › Importar DXF*: elegir capas y opciones mirando el resultado.

En una estructura de barras (:class:`DialogoImportarDXF`) las líneas arman nudos y
barras. En un edificio (:class:`DialogoCalcoDXF`) cada capa queda de calco detrás de
una planta, para dibujar encima (Idea 5, M30); ejes, columnas, vigas y muros llegan
con el reconocimiento del DXF (tarea C13).

La lectura y el armado son de :mod:`nervi.importar.dxf` (sin Qt y sin IA). Acá solo
se eligen las opciones, se ve el modelo que quedaría y, al tocar *Importar*, se
aplica como una edición más: se deshace con Ctrl+Z y queda en el historial.
"""

from __future__ import annotations

import copy
import dataclasses
from pathlib import Path

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ..importar import dxf
from . import estilo, iconos
from .sesion import Sesion

#: Origen con el que queda anotada la importación en el historial del ``.nrv``.
ORIGEN = "importador: DXF"
#: Qué archivos se leen, en la ayuda «?» de los dos diálogos (issue #158).
AYUDA_FORMATO = (
    "Se leen dibujos DXF en texto (ASCII). Los DWG no se leen, porque son un formato "
    "propietario: exportalos a DXF desde el programa de dibujo (con Guardar como)."
)
UNIDADES = {"mm": "milímetros", "cm": "centímetros", "m": "metros", "in": "pulgadas", "ft": "pies"}


def _etiqueta(texto: str, nombre: str | None = None, ajustar: bool = False) -> QLabel:
    lbl = QLabel(texto)
    if nombre:
        lbl.setObjectName(nombre)
    lbl.setWordWrap(ajustar)
    return lbl


def _caja(titulo: str, capa: QVBoxLayout) -> QFormLayout:
    capa.addWidget(_etiqueta(titulo.upper(), "seccion"))
    caja = estilo.nombrado(QWidget(), "caja_ajustes")
    caja.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
    form = QFormLayout(caja)
    form.setContentsMargins(14, 10, 14, 10)
    form.setHorizontalSpacing(16)
    form.setVerticalSpacing(8)
    capa.addWidget(caja)
    return form


class DialogoImportarDXF(QDialog):
    """Capas, unidad y opciones a la izquierda; a la derecha, el modelo que quedaría
    (lo nuevo resaltado) con lo que se agrega y los avisos."""

    def __init__(self, sesion: Sesion, ruta: str | Path, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        from .avisos import IconoAyuda

        self.sesion = sesion
        self.ruta = Path(ruta)
        self.dibujo = dxf.leer(self.ruta)  # DXFError u OSError: los atiende quien llama
        self.resultado: dxf.Importacion | None = None
        self.setWindowTitle("Importar DXF")
        self.resize(1000, 640)
        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(0, 0, 0, 0)
        raiz.setSpacing(0)

        cabecera = estilo.nombrado(QWidget(), "barra")
        cabecera.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        c = QHBoxLayout(cabecera)
        c.setContentsMargins(16, 10, 16, 10)
        c.addWidget(_etiqueta("Importar DXF", "titulo"))
        c.addWidget(_etiqueta(self.ruta.name, "tenue"))
        c.addWidget(
            IconoAyuda(
                "Las líneas y polilíneas de las capas elegidas se vuelven nudos y barras; "
                "a la derecha se ve el modelo que quedaría. Lo importado se suma al modelo "
                "y se deshace con un Ctrl+Z. " + AYUDA_FORMATO
            )
        )
        c.addStretch()
        raiz.addWidget(cabecera)

        medio = QHBoxLayout()
        medio.setContentsMargins(16, 14, 16, 14)
        medio.setSpacing(16)
        raiz.addLayout(medio, 1)

        # --- Opciones -------------------------------------------------------------
        izquierda = estilo.nombrado(QWidget(), "pagina_ajustes")
        izquierda.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        opciones = QVBoxLayout(izquierda)
        opciones.setContentsMargins(0, 0, 0, 0)
        opciones.setSpacing(8)
        desplazable = QScrollArea()
        desplazable.setWidgetResizable(True)
        desplazable.setFrameShape(QScrollArea.Shape.NoFrame)
        desplazable.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        desplazable.setWidget(izquierda)
        desplazable.setFixedWidth(330)
        medio.addWidget(desplazable)

        form = _caja("Capas", opciones)
        self.casillas: dict[str, QCheckBox] = {}
        for nombre in sorted(self.dibujo.capas, key=str.lower):
            n = len(self.dibujo.capas[nombre])
            casilla = QCheckBox(nombre)
            casilla.setChecked(True)
            casilla.toggled.connect(self.actualizar)
            fila = QHBoxLayout()
            fila.addWidget(casilla, 1)
            fila.addWidget(_etiqueta(f"{n} {'línea' if n == 1 else 'líneas'}", "tenue"))
            form.addRow(fila)
            self.casillas[nombre] = casilla
        if not self.casillas:
            form.addRow(_etiqueta("El dibujo no tiene líneas.", "tenue", True))

        form = _caja("Dibujo", opciones)
        self.unidad = QComboBox()
        if self.dibujo.unidad is None:
            self.unidad.addItem("Elegí la unidad", None)
        for clave, nombre in UNIDADES.items():
            self.unidad.addItem(nombre, clave)
        if self.dibujo.unidad is not None:
            self.unidad.setCurrentIndex(self.unidad.findData(self.dibujo.unidad))
        self.unidad.currentIndexChanged.connect(self.actualizar)
        form.addRow("Unidad", self.unidad)
        self.tolerancia = QDoubleSpinBox(suffix=" mm", decimals=1, minimum=0.1, maximum=1000)
        self.tolerancia.setValue(10)
        self.tolerancia.setToolTip("Los puntos más cerca que esto son el mismo nudo.")
        self.tolerancia.valueChanged.connect(self.actualizar)
        form.addRow("Tolerancia", self.tolerancia)

        form = _caja("Opciones", opciones)
        vacio = not sesion.modelo["nudos"]
        self.al_origen = QCheckBox("Llevar el dibujo al origen")
        self.al_origen.setChecked(vacio)
        self.al_origen.setEnabled(vacio)
        if not vacio:
            self.al_origen.setToolTip(
                "Con un modelo que ya tiene nudos, el dibujo va en sus coordenadas."
            )
        self.al_origen.toggled.connect(self.actualizar)
        form.addRow(self.al_origen)
        self.empotrar = QCheckBox("Empotrar los nudos más bajos")
        self.empotrar.setChecked(vacio)
        self.empotrar.toggled.connect(self.actualizar)
        form.addRow(self.empotrar)
        nota = _etiqueta(
            "La X del dibujo es la horizontal del pórtico y la Y, la vertical. "
            "Lo importado se suma al modelo y se deshace con Ctrl+Z.",
            "tenue",
            True,
        )
        opciones.addWidget(nota)
        opciones.addStretch()

        # --- Vista previa -----------------------------------------------------------
        from .vista2d import Vista2D

        class Previa(Vista2D):
            def _leyenda(self, *_args: object) -> None:  # sin resultados ni diagramas que explicar
                pass

        derecha = QVBoxLayout()
        derecha.setSpacing(8)
        self.lbl_resumen = _etiqueta("", "titulo", True)
        derecha.addWidget(self.lbl_resumen)
        self.previa = Sesion(dataclasses.replace(copy.deepcopy(sesion.doc), historial=None))
        self.vista = Previa(self.previa, self)
        derecha.addWidget(self.vista, 1)
        self.lbl_avisos = _etiqueta("", "tenue", True)
        self.lbl_avisos.setTextFormat(Qt.TextFormat.PlainText)
        derecha.addWidget(self.lbl_avisos)
        medio.addLayout(derecha, 1)

        pie = estilo.nombrado(QWidget(), "pie_ajustes")
        pie.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        p = QHBoxLayout(pie)
        p.setContentsMargins(16, 10, 16, 10)
        p.addStretch()
        cancelar = QPushButton("Cancelar")
        cancelar.clicked.connect(self.reject)
        self.b_importar = estilo.nombrado(QPushButton("Importar"), "primario")
        self.b_importar.setDefault(True)
        self.b_importar.clicked.connect(self.importar)
        p.addWidget(cancelar)
        p.addWidget(self.b_importar)
        raiz.addWidget(pie)
        self.actualizar()

    # --- Lógica -----------------------------------------------------------------------
    def capas(self) -> list[str]:
        return [n for n, c in self.casillas.items() if c.isChecked()]

    def actualizar(self, *_args: object) -> None:
        """Vuelve a armar el modelo con las opciones elegidas y lo muestra."""
        try:
            self.resultado = dxf.importar(
                self.dibujo,
                capas=self.capas(),
                unidad=self.unidad.currentData(),
                base=self.sesion.modelo,
                tolerancia=self.tolerancia.value() / 1000,
                al_origen=self.al_origen.isChecked(),
                empotrar_base=self.empotrar.isChecked(),
            )
        except dxf.DXFError as e:
            self.resultado = None
            self.lbl_resumen.setText(str(e))
            self.lbl_avisos.setText("")
            self._mostrar(self.sesion.modelo, set())
            self.b_importar.setEnabled(False)
            return
        r = self.resultado
        self.lbl_resumen.setText(
            f"Se agregan {r.nudos_nuevos} {'nudo' if r.nudos_nuevos == 1 else 'nudos'} y "
            f"{r.barras_nuevas} {'barra' if r.barras_nuevas == 1 else 'barras'}"
        )
        self.lbl_avisos.setText("\n".join(r.avisos))
        # Lo nuevo se resalta solo si hay algo de antes con qué distinguirlo.
        antes = {b["id"] for b in self.sesion.modelo["barras"]}
        nuevas = {b["id"] for b in r.modelo["barras"]} - antes if antes else set()
        self._mostrar(r.modelo, nuevas)
        self.b_importar.setEnabled(r.barras_nuevas > 0)

    def _mostrar(self, modelo: dict, nuevas: set[int]) -> None:
        self.previa.doc.modelo = modelo
        self.vista.colores_barra = dict.fromkeys(nuevas, estilo.ACENTO)
        self.previa.modelo_cambiado.emit()

    def importar(self) -> None:
        if self.resultado is None or not self.resultado.barras_nuevas:
            return
        r = self.resultado
        self.sesion.editar(
            r.modelo,
            origen=ORIGEN,
            descripcion=f"Importar {self.ruta.name} ({r.nudos_nuevos} nudos, "
            f"{r.barras_nuevas} barras)",
        )
        self.accept()


# --- Edificio: capas a calco (y, con la tarea C13, a elementos) --------------------------
#: Ícono del catálogo de cada rol de una capa en un edificio.
ICONOS_ROL = {
    "calco": "capas",
    "ejes": "ejes",
    "columnas": "columnas",
    "vigas": "vigas",
    "muros": "muros",
    "no_usar": "ocultar",
}
#: Ayuda de los roles que todavía no funcionan.
EN_ESPERA = "Llega con el reconocimiento del DXF (tarea C13). Por ahora, importala como calco."
TODAS = "Todas las plantas"


class DialogoCalcoDXF(QDialog):
    """*Importar DXF* en un edificio: cada capa del dibujo va a un rol (calco o no usar;
    ejes, columnas, vigas y muros llegan con la tarea C13). A la derecha, la planta con
    el calco que quedaría. Lo importado es un paso de Ctrl+Z."""

    def __init__(
        self,
        sesion: Sesion,
        ruta: str | Path,
        piso: int | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        from ..fisico import ModeloFisico
        from .avisos import IconoAyuda
        from .edificio import EstadoEdificio, PlantaEdificio

        self.sesion = sesion
        self.ruta = Path(ruta)
        self.dibujo = dxf.leer(self.ruta)  # DXFError u OSError: los atiende quien llama
        self.resultado: dxf.ImportacionEdificio | None = None
        mf = ModeloFisico.desde_json(sesion.fisico) if sesion.fisico else ModeloFisico()
        self.longitud = mf.longitud
        self.setWindowTitle("Importar DXF")
        self.resize(1100, 700)
        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(0, 0, 0, 0)
        raiz.setSpacing(0)

        cabecera = estilo.nombrado(QWidget(), "barra")
        cabecera.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        c = QHBoxLayout(cabecera)
        c.setContentsMargins(16, 10, 16, 10)
        c.addWidget(_etiqueta("Importar DXF", "titulo"))
        c.addWidget(_etiqueta(self.ruta.name, "tenue"))
        c.addWidget(
            IconoAyuda(
                "Cada capa del dibujo queda de calco o no se usa. El calco se ve detrás de "
                "la planta en la etapa Modelo, con enganche a sus líneas para dibujar "
                "encima; se muestra, se oculta o se quita con Calco en la barra de la etapa. "
                "Reconocer ejes, columnas, vigas y muros llega más adelante. Todo se "
                "deshace con un Ctrl+Z. " + AYUDA_FORMATO
            )
        )
        c.addStretch()
        raiz.addWidget(cabecera)

        medio = QHBoxLayout()
        medio.setContentsMargins(16, 14, 16, 14)
        medio.setSpacing(16)
        raiz.addLayout(medio, 1)

        izquierda = estilo.nombrado(QWidget(), "pagina_ajustes")
        izquierda.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        opciones = QVBoxLayout(izquierda)
        opciones.setContentsMargins(0, 0, 0, 0)
        opciones.setSpacing(8)
        desplazable = QScrollArea()
        desplazable.setWidgetResizable(True)
        desplazable.setFrameShape(QScrollArea.Shape.NoFrame)
        desplazable.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        desplazable.setWidget(izquierda)
        desplazable.setFixedWidth(380)
        medio.addWidget(desplazable)

        form = _caja("Capas", opciones)
        self.roles: dict[str, QComboBox] = {}
        for nombre, n in dxf.capas_edificio(self.dibujo).items():
            fila = QHBoxLayout()
            textos = QVBoxLayout()
            textos.setSpacing(0)
            textos.addWidget(QLabel(nombre))
            textos.addWidget(_etiqueta(f"{n} {'línea' if n == 1 else 'líneas'}", "tenue"))
            fila.addLayout(textos, 1)
            combo = self._combo_rol(dxf.rol_sugerido(nombre))
            combo.setAccessibleName(f"Qué es la capa {nombre}")
            combo.currentIndexChanged.connect(self.actualizar)
            fila.addWidget(combo)
            form.addRow(fila)
            self.roles[nombre] = combo
        if not self.roles:
            form.addRow(_etiqueta("El dibujo no tiene líneas.", "tenue", True))

        form = _caja("Planta", opciones)
        self.piso = QComboBox()
        self.piso.setIconSize(QSize(16, 16))
        icono_piso = iconos.qicon("plantas", estilo.actual, 16)
        for p in mf.pisos_ordenados():
            self.piso.addItem(
                icono_piso, f"{p['nombre']} · {p['nivel']:+.2f} {mf.longitud}", p["id"]
            )
        self.piso.addItem(icono_piso, TODAS, None)
        k = self.piso.findData(piso)
        self.piso.setCurrentIndex(k if k >= 0 and piso is not None else 0)
        self.piso.setToolTip("Planta donde se ve el calco")
        self.piso.currentIndexChanged.connect(self.actualizar)
        form.addRow("Se ve en", self.piso)

        form = _caja("Dibujo", opciones)
        self.unidad = QComboBox()
        if self.dibujo.unidad is None:
            self.unidad.addItem("Elegí la unidad", None)
        for clave, nombre in UNIDADES.items():
            self.unidad.addItem(nombre, clave)
        if self.dibujo.unidad is not None:
            self.unidad.setCurrentIndex(self.unidad.findData(self.dibujo.unidad))
        self.unidad.currentIndexChanged.connect(self.actualizar)
        form.addRow("Unidad", self.unidad)
        vacio = (
            not len(mf)
            - len(mf.lista("pisos"))
            - len(mf.lista("materiales"))
            - len(mf.lista("secciones"))
            and not sesion.calco["calcos"]
        )
        self.al_origen = QCheckBox("Llevar el dibujo al origen")
        self.al_origen.setChecked(vacio)
        self.al_origen.setToolTip(
            "La esquina de abajo a la izquierda del dibujo va al (0, 0). Sin marcar, el "
            "dibujo queda en sus coordenadas, para que coincida con lo ya dibujado."
        )
        self.al_origen.toggled.connect(self.actualizar)
        form.addRow(self.al_origen)
        opciones.addStretch()

        derecha = QVBoxLayout()
        derecha.setSpacing(6)
        self.lbl_resumen = _etiqueta("", "titulo", True)
        derecha.addWidget(self.lbl_resumen)
        self.lbl_no_usado = _etiqueta("", "tenue", True)
        derecha.addWidget(self.lbl_no_usado)
        doc = dataclasses.replace(copy.deepcopy(sesion.doc), historial=None)
        self.previa = Sesion(doc)
        self.estado = EstadoEdificio(self.previa)
        self.planta = PlantaEdificio(self.estado)
        self.planta.solo_lectura = True
        derecha.addWidget(self.planta, 1)
        # Avisos como en la revisión de geometría (docs/interfaz.md §3.1): una fila por
        # aviso, con el ícono de aviso, sin texto suelto ni ventanas.
        self.lbl_avisos = _etiqueta("", "seccion")
        derecha.addWidget(self.lbl_avisos)
        self.caja_avisos = estilo.nombrado(QWidget(), "caja_ajustes")
        self.caja_avisos.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.lista_avisos = QVBoxLayout(self.caja_avisos)
        self.lista_avisos.setContentsMargins(10, 6, 10, 6)
        derecha.addWidget(self.caja_avisos)
        medio.addLayout(derecha, 1)

        pie = estilo.nombrado(QWidget(), "pie_ajustes")
        pie.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        capa_pie = QHBoxLayout(pie)
        capa_pie.setContentsMargins(16, 10, 16, 10)
        capa_pie.addStretch()
        cancelar = estilo.nombrado(QPushButton("Cancelar"), "fantasma")
        cancelar.clicked.connect(self.reject)
        self.b_importar = estilo.nombrado(QPushButton("Importar"), "primario")
        self.b_importar.setDefault(True)
        self.b_importar.clicked.connect(self.importar)
        capa_pie.addWidget(cancelar)
        capa_pie.addWidget(self.b_importar)
        raiz.addWidget(pie)
        self.actualizar()

    def _combo_rol(self, rol: str) -> QComboBox:
        combo = QComboBox()
        combo.setIconSize(QSize(16, 16))
        combo.setFixedWidth(130)
        for clave, nombre in dxf.ROLES.items():
            combo.addItem(iconos.qicon(ICONOS_ROL[clave], estilo.actual, 16), nombre, clave)
            if clave not in dxf.ROLES_DISPONIBLES:
                item = estilo.opcion(combo, combo.count() - 1)
                item.setEnabled(False)
                item.setToolTip(EN_ESPERA)
        combo.setCurrentIndex(combo.findData(rol))
        return combo

    # --- Lógica -----------------------------------------------------------------------
    def roles_elegidos(self) -> dict[str, str]:
        return {capa: combo.currentData() for capa, combo in self.roles.items()}

    def _avisos(self, textos: list[str]) -> None:
        while self.lista_avisos.count():
            item = self.lista_avisos.takeAt(0)
            if item is None:  # no pasa: count() > 0 asegura un elemento
                break
            w = item.widget()
            if w is not None:
                w.deleteLater()
        for texto in textos:
            fila = QWidget()
            h = QHBoxLayout(fila)
            h.setContentsMargins(0, 0, 0, 0)
            icono = QLabel()
            icono.setPixmap(iconos.qicon("aviso", estilo.actual, 16).pixmap(16, 16))
            h.addWidget(icono)
            h.addWidget(_etiqueta(texto, None, True), 1)
            self.lista_avisos.addWidget(fila)
        self.lbl_avisos.setText(f"AVISOS ({len(textos)})")
        self.lbl_avisos.setVisible(bool(textos))
        self.caja_avisos.setVisible(bool(textos))

    def actualizar(self, *_args: object) -> None:
        """Vuelve a armar el calco con las opciones elegidas y lo muestra en la planta."""
        piso = self.piso.currentData()
        no_usado = dxf.no_usado(self.dibujo)
        self.lbl_no_usado.setText(f"No se usan {no_usado}." if no_usado else "")
        self.lbl_no_usado.setVisible(bool(no_usado))
        try:
            self.resultado = dxf.importar_edificio(
                self.dibujo,
                self.roles_elegidos(),
                nombre=self.ruta.name,
                piso=piso,
                unidad=self.unidad.currentData(),
                longitud=self.longitud,
                base_calco=self.sesion.doc.calco,
                al_origen=self.al_origen.isChecked(),
            )
        except dxf.DXFError as e:
            self.resultado = None
            self.lbl_resumen.setText(str(e))
            self._avisos([])
            self._mostrar(self.sesion.doc.calco, piso)
            self.b_importar.setEnabled(False)
            return
        r = self.resultado
        if r.capas_calco:
            n = sum(r.capas_calco.values())
            capas = ", ".join(r.capas_calco)
            donde = "todas las plantas" if piso is None else self.piso.currentText().split(" · ")[0]
            self.lbl_resumen.setText(
                f"Queda de calco en {donde}: {capas} ({n} {'línea' if n == 1 else 'líneas'})."
            )
        else:
            self.lbl_resumen.setText("Elegí al menos una capa como calco.")
        self._avisos(r.avisos)
        self._mostrar(r.calco, piso)
        self.b_importar.setEnabled(bool(r.capas_calco))

    def _mostrar(self, calco: dict | None, piso: int | None) -> None:
        self.previa.doc.calco = calco
        self.previa._avisar("calco")
        if piso is not None:
            self.estado.ir_a_piso(piso)

    def importar(self) -> None:
        r = self.resultado
        if r is None or not r.capas_calco:
            return
        self.sesion.editar_calco(r.calco, f"Importar el calco {self.ruta.name}")
        self.accept()
