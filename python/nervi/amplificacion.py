# SPDX-License-Identifier: GPL-3.0-or-later
"""Cuánto cambian los resultados del edificio con el segundo orden P-Δ respecto del
primer orden (issue #19, etapa Cálculo). Sin Qt.

Compara resultados que ya calculó el motor en la misma llamada
(:attr:`nervi.modelo3d.Resultados3D.primer_orden`): los extremos por elemento salen de
:meth:`nervi.idealizacion.ModeloCalculo.resumen` (en Rust) y las derivas de
:meth:`nervi.modelo3d.Resultados3D.derivas`; acá solo se dividen arreglos, sin
recorrer barras en Python.

La **amplificación** de un valor es ``|P-Δ| / |1.er orden|``. Donde el primer orden es
prácticamente nulo (``|v| ≤ 1e-9`` del mayor de su columna, por ejemplo la deriva en Y
con viento solo en X) no hay amplificación y vale ``nan``.

>>> import numpy as np
>>> cociente(np.array([2.0, -4.0, 0.0]), np.array([2.1, -4.4, 1e-20])).round(3)
array([1.05, 1.1 ,  nan])
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .modelo3d import Modelo3D, Resultados3D

#: Debajo de esta fracción del mayor valor de primer orden no hay amplificación.
NULO = 1e-9
#: Momentos que entran en el «|M| máx.» de cada tipo de elemento: en vigas, la flexión
#: vertical; en columnas y muros, la de los dos planos.
MOMENTOS = {
    "vigas": ("Mz_max", "Mz_min"),
    "columnas": ("Mz_max", "Mz_min", "My_max", "My_min"),
    "muros": ("Mz_max", "Mz_min", "My_max", "My_min"),
}


def cociente(primero: np.ndarray, segundo: np.ndarray) -> np.ndarray:
    """``|segundo| / |primero|`` elemento a elemento; ``nan`` donde ``primero`` es
    prácticamente nulo (:data:`NULO`)."""
    a = np.abs(np.asarray(primero, dtype=np.float64))
    b = np.abs(np.asarray(segundo, dtype=np.float64))
    referencia = float(a.max(initial=0.0))
    valido = a > NULO * referencia
    salida = np.full(a.shape, np.nan)
    np.divide(b, a, out=salida, where=valido)
    return salida


def momento_maximo(resumen: dict[str, np.ndarray], lista: str) -> np.ndarray:
    """``|M| máx.`` de cada elemento de un resumen por elemento (:data:`MOMENTOS`)."""
    return np.max(np.abs(np.stack([resumen[c] for c in MOMENTOS[lista]])), axis=0)


@dataclass(frozen=True)
class ComparacionElementos:
    """``|M| máx.`` de cada elemento en los dos análisis y su amplificación, alineados
    por ``id`` (el orden del resumen)."""

    id: np.ndarray
    primer_orden: np.ndarray
    segundo_orden: np.ndarray
    amplificacion: np.ndarray

    def de(self, id: int) -> int | None:
        """Posición del elemento ``id`` (``None`` si no tiene barras)."""
        k = np.flatnonzero(self.id == id)
        return int(k[0]) if k.size else None


def elementos(
    primero: dict[str, np.ndarray], segundo: dict[str, np.ndarray], lista: str
) -> ComparacionElementos:
    """Compara los resúmenes por elemento de ``lista`` del primer orden y del P-Δ, de la
    misma combinación o envolvente. Lanza ``ValueError`` si no son de los mismos
    elementos."""
    if not np.array_equal(primero["id"], segundo["id"]):
        raise ValueError("los dos resúmenes no son de los mismos elementos")
    m1, m2 = momento_maximo(primero, lista), momento_maximo(segundo, lista)
    return ComparacionElementos(primero["id"].copy(), m1, m2, cociente(m1, m2))


def pisos(res: Resultados3D, nombre: str) -> dict[str, np.ndarray]:
    """Derivas de cada piso en la combinación ``nombre`` de ``res`` (resuelto con P-Δ):
    ``maestro``, ``z``, ``h`` y, por dirección ``d`` de ``x`` e ``y``,
    ``deriva_d_1`` (primer orden), ``deriva_d_2`` (P-Δ) y ``amplificacion_d``. Lanza
    ``ValueError`` sin segundo orden o sin diafragmas."""
    lineal = res.primer_orden
    if lineal is None:
        raise ValueError("los resultados no son de un análisis de segundo orden")
    d1, d2 = lineal.derivas(nombre), res.derivas(nombre)
    salida = {k: d1[k].copy() for k in ("maestro", "z", "h")}
    referencia = max(float(np.abs(d1[f"deriva_{d}"]).max(initial=0.0)) for d in "xy")
    for d in "xy":
        a, b = d1[f"deriva_{d}"], d2[f"deriva_{d}"]
        # Una deriva de primer orden nula da un P-Δ nulo salvo el redondeo: se muestran
        # en cero las dos, con la misma referencia en X y en Y.
        nulo = np.abs(a) <= NULO * referencia
        salida[f"deriva_{d}_1"] = np.where(nulo, 0.0, a)
        salida[f"deriva_{d}_2"] = np.where(nulo, 0.0, b)
        salida[f"amplificacion_{d}"] = np.where(nulo, np.nan, cociente(a, b))
    return salida


def maxima(res: Resultados3D) -> tuple[float, str] | None:
    """La mayor amplificación de deriva de piso entre todas las combinaciones de
    ``res`` y la combinación que la da; ``None`` sin segundo orden, sin diafragmas o si
    ninguna combinación desplaza los pisos."""
    if res.primer_orden is None:
        return None
    mayor: tuple[float, str] | None = None
    try:
        for nombre in res.combinaciones:
            p = pisos(res, nombre)
            valores = np.concatenate([p["amplificacion_x"], p["amplificacion_y"]])
            if np.isfinite(valores).any():
                v = float(np.nanmax(valores))
                if mayor is None or v > mayor[0]:
                    mayor = (v, nombre)
    except ValueError:
        return None
    return mayor


def estimacion(
    modelo: Modelo3D, casos: list[str], nombre: str, factores: dict[str, float]
) -> dict[str, np.ndarray]:
    """Para comparar con el P-Δ, la amplificación que estima el índice de estabilidad de
    cada piso con las mismas inercias del modelo: ``1/(1 - Q)`` (ACI 318-19
    §6.6.4.6.2), con ``Q`` de :meth:`nervi.Modelo3D.estabilidad` y la flexibilidad
    lateral de los casos ``Wx`` y ``Wy`` si están entre los ``casos`` del modelo.
    Devuelve ``carga_vertical`` (``ΣPu``), ``q_x``, ``q_y``, ``estimada_x`` y
    ``estimada_y`` por piso (``nan`` si ``Q ≥ 1``). Lanza ``ValueError`` sin
    diafragmas."""
    laterales = {d: f"W{d}" for d in "xy" if f"W{d}" in casos}
    est = modelo.estabilidad({nombre: factores}, laterales=laterales)
    q = est.indice[0]
    estimada = np.full(q.shape, np.nan)
    np.divide(1.0, 1.0 - q, out=estimada, where=q < 1.0)
    return {
        "carga_vertical": est.carga_vertical[0].copy(),
        "q_x": q[:, 0].copy(),
        "q_y": q[:, 1].copy(),
        "estimada_x": estimada[:, 0],
        "estimada_y": estimada[:, 1],
    }
