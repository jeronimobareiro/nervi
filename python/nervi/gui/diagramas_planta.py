# SPDX-License-Identifier: GPL-3.0-or-later
"""Diagramas de esfuerzos sobre la planta del edificio (etapa Cálculo, 22/12/2026).

Cada viga del piso lleva su diagrama rebatido sobre la planta, a un costado de su eje:
el momento del lado traccionado (M− arriba, M+ abajo) y el cortante, el axil y la
deformada con el valor positivo arriba. «Arriba» es el de la lectura de un plano: el de
la pantalla en las vigas horizontales y la izquierda en las verticales, que se leen desde
la derecha. Con el plano ``x-z`` (``My``, ``Vz``: flexión en el plano de la losa) el lado
es el que tiene en el espacio, que en la planta se ve sin rebatir. El axil va escrito en
las columnas y los muros, que en planta se ven de punta.

:func:`armar` junta los datos, sin Qt; :func:`pintar` los dibuja."""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, field
from itertools import pairwise

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPolygonF, QTransform

from ..envolvente import EnvolventeEdificio
from ..fisico import ModeloFisico
from ..idealizacion import ModeloCalculo
from ..modelo3d import ResultadoCaso3D
from ..reparto import A_METROS
from ..rotulos import coma
from . import escena3d, estilo

#: Altura del diagrama más grande, como fracción del largo medio de las vigas del piso.
ALTURA = 0.18
#: Desplazamiento de la deformada en cada plano local: el vertical y el horizontal.
DESPLAZAMIENTO = {"xy": "v", "xz": "w"}
#: Fracción del máximo del piso desde la que se escribe un valor.
MINIMO_ROTULADO = 0.02
#: Diferencia, como fracción del máximo, desde la que el valor del tramo no es el del apoyo.
IGUALES = 0.002
#: Largo en pantalla desde el que una viga lleva números.
LARGO_ROTULADO = 60
#: Veces que se corre un número para no pisar otro.
INTENTOS = 4


@dataclass(frozen=True)
class CurvaViga:
    """Una viga: sus extremos en planta, la abscisa ``s`` de cada estación y las curvas
    (una de un resultado; dos, máximos y mínimos, de una envolvente). ``lado`` es hacia
    dónde va el valor positivo: ``1`` arriba, ``-1`` abajo (de la lectura)."""

    id: int
    p1: tuple[float, float]
    p2: tuple[float, float]
    s: np.ndarray
    curvas: tuple[np.ndarray, ...]
    lado: float


@dataclass(frozen=True)
class DiagramaPlanta:
    """Lo que se dibuja en un piso, con una sola escala."""

    clave: str
    vigas: list[CurvaViga] = field(default_factory=list)
    #: Axil al pie de las columnas y los muros que llegan al piso: ``(x, y, valor)``.
    axiles: list[tuple[float, float, float]] = field(default_factory=list)
    maximo: float = 0.0
    decimales: int = 1


def al_reves(p1: tuple[float, float], p2: tuple[float, float]) -> bool:
    """Si la viga se lee desde ``p2``: de izquierda a derecha y, vertical, hacia arriba."""
    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
    tol = 1e-9 * math.hypot(dx, dy)
    return dx < -tol or (abs(dx) <= tol and dy < 0)


def _axiles(
    mc: ModeloCalculo, mf: ModeloFisico, piso: int, fuentes: list[dict[str, np.ndarray]]
) -> list[tuple[float, float, float]]:
    """Axil al pie del tramo que llega a ``piso`` desde abajo; en una envolvente, la mayor
    compresión, o la tracción si no la hay."""
    nivel = mf.elemento("pisos", piso)["nivel"]
    conect = np.array([b["nudos"] for b in mc.modelo._barras], dtype=np.int64)
    en = mf.en_piso(piso)
    minimos = fuentes[-1]
    salida = []
    for lista in ("columnas", "muros"):
        for el in en[lista]:
            for k in mc.barras_de(lista, el["id"]):
                x, y, z = mc.modelo.coordenadas(int(conect[k][1]))
                if abs(z - nivel) > 1e-6 * max(1.0, abs(nivel)):
                    continue
                n = float(minimos["N"][np.searchsorted(minimos["barra"], k)])
                salida.append((x, y, n))
    return salida


