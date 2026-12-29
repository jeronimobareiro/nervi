# SPDX-License-Identifier: GPL-3.0-or-later
"""Cargas por planta: reparto de las losas a sus vigas y muros (issue #78).

Cada losa del modelo físico carga a los bordes apoyados de su contorno por áreas
tributarias: cada punto de la losa va al borde apoyado más cercano, lo que en una
losa rectangular apoyada en los cuatro lados da los triángulos y trapecios a 45°
del método clásico. Un borde está apoyado si lo cubren entero vigas del mismo piso o
muros que llegan a ese piso o lo atraviesan, sobre la misma recta. El cálculo
geométrico va en Rust (``nervi_core::losas``, método y fuentes en su documentación);
acá se arman los datos y se presentan los resultados.

Cargas de cada losa, en kN/m² (``docs/formato-nrv.md`` §4f):

- ``peso_propio``: espesor por el peso específico del material (``peso`` en kN/m³,
  :data:`PESO_HORMIGON` si no se indica).
- ``permanente``: la que se suma al peso propio (pisos, contrapiso, cielorraso,
  tabiques repartidos). La de la losa, si la tiene, si no la de su piso.
- ``sobrecarga``: la de uso, con la misma regla.
- ``techo``: la sobrecarga de cubierta (caso ``Lr`` del modelo generado), con la
  misma regla.
- ``nieve``: la carga de nieve sobre la cubierta (caso ``S``), con la misma regla.

Las cargas lineales salen en kN/m y las abscisas en la unidad de longitud del modelo
físico, medidas desde ``p1`` de la viga o del muro.

**Huecos** (#148): donde el piso tiene un hueco no hay losa, así que esa parte no
carga a nadie. A cada zona tributaria se le resta lo que cae dentro de los huecos
(``nervi_core::losas``, método en su documentación): bajan juntos el área, el peso
propio, la permanente y la sobrecarga, y el equilibrio sigue siendo exacto con el
área neta de la losa (:attr:`RepartoCargas.areas`).

**Cargas en planta** (U19): las puntuales, lineales y en zonas que el modelo físico
tiene en su lista ``cargas`` se reparten con la misma regla, punto a punto
(``nervi_core::losas::cargas``): sobre el eje de una viga o un muro las recibe ese
elemento; sobre una losa, cada punto va al borde apoyado más cercano. Llegan como
tramos trapezoidales (:attr:`TramoCarga.carga`) y como fuerzas concentradas
(:class:`PuntualReparto`). Lo que cae fuera de las losas o en un hueco no llega a
nadie y queda en :attr:`RepartoCargas.sin_repartir`, con su aviso. El equilibrio
sigue siendo exacto: :meth:`RepartoCargas.total` es :meth:`RepartoCargas.total_losas`
más :meth:`RepartoCargas.total_cargas`.

>>> from nervi.fisico import ModeloFisico
>>> mf = ModeloFisico()
>>> p0 = mf.agregar_piso("PB", 0.0)
>>> p1 = mf.agregar_piso("P1", 3.0, permanente=1.5, sobrecarga=2.0)
>>> h = mf.agregar_material("H-25", "hormigon", fc=25.0)
>>> v = mf.agregar_seccion("V 20x50", "rectangular", b=200.0, h=500.0)
>>> esquinas = [(0, 0), (6, 0), (6, 4), (0, 4)]
>>> for k in range(4):
...     _ = mf.agregar_viga(p1, esquinas[k], esquinas[(k + 1) % 4], v, h)
>>> _ = mf.agregar_losa(p1, esquinas, 120.0, h)
>>> r = mf.repartir_cargas()
>>> round(r.total("sobrecarga"), 9), round(r.total_losas("sobrecarga"), 9)
(48.0, 48.0)
>>> round(r.resultante(("vigas", 1), "sobrecarga"), 9)  # trapecio de 8 m² · 2 kN/m²
16.0
"""

from __future__ import annotations

