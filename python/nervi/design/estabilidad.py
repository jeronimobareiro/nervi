# SPDX-License-Identifier: GPL-3.0-or-later
"""Pisos desplazables del edificio (ACI 318-19 §6.6.4): el índice de estabilidad de
cada piso para sus columnas y sus vigas, y la envolvente con que se diseñan las vigas.

La clasificación es por piso, combinación y dirección, con las inercias reducidas de
§6.6.3.1.1. Convenciones en ``docs/convenciones.md`` §Pisos desplazables.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING

import numpy as np

from ..idealizacion import TIPOS_CASO
from .aci318.columna import FACTORES_INERCIA, es_desplazable, factor_desplazable

if TYPE_CHECKING:
    from ..idealizacion import ModeloCalculo
    from ..modelo3d import EstabilidadPisos, Resultados3D

#: Tipos de carga cuyos momentos llevan ``δs`` (``Ms``, §6.6.4.6.1): viento y empuje.
#: El sismo de diseño (:attr:`nervi.modelo3d.Resultados3D.sismo`) también los lleva.
CARGAS_LATERALES = ("W", "H")


def laterales(mc: ModeloCalculo, res: Resultados3D) -> list[str]:
    """Los casos de carga lateral del edificio (los que dan ``Ms``, §6.6.4.6.1) y, si
    las combinaciones llevan sismo, su clave."""
    casos = [c for c in mc.casos if TIPOS_CASO[c] in CARGAS_LATERALES]
    return [*casos, res.sismo[0]] if res.sismo is not None else casos


def sin_sismo(res: Resultados3D, combinaciones: dict) -> dict:
    """Las ``combinaciones`` sin el factor del sismo: el sismo horizontal no agrega
    carga vertical neta al piso (``ΣPu``; ``Ev`` ya está en el factor de ``D``) y la
    flexibilidad del piso sale de sus cargas laterales."""
    if res.sismo is None:
        return combinaciones
    clave = res.sismo[0]
    salida = {}
    for n, f in combinaciones.items():
        resto = {c: v for c, v in f.items() if c != clave}
        # Una combinación de solo sismo no tiene carga vertical.
        salida[n] = resto or {res.casos[0]: 0.0}
    return salida


class EstabilidadEdificio:
    """Índice ``Q`` de los pisos del edificio por combinación, para cada tramo de
    columna y cada viga. ``motivo`` dice por qué no se pudo calcular (y entonces los pisos se
    toman no desplazables, con aviso)."""

    def __init__(self, mc: ModeloCalculo, res: Resultados3D, combinaciones: dict) -> None:
        self.motivo: str | None = None
        self._ejes = res.ejes
        self._e: EstabilidadPisos | None = None
        #: Casos de carga lateral: los que dan ``Ms`` (§6.6.4.6.1), con el sismo.
        self.laterales = laterales(mc, res)
        if not mc.maestros:
            self.motivo = "el edificio no tiene losas que formen diafragmas"
            return
        inercias = np.array([FACTORES_INERCIA[o.lista] for o in mc.origenes])
        # Con el viento del edificio si está; si no, una fuerza igual por piso.
        viento = {e: c for e, c in (("x", "Wx"), ("y", "Wy")) if c in mc.casos}
        for casos in (viento, {}):
            try:
                self._e = mc.modelo.estabilidad(sin_sismo(res, combinaciones), casos, inercias)
            except ValueError as e:
                self.motivo = str(e)
            else:
                self.motivo = None
                return

    def de_tramo(self, barra: int, z1: float, z2: float) -> dict[str, tuple[float, float]] | None:
        """``{combinación: (Q para Mz, Q para My)}`` del tramo entre las cotas ``z1`` y
        ``z2``: el mayor de los pisos que cruza y, en una columna girada, de las dos
        direcciones. ``None`` si ningún piso con diafragma lo cubre."""
        if self._e is None:
            return None
        e = self._e
        cruza = np.minimum(e.z, z2) - np.maximum(e.z - e.h, z1) > 1e-6 * (z2 - z1)
        if not cruza.any():
            return None
        q = e.indice[:, cruza].max(axis=1)  # (n_comb, 2) en X y en Y
        # Mz flexiona en la dirección local y; My, en la local z.
        ejes = np.abs(self._ejes[barra][1:, :2]) > 1e-3
        return {
            n: (float(q[k, ejes[0]].max()), float(q[k, ejes[1]].max()))
            for k, n in enumerate(e.combinaciones)
        }

    def de_viga(self, barra: int, z: float) -> np.ndarray | None:
        """``Q`` de cada combinación para una barra de viga a la cota ``z``: el mayor de
        los pisos que llegan a esa cota por abajo y por arriba, en la dirección de la
        viga (en una viga oblicua, el mayor de las dos). ``None`` si no hay."""
        if self._e is None:
            return None
        e = self._e
        tol = 1e-6 * e.h
        llega = (e.z - e.h - tol <= z) & (z <= e.z + tol)
        if not llega.any():
            return None
        ejes = np.abs(self._ejes[barra][0, :2]) > 1e-3
        return e.indice[:, llega][:, :, ejes].max(axis=(1, 2))


class DemandasVigas:
    """Envolvente de las vigas con que se diseñan: la del análisis y, en los pisos
    desplazables, con los casos laterales por ``δs`` (§6.6.4.6.3), porque la viga
    equilibra en el nudo los momentos magnificados de las columnas.

    Se amplifican los casos completos, así que cortes y momentos siguen en
    equilibrio. Si las combinaciones ya son de segundo orden (P-Δ) no se amplifica
    nada. Un piso con ``Q ≥ 1`` no tiene ``δs``: queda sin amplificar y
    :attr:`q_max` lo delata."""

    def __init__(
        self,
        mc: ModeloCalculo,
        resultados: Resultados3D,
        estabilidad: EstabilidadEdificio | None = None,
    ) -> None:
        self._res = resultados
        self._env: dict[str, np.ndarray] | None = None
        #: Mayor ``Q`` y mayor ``δs`` de cada barra de viga en las combinaciones con
        #: cargas laterales, si el piso es desplazable.
        self.q_max: dict[int, float] = {}
        self.delta_s: dict[int, float] = {}
        combinaciones = {n: resultados.factores(n) for n in resultados.combinaciones}
        casos = laterales(mc, resultados)
        con_lateral = np.array([any(f.get(c) for c in casos) for f in combinaciones.values()])
        if resultados.segundo_orden or not con_lateral.any():
            return
        if estabilidad is None:
            estabilidad = EstabilidadEdificio(mc, resultados, combinaciones)
        barras = [k for k, o in enumerate(mc.origenes) if o.lista == "vigas"]
        cota = mc.nudos[mc.modelo.arreglos()["conectividad"][barras, 0], 2]
        amplificacion = np.ones((len(combinaciones), len(barras)))
        for j, k in enumerate(barras):
            q = estabilidad.de_viga(k, float(cota[j]))
            if q is None:
                continue
            q = np.where(con_lateral, q, 0.0)
            if not es_desplazable(float(q.max())):
                continue
            self.q_max[k] = float(q.max())
            for n, q_n in enumerate(q.tolist()):
                if es_desplazable(q_n) and q_n < 1.0:
                    amplificacion[n, j] = factor_desplazable(q_n)
            self.delta_s[k] = float(amplificacion[:, j].max())
        if self.q_max:
            estaticos = [c for c in casos if c in resultados.casos]
            self._env = mc.modelo.envolvente_amplificada(
                combinaciones,
                estaticos,
                barras,
                amplificacion,
                resultados.n_estaciones,
                sismo=resultados.sismo,
            )

    def envolvente_barras(self, barras: Sequence[int]) -> dict[str, np.ndarray]:
        """Como :meth:`nervi.modelo3d.Resultados3D.envolvente_barras`, para barras de
        viga."""
        env = self._env
        if env is None or not barras:
            return self._res.envolvente_barras(barras)
        b = env["barra"]
        sel = np.concatenate(
            [np.arange(*np.searchsorted(b, [k, k + 1]), dtype=np.int64) for k in barras]
        )
        return {k: v[sel] for k, v in env.items()}
