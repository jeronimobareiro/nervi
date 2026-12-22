# SPDX-License-Identifier: GPL-3.0-or-later
"""Etapa *Dimensionamiento* del edificio (U7; muestra v2 aprobada el 16/12/2026).

- :class:`PanelDisenoEdificio`: el panel inferior de la etapa, liviano: una fila por
  viga y columna de la planta que se ve con su sección, su armadura resumida y su
  relación. Doble clic abre las verificaciones del elemento
  (:class:`DialogoVerificaciones`).
- :class:`DialogoResolver`: la ventana emergente *Resolver no cumplimientos*: lo que
  no cumple, por qué (las verificaciones que fallan con su artículo) y secciones más
  grandes calculadas con el motor (:mod:`nervi.design.soluciones`); *Aplicar y
  dimensionar* cambia la sección en un solo Ctrl+Z (excepción de la regla P6).
- Funciones para la planta, el 3D, el árbol y Propiedades: :func:`estado_en`,
  :func:`color_estado`, :func:`filas_arbol` y :func:`propiedades`.

Lo que se muestra sale de :attr:`nervi.proyecto.Proyecto.diseno_edificio`; nada se
calcula acá salvo pedir las soluciones al motor.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from typing import TYPE_CHECKING

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QRadioButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..design.proyecto import AVISO_EXPERIMENTAL, Verificacion
from . import arbol, estilo, iconos

if TYPE_CHECKING:
    from ..design.edificio import (
        DisenoColumnaFisica,
        DisenoEdificio,
        DisenoVigaFisica,
        SeccionFlexion,
        TramoColumnaDiseno,
    )
    from ..design.soluciones import Solucion
    from ..fisico import ModeloFisico
    from .sesion import Sesion

#: Alineación de los números en las tablas.
DERECHA = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
#: Secciones del árbol de la etapa, abiertas al entrar.
GRUPOS_ARBOL = ("ok", "no_cumplen", "dim_vigas", "dim_columnas")
#: Encabezados de la tabla del panel.
COLUMNAS = ("Elemento", "Piso", "Sección", "Armadura", "Relación")
#: Encabezados de las verificaciones.
COLUMNAS_VERIF = ("Verificación", "Solicitación / resistencia", "Relación", "Artículo")


def _etiqueta(texto: str, nombre: str) -> QLabel:
    lbl = QLabel(texto)
    lbl.setObjectName(nombre)
    return lbl


def _boton(texto: str, nombre: str) -> QPushButton:
    b = QPushButton(texto)
    b.setObjectName(nombre)
    return b


def _marco(nombre: str) -> QWidget:
    w = QWidget()
    w.setObjectName(nombre)
    return w


# --- Textos y colores ---------------------------------------------------------------
def color_estado(estado: str) -> str:
    """Verde cumple, naranja no cumple y gris sin diseño (tabla §3.1)."""
    t = estilo.actual
    return {"cumple": t.ok, "no cumple": t.negativo}.get(estado, t.texto_3)


def relacion(r: float | None) -> str:
    return "—" if r is None or math.isinf(r) else f"{r:.2f}"


def texto_estado(estado: str, r: float | None) -> str:
    if estado == "cumple":
        return f"✓ {relacion(r)}"
    if estado == "no cumple":
        return "✕ no cumple"
    return "sin diseño"


def _barras(s: SeccionFlexion) -> str:
    if s.disposicion is None:
        return "no alcanza" if s.requerida else "mínima"
    cuenta: dict[int, int] = {}
    for capa in s.disposicion.capas:
        for d in capa:
            cuenta[d] = cuenta.get(d, 0) + 1
    return " + ".join(f"{n}Ø{d}" for d, n in sorted(cuenta.items(), reverse=True))


def resumen_viga(v: DisenoVigaFisica) -> str:
    """Armadura de la viga en pocas palabras: el área superior e inferior más grande
    y los estribos más juntos."""
    if v.estado == "pendiente":
        return v.mensajes[0] if v.mensajes else "sin diseño"
    if v.estado == "no cumple":
        return "no alcanza"
    sup = max((a.disposicion.As for a in v.apoyos if a.disposicion), default=0.0)
    inf = max((t.disposicion.As for t in v.tramos if t.disposicion), default=0.0)
    texto = f"sup. {sup:.0f} · inf. {inf:.0f} mm²"
    s = min((c.estribos.s for c in v.cortante if c.estribos), default=None)
    d = next((c.estribos.diametro for c in v.cortante if c.estribos), None)
    if s is not None:
        texto += f" · eØ{d} c/{s / 10:g}"
    return texto


def _seccion(dim: dict[str, float]) -> str:
    if "d" in dim:
        return f"Ø{dim['d'] / 10:g}"
    return f"{dim['b'] / 10:g}×{dim['h'] / 10:g}"


def tramo_en(c: DisenoColumnaFisica, piso: int) -> TramoColumnaDiseno | None:
    """El tramo de la columna que llega a ``piso`` desde abajo."""
    return next((t for t in c.tramos if t.hasta == piso), None)


def estado_en(
    r: DisenoEdificio | None, lista: str, id: int, piso: int | None = None
) -> tuple[str, float | None]:
    """Estado y relación de la viga o la columna; de una columna, los del tramo que
    llega a ``piso`` (o los de toda la columna)."""
    if r is None:
        return "pendiente", None
    if lista == "columnas":
        c = r.columna(id)
        if c is None:
            return "pendiente", None
        t = tramo_en(c, piso) if piso is not None else None
        return (t.estado, t.relacion) if t is not None else (c.estado, c.relacion)
    v = r.viga(id) if lista == "vigas" else None
    return ("pendiente", None) if v is None else (v.estado, v.relacion)


def nombres_pisos(mf: ModeloFisico) -> dict[int, str]:
    return {int(p["id"]): str(p["nombre"]) for p in mf.lista("pisos")}


def filas_arbol(
    mf: ModeloFisico, r: DisenoEdificio | None, piso: int | None, al_dia: bool
) -> list[arbol.Fila]:
    """Panel *Dimensionamiento* del árbol: estado, lo que no cumple y las vigas y
    columnas de la planta que se ve con su estado."""
    F = arbol.Fila
    filas = [F("ok", "Estado", grupo=True)]
    if r is None:
        filas.append(F("ok", "Sin dimensionar", "dimensioná con F6"))
        return filas
    if not al_dia:
        filas.append(F("ok", "Desactualizado", "dimensioná de nuevo con F6"))
        return filas
    filas.append(
        F("ok", "Al día", f"{len(r.no_cumplen)} no cumplen · {len(r.pendientes)} sin diseño")
    )
    if r.no_cumplen:
        filas.append(F("no_cumplen", "No cumplen", grupo=True, cantidad=len(r.no_cumplen)))
        for lista, i in r.no_cumplen:
            d = r.elemento(lista, i)
            tipo = "Viga" if lista == "vigas" else "Columna"
            filas.append(F(lista, d.nombre if d else "?", tipo, "✕", ref=i))
    if piso is None:
        return filas
    pisos = nombres_pisos(mf)
    vigas = [v for v in r.vigas if mf.elemento("vigas", v.id)["piso"] == piso]
    filas.append(F("dim_vigas", f"Vigas · {pisos[piso]}", grupo=True, cantidad=len(vigas)))
    for v in vigas:
        seccion = mf.elemento("secciones", mf.elemento("vigas", v.id)["seccion"])
        detalle = _seccion(seccion) if seccion["forma"] != "circular" else ""
        filas.append(F("vigas", v.nombre, detalle, texto_estado(v.estado, v.relacion), ref=v.id))
    columnas = [(c, t) for c in r.columnas if (t := tramo_en(c, piso)) is not None]
    filas.append(F("dim_columnas", f"Columnas · {pisos[piso]}", grupo=True, cantidad=len(columnas)))
    for c, t in columnas:
        filas.append(
            F(
                "columnas",
                c.nombre,
                _seccion(t.dimensiones),
                texto_estado(t.estado, t.relacion),
                ref=c.id,
            )
        )
    return filas


def propiedades(
    r: DisenoEdificio | None, mf: ModeloFisico, lista: str, id: int, piso: int | None
) -> tuple[str, list[tuple[str, str]]] | None:
    """La sección *Diseño* de Propiedades: estado y armadura resumida."""
    if r is None or lista not in ("vigas", "columnas"):
        if lista == "muros":
            return "DISEÑO", [("Estado", "los muros todavía no se diseñan")]
        return None
    titulo = "DISEÑO · experimental"
    if lista == "vigas":
        v = r.viga(id)
        if v is None:
            return None
        if v.estado == "pendiente":
            motivo = v.mensajes[0] if v.mensajes else ""
            return titulo, [("Estado", "sin diseño"), ("Motivo", motivo)]
        if v.estado == "no cumple":
            return titulo, [("Estado", "✕ no cumple"), ("", "Resolver no cumplimientos (⚠)")]
        filas = [("Estado", f"✓ cumple · {relacion(v.relacion)}")]
        filas += [(f"Superior A{k}", _barras(a)) for k, a in enumerate(v.apoyos, 1)]
        filas += [(f"Inferior T{k}", _barras(t)) for k, t in enumerate(v.tramos, 1)]
        filas += [
            (f"Estribos T{k}", c.estribos.descripcion if c.estribos else "—")
            for k, c in enumerate(v.cortante, 1)
        ]
        return titulo, filas
    c = r.columna(id)
    if c is None:
        return None
    pisos = nombres_pisos(mf)
    filas = []
    for t in c.tramos:
        arm = t.diseno.seccion.descripcion.split(" (")[0] if t.diseno else "no alcanza"
        marca = "✓" if t.estado == "cumple" else "✕"
        tramo = f"{pisos[t.desde]} → {pisos[t.hasta]}"
        filas.append((tramo, f"{marca} {arm} · {relacion(t.relacion)}"))
    filas.append(("Estribos", "todavía no se diseñan"))
    return titulo, filas


def verificaciones_de(
    r: DisenoEdificio, lista: str, id: int, piso: int | None
) -> tuple[str, list[Verificacion], list[str]]:
    """Título, verificaciones y mensajes de la viga o del tramo de columna."""
    if lista == "columnas":
        c = r.columna(id)
        if c is None:
            return "", [], []
        t = tramo_en(c, piso) if piso is not None else None
        t = (
            t
            or next((x for x in c.tramos if x.estado == "no cumple"), None)
            or (c.tramos[0] if c.tramos else None)
        )
        if t is None:
            return c.nombre, [], c.mensajes
        return c.nombre, t.verificaciones, t.mensajes
    v = r.viga(id)
    if v is None:
        return "", [], []
    return v.nombre, v.verificaciones, v.mensajes


# --- Tablas -------------------------------------------------------------------------
def _tabla(encabezados: tuple[str, ...]) -> QTableWidget:
    t = QTableWidget(0, len(encabezados))
    t.setHorizontalHeaderLabels(encabezados)
    t.verticalHeader().setVisible(False)
    t.verticalHeader().setDefaultSectionSize(26)
    t.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    t.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
    t.horizontalHeader().setStretchLastSection(True)
    return t


def llenar_verificaciones(t: QTableWidget, verificaciones: list[Verificacion]) -> None:
    t.setRowCount(len(verificaciones))
    for k, v in enumerate(verificaciones):
        r = v.relacion
        sol = (
            f"{abs(v.solicitacion):.4g} {v.unidad} / sin solución con armadura simple"
            if v.resistencia <= 0
            else f"{abs(v.solicitacion):.4g} / {v.resistencia:.4g} {v.unidad}"
        )
        textos = (v.nombre, sol, f"{'✓' if r <= 1 else '✕'} {relacion(r)}", v.articulo)
        for col, texto in enumerate(textos):
            item = QTableWidgetItem(texto)
            if col in (1, 2):
                item.setTextAlignment(DERECHA)
            if col == 2:
                item.setForeground(QColor(estilo.actual.ok if r <= 1 else estilo.actual.negativo))
            t.setItem(k, col, item)


class DialogoVerificaciones(QDialog):
    """Las verificaciones de una viga o un tramo de columna, con su artículo."""

    def __init__(
        self,
        titulo: str,
        verificaciones: list[Verificacion],
        mensajes: list[str],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"Verificaciones · {titulo}")
        self.resize(760, 420)
        capa = QVBoxLayout(self)
        capa.addWidget(_etiqueta(f"VERIFICACIONES · {titulo}", "seccion"))
        self.tabla = _tabla(COLUMNAS_VERIF)
        self.tabla.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        llenar_verificaciones(self.tabla, verificaciones)
        capa.addWidget(self.tabla, 1)
        notas = _etiqueta("\n".join(mensajes), "tenue")
        notas.setWordWrap(True)
        capa.addWidget(notas)
        pie = QHBoxLayout()
        pie.addStretch()
        cerrar = _boton("Cerrar", "fantasma")
        cerrar.clicked.connect(self.accept)
        pie.addWidget(cerrar)
        capa.addLayout(pie)


class PanelDisenoEdificio(QWidget):
    """Panel inferior de la etapa: una fila por viga y columna de la planta que se ve."""

    #: ``(lista, id)`` elegido en la tabla.
    elemento_elegido = Signal(str, int)

    def __init__(
        self, sesion: Sesion, piso: Callable[[], int | None], parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self.sesion = sesion
        #: Función sin argumentos que da el piso que se ve.
        self.piso = piso
        self._orden: list[tuple[str, int]] = []
        self._cargando = False
        capa = QVBoxLayout(self)
        capa.setContentsMargins(10, 8, 10, 6)
        capa.setSpacing(6)
        self.aviso = _etiqueta(f"⚠  {AVISO_EXPERIMENTAL}", "aviso")
        self.aviso.setWordWrap(True)
        capa.addWidget(self.aviso)
        self.tabla = _tabla(COLUMNAS)
        self.tabla.itemSelectionChanged.connect(self._fila_elegida)
        self.tabla.cellDoubleClicked.connect(lambda fila, _c: self.ver_verificaciones(fila))
        capa.addWidget(self.tabla, 1)
        pie = QHBoxLayout()
        self.lbl_estado = QLabel()
        pie.addWidget(self.lbl_estado)
        pie.addSpacing(12)
        self.lbl_ayuda = _etiqueta(
            "Planta que se ve. Doble clic en un elemento: sus verificaciones.", "tenue"
        )
        pie.addWidget(self.lbl_ayuda, 1)
        capa.addLayout(pie)
        self.actualizar()

    def actualizar(self) -> None:
        s = self.sesion
        r = s.diseno_edificio
        self._cargando = True
        self.tabla.setRowCount(0)
        self._orden = []
        piso = self.piso()
        al_dia = r is not None and s.diseno_edificio_al_dia
        if r is not None and al_dia and piso is not None:
            from ..fisico import ModeloFisico

            mf = ModeloFisico.desde_json(s.fisico or {})
            pisos = nombres_pisos(mf)
            filas: list[tuple[tuple[str, ...], str]] = []
            for v in r.vigas:
                if mf.elemento("vigas", v.id)["piso"] != piso:
                    continue
                self._orden.append(("vigas", v.id))
                seccion = mf.elemento("secciones", mf.elemento("vigas", v.id)["seccion"])
                filas.append(
                    (
                        (
                            v.nombre,
                            pisos[piso],
                            _seccion(seccion) if seccion["forma"] != "circular" else "",
                            resumen_viga(v),
                            texto_estado(v.estado, v.relacion),
                        ),
                        v.estado,
                    )
                )
            for c in r.columnas:
                t = tramo_en(c, piso)
                if t is None:
                    continue
                self._orden.append(("columnas", c.id))
                arm = t.diseno.seccion.descripcion.split(" (")[0] if t.diseno else "no alcanza"
                filas.append(
                    (
                        (
                            c.nombre,
                            f"{pisos[t.desde]} → {pisos[t.hasta]}",
                            _seccion(t.dimensiones),
                            arm,
                            texto_estado(t.estado, t.relacion),
                        ),
                        t.estado,
                    )
                )
            self.tabla.setRowCount(len(filas))
            for k, (textos, estado) in enumerate(filas):
                for col, texto in enumerate(textos):
                    item = QTableWidgetItem(texto)
                    if col == len(textos) - 1:
                        item.setTextAlignment(DERECHA)
                        item.setForeground(QColor(color_estado(estado)))
                    self.tabla.setItem(k, col, item)
        self._cargando = False
        if r is None:
            texto = "Sin dimensionar: dimensioná las vigas y columnas con F6"
            color = estilo.actual.texto_2
        elif not s.diseno_edificio_al_dia:
            texto = "● Dimensionamiento desactualizado: dimensioná de nuevo con F6"
            color = estilo.actual.negativo
        else:
            texto = (
                f"● Diseño al día · {len(r.no_cumplen)} no cumplen · "
                f"{len(r.pendientes)} sin diseño · los muros todavía no se diseñan"
            )
            color = estilo.actual.ok
        self.lbl_estado.setText(texto)
        self.lbl_estado.setStyleSheet(f"color: {color};")
        self.lbl_ayuda.setVisible(al_dia)

    def marcar(self, eleccion: tuple[str, int] | None) -> None:
        """Marca la fila del elemento elegido en la planta, el 3D o el árbol."""
        self._cargando = True
        if eleccion in self._orden:
            self.tabla.selectRow(self._orden.index(eleccion))
        else:
            self.tabla.clearSelection()
        self._cargando = False

    def _fila_elegida(self) -> None:
        if self._cargando:
            return
        filas = self.tabla.selectionModel().selectedRows()
        if filas and filas[0].row() < len(self._orden):
            self.elemento_elegido.emit(*self._orden[filas[0].row()])

    def ver_verificaciones(self, fila: int) -> DialogoVerificaciones | None:
        r = self.sesion.diseno_edificio
        if r is None or fila >= len(self._orden):
            return None
        lista, id = self._orden[fila]
        titulo, verifs, mensajes = verificaciones_de(r, lista, id, self.piso())
        d = DialogoVerificaciones(titulo, verifs, mensajes, self)
        d.open()
        return d


# --- Resolver no cumplimientos ------------------------------------------------------
class DialogoResolver(QDialog):
    """Ventana emergente *Resolver no cumplimientos* (U7, paso 5)."""

    #: Pide abrir el elemento en la etapa Modelo para cambiarlo a mano.
    ver_en_modelo = Signal(str, int)
    #: Pide elegir el elemento en la planta.
    ver_en_planta = Signal(str, int)
    #: Se aplicó una solución; lleva el texto para la barra de estado.
    aplicada = Signal(str)

    def __init__(self, sesion: Sesion, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.sesion = sesion
        self.soluciones: list[Solucion] = []
        self._juntos: list[int] = []
        self.setWindowTitle("Resolver no cumplimientos")
        self.resize(980, 580)
        capa = QVBoxLayout(self)
        capa.setContentsMargins(0, 0, 0, 0)
        capa.setSpacing(0)
        cab = _marco("barra")
        hc = QHBoxLayout(cab)
        hc.setContentsMargins(14, 10, 14, 10)
        icono = QLabel()
        escala = self.devicePixelRatioF()
        icono.setPixmap(iconos.pixmap("aviso", estilo.actual.negativo, 18, escala))
        hc.addWidget(icono)
        hc.addWidget(_etiqueta("Resolver no cumplimientos", "titulo"))
        self.lbl_cuantos = _etiqueta("", "tenue")
        hc.addWidget(self.lbl_cuantos)
        hc.addStretch()
        capa.addWidget(cab)

        cuerpo = QHBoxLayout()
        cuerpo.setContentsMargins(14, 12, 14, 12)
        cuerpo.setSpacing(14)
        izq = QVBoxLayout()
        izq.addWidget(_etiqueta("NO CUMPLEN", "seccion"))
        self.lista = QListWidget()
        self.lista.setFixedWidth(240)
        self.lista.currentRowChanged.connect(self._elegido)
        izq.addWidget(self.lista, 1)
        cuerpo.addLayout(izq)
        der = QVBoxLayout()
        der.setSpacing(8)
        self.lbl_por_que = _etiqueta("", "seccion")
        der.addWidget(self.lbl_por_que)
        self.lbl_causa = QLabel()
        self.lbl_causa.setWordWrap(True)
        der.addWidget(self.lbl_causa)
        self.verif = _tabla(COLUMNAS_VERIF)
        self.verif.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        der.addWidget(self.verif)
        der.addWidget(_etiqueta("SOLUCIONES PROPUESTAS · calculadas con el motor", "seccion"))
        self.capa_soluciones = QVBoxLayout()
        self.capa_soluciones.setSpacing(4)
        der.addLayout(self.capa_soluciones)
        self.opciones: list[QRadioButton] = []
        self.a_mano = QRadioButton(
            "Cambiar la sección o el material a mano (abre el elemento en Modelo)"
        )
        der.addWidget(self.a_mano)
        self.juntos = QCheckBox()
        self.juntos.setChecked(True)
        self.juntos.toggled.connect(lambda _v: self._buscar())
        der.addWidget(self.juntos)
        nota = _etiqueta(
            "Aplicar cambia la sección en el modelo (un solo Ctrl+Z), calcula y dimensiona "
            "de nuevo. Lo que deje de cumplir aparece en esta lista.",
            "tenue",
        )
        nota.setWordWrap(True)
        der.addWidget(nota)
        der.addStretch()
        cuerpo.addLayout(der, 1)
        capa.addLayout(cuerpo, 1)

        pie = _marco("pie_ajustes")
        hp = QHBoxLayout(pie)
        hp.setContentsMargins(14, 10, 14, 10)
        hp.addWidget(_etiqueta("Enter aplica · Esc cierra", "tenue"))
        self.lbl_error = _etiqueta("", "aviso")
        self.lbl_error.hide()
        hp.addWidget(self.lbl_error)
        hp.addStretch()
        self.b_planta = _boton("Ver en la planta", "fantasma")
        self.b_planta.clicked.connect(self._ver_en_planta)
        hp.addWidget(self.b_planta)
        cerrar = _boton("Cerrar", "fantasma")
        cerrar.clicked.connect(self.reject)
        hp.addWidget(cerrar)
        self.b_aplicar = _boton("Aplicar y dimensionar", "primario")
        self.b_aplicar.setDefault(True)
        self.b_aplicar.clicked.connect(self.aplicar)
        hp.addWidget(self.b_aplicar)
        capa.addWidget(pie)
        self.actualizar()

    # -- datos ------------------------------------------------------------------------
    def _mf(self) -> ModeloFisico:
        from ..fisico import ModeloFisico

        return ModeloFisico.desde_json(self.sesion.fisico or {})

    def actualizar(self) -> None:
        """Vuelve a llenar la lista con lo que no cumple."""
        r = self.sesion.diseno_edificio
        al_dia = r is not None and self.sesion.diseno_edificio_al_dia
        no: list[tuple[str, int]] = list(r.no_cumplen) if r is not None and al_dia else []
        self._no: list[tuple[str, int]] = no
        cuantos = "1 elemento" if len(no) == 1 else f"{len(no)} elementos"
        self.lbl_cuantos.setText(f"{cuantos} · {self._norma()}")
        self.lista.blockSignals(True)
        self.lista.clear()
        for lista, i in no:
            d = r.elemento(lista, i) if r is not None else None
            tipo = "Viga" if lista == "vigas" else "Columna"
            causa = self._causa_corta(lista, i)
            item = QListWidgetItem(f"✕  {d.nombre if d else '?'} · {tipo}\n     {causa}")
            item.setForeground(QColor(estilo.actual.negativo))
            self.lista.addItem(item)
        self.lista.blockSignals(False)
        if no:
            self.lista.setCurrentRow(0)
            self._elegido(0)
        else:
            self._vacio()

    def _norma(self) -> str:
        from ..design import proyecto

        # Solo la sigla ("ACI 318-19"): el título completo no entra en la cabecera.
        return proyecto.norma_hormigon(self.sesion.diseno).titulo.split(" · ")[0]

    def _causa_corta(self, lista: str, i: int) -> str:
        r = self.sesion.diseno_edificio
        if r is None:
            return ""
        _t, verifs, _m = verificaciones_de(r, lista, i, None)
        malas = [v.nombre.split(" apoyo")[0].split(" tramo")[0] for v in verifs if v.relacion > 1]
        return ", ".join(dict.fromkeys(malas)) or "sin armadura que alcance"

    def _vacio(self) -> None:
        self.lbl_por_que.setText("TODO CUMPLE")
        self.lbl_causa.setText("No queda nada que resolver.")
        self.lbl_causa.setStyleSheet(f"color: {estilo.actual.ok};")
        self.verif.setRowCount(0)
        self._poner_soluciones([])
        self.juntos.hide()
        self.b_aplicar.setEnabled(False)
        self.b_planta.setEnabled(False)

    def elegido(self) -> tuple[str, int] | None:
        k = self.lista.currentRow()
        return self._no[k] if 0 <= k < len(self._no) else None

    def _elegido(self, _fila: int) -> None:
        el = self.elegido()
        r = self.sesion.diseno_edificio
        if el is None or r is None:
            return
        lista, i = el
        nombre, verifs, mensajes = verificaciones_de(r, lista, i, None)
        self.lbl_por_que.setText(f"POR QUÉ NO CUMPLE · {nombre}")
        causas = [m for m in mensajes if not m.startswith("Supuestos")]
        self.lbl_causa.setText("\n".join(causas[:2]))
        self.lbl_causa.setStyleSheet(f"color: {estilo.actual.negativo};")
        malas = [v for v in verifs if v.relacion > 1]
        llenar_verificaciones(self.verif, malas)
        self.verif.setFixedHeight(30 + 26 * max(len(malas), 1))
        from ..design import soluciones

        self._juntos = soluciones.parecidos(self._mf(), r, lista, i)
        if self._juntos:
            nombres = ", ".join(
                d.nombre for j in self._juntos if (d := r.elemento(lista, j)) is not None
            )
            self.juntos.setText(f"Aplicar también a {nombres} (misma sección y mismo problema)")
            self.juntos.show()
        else:
            self.juntos.hide()
        self.b_planta.setEnabled(True)
        self._buscar()

    def _buscar(self) -> None:
        """Pide al motor las soluciones del elemento elegido."""
        el = self.elegido()
        if el is None:
            return
        from ..design import soluciones

        juntos = self._juntos if not self.juntos.isHidden() and self.juntos.isChecked() else []
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            self.soluciones = soluciones.proponer(self.sesion, *el, juntos)
            self.lbl_error.hide()
        except (ValueError, KeyError) as e:
            self.soluciones = []
            self.lbl_error.setText(f"No se pudieron calcular soluciones: {e}")
            self.lbl_error.show()
        finally:
            QApplication.restoreOverrideCursor()
        self._poner_soluciones(self.soluciones)

    def _poner_soluciones(self, sols: list[Solucion]) -> None:
        for b in self.opciones:
            self.capa_soluciones.removeWidget(b)
            b.hide()
            b.deleteLater()
        self.opciones = []
        primera = True
        for s in sols:
            lista, i = s.elementos[0]
            arm = ""
            if lista == "vigas" and (v := s.diseno.viga(i)) is not None:
                arm = resumen_viga(v)
            elif (c := s.diseno.columna(i)) is not None:
                t = next((x for x in c.tramos if x.diseno is not None), None)
                arm = t.diseno.seccion.descripcion if t is not None and t.diseno else ""
            if s.cumple:
                texto = (
                    f"Agrandar la sección a {s.b / 10:g}×{s.h / 10:g}  ·  "
                    f"cumple con relación {relacion(s.relacion)}"
                )
            elif s.nuevas_fallas:
                texto = (
                    f"Agrandar la sección a {s.b / 10:g}×{s.h / 10:g}  ·  cumple, pero deja de "
                    f"cumplir {self._nombres(s.nuevas_fallas, s)}"
                    if all(x.estado == "cumple" for x in s.disenos)
                    else f"Agrandar la sección a {s.b / 10:g}×{s.h / 10:g}  ·  no alcanza"
                )
            else:
                texto = f"Agrandar la sección a {s.b / 10:g}×{s.h / 10:g}  ·  no alcanza"
            if arm and s.cumple:
                texto += f"  ·  {arm}"
            rb = QRadioButton(texto)
            rb.setEnabled(s.cumple or bool(s.nuevas_fallas))
            if s.cumple and primera:
                rb.setChecked(True)
                primera = False
            self.capa_soluciones.addWidget(rb)
            self.opciones.append(rb)
        if primera:
            self.a_mano.setChecked(True)
        self.b_aplicar.setEnabled(self.elegido() is not None)
        self.b_aplicar.setText("Aplicar y dimensionar")

    @staticmethod
    def _nombres(elementos: list[tuple[str, int]], s: Solucion) -> str:
        return ", ".join(
            d.nombre for lista, i in elementos if (d := s.diseno.elemento(lista, i)) is not None
        )

    # -- acciones ---------------------------------------------------------------------
    def aplicar(self) -> bool:
        """Aplica la solución elegida (un Ctrl+Z) y dimensiona de nuevo; *a mano*
        abre el elemento en Modelo."""
        el = self.elegido()
        if el is None:
            return False
        if self.a_mano.isChecked():
            self.ver_en_modelo.emit(*el)
            self.accept()
            return True
        k = next((k for k, b in enumerate(self.opciones) if b.isChecked()), None)
        if k is None:
            return False
        sol = self.soluciones[k]
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            self.sesion.aplicar_solucion(sol)
        except (ValueError, KeyError) as e:
            self.lbl_error.setText(f"No se pudo aplicar: {e}")
            self.lbl_error.show()
            return False
        finally:
            QApplication.restoreOverrideCursor()
        self.actualizar()
        r = self.sesion.diseno_edificio
        quedan = len(r.no_cumplen) if r is not None else 0
        self.aplicada.emit(
            f"Sección {sol.b / 10:g}×{sol.h / 10:g} en {self._nombres(sol.elementos, sol)} · "
            + ("todo cumple" if quedan == 0 else f"{quedan} no cumplen")
        )
        return True

    def _ver_en_planta(self) -> None:
        el = self.elegido()
        if el is not None:
            self.ver_en_planta.emit(*el)