import functools
import math
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, NamedTuple

import numpy as np

from . import _core
from .formato import fisico as _formato

if TYPE_CHECKING:
    from .fisico import ModeloFisico

#: Casos de carga del reparto, en este orden.
CASOS = ("peso_propio", "permanente", "sobrecarga", "techo", "nieve")
#: Peso específico del hormigón armado cuando el material no da el suyo (kN/m³).
#: Valor usual de los reglamentos (por ejemplo CIRSOC 101-2005, tabla 1; ASCE 7-22,
#: tabla C3.1-2 da 23,6 para el hormigón simple sin armadura).
PESO_HORMIGON = 25.0
#: Factor de la unidad de longitud del modelo físico a metros.
A_METROS = {"mm": 1e-3, "cm": 1e-2, "m": 1.0}
#: Tolerancia geométrica relativa al tamaño del modelo (para decidir si una viga está
#: sobre un borde). No cambia la exactitud del reparto, que es cerrada.
TOL_RELATIVA = 1e-6

_TEXTO_MOTIVO = {
    "no_convexa": "no es convexa: todavía no se reparte (dividila en losas convexas)",
    "sin_apoyos": "no tiene ningún borde sobre una viga o un muro",
    "borde_parcial": "tiene un borde apoyado solo en parte: se toma como libre",
    "fuera_del_borde": (
        "tiene un borde libre que no se puede repartir por áreas tributarias "
        "(voladizo o borde oblicuo)"
    ),
}

Apoyo = tuple[str, int]  # ("vigas", id) o ("muros", id)


@dataclass(frozen=True)
class TramoCarga:
    """Carga trapezoidal de una losa (o de una carga en planta) sobre una viga o un
    muro, de ``a`` a ``b``."""

    #: Losa de la que sale; ``None`` si sale de una carga en planta.
    losa: int | None
    apoyo: Apoyo
    piso: int
    a: float
    b: float
    #: Ancho tributario en ``a`` y en ``b``, en la unidad de longitud del modelo.
    ancho: tuple[float, float]
    #: Caso -> carga lineal en ``a`` y en ``b`` (kN/m).
    cargas: dict[str, tuple[float, float]]

    def resultante(self, caso: str) -> float:
        """Fuerza total del tramo en ``caso`` (kN)."""
        q1, q2 = self.cargas[caso]
        return 0.5 * (q1 + q2) * (self.b - self.a) * self._m

    _m: float = field(default=1.0, repr=False, compare=False)
    #: Carga en planta de la que sale (su ``id``), si no sale de una losa.
    carga: int | None = None


@dataclass(frozen=True)
class PuntualReparto:
    """Fuerza concentrada que una carga en planta deja sobre una viga o un muro."""

    carga: int
    apoyo: Apoyo
    piso: int
    #: Abscisa desde ``p1`` del apoyo, en la unidad de longitud del modelo.
    s: float
    #: Caso -> fuerza hacia abajo (kN); cero en los casos que no son el de la carga.
    cargas: dict[str, float]


@dataclass(frozen=True)
class AvisoCargaPlanta:
    """Parte de una carga en planta que no llega a ningún apoyo."""

    carga: int
    motivo: str
    #: Fuerza que no se reparte (kN).
    fuerza: float

    @property
    def texto(self) -> str:
        donde = {
            "fuera_de_losas": "cae fuera de las losas o en un hueco",
            "losa_sin_repartir": "cae en una losa que no se reparte",
        }[self.motivo]
        return (
            f"Parte de la carga {self.carga} {donde}: {self.fuerza:.3g} kN no llegan a "
            "ningún apoyo."
        )


@dataclass(frozen=True)
class ZonaTributaria:
    """Parte de la losa que carga a un borde, con los apoyos que lo cubren."""

    losa: int
    apoyos: tuple[Apoyo, ...]
    contorno: tuple[tuple[float, float], ...]


