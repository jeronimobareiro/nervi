# SPDX-License-Identifier: GPL-3.0-or-later
"""Cotas de la planta del edificio (Idea 1, U9; muestra aprobada en la lámina 1 de
``gui/usabilidad/``).

Como en un plano de encofrado (``docs/interfaz.md`` P10):

* **cotas entre ejes**: una cadena de cotas parciales por cada familia de ejes
  paralelos, abajo para los ejes que van de abajo hacia arriba y a la derecha para
  los que van de izquierda a derecha, con trazo oblicuo de 45° en cada eje y el
  valor sobre la línea, paralelo a ella; con tres ejes o más, una segunda línea más
  afuera con la cota total;
* **luces de las vigas**: el largo de eje a eje debajo de cada viga (``L = 6,00``),
  del lado opuesto a su nombre.

Lo geométrico (:func:`familias_ejes`) no depende de Qt, para probarlo aparte. Se
dibuja con :func:`pintar_cotas_ejes` y :func:`pintar_luces` desde
:class:`nervi.gui.edificio.PlantaEdificio`.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from itertools import pairwise

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QHBoxLayout, QToolButton, QWidget

from . import estilo, iconos

#: Dos ejes son paralelos si el seno del ángulo entre ellos no pasa de esto.
TOLERANCIA_PARALELO = 1e-6
#: Separación en píxeles entre la punta de los ejes y la primera línea de cota.
SEPARACION = 16.0
#: Lugar que ocupa la burbuja del eje (13 px de distancia y 11 de radio, ver
#: ``PlantaEdificio._ejes``) más un respiro.
BURBUJA = 30.0
#: Distancia entre la línea de parciales y la de la cota total.
ENTRE_LINEAS = 20.0
#: Medio largo del trazo oblicuo de cada extremo, en píxeles.
TRAZO = 4.0
#: Margen extra del encuadre automático cuando se ven las cotas.
MARGEN_COTAS = 24


@dataclass(frozen=True)
class FamiliaEjes:
    """Ejes paralelos entre sí, ordenados por su distancia a lo largo de ``normal``.

    ``direccion`` apunta hacia la derecha (o hacia arriba, si los ejes son
    verticales) y ``normal`` es ``direccion`` girada 90° a la izquierda. ``desplazamientos``
    son las posiciones de los ejes medidas sobre ``normal`` (sin repetidos), y
    ``tramo`` el alcance de los ejes sobre ``direccion``. ``burbuja_al_final`` dice si
    las burbujas (extremo ``p2``) están del lado del final del tramo.
    """

    direccion: tuple[float, float]
    normal: tuple[float, float]
    desplazamientos: tuple[float, ...]
    nombres: tuple[str, ...]
    tramo: tuple[float, float]
    burbuja_al_final: bool

    @property
    def horizontal(self) -> bool:
        """Ejes más cerca de la horizontal que de la vertical (su cota va a la derecha)."""
        return abs(self.direccion[0]) >= abs(self.direccion[1])

    def parciales(self) -> list[float]:
        """Distancias entre ejes consecutivos."""
        d = self.desplazamientos
        return [b - a for a, b in pairwise(d)]

    def total(self) -> float:
        return self.desplazamientos[-1] - self.desplazamientos[0]


def _unitario(dx: float, dy: float) -> tuple[float, float] | None:
    largo = math.hypot(dx, dy)
    if largo == 0.0:
        return None
    ux, uy = dx / largo, dy / largo
    # Sentido canónico: hacia la derecha; si es vertical, hacia arriba.
    if ux < -TOLERANCIA_PARALELO or (abs(ux) <= TOLERANCIA_PARALELO and uy < 0):
        ux, uy = -ux, -uy
    return ux, uy


def familias_ejes(ejes: Iterable[dict]) -> list[FamiliaEjes]:
    """Agrupa los ejes paralelos. Solo vuelven las familias de dos ejes o más."""
    grupos: list[tuple[tuple[float, float], list[dict]]] = []
    for e in ejes:
        (x1, y1), (x2, y2) = e["p1"], e["p2"]
        u = _unitario(x2 - x1, y2 - y1)
        if u is None:
            continue
        for d, lista in grupos:
            if abs(d[0] * u[1] - d[1] * u[0]) <= TOLERANCIA_PARALELO:
                lista.append(e)
                break
        else:
            grupos.append((u, [e]))
    familias = []
    for d, lista in grupos:
        n = (-d[1], d[0])
        filas = []
        inicio, fin = math.inf, -math.inf
        al_final = 0
        for e in lista:
            (x1, y1), (x2, y2) = e["p1"], e["p2"]
            s1, s2 = x1 * d[0] + y1 * d[1], x2 * d[0] + y2 * d[1]
            inicio, fin = min(inicio, s1, s2), max(fin, s1, s2)
            al_final += 1 if s2 > s1 else -1
            filas.append((x1 * n[0] + y1 * n[1], str(e.get("nombre", ""))))
        filas.sort()
        # Ejes superpuestos (misma posición) cuentan una vez: la cota entre ellos es cero.
        unicos: list[tuple[float, str]] = []
        for o, nombre in filas:
            if unicos and abs(o - unicos[-1][0]) <= TOLERANCIA_PARALELO * max(1.0, abs(o)):
                continue
            unicos.append((o, nombre))
        if len(unicos) < 2:
            continue
        familias.append(
            FamiliaEjes(
                d,
                n,
                tuple(o for o, _ in unicos),
                tuple(nombre for _, nombre in unicos),
                (inicio, fin),
                al_final >= 0,
            )
        )
    return familias


def texto_medida(valor: float, longitud: str) -> str:
    """Medida de una cota con coma decimal: 6,00 (m), 600 (cm), 6000 (mm)."""
    decimales = {"m": 2, "cm": 0, "mm": 0}.get(longitud, 2)
    return f"{valor:.{decimales}f}".replace(".", ",")


def _angulo_legible(a: QPointF, b: QPointF) -> float:
    """Ángulo en grados de ``a→b`` en pantalla, para que el texto no quede al revés."""
    angulo = math.degrees(math.atan2(-(b.y() - a.y()), b.x() - a.x()))
    if angulo > 90 or angulo <= -90:
        angulo += 180
    return angulo


def _linea_cota(p: QPainter, a: QPointF, b: QPointF, texto: str, color: QColor) -> None:
    """Línea de cota de ``a`` a ``b`` con trazos oblicuos y el valor sobre la línea."""
    largo = math.hypot(b.x() - a.x(), b.y() - a.y())
    if largo < 1.0:
        return
    ux, uy = (b.x() - a.x()) / largo, (b.y() - a.y()) / largo
    # Trazo a 45° entre la línea y su perpendicular, igual en los dos extremos.
    ox, oy = (ux - uy) * TRAZO * math.sqrt(0.5), (uy + ux) * TRAZO * math.sqrt(0.5)
    p.setPen(QPen(color, 1))
    p.drawLine(a, b)
    pluma = QPen(color, 1.6)
    p.setPen(pluma)
    for c in (a, b):
        p.drawLine(QPointF(c.x() - ox, c.y() - oy), QPointF(c.x() + ox, c.y() + oy))
    ancho = p.fontMetrics().horizontalAdvance(texto) + 6
    if ancho > largo - 2 * TRAZO:
        return  # no entra: en un plano se acercaría con el zoom
    p.save()
    p.translate((a + b) / 2)
    p.rotate(-_angulo_legible(a, b))
    p.setPen(color)
    p.drawText(QRectF(-ancho / 2, -15, ancho, 13), Qt.AlignmentFlag.AlignCenter, texto)
    p.restore()


def pintar_cotas_ejes(
    p: QPainter,
    a_pantalla: Callable[[float, float], QPointF],
    escala: float,
    ejes: Sequence[dict],
    longitud: str,
) -> None:
    """Cadenas de cotas entre ejes paralelos, abajo y a la derecha de la planta."""
    for f in familias_ejes(ejes):
        _pintar_familia(p, a_pantalla, escala, f, longitud)


def _pintar_familia(
    p: QPainter,
    a_pantalla: Callable[[float, float], QPointF],
    escala: float,
    f: FamiliaEjes,
    longitud: str,
) -> None:
    """Cadena de cotas de una familia de ejes, con sus líneas de extensión."""
    color = QColor(estilo.actual.texto_2)
    d, n = f.direccion, f.normal
    # Abajo para los ejes verticales (inicio del tramo), a la derecha para los
    # horizontales (final del tramo), como en los planos.
    al_final = f.horizontal
    signo = 1.0 if al_final else -1.0
    borde = f.tramo[1] if al_final else f.tramo[0]
    con_burbuja = al_final == f.burbuja_al_final
    hueco = (SEPARACION + (BURBUJA if con_burbuja else 0.0)) / escala

    def punto(s: float, o: float) -> QPointF:
        return a_pantalla(s * d[0] + o * n[0], s * d[1] + o * n[1])

    lineas = [borde + signo * hueco]
    if len(f.desplazamientos) > 2:
        lineas.append(lineas[0] + signo * ENTRE_LINEAS / escala)
    # Líneas de extensión desde la punta de cada eje (o pasada la burbuja) hasta un
    # poco más allá de su línea de cota: los extremos llegan hasta la cota total.
    desde = borde + signo * ((BURBUJA - 4.0) if con_burbuja else 3.0) / escala
    p.setPen(QPen(QColor(estilo.actual.texto_3), 0.8))
    extremos = (f.desplazamientos[0], f.desplazamientos[-1])
    for o in f.desplazamientos:
        if o in extremos or len(lineas) == 1:
            p.drawLine(punto(desde, o), punto(lineas[-1] + signo * 5.0 / escala, o))
        else:
            p.drawLine(punto(desde, o), punto(lineas[0] + signo * 3.0 / escala, o))
    s = lineas[0]
    for o1, o2 in pairwise(f.desplazamientos):
        _linea_cota(p, punto(s, o1), punto(s, o2), texto_medida(o2 - o1, longitud), color)
    if len(lineas) > 1:
        s = lineas[1]
        o1, o2 = extremos
        _linea_cota(p, punto(s, o1), punto(s, o2), texto_medida(o2 - o1, longitud), color)


def pintar_luces(
    p: QPainter,
    a_pantalla: Callable[[float, float], QPointF],
    vigas: Sequence[tuple[dict, float]],
    longitud: str,
    elegidas: set[int],
) -> None:
    """``L = 6,00`` debajo de cada viga. ``vigas`` son pares ``(viga, medio ancho en
    píxeles)``; el texto va del lado opuesto al nombre."""
    for v, medio in vigas:
        (x1, y1), (x2, y2) = v["p1"], v["p2"]
        largo = math.hypot(x2 - x1, y2 - y1)
        a, b = a_pantalla(x1, y1), a_pantalla(x2, y2)
        texto = f"L = {texto_medida(largo, longitud)}"
        ancho = p.fontMetrics().horizontalAdvance(texto) + 6
        if ancho > math.hypot(b.x() - a.x(), b.y() - a.y()) - 20:
            continue
        p.save()
        p.translate((a + b) / 2)
        p.rotate(-_angulo_legible(a, b))
        p.setPen(QColor(estilo.actual.acento if v["id"] in elegidas else estilo.actual.texto_3))
        p.drawText(QRectF(-ancho / 2, medio + 2, ancho, 14), Qt.AlignmentFlag.AlignCenter, texto)
        p.restore()


class BotonCotas(QWidget):
    """Botón con el ícono ``cotas`` abajo a la derecha de la planta, sobre el cuadro de
    coordenadas y escala: muestra u oculta las cotas sin ir al menú (pedido del
    23/12/2026). Es el mismo ajuste que *Ver > Cotas* y que las preferencias."""

    def __init__(self, lienzo: QWidget) -> None:
        super().__init__(lienzo)
        self.lienzo = lienzo
        capa = QHBoxLayout(self)
        capa.setContentsMargins(0, 0, 0, 0)
        grupo = QWidget()
        grupo.setObjectName("grupo")
        g = QHBoxLayout(grupo)
        g.setContentsMargins(2, 2, 2, 2)
        self.boton = QToolButton()
        self.boton.setObjectName("segmento")
        self.boton.setCheckable(True)
        self.boton.setChecked(True)
        self.boton.setToolTip("Cotas entre ejes y luces de las vigas (Ver > Cotas)")
        self.boton.setAccessibleName("Cotas")
        self.boton.setIconSize(QSize(16, 16))
        self.boton.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        g.addWidget(self.boton)
        capa.addWidget(grupo)
        self.actualizar_iconos()

    def actualizar_iconos(self) -> None:
        self.boton.setIcon(iconos.qicon("cotas", estilo.actual, 16, self.devicePixelRatioF()))

    def poner(self, visibles: bool) -> None:
        """Marca el botón sin avisar (lo llama la ventana al aplicar el ajuste)."""
        self.boton.blockSignals(True)
        self.boton.setChecked(visibles)
        self.boton.blockSignals(False)

    def acomodar(self) -> None:
        # Encima del cuadro de coordenadas y escala (24 px de alto a 12 px del borde).
        self.adjustSize()
        self.move(
            self.lienzo.width() - self.width() - 12,
            self.lienzo.height() - 36 - 8 - self.height(),
        )
