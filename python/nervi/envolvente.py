# SPDX-License-Identifier: GPL-3.0-or-later
"""Envolvente de un grupo de combinaciones del edificio (ELU o ELS), para mostrarla como
una combinación más: sus diagramas, los extremos de cada elemento, reacciones,
desplazamientos y derivas, siempre con la combinación que da cada valor. Sin Qt.

Los extremos salen del motor en Rust sobre los resultados exactos de cada combinación.
El máximo y el mínimo de una envolvente no son simultáneos."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from . import _core
from .idealizacion import ESFUERZOS, ModeloCalculo
from .modelo3d import Resultados3D


@dataclass(frozen=True)
class CurvaEnvolvente:
    """Una de las dos curvas de la envolvente, con los arreglos de
    :attr:`nervi.modelo3d.ResultadoCaso3D.diagramas` (``barra``, ``x`` y los esfuerzos)."""

    nombre: str
    diagramas: dict[str, np.ndarray]


class EnvolventeEdificio:
    """Envolvente ``nombre`` de las ``combinaciones`` de ``resultados``, que tienen que
    traerla como grupo (``mc.resolver(..., envolvente=True, grupos={nombre: ...})``)."""

    def __init__(
        self, nombre: str, mc: ModeloCalculo, resultados: Resultados3D, combinaciones: Sequence[str]
    ) -> None:
        self.nombre = nombre
        self.combinaciones = list(combinaciones)
        self._mc = mc
        self._res = resultados
        self._resumenes: dict[str, dict[str, np.ndarray]] = {}
        crudo = resultados.envolvente_grupo(nombre)
        comunes = {"barra": crudo["barra"], "x": crudo["x"]}
        #: La curva de los máximos y la de los mínimos, en las mismas estaciones.
        self.maxima, self.minima = (
            CurvaEnvolvente(nombre, {**comunes, **{e: crudo[f"{e}_{lado}"] for e in ESFUERZOS}})
            for lado in ("max", "min")
        )

    @property
    def resultados(self) -> Resultados3D:
        """Los resultados de los que sale la envolvente."""
        return self._res

    def resumen(self, lista: str) -> dict[str, np.ndarray]:
        """:meth:`nervi.idealizacion.ModeloCalculo.resumen_envolvente` de ``lista``."""
        if lista not in self._resumenes:
            self._resumenes[lista] = self._mc.resumen_envolvente(
                self._res, lista, self.combinaciones
            )
        return self._resumenes[lista]

    def _extremos(self, valores: list[np.ndarray]) -> dict[str, np.ndarray]:
        r = _core.extremos_por_valor([np.ascontiguousarray(v) for v in valores])
        nombres = np.array(self.combinaciones, dtype=object)
        return {k: nombres[v] if k.endswith("_comb") else v for k, v in r.items()}

    def reacciones(self, nudos: np.ndarray) -> dict[str, np.ndarray]:
        """``max``, ``min``, ``max_comb`` y ``min_comb`` ``(n, 6)`` de las reacciones de
        ``nudos``."""
        return self._extremos([self._res[c].reacciones[nudos] for c in self.combinaciones])

    def desplazamientos(self, n: int) -> dict[str, np.ndarray]:
        """Lo mismo de los desplazamientos de los primeros ``n`` nudos."""
        return self._extremos([self._res[c].desplazamientos[:n] for c in self.combinaciones])

    def derivas(self) -> tuple[dict[str, np.ndarray], dict[str, np.ndarray]]:
        """Los pisos (``maestro``, ``z``, ``h``) y los extremos ``(n_pisos, 4)`` de ``ux``,
        ``uy``, ``deriva_x`` y ``deriva_y``. Lanza ``ValueError`` sin diafragmas."""
        todas = [self._res.derivas(c) for c in self.combinaciones]
        columnas = ("ux", "uy", "deriva_x", "deriva_y")
        return todas[0], self._extremos([np.column_stack([d[c] for c in columnas]) for d in todas])