@dataclass(frozen=True)
class AvisoReparto:
    losa: int
    #: Lado del contorno (del punto ``lado`` al siguiente), si el aviso es de un lado.
    lado: int | None
    motivo: str

    @property
    def texto(self) -> str:
        donde = f" (lado {self.lado + 1})" if self.lado is not None else ""
        return f"La losa {self.losa}{donde} {_TEXTO_MOTIVO[self.motivo]}."


class ArreglosReparto(NamedTuple):
    """Tramos y fuerzas del reparto en arreglos (:meth:`RepartoCargas.arreglos`)."""

    #: K x 6: losa (índice en ``ids_losas``, ``-1`` si sale de una carga en planta),
    #: apoyo (índice en ``apoyos``), ``a``, ``b``, ancho en ``a`` y en ``b`` (unidad
    #: del modelo).
    piezas: np.ndarray
    #: K x C x 2: carga lineal (kN/m) de cada caso de :data:`CASOS` en ``a`` y en ``b``.
    lineales: np.ndarray
    #: P x 3: apoyo, abscisa ``s`` desde ``p1`` (unidad del modelo) y carga en planta.
    puntuales: np.ndarray
    #: P x C: fuerza (kN) de cada caso.
    fuerzas_puntuales: np.ndarray
    apoyos: list[Apoyo]
    ids_losas: list[int]


