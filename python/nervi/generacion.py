# SPDX-License-Identifier: GPL-3.0-or-later
"""Generación automática del edificio (Idea 5, *Modelo esencial*: M14, M15 y M16).

- :func:`agregar_grilla` (M14): la grilla de ejes de replanteo en un paso, con la
  cantidad, las separaciones y los nombres.
- :func:`vigas_automaticas` (M15): una viga sobre cada eje entre columnas
  consecutivas del piso, donde todavía no hay viga.
- :func:`losas_automaticas` (M16): una losa en cada paño cerrado por vigas y muros del
  piso que todavía no tiene losa.

La geometría (columnas sobre cada eje, paños de la planta y paños libres) va en Rust
(``nervi_core::planta``); este módulo solo arma los elementos y los agrega al
:class:`nervi.fisico.ModeloFisico`. Cada función cambia el modelo entero o nada: si
un elemento no es válido, lanza :class:`nervi.formato.FormatoError` y el modelo
queda como estaba. Se usan como métodos de :class:`~nervi.fisico.ModeloFisico`.

>>> from nervi.fisico import ModeloFisico
>>> mf = ModeloFisico()
>>> pb = mf.agregar_piso("PB", 0.0)
>>> p1 = mf.agregar_piso("P1", 3.0)
>>> h = mf.agregar_material("H-25", "hormigon", fc=25.0)
>>> c = mf.agregar_seccion("C 30x30", "rectangular", b=300.0, h=300.0)
>>> v = mf.agregar_seccion("V 20x50", "rectangular", b=200.0, h=500.0)
>>> len(mf.agregar_grilla([5.0, 5.0], [4.0]))  # ejes A, B, C y 1, 2
5
>>> for x in (0.0, 5.0, 10.0):
...     for y in (0.0, 4.0):
...         _ = mf.agregar_columna((x, y), pb, p1, c, h)
>>> len(mf.vigas_automaticas(p1, v, h))
7
>>> len(mf.losas_automaticas(p1, 120.0, h))
2
"""

from __future__ import annotations

import string
from collections.abc import Callable, Iterable, Iterator, Sequence
from typing import TYPE_CHECKING

from .enganche import panos_libres, vigas_entre_columnas

if TYPE_CHECKING:
    from .fisico import ModeloFisico

#: Metros por unidad de longitud del modelo físico.
_METROS = {"mm": 1e-3, "cm": 1e-2, "m": 1.0}


def tolerancia(mf: ModeloFisico) -> float:
    """Distancia a la que dos puntos del modelo se toman como el mismo: 1 µm en la
    unidad del modelo, la misma que usan las herramientas de dibujo."""
    return 1e-6 / _METROS.get(mf.longitud, 1.0)


def letras() -> Iterator[str]:
    """A, B, …, Z, AA, AB, … (los nombres de los ejes verticales)."""
    for n in range(1, 4):
        for k in range(26**n):
            s = ""
            for _ in range(n):
                k, r = divmod(k, 26)
                s = string.ascii_uppercase[r] + s
            yield s


def _numeros() -> Iterator[str]:
    return (str(k) for k in range(1, 100_000))


def _en_bloque(mf: ModeloFisico, cambio: Callable[[ModeloFisico], list[int]]) -> list[int]:
    """Aplica ``cambio`` (que solo agrega elementos) sobre ``mf``; si falla, quita lo
    que llegó a agregar y deja el modelo como estaba."""
    from .formato import fisico as _formato

    largos = {k: len(v) for k, v in mf._datos.items() if isinstance(v, list)}
    try:
        return cambio(mf)
    except BaseException:
        for k, n in largos.items():
            del mf._datos[k][n:]
        mf._ctx = _formato.contexto(mf._datos)
        raise


def _lista(mf: ModeloFisico, nombre: str) -> list[dict]:
    """La lista tal cual (sin copiar): solo para leer."""
    return mf._datos[nombre]


