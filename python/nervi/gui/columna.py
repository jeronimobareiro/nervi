# SPDX-License-Identifier: GPL-3.0-or-later
"""Ventana emergente *Columna* (Idea 6, parte hormigón, tarea U4).

Define una columna completa, de uno o varios tramos, en una sola ventana, según la
maqueta aprobada (``gui/columnas/1-columna``, registrada en ``docs/interfaz.md`` zona
10). Tres columnas:

- **Izquierda:** plantas (desde y hasta), ubicación (ángulo), vínculo en la base
  (empotrada, articulada o elástica con sus resortes) y datos para el diseño
  (pandeo ``k`` en X e Y, recubrimiento y hormigón). Los datos que vienen del
  proyecto se ven en gris; al escribir uno queda propio de la columna.
- **Centro:** sección por tramo (un tramo por entrepiso, de arriba hacia abajo),
  *Igual en todos* y la edición del tramo elegido (rectangular o circular y sus
  medidas en mm).
- **Derecha:** alzado con los niveles, las alturas y la sección de cada tramo, y la
  mini planta con el ángulo.

Trabaja sobre una copia (patrón P3): *Aceptar* aplica todo como un solo Ctrl+Z y
*Cancelar* no cambia nada. Se abre con doble clic sobre una columna de la planta o
con *Columna completa…* de Propiedades, solo en la etapa Modelo.

En Ubicación, el **punto fijo** (#144): un selector de nueve puntos sobre la sección
(centro, caras y esquinas) y, con varios tramos, *Alinear tramos* al punto fijo o al
eje; la mini planta marca el punto fijo.

Quedan para después (ver ``docs/ESTADO.md``): coeficientes de empotramiento y rigidez
axil, desnivel y altura de apoyo, la sección libre dibujada y los otros materiales
(acero, madera y mixta, tareas U12 y U18).
"""

from __future__ import annotations

import copy
from functools import partial

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QMouseEvent, QPainter, QPaintEvent, QPen, QPolygonF
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFormLayout,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMenu,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..fisico import ModeloFisico
from ..formato.fisico import FIJOS
from . import estilo, iconos
from .dibujo import NOMBRES_FIJO, marca_fijo
from .edificio import EstadoEdificio, _caja, _medida, _nivel, _nombre_libre, _seccion

#: Íconos del catálogo que usa la ventana (``docs/iconos.md``).
ICONOS = (
    "columnas",
    "vinculo_empotrado",
    "vinculo_articulado",
    "vinculo_elastico",
    "base_continua",
    "base_articulada",
    "cabeza_continua",
    "cabeza_articulada",
    "seccion_rectangular",
    "seccion_circular",
    "copiar",
)
#: Vínculos en la base, en el orden de los botones: (valor del .nrv, nombre, ícono).
VINCULOS = (
    ("empotrado", "Empotrada", "vinculo_empotrado"),
    ("articulado", "Articulada", "vinculo_articulado"),
    ("elastico", "Elástica", "vinculo_elastico"),
)
#: Extremos de la columna (U5): clave del ``.nrv``, nombre e íconos (continua, articulada).
EXTREMOS_COLUMNA = (
    ("articulada_base", "Base", ("base_continua", "base_articulada")),
    ("articulada_cabeza", "Cabeza", ("cabeza_continua", "cabeza_articulada")),
)
#: Resortes del apoyo elástico, en el orden de ``fisico.json`` (kN/m y kN·m/rad).
RESORTES = ("kx", "ky", "kz", "krx", "kry", "krz")
#: Pandeo por omisión en la ventana: lo decide el diseño (ACI 318-19 §6.6.4.4.3).
PANDEO_DEFECTO = 1.0


def _seccion_circular(mf: ModeloFisico, d: float) -> int:
    for s in mf.lista("secciones"):
        if s["forma"] == "circular" and s["d"] == d:
            return s["id"]
    nombre = f"Ø{_medida(d)}"
    usados = {s["nombre"] for s in mf.lista("secciones")}
    return mf.agregar_seccion(
        nombre if nombre not in usados else _nombre_libre(mf, "secciones", nombre),
        "circular",
        d=d,
    )


def forma_de(seccion: dict) -> dict:
    """La sección del ``.nrv`` como la edita la ventana: ``forma`` y ``x``, ``y`` en mm
    (en la circular, ``x`` es el diámetro e ``y`` vale lo mismo)."""
    if seccion["forma"] == "circular":
        return {"forma": "circular", "x": seccion["d"], "y": seccion["d"]}
    return {"forma": "rectangular", "x": seccion["b"], "y": seccion["h"]}


def texto_forma(f: dict) -> str:
    if f["forma"] == "circular":
        return f"Circular  Ø{_medida(f['x'])} cm"
    return f"Rectangular  {_medida(f['x'])} × {_medida(f['y'])} cm"