class RepartoCargas:
    """Resultado de :meth:`nervi.fisico.ModeloFisico.repartir_cargas`.

    Guarda los tramos en arreglos tal como salen del motor; :attr:`tramos` y
    :attr:`zonas` arman los objetos de Python recién cuando se piden, y las sumas por
    apoyo y totales se hacen sobre los arreglos."""

    casos = CASOS

    def __init__(
        self,
        longitud: str,
        cargas_losa: dict[int, dict[str, float]],
        areas: dict[int, float],
        ids_losas: list[int],
        apoyos: list[Apoyo],
        pisos_apoyo: list[int],
        salida: dict[str, np.ndarray],
        planta: dict | None = None,
    ) -> None:
        self.longitud: str = longitud
        #: Losa -> caso -> carga de superficie (kN/m²).
        self.cargas_losa: dict[int, dict[str, float]] = cargas_losa
        #: Losa -> área neta en planta, descontados los huecos (en la unidad de
        #: longitud al cuadrado).
        self.areas: dict[int, float] = areas
        self._ids_losas = ids_losas
        self._apoyos = apoyos
        self._pisos_apoyo = pisos_apoyo
        self._piezas = salida["piezas"]
        self._lineales = salida["cargas"]
        self._regiones = salida["regiones"]
        self._a_m = A_METROS[longitud]
        self.avisos: list[AvisoReparto] = [
            AvisoReparto(ids_losas[il], lado, motivo) for il, lado, motivo in salida["avisos"]
        ]
        #: Losas que se repartieron enteras.
        self.repartidas: set[int] = {ids_losas[k] for k, ok in enumerate(salida["repartida"]) if ok}
        # Cargas en planta (U19): sus tramos van al final de las piezas, con el ancho en 0
        # (no suman área tributaria) y la carga en la columna de su caso.
        n_losas = len(self._piezas)
        #: Carga en planta -> caso -> resultante (kN) y -> lo que no llega a ningún apoyo.
        self.cargas_planta: dict[int, dict[str, float]] = {}
        self.sin_repartir: dict[int, float] = {}
        self.avisos_cargas: list[AvisoCargaPlanta] = []
        self._carga_de_pieza = np.full(n_losas, -1, dtype=np.int64)
        self._ids_cargas: list[int] = []
        self._puntuales = np.zeros((0, 3))
        self._fuerzas_puntuales = np.zeros((0, len(CASOS)))
        if planta is not None:
            self._sumar_planta(planta)
        largo = self._piezas[:, 3] - self._piezas[:, 2] if len(self._piezas) else np.zeros(0)
        #: Fuerza de cada pieza en cada caso (kN), K x C.
        self._fuerzas = 0.5 * self._lineales.sum(axis=2) * (largo * self._a_m)[:, None]
        self._areas_piezas = (
            0.5
            * (self._piezas[:, 4] + self._piezas[:, 5] if len(self._piezas) else np.zeros(0))
            * largo
        )
        self._indexar()

    def _sumar_planta(self, planta: dict) -> None:
        """Suma los tramos y las fuerzas de las cargas en planta (salida del motor)."""
        ids, casos, resultantes, salida = (
            planta["ids"],
            planta["casos"],
            planta["resultantes"],
            planta["salida"],
        )
        self._ids_cargas = list(ids)
        columna = np.array([CASOS.index(c) for c in casos], dtype=np.int64)
        for k, i in enumerate(ids):
            self.cargas_planta[i] = {c: (resultantes[k] if c == casos[k] else 0.0) for c in CASOS}
        sin = salida["sin_repartir"].tolist()
        self.sin_repartir = {i: sin[k] for k, i in enumerate(ids) if sin[k] != 0.0}
        self.avisos_cargas = [
            AvisoCargaPlanta(ids[k], motivo, sin[k]) for k, motivo in salida["avisos"]
        ]
        piezas = salida["piezas"]
        if len(piezas):
            carga = piezas[:, 0].astype(np.int64)
            filas = np.zeros((len(piezas), 6))
            filas[:, 0] = -1.0
            filas[:, 1:4] = piezas[:, 1:4]
            lineales = np.zeros((len(piezas), len(CASOS), 2))
            lineales[np.arange(len(piezas)), columna[carga], :] = piezas[:, 4:6]
            base = len(self._piezas)
            self._piezas = np.vstack([self._piezas.reshape(-1, 6), filas])
            self._lineales = np.concatenate([self._lineales.reshape(base, len(CASOS), 2), lineales])
            self._carga_de_pieza = np.concatenate([self._carga_de_pieza, carga])
        pts = salida["puntuales"]
        if len(pts):
            carga = pts[:, 0].astype(np.int64)
            self._puntuales = np.column_stack([pts[:, 1], pts[:, 2], carga])
            self._fuerzas_puntuales = np.zeros((len(pts), len(CASOS)))
            self._fuerzas_puntuales[np.arange(len(pts)), columna[carga]] = pts[:, 3]

    def _indexar(self) -> None:
        """Filas de las piezas y de las fuerzas concentradas de cada apoyo."""
        apoyos = self._apoyos
        unicos = list(dict.fromkeys(apoyos))
        numero = {a: k for k, a in enumerate(unicos)}
        clave = np.array([numero[a] for a in apoyos], dtype=np.int64)

        def agrupar(columna_apoyo: np.ndarray) -> dict[Apoyo, np.ndarray]:
            col = clave[columna_apoyo.astype(np.int64)] if len(columna_apoyo) else clave[:0]
            orden = np.argsort(col, kind="stable")
            cortes = np.searchsorted(col[orden], np.arange(len(unicos) + 1))
            return {
                a: orden[cortes[k] : cortes[k + 1]]
                for k, a in enumerate(unicos)
                if cortes[k + 1] > cortes[k]
            }

        self._filas = agrupar(self._piezas[:, 1] if len(self._piezas) else np.zeros(0))
        self._filas_puntuales = agrupar(
            self._puntuales[:, 0] if len(self._puntuales) else np.zeros(0)
        )

    @functools.cached_property
    def tramos(self) -> list[TramoCarga]:
        """Todos los tramos de carga: los de cada losa en el orden de su contorno y, al
        final, los de las cargas en planta."""
        ids, apoyos, pisos = self._ids_losas, self._apoyos, self._pisos_apoyo
        cargas = self._carga_de_pieza.tolist()
        return [
            TramoCarga(
                losa=ids[int(il)] if cargas[k] < 0 else None,
                apoyo=apoyos[int(ia)],
                piso=pisos[int(ia)],
                a=a,
                b=b,
                ancho=(wa, wb),
                cargas={c: tuple(q) for c, q in zip(CASOS, lineal, strict=True)},
                _m=self._a_m,
                carga=self._ids_cargas[cargas[k]] if cargas[k] >= 0 else None,
            )
            for k, ((il, ia, a, b, wa, wb), lineal) in enumerate(
                zip(self._piezas.tolist(), self._lineales.tolist(), strict=True)
            )
        ]

    @functools.cached_property
    def puntuales(self) -> list[PuntualReparto]:
        """Fuerzas concentradas que las cargas en planta dejan sobre vigas y muros."""
        return [
            PuntualReparto(
                carga=self._ids_cargas[int(c)],
                apoyo=self._apoyos[int(ia)],
                piso=self._pisos_apoyo[int(ia)],
                s=s,
                cargas=dict(zip(CASOS, f, strict=True)),
            )
            for (ia, s, c), f in zip(
                self._puntuales.tolist(), self._fuerzas_puntuales.tolist(), strict=True
            )
        ]

    def arreglos(self) -> ArreglosReparto:
        """Los tramos y las fuerzas concentradas en arreglos, tal como salen del motor,
        para quien los procese en bloque (el predimensionado de columnas)."""
        return ArreglosReparto(
            self._piezas.reshape(-1, 6),
            self._lineales.reshape(len(self._piezas), len(CASOS), 2),
            self._puntuales.reshape(-1, 3),
            self._fuerzas_puntuales.reshape(-1, len(CASOS)),
            list(self._apoyos),
            list(self._ids_losas),
        )

    def puntuales_de(self, apoyo: Apoyo) -> list[PuntualReparto]:
        """Fuerzas concentradas sobre una viga (``("vigas", id)``) o un muro."""
        puntuales = self.puntuales
        return [puntuales[k] for k in self._filas_puntuales.get(apoyo, ())]

    @functools.cached_property
    def zonas(self) -> list[ZonaTributaria]:
        """Zonas tributarias de cada borde apoyado."""
        return [
            ZonaTributaria(
                losa=self._ids_losas[il],
                apoyos=tuple(self._apoyos[i] for i in ias),
                contorno=tuple(map(tuple, poligono.tolist())),
            )
            for il, ias, poligono in self._regiones
        ]

    def de(self, apoyo: Apoyo) -> list[TramoCarga]:
        """Tramos de carga sobre una viga (``("vigas", id)``) o un muro."""
        tramos = self.tramos
        return [tramos[k] for k in self._filas.get(apoyo, ())]

    def de_viga(self, id: int) -> list[TramoCarga]:
        return self.de(("vigas", id))

    def de_muro(self, id: int) -> list[TramoCarga]:
        return self.de(("muros", id))

    def resultante(self, apoyo: Apoyo, caso: str) -> float:
        """Fuerza total que recibe un apoyo en ``caso`` (kN), de las losas y de las
        cargas en planta."""
        filas = self._filas.get(apoyo, ())
        r = math.fsum(self._fuerzas[filas, CASOS.index(caso)]) if len(filas) else 0.0
        puntuales = self._filas_puntuales.get(apoyo, ())
        if len(puntuales):
            r += math.fsum(self._fuerzas_puntuales[puntuales, CASOS.index(caso)])
        return r

    @functools.cached_property
    def _reparto_por_carga(self) -> dict[int, dict[Apoyo, float]]:
        aportes: dict[int, dict[Apoyo, list[float]]] = {}
        fuerzas = self._fuerzas.sum(axis=1).tolist() if len(self._fuerzas) else []
        for k, c in enumerate(self._carga_de_pieza.tolist()):
            if c >= 0:
                apoyo = self._apoyos[int(self._piezas[k, 1])]
                aportes.setdefault(self._ids_cargas[c], {}).setdefault(apoyo, []).append(fuerzas[k])
        puntuales = self._fuerzas_puntuales.sum(axis=1).tolist()
        for (ia, _s, ic), f in zip(self._puntuales.tolist(), puntuales, strict=True):
            apoyo = self._apoyos[int(ia)]
            aportes.setdefault(self._ids_cargas[int(ic)], {}).setdefault(apoyo, []).append(f)
        return {
            i: {a: math.fsum(f) for a, f in por_apoyo.items()} for i, por_apoyo in aportes.items()
        }

    def de_carga(self, carga: int) -> dict[Apoyo, float]:
        """Lo que la carga en planta ``carga`` le da a cada viga o muro (kN), en el orden
        en que salen del motor. Suma :attr:`cargas_planta` menos :attr:`sin_repartir`."""
        return dict(self._reparto_por_carga.get(carga, {}))

    def area_tributaria(self, apoyo: Apoyo) -> float:
        """Área de losa que carga al apoyo (en la unidad de longitud al cuadrado)."""
        filas = self._filas.get(apoyo, ())
        return math.fsum(self._areas_piezas[filas]) if len(filas) else 0.0

    def total(self, caso: str) -> float:
        """Suma de las cargas que reciben vigas y muros en ``caso`` (kN)."""
        c = CASOS.index(caso)
        if not len(self._puntuales):
            return math.fsum(self._fuerzas[:, c])
        return math.fsum([*self._fuerzas[:, c], *self._fuerzas_puntuales[:, c]])

    def total_cargas(self, caso: str) -> float:
        """Lo que las cargas en planta de ``caso`` le dan a vigas y muros (kN): su
        resultante menos lo que no llega a ningún apoyo."""
        return math.fsum(
            [q[caso] for q in self.cargas_planta.values()]
            + [-f for i, f in self.sin_repartir.items() if self.cargas_planta[i][caso]]
        )

    def total_losas(self, caso: str) -> float:
        """Carga total de las losas repartidas en ``caso`` (kN). Con
        :meth:`total_cargas`, tiene que sumar :meth:`total` (equilibrio global)."""
        m2 = self._a_m**2
        return math.fsum(
            self.cargas_losa[k][caso] * self.areas[k] * m2 for k in sorted(self.repartidas)
        )