def agregar_grilla(
    mf: ModeloFisico,
    separaciones_x: Sequence[float],
    separaciones_y: Sequence[float],
    *,
    origen: Sequence[float] = (0.0, 0.0),
    vuelo: float = 1.0,
    nombres_x: Sequence[str] | None = None,
    nombres_y: Sequence[str] | None = None,
) -> list[int]:
    """Agrega la grilla de ejes de replanteo en un paso (M14).

    Hay ``len(separaciones_x) + 1`` ejes verticales (``x`` constante) desde
    ``origen[0]`` y ``len(separaciones_y) + 1`` horizontales desde ``origen[1]``,
    separados lo que dicen las listas (en la unidad del modelo, mayores que cero).
    Cada eje pasa ``vuelo`` más allá de los ejes extremos. Los verticales se llaman
    con letras (A, B…) y los horizontales con números (1, 2…), como los que se
    dibujan con el mouse, salteando los nombres que ya se usan, salvo que
    ``nombres_x`` o ``nombres_y`` den los suyos. Los verticales van de abajo hacia
    arriba y los horizontales de izquierda a derecha (la burbuja en ``p2``).
    Devuelve los ``id`` de los ejes nuevos, primero los verticales."""
    ejes = ejes_grilla(
        mf,
        separaciones_x,
        separaciones_y,
        origen=origen,
        vuelo=vuelo,
        nombres_x=nombres_x,
        nombres_y=nombres_y,
    )

    def cambio(m: ModeloFisico) -> list[int]:
        return [m.agregar_eje(n, a, b) for n, a, b in ejes]

    return _en_bloque(mf, cambio)


def vigas_automaticas(
    mf: ModeloFisico,
    piso: int,
    seccion: int,
    material: int,
    *,
    tol: float | None = None,
) -> list[int]:
    """Agrega las vigas del ``piso`` sobre los ejes, entre columnas (M15).

    Toma las columnas que llegan al piso desde abajo o que salen de él hacia arriba
    y, en cada eje de replanteo, pone una viga entre cada par de columnas
    consecutivas que caen sobre él, salvo donde ya hay una viga del piso sobre ese
    eje. Devuelve los ``id`` de las vigas nuevas, en el orden de los ejes."""
    tramos = tramos_vigas(mf, piso, tol=tol)

    def cambio(m: ModeloFisico) -> list[int]:
        return [m.agregar_viga(piso, a, b, seccion, material) for a, b in tramos]

    return _en_bloque(mf, cambio)


def losas_automaticas(
    mf: ModeloFisico,
    piso: int,
    espesor: float,
    material: int,
    *,
    tol: float | None = None,
) -> list[int]:
    """Agrega una losa de ``espesor`` (mm) en cada paño del ``piso`` cerrado por sus
    vigas y por los muros que llegan a él, salvo en los que ya tienen losa (M16) y en
    los que tapa un hueco del piso (#148).

    Los contornos son los mismos que da la herramienta *Losa* con un clic adentro
    del paño (:func:`nervi.enganche.pano_en`). Devuelve los ``id`` de las losas
    nuevas, de abajo hacia arriba y de izquierda a derecha."""
    contornos = contornos_losas(mf, piso, tol=tol)

    def cambio(m: ModeloFisico) -> list[int]:
        return [m.agregar_losa(piso, c, espesor, material) for c in contornos]

    return _en_bloque(mf, cambio)


def fijo_automatico(mf: ModeloFisico, punto: Sequence[float], *, tol: float | None = None) -> str:
    """Punto fijo de una columna nueva en ``punto`` según los ejes extremos del
    edificio (issue #144): sobre un eje extremo en X y otro en Y, la esquina exterior;
    sobre uno solo, el centro de la cara exterior; si no, el centro. Sin ejes, el
    centro. Vale para columnas sin girar: X e Y de la sección son los de la planta.

    >>> from nervi.fisico import ModeloFisico
    >>> mf = ModeloFisico()
    >>> ids = agregar_grilla(mf, [6.0, 6.0], [5.0])
    >>> [fijo_automatico(mf, p) for p in ((0.0, 0.0), (6.0, 5.0), (12.0, 2.0), (6.0, 2.0))]
    ['x-y-', 'y+', 'x+', 'centro']
    """
    ejes = _lista(mf, "ejes")
    if not ejes:
        return "centro"
    if tol is None:
        tol = tolerancia(mf)
    xs = [x for e in ejes for x in (e["p1"][0], e["p2"][0]) if abs(e["p1"][0] - e["p2"][0]) <= tol]
    ys = [y for e in ejes for y in (e["p1"][1], e["p2"][1]) if abs(e["p1"][1] - e["p2"][1]) <= tol]

    def lado(v: float, valores: list[float]) -> str:
        if len(set(valores)) < 2:
            return ""
        if abs(v - min(valores)) <= tol:
            return "-"
        if abs(v - max(valores)) <= tol:
            return "+"
        return ""

    lx, ly = lado(punto[0], xs), lado(punto[1], ys)
    fijo = (f"x{lx}" if lx else "") + (f"y{ly}" if ly else "")
    return fijo or "centro"