class DatosColumna:
    """Lo que edita la ventana, sin Qt: la columna y una forma por entrepiso.

    ``formas`` tiene una entrada por piso al que llega un tramo (el de arriba de cada
    entrepiso), de abajo hacia arriba. :meth:`escribir` lo lleva al modelo físico con
    las secciones que hagan falta y deja la columna con ``seccion`` (el primer tramo)
    y ``tramos`` (solo donde la sección cambia)."""

    def __init__(self, mf: ModeloFisico, id: int) -> None:
        self.mf = mf
        self.id = id
        self.columna = mf.elemento("columnas", id)
        self.pisos = mf.pisos_ordenados()
        secciones = {s["id"]: s for s in mf.lista("secciones")}
        #: Forma de cada piso alcanzado, por id del piso de arriba del entrepiso.
        self.formas: dict[int, dict] = {}
        for t in mf.tramos_columna(id):
            for p in self._entre(t["desde"], t["hasta"]):
                self.formas[p] = forma_de(secciones[t["seccion"]])

    def _orden(self, piso: int) -> int:
        return [p["id"] for p in self.pisos].index(piso)

    def _entre(self, desde: int, hasta: int) -> list[int]:
        """Pisos que son cabeza de un entrepiso entre ``desde`` y ``hasta``."""
        a, b = self._orden(desde), self._orden(hasta)
        return [p["id"] for p in self.pisos[a + 1 : b + 1]]

    def entrepisos(self) -> list[int]:
        """Pisos de arriba de cada entrepiso de la columna, de abajo hacia arriba."""
        return self._entre(self.columna["desde"], self.columna["hasta"])

    def poner_plantas(self, desde: int, hasta: int) -> None:
        """Cambia desde y hasta; los entrepisos nuevos toman la forma del más cercano."""
        if self._orden(hasta) <= self._orden(desde):
            raise ValueError("'Hasta' tiene que estar más arriba que 'Desde'")
        viejos = self.entrepisos()
        self.columna["desde"], self.columna["hasta"] = desde, hasta
        nuevas = {}
        for p in self.entrepisos():
            if p in self.formas:
                nuevas[p] = self.formas[p]
            else:
                cerca = min(viejos, key=lambda q: abs(self._orden(q) - self._orden(p)))
                nuevas[p] = copy.deepcopy(self.formas[cerca])
        self.formas = nuevas

    def igual_en_todos(self, piso: int) -> None:
        for p in self.formas:
            self.formas[p] = copy.deepcopy(self.formas[piso])

    def copiar_de(self, otra: int) -> None:
        """Toma de la columna ``otra`` el ángulo, el material, el vínculo, los datos
        para el diseño y la sección de cada entrepiso que las dos tienen."""
        o = DatosColumna(self.mf, otra)
        for clave in (
            "angulo",
            "material",
            "apoyo",
            "resortes",
            "articulada_base",
            "articulada_cabeza",
            "pandeo",
            "recubrimiento",
        ):
            if clave in o.columna:
                self.columna[clave] = copy.deepcopy(o.columna[clave])
            elif clave != "material":
                self.columna.pop(clave, None)
        for p in self.formas:
            if p in o.formas:
                self.formas[p] = copy.deepcopy(o.formas[p])

    def escribir(self, mf: ModeloFisico) -> None:
        """Escribe la columna en ``mf`` (un modelo con los mismos datos que el de
        partida): crea las secciones que falten y edita la columna en un paso."""
        ids = []
        for p in self.entrepisos():
            f = self.formas[p]
            x, y = float(f["x"]), float(f["y"])
            ids.append(_seccion_circular(mf, x) if f["forma"] == "circular" else _seccion(mf, x, y))
        pisos = self.entrepisos()
        abajo = [self.columna["desde"], *pisos[:-1]]  # piso del pie de cada entrepiso
        tramos = [
            {"piso": abajo[k], "seccion": ids[k]}
            for k in range(1, len(ids))
            if ids[k] != ids[k - 1]
        ]
        c = self.columna
        cambios = {
            clave: c.get(clave)
            for clave in (
                "nombre",
                "desde",
                "hasta",
                "angulo",
                "material",
                "apoyo",
                "resortes",
                "articulada_base",
                "articulada_cabeza",
                "pandeo",
                "recubrimiento",
                "fijo",
                "alinear",
            )
        }
        cambios["seccion"] = ids[0]
        cambios["tramos"] = tramos or None
        if cambios.get("apoyo") != "elastico":
            cambios["resortes"] = None
        if cambios.get("apoyo") == "empotrado":
            cambios["apoyo"] = None  # es lo que vale sin la clave
        mf.editar("columnas", self.id, **cambios)


class SelectorFijo(QWidget):
    """Selector del punto fijo (#144): la sección con nueve puntos (centro, centros de
    las caras y esquinas); un clic elige uno. El elegido va en el acento."""

    elegido = Signal(str)
    LADO = 96

    def __init__(self) -> None:
        super().__init__()
        self.fijo = "centro"
        self.setFixedSize(self.LADO, self.LADO)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Clic en un punto de la sección: centro, centro de una cara o esquina")

    def poner(self, fijo: str) -> None:
        self.fijo = fijo
        self.setAccessibleName(f"Punto fijo: {NOMBRES_FIJO[fijo][1]}")
        self.update()

    def _puntos(self) -> dict[str, QPointF]:
        m, s = 18.0, self.LADO - 36.0
        return {k: QPointF(m + s / 2 * (1 + u), m + s / 2 * (1 - v)) for k, (u, v) in FIJOS.items()}

    def paintEvent(self, _evento: QPaintEvent) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        m, s = 18.0, self.LADO - 36.0
        p.setPen(QPen(QColor(estilo.ESTRUCTURA), 1.6))
        p.setBrush(QColor(estilo.FONDO))
        p.drawRect(QRectF(m, m, s, s))
        for k, q in self._puntos().items():
            if k == self.fijo:
                p.setPen(QPen(QColor(estilo.ACENTO), 1.5))
                p.setBrush(QColor(estilo.ACENTO_SUAVE))
                p.drawEllipse(q, 8, 8)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(estilo.ACENTO))
                p.drawEllipse(q, 4, 4)
            else:
                p.setPen(QPen(QColor(estilo.TEXTO_3), 1.4))
                p.setBrush(QColor(estilo.PANEL))
                p.drawEllipse(q, 4, 4)

    def mousePressEvent(self, evento: QMouseEvent) -> None:
        pos = evento.position()
        k, q = min(
            self._puntos().items(),
            key=lambda kq: (kq[1].x() - pos.x()) ** 2 + (kq[1].y() - pos.y()) ** 2,
        )
        if (q.x() - pos.x()) ** 2 + (q.y() - pos.y()) ** 2 <= 14**2 and k != self.fijo:
            self.poner(k)
            self.elegido.emit(k)