def _de_uso(el: dict, clave: str, destinos: dict[int, dict]) -> float | None:
    """``clave`` (``"sobrecarga"`` o ``"techo"``) de un piso o una losa: su propio
    valor, o el de su destino si tiene uno con valor (0 si el destino es del otro
    caso); ``None`` si no da ninguno (``docs/formato-nrv.md`` §4f, versión 9)."""
    if clave in el:
        return float(el[clave])
    destino = destinos.get(el.get("destino", 0))
    if destino is None or "valor" not in destino:
        return None
    return float(destino["valor"]) if destino["caso"] == clave else 0.0


def cargas_losa(mf: ModeloFisico, losa: dict) -> dict[str, float]:
    """Cargas de superficie de una losa (kN/m²) según las reglas del módulo."""
    ids = mf._ctx.ids  # solo lectura: sin copiar
    piso = ids["pisos"][losa["piso"]]
    material = ids["materiales"][losa["material"]]
    peso = material.get("peso", PESO_HORMIGON)
    destinos = ids["destinos"]

    def uso(clave: str) -> float:
        for el in (losa, piso):
            v = _de_uso(el, clave, destinos)
            if v is not None:
                return v
        return 0.0

    return {
        "peso_propio": losa["espesor"] * 1e-3 * peso,
        "permanente": losa.get("permanente", piso.get("permanente", 0.0)),
        "sobrecarga": uso("sobrecarga"),
        "techo": uso("techo"),
        "nieve": losa.get("nieve", piso.get("nieve", 0.0)),
    }