def armar(
    mc: ModeloCalculo,
    mf: ModeloFisico,
    piso: int,
    resultado: ResultadoCaso3D | EnvolventeEdificio,
    ejes: np.ndarray,
    clave: str,
    plano: str = "xy",
) -> DiagramaPlanta:
    """El diagrama ``clave`` (``M``, ``V``, ``N`` o ``D``) del ``piso``. ``ejes`` son los
    ejes locales de las barras que da el motor (:attr:`Resultados3D.ejes`). La deformada va
    en milímetros; una envolvente no tiene."""
    env = isinstance(resultado, EnvolventeEdificio)
    if isinstance(resultado, EnvolventeEdificio):
        fuentes = [resultado.maxima.diagramas, resultado.minima.diagramas]
    else:
        fuentes = [resultado.diagramas]
    if clave == "N":
        axiles = _axiles(mc, mf, piso, fuentes)
        return DiagramaPlanta(clave, axiles=axiles, decimales=0)
    if clave == "D" and env:
        return DiagramaPlanta(clave)
    columna = DESPLAZAMIENTO[plano] if clave == "D" else escena3d.ESFUERZO_PLANO[plano][clave]
    factor = 1000.0 * A_METROS[mc.longitud] if clave == "D" else 1.0
    barra = fuentes[0]["barra"]
    vigas, maximo = [], 0.0
    for v in mf.en_piso(piso)["vigas"]:
        barras = mc.barras_de("vigas", v["id"])
        if not barras:
            continue
        rangos = [
            slice(int(np.searchsorted(barra, k, "left")), int(np.searchsorted(barra, k, "right")))
            for k in barras
        ]
        s = np.concatenate(
            [
                fuentes[0]["x"][r] + mc.origenes[k].s0 + mc.origenes[k].brazo_i
                for r, k in zip(rangos, barras, strict=True)
            ]
        )
        curvas = tuple(np.concatenate([f[columna][r] for r in rangos]) * factor for f in fuentes)
        p1, p2 = (float(v["p1"][0]), float(v["p1"][1])), (float(v["p2"][0]), float(v["p2"][1]))
        lado = -1.0 if clave == "M" else 1.0
        if plano == "xz":
            # ``z`` local es horizontal: el positivo va hacia donde apunta en la planta.
            arriba = np.array([p1[1] - p2[1], p2[0] - p1[0]]) * (-1.0 if al_reves(p1, p2) else 1.0)
            lado = 1.0 if float(ejes[barras[0]][2][:2] @ arriba) >= 0 else -1.0
        vigas.append(CurvaViga(v["id"], p1, p2, s, curvas, lado))
        maximo = max(maximo, *(float(np.abs(c).max()) for c in curvas))
    return DiagramaPlanta(clave, vigas, maximo=maximo, decimales=2 if clave == "D" else 1)


def rotulos(curva: CurvaViga, maximo: float) -> list[tuple[int, float]]:
    """``(estación, valor)`` de lo que se escribe en una viga: los dos apoyos y el mayor
    de cada signo en el tramo, sin repetir ni escribir valores despreciables. En una
    envolvente, cada curva da los de su signo."""
    n = len(curva.s)
    salida: dict[tuple[int, bool], float] = {}
    varias = len(curva.curvas) > 1
    for k, valores in enumerate(curva.curvas):
        for i in (0, n - 1, int(np.argmax(valores)), int(np.argmin(valores))):
            v = float(valores[i])
            if abs(v) < MINIMO_ROTULADO * maximo or (varias and (v > 0) != (k == 0)):
                continue
            if 0 < i < n - 1 and any(
                abs(v - float(valores[j])) < IGUALES * maximo for j in (0, n - 1)
            ):
                continue  # el extremo del tramo es el del apoyo: ya está escrito
            salida.setdefault((i, v > 0), v)
    return [(i, v) for (i, _), v in sorted(salida.items())]


def _tinta(v: float) -> QColor:
    return QColor(estilo.actual.positivo if v > 0 else estilo.actual.negativo)


def _cartel(p: QPainter, caja: QRectF, texto: str, color: QColor) -> None:
    fondo = QColor(estilo.actual.panel)
    fondo.setAlpha(215)
    p.fillRect(caja, fondo)
    p.setPen(color)
    p.drawText(caja, int(Qt.AlignmentFlag.AlignCenter), texto)