class Alzado(QWidget):
    """Alzado de la columna con los niveles, las alturas y la sección de cada tramo, y
    la mini planta con el ángulo. Los colores salen de :mod:`estilo`; el apoyo se
    dibuja con los símbolos habituales (P10: empotramiento con rayado, articulación
    con triángulo, apoyo elástico con resorte)."""

    def __init__(self, datos: DatosColumna) -> None:
        super().__init__()
        self.datos = datos
        self.elegido: int | None = None
        self.setMinimumSize(240, 380)

    def paintEvent(self, _evento: QPaintEvent) -> None:
        d = self.datos
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor(estilo.PANEL))
        pisos = {q["id"]: q for q in d.pisos}
        orden = [d.columna["desde"], *d.entrepisos()]
        niveles = [pisos[q]["nivel"] for q in orden]
        z0, z1 = niveles[0], niveles[-1]
        alto_planta = 90
        arriba, abajo = 24.0, self.height() - alto_planta - 40.0
        alto = max(abajo - arriba, 10.0)
        escala_z = alto / max(z1 - z0, 1e-9)
        ancho_max = max(f["x"] for f in d.formas.values())
        cx = self.width() * 0.45
        escala_x = min(60.0 / max(ancho_max, 1.0), 0.2)
        fuente = QFont(self.font())
        fuente.setPointSizeF(8)
        p.setFont(fuente)

        def y_de(z: float) -> float:
            return abajo - (z - z0) * escala_z

        # Niveles: línea de trazos de lado a lado con nombre y cota.
        for q, z in zip(orden, niveles, strict=True):
            y = y_de(z)
            p.setPen(QPen(QColor(estilo.TEXTO_3), 1, Qt.PenStyle.DashLine))
            p.drawLine(QPointF(12, y), QPointF(self.width() - 12, y))
            p.setPen(QColor(estilo.TEXTO_2))
            r = QRectF(self.width() - 150, y - 16, 138, 14)
            p.drawText(
                r, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, pisos[q]["nombre"]
            )
            r = QRectF(self.width() - 150, y + 1, 138, 14)
            p.drawText(r, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, _nivel(z))
        # Tramos: rectángulo con ancho proporcional y la sección escrita vertical.
        for k, q in enumerate(d.entrepisos()):
            f = d.formas[q]
            ya, yb = y_de(niveles[k + 1]), y_de(niveles[k])
            w = max(f["x"] * escala_x, 6.0)
            rect = QRectF(cx - w / 2, ya, w, yb - ya)
            elegido = q == self.elegido
            p.setPen(QPen(QColor(estilo.ACENTO if elegido else estilo.ESTRUCTURA), 1.6))
            relleno = QColor(estilo.ACENTO_SUAVE if elegido else estilo.HOVER)
            p.setBrush(relleno)
            p.drawRect(rect)
            p.save()
            p.translate(rect.center())
            p.rotate(-90)
            p.setPen(QColor(estilo.ACENTO if elegido else estilo.TEXTO_2))
            texto = (
                f"Ø{_medida(f['x'])}"
                if f["forma"] == "circular"
                else f"{_medida(f['x'])}×{_medida(f['y'])}"
            )
            p.drawText(QRectF(-60, -8, 120, 16), Qt.AlignmentFlag.AlignCenter, texto)
            p.restore()
            # Altura del entrepiso, a la izquierda.
            p.setPen(QPen(QColor(estilo.TEXTO_3), 1))
            xa = 30.0
            p.drawLine(QPointF(xa, ya), QPointF(xa, yb))
            p.save()
            p.translate(xa - 6, (ya + yb) / 2)
            p.rotate(-90)
            p.setPen(QColor(estilo.TEXTO_2))
            h = niveles[k + 1] - niveles[k]
            p.drawText(QRectF(-40, -8, 80, 16), Qt.AlignmentFlag.AlignCenter, f"{h:.2f}")
            p.restore()
        self._apoyo(p, cx, y_de(z0))
        # Articulaciones (U5): rótula hueca dentro de la columna, junto al extremo.
        p.setPen(QPen(QColor(estilo.TEXTO), 1.5))
        p.setBrush(QColor(estilo.PANEL))
        if d.columna.get("articulada_base"):
            p.drawEllipse(QPointF(cx, y_de(niveles[0]) - 7), 5, 5)
        if d.columna.get("articulada_cabeza"):
            p.drawEllipse(QPointF(cx, y_de(niveles[-1]) + 7), 5, 5)
        self._planta(p, QRectF(12, self.height() - alto_planta, self.width() - 24, alto_planta))
        p.end()

    def _apoyo(self, p: QPainter, cx: float, y: float) -> None:
        """Símbolo del vínculo con la fundación, si la columna arranca en la base."""
        d = self.datos
        if d.columna["desde"] != d.pisos[0]["id"]:
            return
        tipo = d.columna.get("apoyo", "empotrado")
        p.setPen(QPen(QColor(estilo.ESTRUCTURA), 1.4))
        p.setBrush(Qt.BrushStyle.NoBrush)
        if tipo == "articulado":
            p.drawPolygon(
                QPolygonF([QPointF(cx, y), QPointF(cx - 9, y + 12), QPointF(cx + 9, y + 12)])
            )
            y += 12
        elif tipo == "elastico":
            puntos = [QPointF(cx, y)]
            for k in range(1, 6):
                puntos.append(QPointF(cx + (6 if k % 2 else -6), y + 2.5 * k))
            puntos.append(QPointF(cx, y + 15))
            p.drawPolyline(QPolygonF(puntos))
            y += 15
        p.drawLine(QPointF(cx - 34, y), QPointF(cx + 34, y))
        for k in range(8):
            x = cx - 32 + 9 * k
            p.drawLine(QPointF(x, y), QPointF(x - 6, y + 7))

    def _planta(self, p: QPainter, r: QRectF) -> None:
        d = self.datos
        angulo = d.columna.get("angulo") or 0.0
        p.setPen(QColor(estilo.TEXTO_3))
        texto = f"PLANTA · ÁNGULO {angulo:g}°"
        p.drawText(
            QRectF(r.left(), r.top(), r.width() * 0.55, 18), Qt.AlignmentFlag.AlignLeft, texto
        )
        centro = QPointF(r.left() + r.width() * 0.72, r.center().y())
        p.setPen(QPen(QColor(estilo.TEXTO_3), 1, Qt.PenStyle.DashDotLine))
        p.drawLine(QPointF(centro.x() - 32, centro.y()), QPointF(centro.x() + 32, centro.y()))
        p.drawLine(QPointF(centro.x(), centro.y() - 32), QPointF(centro.x(), centro.y() + 32))
        f = d.formas[self.elegido] if self.elegido in d.formas else d.formas[d.entrepisos()[-1]]
        escala = 40.0 / max(f["x"], f["y"], 1.0)
        # El cruce de los ejes es el punto fijo (#144): la sección se corre a su lado.
        # Con los tramos alineados al eje, se corre como la sección de la base.
        u, v = FIJOS[d.columna.get("fijo", "centro")]
        base = d.formas[d.entrepisos()[0]]
        ref = base if d.columna.get("alinear") == "eje" else f
        dx, dy = -u * ref["x"] * escala / 2, v * ref["y"] * escala / 2
        p.setPen(QPen(QColor(estilo.ACENTO), 1.6))
        p.setBrush(QColor(estilo.ACENTO_SUAVE))
        p.save()
        p.translate(centro)
        p.rotate(-angulo)
        bx, hy = f["x"] * escala, f["y"] * escala
        if f["forma"] == "circular":
            p.drawEllipse(QPointF(dx, dy), bx / 2, bx / 2)
        else:
            p.drawRect(QRectF(dx - bx / 2, dy - hy / 2, bx, hy))
        p.restore()
        if (u, v) != (0, 0):
            marca_fijo(p, centro, QColor(estilo.ACENTO), 4.0)