def _huecos_por_piso(mf: ModeloFisico) -> dict[int, list[list[list[float]]]]:
    """Contornos de los huecos de cada piso."""
    salida: dict[int, list[list[list[float]]]] = {}
    for h in mf._datos.get("huecos", ()):  # solo lectura: sin copiar
        salida.setdefault(h["piso"], []).append(h["contorno"])
    return salida


def area_en_huecos(mf: ModeloFisico, losa: dict) -> float:
    """Área del contorno de ``losa`` que cae dentro de los huecos de su piso (0 si el
    piso no tiene huecos)."""
    huecos = _huecos_por_piso(mf).get(losa["piso"])
    if not huecos:
        return 0.0
    return _core.areas_en_huecos(
        [[tuple(p) for p in losa["contorno"]]], [[tuple(p) for p in h] for h in huecos]
    )[0]


def _tolerancia(mf: ModeloFisico, vertices: np.ndarray, apoyos: np.ndarray) -> float:
    """``TOL_RELATIVA`` por la mayor coordenada del modelo (al menos 1 m)."""
    uno = 1.0 / A_METROS[mf.longitud]  # 1 m en la unidad del modelo
    mayor = max(float(np.abs(vertices).max(initial=0.0)), float(np.abs(apoyos).max(initial=0.0)))
    return TOL_RELATIVA * max(mayor, uno)