def pintar(
    p: QPainter,
    a_pantalla: Callable[[float, float], QPointF],
    escala: float,
    d: DiagramaPlanta,
    valores: bool,
) -> None:
    """Dibuja ``d`` en la planta; ``escala`` son píxeles por unidad de longitud."""
    p.save()
    fuente = QFont(p.font())
    fuente.setWeight(QFont.Weight.DemiBold)
    p.setFont(fuente)
    fm = p.fontMetrics()
    alto = fm.height()
    if valores:
        for x, y, n in d.axiles:
            q = a_pantalla(x, y)
            texto = coma(n, d.decimales)
            ancho = fm.horizontalAdvance(texto) + 6
            _cartel(p, QRectF(q.x() + 10, q.y() - alto - 8, ancho, alto), texto, _tinta(n))
    if d.maximo <= 1e-12 or not d.vigas:
        p.restore()
        return
    medio = float(np.mean([math.dist(v.p1, v.p2) for v in d.vigas]))
    px = ALTURA * medio * escala / d.maximo
    ocupadas: list[QRectF] = []
    carteles: list[tuple[QTransform, QRectF, str, QColor]] = []
    for v in d.vigas:
        inicio, fin = (v.p2, v.p1) if al_reves(v.p1, v.p2) else (v.p1, v.p2)
        a, b = a_pantalla(*inicio), a_pantalla(*fin)
        largo = math.hypot(b.x() - a.x(), b.y() - a.y())
        xs = v.s * escala
        if al_reves(v.p1, v.p2):
            xs = largo - xs
        # Ejes de lectura: x a lo largo de la viga, y de la pantalla hacia abajo.
        giro = QTransform()
        giro.translate(a.x(), a.y())
        giro.rotate(math.degrees(math.atan2(b.y() - a.y(), b.x() - a.x())))
        p.save()
        p.setTransform(giro, True)
        for signo in (1, -1):
            curva = v.curvas[0] if signo > 0 else v.curvas[-1]
            parte = np.where(signo * curva > 0, curva, 0.0)
            if not parte.any():
                continue
            ys = -v.lado * parte * px
            c = QColor(estilo.actual.acento) if d.clave == "D" else _tinta(signo)
            relleno = QColor(c)
            relleno.setAlpha(34)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(relleno)
            puntos = [QPointF(float(x), float(y)) for x, y in zip(xs, ys, strict=True)]
            borde = [QPointF(float(xs[0]), 0.0), *puntos, QPointF(float(xs[-1]), 0.0)]
            p.drawPolygon(QPolygonF(borde))
            # El contorno, solo donde hay diagrama: sobre el eje taparía la viga.
            p.setPen(QPen(c, 1.25))
            for q, r in pairwise(borde):
                if q.y() or r.y():
                    p.drawLine(q, r)
        p.setBrush(Qt.BrushStyle.NoBrush)
        if valores and largo >= LARGO_ROTULADO:
            for i, valor in rotulos(v, d.maximo):
                texto = coma(valor, d.decimales)
                ancho = fm.horizontalAdvance(texto) + 6
                y = -v.lado * valor * px
                y = y - alto - 1 if y < 0 else y + 1
                # En los apoyos el número va hacia adentro de su viga, para no pisar el de
                # la viga de al lado.
                x = min(max(float(xs[i]) - ancho / 2, 7.0), largo - ancho - 7.0)
                caja = QRectF(x, y, ancho, alto)
                # En una esquina se juntan los números de dos vigas: el segundo se corre
                # hacia adentro de la suya.
                paso = ancho / 2 if x < largo / 2 else -ancho / 2
                for _ in range(INTENTOS):
                    if not any(o.intersects(giro.mapRect(caja)) for o in ocupadas):
                        break
                    caja.translate(paso, 0.0)
                ocupadas.append(giro.mapRect(caja))
                carteles.append((giro, caja, texto, _tinta(valor)))
        p.restore()
    # Los números van al final: ningún diagrama los tapa.
    base = p.transform()
    for giro, caja, texto, color in carteles:
        p.setTransform(giro * base)
        _cartel(p, caja, texto, color)
    p.restore()
