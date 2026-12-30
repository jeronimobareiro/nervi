# SPDX-License-Identifier: GPL-3.0-or-later
"""Revisión de geometría del edificio y fusión de nudos cercanos (Idea 5: M32 y M33).

:func:`revisar` busca en el :class:`nervi.fisico.ModeloFisico` lo que suele ser un
error de dibujo y da un :class:`Problema` por cada uno, con los elementos, el piso y
un punto para ir a verlo:

- ``nudos_cercanos``: extremos de elementos distintos a menos de la tolerancia sin
  ser el mismo punto (se quisieron iguales; el modelo de cálculo no los une).
- ``superpuestos``: vigas del mismo piso, o muros, encimados sobre la misma recta, y
  columnas repetidas en el mismo lugar.
- ``corto``: vigas y muros más cortos que ``largo_minimo``.
- ``sin_apoyo``: columnas que no nacen de una columna ni de un muro (salvo en el
  piso más bajo).
- ``losa_sin_cerrar``: losas con bordes sin viga ni muro debajo.

Son avisos: un voladizo o una columna sobre una viga pueden ser a propósito.
:func:`fusionar_nudos` junta los puntos a menos de la tolerancia (en cadena) en el
primero del grupo, con prioridad de columnas, muros, vigas y losas, y quita los
elementos que quedan sin largo.

La búsqueda (pares cercanos, grupos, superposiciones, bordes y columnas sin apoyo) va
en Rust (``nervi_core::planta``); este módulo arma los datos y redacta los avisos.
"""

from __future__ import annotations

import copy
import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np

from . import _core
from .enganche import _segmentos

if TYPE_CHECKING:
    from .fisico import ModeloFisico

#: Tipos de problema, con su nombre para la interfaz.
TIPOS = {
    "nudos_cercanos": "Nudos cercanos",
    "superpuestos": "Elementos superpuestos",
    "corto": "Elemento muy corto",
    "sin_apoyo": "Columna sin apoyo",
    "losa_sin_cerrar": "Losa sin cerrar",
}
#: Tolerancia por omisión de la revisión y de la fusión, en metros.
TOLERANCIA_M = 0.01
#: Largo por debajo del cual una viga o un muro se avisa como muy corto, en metros.
LARGO_MINIMO_M = 0.10
_METROS = {"mm": 1e-3, "cm": 1e-2, "m": 1.0}

Elemento = tuple[str, int]


@dataclass(frozen=True)
class Problema:
    """Un problema de la geometría del edificio."""

    tipo: str
    elementos: tuple[Elemento, ...]
    piso: int | None
    punto: tuple[float, float]  # dónde mirarlo en planta
    detalle: str

    @property
    def nombre(self) -> str:
        return TIPOS[self.tipo]


def tolerancia_por_omision(mf: ModeloFisico) -> float:
    """:data:`TOLERANCIA_M` en la unidad del modelo."""
    return TOLERANCIA_M / _METROS.get(mf.longitud, 1.0)


def _num(v: float, unidad: str) -> str:
    return f"{v:.3f} {unidad}".replace(".", ",")


def _pts(lista: Sequence[Sequence[float]]) -> np.ndarray:
    return np.asarray(lista, dtype=float).reshape(-1, 2)


def _puntos_planta(datos: dict) -> list[tuple[tuple[float, float], Elemento, int | None]]:
    """Cada punto de la planta con su elemento y su piso, en el orden de prioridad de
    la fusión: columnas, muros, vigas y vértices de losas."""
    salida = []
    for c in datos["columnas"]:
        salida.append((tuple(c["punto"]), ("columnas", c["id"]), c["hasta"]))
    for lista, clave in (("muros", "hasta"), ("vigas", "piso")):
        for e in datos[lista]:
            salida.append((tuple(e["p1"]), (lista, e["id"]), e[clave]))
            salida.append((tuple(e["p2"]), (lista, e["id"]), e[clave]))
    for losa in datos["losas"]:
        for q in losa["contorno"]:
            salida.append((tuple(q), ("losas", losa["id"]), losa["piso"]))
    return salida