def repartir(mf: ModeloFisico, tol: float | None = None) -> RepartoCargas:
    """Reparte las losas de ``mf`` (:class:`nervi.fisico.ModeloFisico`) a sus apoyos."""
    # Se leen los datos sin copiarlos (el reparto no los cambia).
    datos = mf._datos
    a_m = A_METROS[mf.longitud]
    niveles = {p["id"]: p["nivel"] for p in datos["pisos"]}
    pisos = {i: k for k, i in enumerate(sorted(niveles, key=niveles.__getitem__))}

    apoyos: list[Apoyo] = []
    lista_apoyos: list[list[float]] = []
    grupos_apoyos: list[int] = []
    piso_apoyo: list[int] = []
    for v in datos["vigas"]:
        apoyos.append(("vigas", v["id"]))
        lista_apoyos.append([*v["p1"], *v["p2"]])
        grupos_apoyos.append(pisos[v["piso"]])
        piso_apoyo.append(v["piso"])
    for m in datos["muros"]:
        # El muro apoya las losas de los pisos que alcanza por encima de su base.
        for piso, nivel in niveles.items():
            if niveles[m["desde"]] < nivel <= niveles[m["hasta"]]:
                apoyos.append(("muros", m["id"]))
                lista_apoyos.append([*m["p1"], *m["p2"]])
                grupos_apoyos.append(pisos[piso])
                piso_apoyo.append(piso)

    losas = datos["losas"]
    lista_vertices: list[list[float]] = []
    inicio = [0]
    for losa in losas:
        lista_vertices += losa["contorno"]
        inicio.append(len(lista_vertices))
    vertices = np.array(lista_vertices, dtype=float).reshape(-1, 2)
    filas_apoyos = np.array(lista_apoyos, dtype=float).reshape(-1, 4)
    if tol is None:
        tol = _tolerancia(mf, vertices, filas_apoyos)
    q = {losa["id"]: cargas_losa(mf, losa) for losa in losas}
    # El motor multiplica la carga por el ancho (en la unidad del modelo): pasar kN/m²
    # por metro de esa unidad deja la carga lineal en kN/m.
    cargas = np.array(
        [[q[losa["id"]][c] * a_m for c in CASOS] for losa in losas], dtype=float
    ).reshape(len(losas), len(CASOS))
    huecos = datos.get("huecos", [])
    v_huecos: list[list[float]] = []
    inicio_huecos = [0]
    for h in huecos:
        v_huecos += h["contorno"]
        inicio_huecos.append(len(v_huecos))
    salida = _core.repartir_losas(
        _core.VERSION_CONTRATO_LOSAS,
        vertices,
        np.array(inicio, dtype=np.int64),
        np.array([pisos[losa["piso"]] for losa in losas], dtype=np.int64),
        filas_apoyos,
        np.array(grupos_apoyos, dtype=np.int64),
        cargas,
        np.array(v_huecos, dtype=float).reshape(-1, 2),
        np.array(inicio_huecos, dtype=np.int64),
        np.array([pisos[h["piso"]] for h in huecos], dtype=np.int64),
        float(tol),
    )
    en_huecos = salida["area_huecos"].tolist()
    planta = _repartir_planta(
        datos,
        a_m,
        pisos,
        vertices,
        inicio,
        filas_apoyos,
        grupos_apoyos,
        (v_huecos, inicio_huecos, [pisos[h["piso"]] for h in huecos]),
        tol,
    )
    return RepartoCargas(
        mf.longitud,
        q,
        {
            losa["id"]: abs(_formato.area_poligono([tuple(p) for p in losa["contorno"]]))
            - en_huecos[k]
            for k, losa in enumerate(losas)
        },
        [losa["id"] for losa in losas],
        apoyos,
        piso_apoyo,
        salida,
        planta,
    )