class DialogoColumna(QDialog):
    """Ventana *Columna* sobre una copia de la columna ``id`` (patrón P3)."""

    #: El modelo cambió con *Aceptar* (para las pruebas y para quien la abre).
    aplicada = Signal()

    def __init__(self, estado: EstadoEdificio, id: int, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.estado = estado
        self.datos = DatosColumna(estado.modelo(), id)
        mf = self.datos.mf
        diseno = getattr(estado.sesion, "diseno", None) or {}
        #: Recubrimiento de los criterios de diseño del proyecto (mm).
        self.recubrimiento_obra = float(diseno.get("criterios", {}).get("recubrimiento", 40.0))
        self._llenando = False
        self.setWindowTitle("Columna")
        self.setMinimumWidth(980)
        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(0, 0, 0, 0)
        raiz.setSpacing(0)
        raiz.addWidget(self._cabecera())

        cuerpo = QHBoxLayout()
        cuerpo.setContentsMargins(16, 14, 16, 14)
        cuerpo.setSpacing(16)
        cuerpo.addLayout(self._izquierda(mf), 4)
        cuerpo.addLayout(self._centro(), 5)
        self.alzado = Alzado(self.datos)
        der = QVBoxLayout()
        der.setSpacing(6)
        der.addWidget(estilo.nombrado(QLabel("ALZADO"), "seccion"))
        der.addWidget(self.alzado, 1)
        cuerpo.addLayout(der, 3)
        raiz.addLayout(cuerpo, 1)
        raiz.addWidget(self._pie(mf))
        self._llenar()
        self.tabla.selectRow(0)

    # -- armado -------------------------------------------------------------------
    def _cabecera(self) -> QWidget:
        cab = estilo.nombrado(QWidget(), "barra")
        cab.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        c = QHBoxLayout(cab)
        c.setContentsMargins(16, 10, 16, 10)
        icono = QLabel()
        icono.setPixmap(iconos.pixmap("columnas", estilo.ACENTO, 20, self.devicePixelRatioF()))
        c.addWidget(icono)
        c.addWidget(estilo.nombrado(QLabel("Columna"), "titulo"))
        self.nombre = QLineEdit(self.datos.columna.get("nombre", ""))
        self.nombre.setPlaceholderText(f"C{self.datos.id}")
        self.nombre.setMaximumWidth(120)
        self.nombre.textChanged.connect(self._nombre)
        c.addWidget(self.nombre)
        x, y = self.datos.columna["punto"]
        lugar = estilo.nombrado(QLabel(f"x {x:g} · y {y:g} {self.datos.mf.longitud}"), "etiqueta")
        c.addWidget(lugar)
        c.addStretch()
        return cab

    def _izquierda(self, mf: ModeloFisico) -> QVBoxLayout:
        capa = QVBoxLayout()
        capa.setSpacing(12)
        f = QFormLayout()
        f.setHorizontalSpacing(14)
        f.setVerticalSpacing(8)
        self.desde, self.hasta = QComboBox(), QComboBox()
        for q in self.datos.pisos:
            texto = f"{q['nombre']} · {_nivel(q['nivel'])}"
            self.desde.addItem(texto, q["id"])
            self.hasta.addItem(texto, q["id"])
        self.desde.currentIndexChanged.connect(self._plantas)
        self.hasta.currentIndexChanged.connect(self._plantas)
        f.addRow("Desde", self.desde)
        f.addRow("Hasta", self.hasta)
        capa.addWidget(_caja("Plantas", f))

        f = QFormLayout()
        f.setHorizontalSpacing(14)
        self.angulo = QDoubleSpinBox(decimals=1, minimum=-360.0, maximum=360.0, suffix=" °")
        self.angulo.valueChanged.connect(self._angulo)
        f.addRow("Ángulo", self.angulo)
        fila = QHBoxLayout()
        fila.setSpacing(10)
        self.selector_fijo = SelectorFijo()
        self.selector_fijo.elegido.connect(self._fijo)
        self.lbl_fijo = QLabel()
        self.lbl_fijo.setStyleSheet("font-weight: 600;")
        fila.addWidget(self.selector_fijo)
        fila.addWidget(self.lbl_fijo)
        fila.addStretch()
        f.addRow("Punto fijo", fila)
        self.alinear = QComboBox()
        self.alinear.addItem("Al punto fijo", "fijo")
        self.alinear.addItem("Al eje", "eje")
        self.alinear.setToolTip(
            "Con varios tramos. Al punto fijo: la cara o la esquina fija sigue a plomo. "
            "Al eje: los tramos de arriba se centran en el eje del de abajo"
        )
        self.alinear.currentIndexChanged.connect(self._alinear)
        f.addRow("Alinear tramos", self.alinear)
        self._form_ubicacion = f
        capa.addWidget(_caja("Ubicación", f))

        capa_vinculo = QVBoxLayout()
        capa_vinculo.setSpacing(8)
        grupo = estilo.nombrado(QWidget(), "grupo")
        g = QHBoxLayout(grupo)
        g.setContentsMargins(2, 2, 2, 2)
        g.setSpacing(2)
        self.vinculos: dict[str, QPushButton] = {}
        for valor, nombre, icono in VINCULOS:
            b = estilo.nombrado(QPushButton(nombre), "segmento")
            b.setCheckable(True)
            b.setIcon(iconos.qicon(icono, estilo.actual, 16, self.devicePixelRatioF()))
            b.setAutoExclusive(True)
            b.clicked.connect(lambda _=False, v=valor: self._vinculo(v))
            g.addWidget(b)
            self.vinculos[valor] = b
        capa_vinculo.addWidget(grupo)
        self.resortes_caja = QWidget()
        rg = QGridLayout(self.resortes_caja)
        rg.setContentsMargins(0, 0, 0, 0)
        rg.setHorizontalSpacing(8)
        self.resortes: list[QDoubleSpinBox] = []
        for k, nombre in enumerate(RESORTES):
            s = QDoubleSpinBox(decimals=0, minimum=0.0, maximum=1e12)
            s.setSuffix(" kN/m" if k < 3 else " kN·m/rad")
            s.setToolTip(f"{nombre}: rigidez del resorte en ejes globales")
            s.valueChanged.connect(self._resortes)
            rg.addWidget(QLabel(nombre), k // 2, (k % 2) * 2)
            rg.addWidget(s, k // 2, (k % 2) * 2 + 1)
            self.resortes.append(s)
        capa_vinculo.addWidget(self.resortes_caja)
        self.lbl_vinculo = estilo.nombrado(QLabel(), "tenue")
        self.lbl_vinculo.setWordWrap(True)
        capa_vinculo.addWidget(self.lbl_vinculo)
        capa.addWidget(_caja("Vínculo en la base", capa_vinculo))

        # Extremos (U5): continuo o articulado en la base y en la cabeza.
        f = QFormLayout()
        f.setHorizontalSpacing(14)
        f.setVerticalSpacing(8)
        self.extremos: dict[str, dict[bool, QPushButton]] = {}
        for clave, nombre, iconos_ in EXTREMOS_COLUMNA:
            grupo = estilo.nombrado(QWidget(), "grupo")
            g = QHBoxLayout(grupo)
            g.setContentsMargins(2, 2, 2, 2)
            g.setSpacing(2)
            botones: dict[bool, QPushButton] = {}
            for articulada, texto, icono in (
                (False, "Continua", iconos_[0]),
                (True, "Articulada", iconos_[1]),
            ):
                b = estilo.nombrado(QPushButton(texto), "segmento")
                b.setCheckable(True)
                b.setIcon(iconos.qicon(icono, estilo.actual, 16, self.devicePixelRatioF()))
                b.setAutoExclusive(True)
                b.clicked.connect(lambda _=False, c=clave, a=articulada: self._extremo(c, a))
                g.addWidget(b)
                botones[articulada] = b
            self.extremos[clave] = botones
            f.addRow(nombre, grupo)
        capa.addWidget(_caja("Extremos", f))

        f = QFormLayout()
        f.setHorizontalSpacing(14)
        f.setVerticalSpacing(8)
        fila = QHBoxLayout()
        self.pandeo = [QLineEdit(), QLineEdit()]
        for eje, w in zip("XY", self.pandeo, strict=True):
            w.setPlaceholderText(f"{PANDEO_DEFECTO:.2f}")
            w.setToolTip(
                f"Factor de longitud efectiva k para el pandeo alrededor del eje {eje} "
                "de la sección. Vacío: lo decide el diseño."
            )
            w.textChanged.connect(self._pandeo)
            fila.addWidget(w)
        f.addRow("Pandeo k (X · Y)", fila)
        self.recubrimiento = QLineEdit()
        self.recubrimiento.setPlaceholderText(f"{self.recubrimiento_obra:g}")
        self.recubrimiento.setToolTip(
            "Recubrimiento libre hasta el estribo, en mm. Vacío: el de los criterios de "
            "diseño del proyecto."
        )
        self.recubrimiento.textChanged.connect(self._recubrimiento)
        f.addRow("Recubrimiento [mm]", self.recubrimiento)
        self.material = QComboBox()
        for m in mf.lista("materiales"):
            if m["tipo"] == "hormigon":
                self.material.addItem(f"{m['nombre']} · f'c {m['fc']:g} MPa", m["id"])
        self.material.currentIndexChanged.connect(self._material)
        f.addRow("Hormigón", self.material)
        nota = estilo.nombrado(
            QLabel(
                "Los valores en gris vienen de los datos generales de la obra. Al escribir "
                "uno, queda propio de esta columna."
            ),
            "tenue",
        )
        nota.setWordWrap(True)
        f.addRow(nota)
        capa.addWidget(_caja("Datos para el diseño", f))
        capa.addStretch()
        return capa

    def _centro(self) -> QVBoxLayout:
        capa = QVBoxLayout()
        capa.setSpacing(12)
        caja = QVBoxLayout()
        caja.setSpacing(8)
        self.tabla = QTableWidget(0, 2)
        self.tabla.setHorizontalHeaderLabels(["Tramo", "Sección"])
        self.tabla.verticalHeader().hide()
        self.tabla.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.ResizeMode.ResizeToContents
        )
        self.tabla.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.tabla.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.tabla.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.tabla.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tabla.itemSelectionChanged.connect(self._tramo_elegido)
        caja.addWidget(self.tabla)
        self.igual = QPushButton("Igual en todos")
        self.igual.setIcon(iconos.qicon("copiar", estilo.actual, 16, self.devicePixelRatioF()))
        self.igual.setToolTip("Todos los tramos con la sección del tramo elegido")
        self.igual.clicked.connect(self._igual)
        fila = QHBoxLayout()
        fila.addWidget(self.igual)
        fila.addStretch()
        caja.addLayout(fila)
        capa.addWidget(_caja("Sección por tramo", caja), 1)

        f = QFormLayout()
        f.setHorizontalSpacing(14)
        f.setVerticalSpacing(8)
        grupo = estilo.nombrado(QWidget(), "grupo")
        g = QHBoxLayout(grupo)
        g.setContentsMargins(2, 2, 2, 2)
        g.setSpacing(2)
        self.formas: dict[str, QPushButton] = {}
        for valor, nombre, icono in (
            ("rectangular", "Rectangular", "seccion_rectangular"),
            ("circular", "Circular", "seccion_circular"),
        ):
            b = estilo.nombrado(QPushButton(nombre), "segmento")
            b.setCheckable(True)
            b.setIcon(iconos.qicon(icono, estilo.actual, 16, self.devicePixelRatioF()))
            b.setAutoExclusive(True)
            b.clicked.connect(lambda _=False, v=valor: self._forma(v))
            g.addWidget(b)
            self.formas[valor] = b
        f.addRow("Tipo", grupo)
        # En cm, como se nombran las secciones (30x30); el .nrv guarda mm.
        self.ancho_x = QDoubleSpinBox(decimals=1, minimum=5.0, maximum=1000.0, suffix=" cm")
        self.ancho_y = QDoubleSpinBox(decimals=1, minimum=5.0, maximum=1000.0, suffix=" cm")
        self.ancho_x.valueChanged.connect(self._medidas)
        self.ancho_y.valueChanged.connect(self._medidas)
        self.lbl_x, self.lbl_y = QLabel("Ancho X"), QLabel("Ancho Y")
        f.addRow(self.lbl_x, self.ancho_x)
        f.addRow(self.lbl_y, self.ancho_y)
        self.caja_tramo = _caja("Tramo elegido", f)
        capa.addWidget(self.caja_tramo)
        return capa

    def _pie(self, mf: ModeloFisico) -> QWidget:
        pie = estilo.nombrado(QWidget(), "pie_ajustes")
        pie.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        p = QHBoxLayout(pie)
        p.setContentsMargins(16, 10, 16, 10)
        self.copiar = QPushButton("Copiar de…")
        self.copiar.setIcon(iconos.qicon("copiar", estilo.actual, 16, self.devicePixelRatioF()))
        menu = QMenu(self.copiar)
        nombres = {q["id"]: q["nombre"] for q in self.datos.pisos}
        for c in mf.lista("columnas"):
            if c["id"] == self.datos.id:
                continue
            texto = (
                f"{c.get('nombre') or 'C' + str(c['id'])} · "
                f"{nombres[c['desde']]} → {nombres[c['hasta']]}"
            )
            menu.addAction(texto, partial(self.copiar_de, c["id"]))
        self.copiar.setMenu(menu)
        self.copiar.setEnabled(not menu.isEmpty())
        p.addWidget(self.copiar)
        p.addWidget(
            estilo.nombrado(
                QLabel("Enter acepta · Esc cancela · Ctrl+Z deshace la columna entera"), "tenue"
            )
        )
        p.addStretch()
        self.lbl_error = estilo.nombrado(QLabel(), "aviso")
        self.lbl_error.hide()
        p.addWidget(self.lbl_error)
        cancelar = estilo.nombrado(QPushButton("Cancelar"), "fantasma")
        self.aceptar = estilo.nombrado(QPushButton("Aceptar"), "primario")
        self.aceptar.setDefault(True)
        cancelar.clicked.connect(self.reject)
        self.aceptar.clicked.connect(self.aplicar)
        p.addWidget(cancelar)
        p.addWidget(self.aceptar)
        return pie

    # -- datos -> controles ---------------------------------------------------------
    def _llenar(self) -> None:
        """Pone en los controles lo que hay en :attr:`datos`."""
        self._llenando = True
        c = self.datos.columna
        self.desde.setCurrentIndex(self.desde.findData(c["desde"]))
        self.hasta.setCurrentIndex(self.hasta.findData(c["hasta"]))
        self.angulo.setValue(c.get("angulo") or 0.0)
        fijo = c.get("fijo", "centro")
        self.selector_fijo.poner(fijo)
        self.lbl_fijo.setText(NOMBRES_FIJO[fijo][1])
        self.alinear.setCurrentIndex(self.alinear.findData(c.get("alinear", "fijo")))
        self._form_ubicacion.setRowVisible(self.alinear, len(self.datos.entrepisos()) > 1)
        apoyo = c.get("apoyo", "empotrado")
        self.vinculos[apoyo].setChecked(True)
        for s, k in zip(self.resortes, c.get("resortes") or [0.0] * 6, strict=True):
            s.setValue(k)
        for clave, botones in self.extremos.items():
            botones[bool(c.get(clave))].setChecked(True)
        pandeo = c.get("pandeo")
        for w, k in zip(self.pandeo, pandeo or ("", ""), strict=True):
            w.setText("" if k == "" else f"{k:g}")
        rec = c.get("recubrimiento")
        self.recubrimiento.setText("" if rec is None else f"{rec:g}")
        k = self.material.findData(c["material"])
        if k >= 0:
            self.material.setCurrentIndex(k)
        self._llenando = False
        self._vinculo_visible()
        self._llenar_tabla()

    def _llenar_tabla(self) -> None:
        elegido = self._piso_elegido()
        pisos = {q["id"]: q for q in self.datos.pisos}
        filas = list(reversed(self.datos.entrepisos()))  # de arriba hacia abajo
        abajo = {p: self.datos.pisos[self.datos._orden(p) - 1] for p in filas}
        self._llenando = True
        self.tabla.setRowCount(len(filas))
        for k, piso in enumerate(filas):
            q = pisos[piso]
            tramo = QTableWidgetItem(
                f"{q['nombre']}\n{_nivel(abajo[piso]['nivel'])} → {_nivel(q['nivel'])}"
            )
            tramo.setData(Qt.ItemDataRole.UserRole, piso)
            self.tabla.setItem(k, 0, tramo)
            f = self.datos.formas[piso]
            sec = QTableWidgetItem(texto_forma(f))
            clave = "seccion_circular" if f["forma"] == "circular" else "seccion_rectangular"
            sec.setIcon(iconos.qicon(clave, estilo.actual, 16, self.devicePixelRatioF()))
            self.tabla.setItem(k, 1, sec)
        self.tabla.resizeRowsToContents()
        self._llenando = False
        if elegido in filas:
            self.tabla.selectRow(filas.index(elegido))
        elif filas:
            self.tabla.selectRow(0)
        self.alzado.update()

    def _piso_elegido(self) -> int | None:
        filas = self.tabla.selectionModel().selectedRows() if self.tabla.rowCount() else []
        if not filas:
            return None
        return estilo.celda(self.tabla, filas[0].row(), 0).data(Qt.ItemDataRole.UserRole)

    def _vinculo_visible(self) -> None:
        en_base = self.datos.columna["desde"] == self.datos.pisos[0]["id"]
        for b in self.vinculos.values():
            b.setEnabled(en_base)
        elastico = self.datos.columna.get("apoyo") == "elastico"
        self.resortes_caja.setVisible(en_base and elastico)
        self.lbl_vinculo.setText(
            ""
            if en_base
            else "La columna nace sobre otro piso: el vínculo con la "
            "fundación solo vale si arranca en la base."
        )
        self.lbl_vinculo.setVisible(not en_base)
        self.alzado.update()

    # -- controles -> datos ---------------------------------------------------------
    def _nombre(self, texto: str) -> None:
        texto = texto.strip()
        if texto:
            self.datos.columna["nombre"] = texto
        else:
            self.datos.columna.pop("nombre", None)

    def _plantas(self) -> None:
        if self._llenando:
            return
        try:
            self.datos.poner_plantas(self.desde.currentData(), self.hasta.currentData())
        except ValueError as e:
            self._error(str(e))
            return
        self._error("")
        self._vinculo_visible()
        self._llenar_tabla()

    def _angulo(self, valor: float) -> None:
        if not self._llenando:
            if valor:
                self.datos.columna["angulo"] = valor
            else:
                self.datos.columna.pop("angulo", None)
            self.alzado.update()

    def _fijo(self, fijo: str) -> None:
        """Punto fijo elegido en el selector: el punto queda donde está y la sección se
        acomoda a su alrededor, como en Propiedades (#144)."""
        if fijo == "centro":
            self.datos.columna.pop("fijo", None)
        else:
            self.datos.columna["fijo"] = fijo
        self.lbl_fijo.setText(NOMBRES_FIJO[fijo][1])
        self.alzado.update()

    def _alinear(self, _i: int) -> None:
        if self._llenando:
            return
        if self.alinear.currentData() == "eje":
            self.datos.columna["alinear"] = "eje"
        else:
            self.datos.columna.pop("alinear", None)
        self.alzado.update()

    def _vinculo(self, valor: str) -> None:
        c = self.datos.columna
        c["apoyo"] = valor
        if valor == "elastico" and not c.get("resortes"):
            c["resortes"] = [s.value() for s in self.resortes]
        self._vinculo_visible()

    def _extremo(self, clave: str, articulada: bool) -> None:
        if articulada:
            self.datos.columna[clave] = True
        else:
            self.datos.columna.pop(clave, None)
        self.alzado.update()

    def _resortes(self) -> None:
        if not self._llenando and self.datos.columna.get("apoyo") == "elastico":
            self.datos.columna["resortes"] = [s.value() for s in self.resortes]

    def _pandeo(self) -> None:
        if self._llenando:
            return
        textos = [w.text().strip().replace(",", ".") for w in self.pandeo]
        if not any(textos):
            self.datos.columna.pop("pandeo", None)
            self._error("")
            return
        try:
            k = [float(t) if t else PANDEO_DEFECTO for t in textos]
        except ValueError:
            self._error("El pandeo k tiene que ser un número")
            return
        self.datos.columna["pandeo"] = k
        self._error("")

    def _recubrimiento(self, texto: str) -> None:
        if self._llenando:
            return
        texto = texto.strip().replace(",", ".")
        if not texto:
            self.datos.columna.pop("recubrimiento", None)
            self._error("")
            return
        try:
            self.datos.columna["recubrimiento"] = float(texto)
        except ValueError:
            self._error("El recubrimiento tiene que ser un número en mm")
            return
        self._error("")

    def _material(self) -> None:
        if not self._llenando and self.material.currentData() is not None:
            self.datos.columna["material"] = self.material.currentData()

    def _tramo_elegido(self) -> None:
        piso = self._piso_elegido()
        self.alzado.elegido = piso
        self.alzado.update()
        if piso is None:
            return
        nombre = next(q["nombre"] for q in self.datos.pisos if q["id"] == piso)
        titulo = self.caja_tramo.findChild(QLabel, "seccion")
        if titulo is None:
            raise LookupError("la caja del tramo no tiene título")
        titulo.setText(f"TRAMO ELEGIDO · {nombre.upper()}")
        f = self.datos.formas[piso]
        self._llenando = True
        self.formas[f["forma"]].setChecked(True)
        self.ancho_x.setValue(f["x"] / 10)
        self.ancho_y.setValue(f["y"] / 10)
        self._llenando = False
        self._etiquetas_forma(f["forma"])

    def _etiquetas_forma(self, forma: str) -> None:
        circular = forma == "circular"
        self.lbl_x.setText("Diámetro" if circular else "Ancho X")
        self.lbl_y.setVisible(not circular)
        self.ancho_y.setVisible(not circular)

    def _forma(self, forma: str) -> None:
        piso = self._piso_elegido()
        if piso is None:
            return
        f = self.datos.formas[piso]
        f["forma"] = forma
        if forma == "circular":
            f["y"] = f["x"]
        self._etiquetas_forma(forma)
        self._actualizar_fila(piso)

    def _medidas(self) -> None:
        piso = self._piso_elegido()
        if self._llenando or piso is None:
            return
        f = self.datos.formas[piso]
        f["x"] = round(self.ancho_x.value() * 10, 6)
        f["y"] = f["x"] if f["forma"] == "circular" else round(self.ancho_y.value() * 10, 6)
        self._actualizar_fila(piso)

    def _actualizar_fila(self, piso: int) -> None:
        for k in range(self.tabla.rowCount()):
            if estilo.celda(self.tabla, k, 0).data(Qt.ItemDataRole.UserRole) == piso:
                f = self.datos.formas[piso]
                estilo.celda(self.tabla, k, 1).setText(texto_forma(f))
                clave = "seccion_circular" if f["forma"] == "circular" else "seccion_rectangular"
                estilo.celda(self.tabla, k, 1).setIcon(
                    iconos.qicon(clave, estilo.actual, 16, self.devicePixelRatioF())
                )
        self.alzado.update()

    def _igual(self) -> None:
        piso = self._piso_elegido()
        if piso is not None:
            self.datos.igual_en_todos(piso)
            self._llenar_tabla()

    def copiar_de(self, otra: int) -> None:
        """*Copiar de…*: los datos de otra columna (ver :meth:`DatosColumna.copiar_de`)."""
        self.datos.copiar_de(otra)
        self._llenar()

    def _error(self, texto: str) -> None:
        self.lbl_error.setText(f"✕ {texto}" if texto else "")
        self.lbl_error.setVisible(bool(texto))
        self.aceptar.setEnabled(not texto)

    # -- aplicar --------------------------------------------------------------------
    def aplicar(self) -> None:
        """*Aceptar*: escribe la columna en el modelo en un solo Ctrl+Z."""
        nombre = self.datos.columna.get("nombre") or f"C{self.datos.id}"
        textos: list[str] = []
        self.estado.mensaje.connect(textos.append)
        try:
            ok = self.estado.aplicar(self.datos.escribir, f"Columna {nombre}")
        finally:
            self.estado.mensaje.disconnect(textos.append)
        if ok:
            self.aplicada.emit()
            self.accept()
        else:
            self._error(textos[-1] if textos else "No se pudo aplicar")


def abrir(estado: EstadoEdificio, id: int, parent: QWidget | None = None) -> bool:
    """Abre la ventana *Columna* de la columna ``id``; ``True`` si se aceptó."""
    return DialogoColumna(estado, id, parent).exec() == QDialog.DialogCode.Accepted


__all__ = ["DatosColumna", "DialogoColumna", "abrir"]