def revisar(
    mf: ModeloFisico, tolerancia: float | None = None, largo_minimo: float | None = None
) -> list[Problema]:
    """Los problemas de geometría de ``mf`` (un :class:`~nervi.fisico.ModeloFisico`),
    con ``tolerancia`` y ``largo_minimo`` en la unidad del modelo (por omisión 1 cm y
    10 cm). En el orden de :data:`TIPOS`."""
    datos = mf._datos  # solo lectura
    u = mf.longitud
    tol = tolerancia_por_omision(mf) if tolerancia is None else float(tolerancia)
    lmin = LARGO_MINIMO_M / _METROS.get(u, 1.0) if largo_minimo is None else float(largo_minimo)
    nivel = {p["id"]: p["nivel"] for p in datos["pisos"]}
    problemas: list[Problema] = []

    # Nudos cercanos: un aviso por grupo de puntos que se juntarían (los mismos grupos
    # que fusionar_nudos), con el elemento que manda y los que tienen puntos corridos.
    pts = _puntos_planta(datos)
    grupos_pts: dict[int, list[int]] = {}
    if pts:
        for k, r in enumerate(_core.agrupar(_pts([p for p, _, _ in pts]), tol)):
            grupos_pts.setdefault(r, []).append(k)
    for r, ks in grupos_pts.items():
        base = pts[r][0]
        corridos = [k for k in ks if pts[k][0] != base]
        if not corridos:
            continue
        elementos = [pts[r][1]]
        for k in corridos:
            if pts[k][1] not in elementos:
                elementos.append(pts[k][1])
        if len(elementos) < 2:
            continue  # puntos del mismo elemento (p. ej. un vértice de losa repetido)
        d = max(math.dist(base, pts[k][0]) for k in corridos)
        problemas.append(
            Problema(
                "nudos_cercanos",
                tuple(elementos),
                pts[corridos[0]][2],
                base,
                f"Puntos a {_num(d, u)}, menos que la tolerancia: no se unen en el cálculo",
            )
        )

    # Superpuestos: vigas por piso y muros por piso de arriba.
    for lista, clave in (("vigas", "piso"), ("muros", "hasta")):
        els = datos[lista]
        segs = [(tuple(e["p1"]), tuple(e["p2"])) for e in els]
        grupo = [int(e[clave]) for e in els]
        for i, j, solape in _core.superpuestos(_segmentos(segs), grupo, tol):
            a, b = els[i], els[j]
            medio = tuple((np.asarray(a["p1"]) + np.asarray(a["p2"])) / 2)
            problemas.append(
                Problema(
                    "superpuestos",
                    ((lista, a["id"]), (lista, b["id"])),
                    a[clave],
                    medio,
                    f"Se superponen {_num(solape, u)} sobre la misma recta",
                )
            )
    # Columnas repetidas: en el mismo lugar y con tramos de altura que se pisan.
    cols = datos["columnas"]
    rep = _core.agrupar(_pts([c["punto"] for c in cols]), tol)
    grupos: dict[int, list[dict]] = {}
    for c, r in zip(cols, rep, strict=True):
        grupos.setdefault(r, []).append(c)
    for g in grupos.values():
        for k, a in enumerate(g):
            for b in g[k + 1 :]:
                if min(nivel[a["hasta"]], nivel[b["hasta"]]) > max(
                    nivel[a["desde"]], nivel[b["desde"]]
                ):
                    problemas.append(
                        Problema(
                            "superpuestos",
                            (("columnas", a["id"]), ("columnas", b["id"])),
                            a["hasta"],
                            tuple(a["punto"]),
                            "Dos columnas en el mismo lugar y en la misma altura",
                        )
                    )

    # Elementos muy cortos.
    for lista, clave in (("vigas", "piso"), ("muros", "hasta")):
        for e in datos[lista]:
            largo = math.dist(e["p1"], e["p2"])
            if largo < lmin:
                problemas.append(
                    Problema(
                        "corto",
                        ((lista, e["id"]),),
                        e[clave],
                        tuple(e["p1"]),
                        f"Mide {_num(largo, u)} (menos de {_num(lmin, u)})",
                    )
                )

    # Columnas sin apoyo: ni columna ni muro que llegue a su base.
    abajo = min(nivel.values(), default=0.0)
    por_base: dict[int, list[dict]] = {}
    for c in cols:
        if nivel[c["desde"]] > abajo:
            por_base.setdefault(c["desde"], []).append(c)
    for piso_base, cs in por_base.items():
        z = nivel[piso_base]
        apoyos = [c["punto"] for c in cols if nivel[c["desde"]] < z <= nivel[c["hasta"]]]
        muros = [
            (tuple(m["p1"]), tuple(m["p2"]))
            for m in datos["muros"]
            if nivel[m["desde"]] < z <= nivel[m["hasta"]]
        ]
        for k in _core.puntos_sin_apoyo(
            _pts([c["punto"] for c in cs]), _pts(apoyos), _segmentos(muros), tol
        ):
            c = cs[k]
            problemas.append(
                Problema(
                    "sin_apoyo",
                    (("columnas", c["id"]),),
                    piso_base,
                    tuple(c["punto"]),
                    "No hay columna ni muro debajo: apoya en una viga o en nada",
                )
            )

    # Losas con bordes sin viga ni muro, piso por piso.
    losas_de: dict[int, list[dict]] = {}
    for losa in datos["losas"]:
        losas_de.setdefault(losa["piso"], []).append(losa)
    for piso, losas in losas_de.items():
        z = nivel[piso]
        apoyos = [(tuple(v["p1"]), tuple(v["p2"])) for v in datos["vigas"] if v["piso"] == piso]
        apoyos += [
            (tuple(m["p1"]), tuple(m["p2"]))
            for m in datos["muros"]
            if nivel[m["desde"]] < z <= nivel[m["hasta"]]
        ]
        contornos = [[(float(q[0]), float(q[1])) for q in s["contorno"]] for s in losas]
        for losa, lados in zip(
            losas, _core.losas_sin_apoyo(contornos, _segmentos(apoyos), tol), strict=True
        ):
            if not lados:
                continue
            c = losa["contorno"]
            k = lados[0]
            a, b = c[k], c[(k + 1) % len(c)]
            n = len(lados)
            problemas.append(
                Problema(
                    "losa_sin_cerrar",
                    (("losas", losa["id"]),),
                    piso,
                    ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2),
                    f"{n} borde{'s' if n > 1 else ''} sin viga ni muro debajo",
                )
            )
    orden = list(TIPOS)
    return sorted(problemas, key=lambda p: orden.index(p.tipo))