def resultante_carga(carga: dict, a_m: float) -> float:
    """Resultante de una carga en planta (kN): la fuerza, la integral de la carga lineal
    o la carga de la zona por su área; ``a_m`` pasa la unidad del modelo a metros."""
    forma = _formato.forma_carga(carga)
    if forma == "puntual":
        return float(carga["valor"])
    if forma == "lineal":
        fin = carga.get("valor_fin", carga["valor"])
        return 0.5 * (carga["valor"] + fin) * math.dist(carga["p1"], carga["p2"]) * a_m
    area = abs(_formato.area_poligono([tuple(p) for p in carga["contorno"]]))
    return float(carga["valor"]) * area * a_m * a_m


_TIPO_CARGA = {"puntual": 0, "lineal": 1, "zona": 2}


def _repartir_planta(
    datos: dict,
    a_m: float,
    pisos: dict[int, int],
    vertices: np.ndarray,
    inicio: list[int],
    filas_apoyos: np.ndarray,
    grupos_apoyos: list[int],
    huecos: tuple[list[list[float]], list[int], list[int]],
    tol: float,
) -> dict | None:
    """Reparte las cargas en planta (U19) con el motor; ``None`` si no hay."""
    cargas = datos.get("cargas") or []
    if not cargas:
        return None
    puntos: list[list[float]] = []
    inicio_puntos = [0]
    for c in cargas:
        forma = _formato.forma_carga(c)
        puntos += (
            [c["punto"]]
            if forma == "puntual"
            else [c["p1"], c["p2"]]
            if forma == "lineal"
            else c["contorno"]
        )
        inicio_puntos.append(len(puntos))
    v_huecos, inicio_huecos, grupos_huecos = huecos
    salida = _core.repartir_cargas_planta(
        _core.VERSION_CONTRATO_LOSAS,
        vertices,
        np.array(inicio, dtype=np.int64),
        np.array([pisos[losa["piso"]] for losa in datos["losas"]], dtype=np.int64),
        filas_apoyos,
        np.array(grupos_apoyos, dtype=np.int64),
        np.array(v_huecos, dtype=float).reshape(-1, 2),
        np.array(inicio_huecos, dtype=np.int64),
        np.array(grupos_huecos, dtype=np.int64),
        np.array([_TIPO_CARGA[_formato.forma_carga(c)] for c in cargas], dtype=np.int64),
        np.array(puntos, dtype=float).reshape(-1, 2),
        np.array(inicio_puntos, dtype=np.int64),
        np.array([pisos[c["piso"]] for c in cargas], dtype=np.int64),
        np.array([[c["valor"], c.get("valor_fin", c["valor"])] for c in cargas], dtype=float),
        float(a_m),
        float(tol),
    )
    return {
        "ids": [c["id"] for c in cargas],
        "casos": [c["caso"] for c in cargas],
        "resultantes": [resultante_carga(c, a_m) for c in cargas],
        "salida": salida,
    }