def tramos_vigas(mf: ModeloFisico, piso: int, *, tol: float | None = None) -> list[tuple]:
    """Los tramos ``(p1, p2)`` que agregaría :func:`vigas_automaticas` (vista previa)."""
    mf.nivel(piso)  # KeyError si el piso no existe
    tol = tolerancia(mf) if tol is None else float(tol)
    columnas = [
        tuple(c["punto"]) for c in _lista(mf, "columnas") if piso in (c["desde"], c["hasta"])
    ]
    ejes = [(tuple(e["p1"]), tuple(e["p2"])) for e in _lista(mf, "ejes")]
    existentes = [
        (tuple(v["p1"]), tuple(v["p2"])) for v in _lista(mf, "vigas") if v["piso"] == piso
    ]
    return vigas_entre_columnas(ejes, columnas, existentes, tol)


def contornos_losas(mf: ModeloFisico, piso: int, *, tol: float | None = None) -> list[list[tuple]]:
    """Los contornos que agregaría :func:`losas_automaticas` (vista previa)."""
    mf.nivel(piso)  # KeyError si el piso no existe
    tol = tolerancia(mf) if tol is None else float(tol)
    apoyos = [(tuple(e["p1"]), tuple(e["p2"])) for e in _lista(mf, "vigas") if e["piso"] == piso]
    apoyos += [(tuple(e["p1"]), tuple(e["p2"])) for e in _lista(mf, "muros") if e["hasta"] == piso]
    ocupados = [losa["contorno"] for losa in _lista(mf, "losas") if losa["piso"] == piso]
    huecos = [h["contorno"] for h in _lista(mf, "huecos") if h["piso"] == piso]
    return panos_libres(apoyos, ocupados, tol, huecos)


def ejes_grilla(
    mf: ModeloFisico,
    separaciones_x: Sequence[float],
    separaciones_y: Sequence[float],
    *,
    origen: Sequence[float] = (0.0, 0.0),
    vuelo: float = 1.0,
    nombres_x: Sequence[str] | None = None,
    nombres_y: Sequence[str] | None = None,
) -> list[tuple[str, tuple, tuple]]:
    """Los ejes ``(nombre, p1, p2)`` que agregaría :func:`agregar_grilla` (vista
    previa), primero los verticales. Lanza ``ValueError`` como ella."""
    sx = [float(s) for s in separaciones_x]
    sy = [float(s) for s in separaciones_y]
    if any(not s > 0.0 for s in (*sx, *sy)):
        raise ValueError("las separaciones entre ejes tienen que ser mayores que cero")
    if not vuelo >= 0.0:
        raise ValueError("el vuelo de los ejes no puede ser negativo")
    x0, y0 = float(origen[0]), float(origen[1])
    xs, ys = [x0], [y0]
    for s in sx:
        xs.append(xs[-1] + s)
    for s in sy:
        ys.append(ys[-1] + s)
    usados = {e["nombre"] for e in _lista(mf, "ejes")}

    def nombres(
        propios: Sequence[str] | None, generador: Iterable[str], cantidad: int
    ) -> list[str]:
        if propios is not None:
            dados = [str(n) for n in propios]
            if len(dados) != cantidad:
                raise ValueError(f"hacen falta {cantidad} nombres de ejes, no {len(dados)}")
            return dados
        salida = []
        for n in generador:
            if n not in usados:
                salida.append(n)
                if len(salida) == cantidad:
                    return salida
        raise ValueError("no quedan nombres libres para los ejes")

    nx = nombres(nombres_x, letras(), len(xs))
    ny = nombres(nombres_y, _numeros(), len(ys))
    ya, yb = ys[0] - vuelo, ys[-1] + vuelo
    xa, xb = xs[0] - vuelo, xs[-1] + vuelo
    return [(n, (x, ya), (x, yb)) for n, x in zip(nx, xs, strict=True)] + [
        (n, (xa, y), (xb, y)) for n, y in zip(ny, ys, strict=True)
    ]