def nudos_a_fusionar(mf: ModeloFisico, tolerancia: float | None = None) -> int:
    """Cuántos puntos movería :func:`fusionar_nudos` con ``tolerancia`` (sin cambiar
    ``mf``)."""
    tol = tolerancia_por_omision(mf) if tolerancia is None else float(tolerancia)
    xy = [p for p, _, _ in _puntos_planta(mf._datos)]
    if not xy:
        return 0
    rep = _core.agrupar(_pts(xy), tol)
    return sum(1 for k, r in enumerate(rep) if xy[r] != xy[k])


def fusionar_nudos(mf: ModeloFisico, tolerancia: float | None = None) -> dict[str, int]:
    """Junta los puntos de la planta a menos de ``tolerancia`` (en cadena) en el
    primero de cada grupo: manda una columna, después un muro, una viga y por último
    un vértice de losa (M33). Las vigas y los muros que quedan sin largo se quitan, y
    los vértices repetidos de las losas también. Cambia ``mf`` entero o nada.

    Devuelve cuántos ``puntos`` se movieron y cuántos elementos se ``quitaron``."""
    tol = tolerancia_por_omision(mf) if tolerancia is None else float(tolerancia)
    datos = copy.deepcopy(mf._datos)
    pts = _puntos_planta(datos)
    xy = [p for p, _, _ in pts]
    rep = _core.agrupar(_pts(xy), tol)
    nuevos = [list(xy[r]) for r in rep]
    movidos = sum(1 for k, r in enumerate(rep) if xy[r] != xy[k])
    if not movidos:
        return {"puntos": 0, "quitados": 0}
    k = 0
    for c in datos["columnas"]:
        c["punto"] = nuevos[k]
        k += 1
    for lista in ("muros", "vigas"):
        for e in datos[lista]:
            e["p1"], e["p2"] = nuevos[k], nuevos[k + 1]
            k += 2
    for losa in datos["losas"]:
        m = len(losa["contorno"])
        contorno = nuevos[k : k + m]
        k += m
        limpio = [q for i, q in enumerate(contorno) if q != contorno[i - 1]]
        losa["contorno"] = limpio
    quitados = 0
    for lista in ("muros", "vigas"):
        antes = len(datos[lista])
        datos[lista] = [e for e in datos[lista] if e["p1"] != e["p2"]]
        quitados += antes - len(datos[lista])
    antes = len(datos["losas"])
    datos["losas"] = [s for s in datos["losas"] if len(s["contorno"]) >= 3]
    quitados += antes - len(datos["losas"])
    mf._probar(datos)
    return {"puntos": movidos, "quitados": quitados}
