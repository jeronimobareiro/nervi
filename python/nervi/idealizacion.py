# SPDX-License-Identifier: GPL-3.0-or-later
"""Modelo de cálculo generado desde el modelo físico del edificio (issue #74).

:func:`generar` idealiza un :class:`nervi.fisico.ModeloFisico` en un pórtico espacial
(:class:`nervi.Modelo3D`): columnas y vigas en sus ejes, brazos rígidos de las vigas
hasta la cara de la columna o del muro (una columna ubicada por la cara o la esquina,
#144, tiene sus nudos en ese punto fijo y un brazo horizontal hasta su eje), un
diafragma rígido por cada piso con losas, empotramientos en la base y las cargas de
las losas repartidas a las vigas (#78) más el peso propio. La geometría, la partición
de las barras y el paso de las cargas están en Rust (``nervi_core::idealizacion``);
este módulo arma los datos, pone las secciones y los materiales y guarda de qué
elemento físico sale cada barra, para devolverle los resultados.

Casos de carga (:data:`CASOS`): ``D`` (peso propio de losas y barras más la
permanente de las losas) y ``L`` (sobrecarga) siempre; y, si el edificio los tiene
(issue #150), ``Lr`` (sobrecarga de cubierta de las losas), ``S`` (nieve de las
losas), ``H`` (empuje de suelo sobre los muros) y ``Wx`` y ``Wy`` (fuerzas de viento
de cada piso en su diafragma). :func:`casos_de` dice cuáles tiene un edificio.

Provisorio hasta las láminas (Fase 6): un muro es una columna ancha equivalente
sobre su centro, y una viga apoyada en todo su largo sobre un muro no es una barra:
su carga pasa al muro.

>>> import sys; sys.path.insert(0, "examples")
>>> from edificio_fisico import armar
>>> mc = generar(armar())
>>> len(mc.modelo.diafragmas)
3
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np

from . import _core
from .formato import edificio as _edificio_fmt
from .formato import fisico as _fisico_fmt
from .modelo3d import Modelo3D, ResultadoCaso3D, Resultados3D
from .reparto import A_METROS, PESO_HORMIGON, TOL_RELATIVA
from .secciones import circular, rectangular

if TYPE_CHECKING:
    from .dinamica import ResultadoSismo3D, ResultadosModal3D
    from .fisico import ModeloFisico

#: Casos que puede tener el modelo generado y de qué casos del reparto de las losas
#: salen (``H``, ``Wx`` y ``Wy`` no vienen de las losas: ver :func:`generar`).
CASOS: dict[str, tuple[str, ...]] = {
    "D": ("peso_propio", "permanente"),
    "L": ("sobrecarga",),
    "Lr": ("techo",),
    "S": ("nieve",),
    "H": (),
    "Wx": (),
    "Wy": (),
}
#: El sismo de diseño en las combinaciones (C11, #81). No es un caso del modelo (no
#: tiene cargas): es la respuesta modal espectral de :meth:`ModeloCalculo.sismo`, que
#: entra en :meth:`ModeloCalculo.resolver` con ``sismo=``.
CASO_SISMO = _edificio_fmt.CASO_SISMO
#: Tipo de carga de cada caso (:data:`nervi.design.combinaciones.TIPOS_CARGA`).
TIPOS_CASO = {
    "D": "D",
    "L": "L",
    "Lr": "Lr",
    "S": "S",
    "H": "H",
    "Wx": "W",
    "Wy": "W",
    CASO_SISMO: "E",
}
#: Casos que el modelo generado tiene siempre, aunque no tengan cargas.
CASOS_BASE = ("D", "L")
#: Peso específico del acero estructural, kN/m³ (EN 1991-1-1, Anexo A, Tabla A.4).
PESO_ACERO = 78.5
#: Coeficientes de Poisson ``nu`` para ``G = E / (2 (1 + nu))``: hormigón 0.2 (ACI
#: 318-19 R19.2.3) y acero 0.3 (AISC 360-22, Sección B4).
POISSON = {"hormigon": 0.2, "acero": 0.3}
TIPOS = ("columnas", "muros", "vigas")


def casos_de(mf: ModeloFisico | dict) -> list[str]:
    """Casos del modelo generado desde ``mf`` (:class:`nervi.fisico.ModeloFisico` o
    el diccionario de ``fisico.json``), en
    el orden de :data:`CASOS`: ``D`` y ``L`` siempre y los demás solo si alguna carga
    del edificio los usa (``techo`` o ``nieve`` de pisos, losas o cargas en planta
    distintos de cero,
    ``viento`` de un piso o ``empuje`` de un muro). Así un edificio sin esas cargas
    tiene los mismos casos y combinaciones que antes del issue #150.

    >>> from nervi.fisico import ModeloFisico
    >>> mf = ModeloFisico()
    >>> _ = mf.agregar_piso("Techo", 3.0, techo=0.96, viento=(12.0, 0.0))
    >>> casos_de(mf)
    ['D', 'L', 'Lr', 'Wx']
    """
    datos = mf if isinstance(mf, dict) else mf._datos  # solo lectura
    hay = set(CASOS_BASE)
    for lista in ("pisos", "losas"):
        for el in datos.get(lista, ()):
            if el.get("techo"):
                hay.add("Lr")
            if el.get("nieve"):
                hay.add("S")
    # Cargas en planta (U19) de techo o nieve.
    for c in datos.get("cargas", ()):
        if c["valor"] or c.get("valor_fin"):
            hay |= {"techo": {"Lr"}, "nieve": {"S"}}.get(c["caso"], set())
    for p in datos.get("pisos", ()):
        fx, fy = p.get("viento") or (0.0, 0.0)
        if fx:
            hay.add("Wx")
        if fy:
            hay.add("Wy")
    if any(any(m.get("empuje") or ()) for m in datos.get("muros", ())):
        hay.add("H")
    return [c for c in CASOS if c in hay]


def combinaciones(
    norma: str = "ASCE 7-16",
    casos: list[str] | tuple[str, ...] = CASOS_BASE,
    sismo: Mapping[str, object] | None = None,
) -> dict[str, dict[str, float]]:
    """Combinaciones de resistencia con que se calcula el edificio, generadas con la
    norma de cargas ``norma`` (:mod:`nervi.normas`) para sus ``casos`` (por omisión
    ``D`` y ``L``; los de un edificio los da :func:`casos_de`). Con ASCE 7-16 y solo ``D``
    y ``L``: §2.3.1 (1) ``1.4D`` y (2) ``1.2D + 1.6L``. ``Lr`` y ``S`` son cargas de
    cubierta, ``Wx`` y ``Wy`` viento (cada uno en los dos sentidos) y ``H`` empuje de
    suelo, con su factor cuando suma y cuando se opone
    (:func:`nervi.design.combinaciones.generar`).

    Con el caso ``E`` (:data:`CASO_SISMO`) entran las combinaciones sísmicas (con
    ASCE 7-16, §2.3.6 (6) y (7)), una sola vez cada una: el sismo espectral no tiene
    signo y :meth:`ModeloCalculo.resolver` resuelve cada una con ``+E`` y ``-E``.
    ``sismo`` (los datos de ``edificio.json`` → ``sismo``) da ``Ev = 0.2 SDS D`` (si
    ``vertical`` no es falso) y la redundancia (``redundancia``) de §12.4.2.

    >>> combinaciones()
    {'2.3.1(1): 1.4·D': {'D': 1.4}, '2.3.1(2): 1.2·D + 1.6·L': {'D': 1.2, 'L': 1.6}}
    >>> list(combinaciones(casos=["D", "L", "H"]))[:2]
    ['2.3.1(1): 1.4·D + 1.6·H', '2.3.1(1): 1.4·D + 0.9·H']
    """
    import warnings

    from .design import combinaciones as _comb

    for c in casos:
        if c not in CASOS and c != CASO_SISMO:
            raise ValueError(f"caso {c!r} desconocido; válidos {(*CASOS, CASO_SISMO)}")
    ev, rho = 0.0, 1.0
    if sismo is not None:
        if sismo.get("vertical", True):
            ev = 0.2 * _numero(sismo, "SDS")
        rho = _numero(sismo, "redundancia", 1.0)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", _comb.ModuloExperimentalWarning)
        combs = _comb.generar(
            {c: TIPOS_CASO[c] for c in casos}, norma=norma, sismo_vertical=ev, redundancia=rho
        )
    salida = _comb.como_diccionario(combs)
    # El sismo espectral es un valor absoluto: la variante con -E es la misma.
    return {k: f for k, f in salida.items() if f.get(CASO_SISMO, 0.0) >= 0.0}


def expandir_sismo(
    combinaciones: Mapping[str, Mapping[str, float]],
) -> dict[str, dict[str, float]]:
    """Cada combinación con el caso ``E`` (:data:`CASO_SISMO`) en sus dos estados,
    ``"{nombre} (+E)"`` y ``"{nombre} (-E)"``, con ``+|fE|`` y ``-|fE|``: el sismo
    espectral es un valor absoluto y la norma lo combina con los dos signos. Las
    demás quedan igual. ``ValueError`` si un nombre nuevo choca con otro."""
    salida: dict[str, dict[str, float]] = {}
    for nombre, f in combinaciones.items():
        fe = float(f.get(CASO_SISMO, 0.0))
        if fe == 0.0:
            salida[nombre] = dict(f)
            continue
        for signo, rotulo in ((1.0, "+"), (-1.0, "-")):
            n = f"{nombre} ({rotulo}{CASO_SISMO})"
            if n in combinaciones or n in salida:
                raise ValueError(f"la combinación {n!r} ya existe")
            salida[n] = {**f, CASO_SISMO: signo * abs(fe)}
    return salida


def _numero(datos: Mapping[str, object], clave: str, defecto: float | None = None) -> float:
    """El número ``datos[clave]`` (o ``defecto`` si falta). ``ValueError`` si no es un
    número."""
    v = datos.get(clave, defecto)
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise ValueError(f"el sismo necesita {clave!r} numérico")
    return float(v)


def masa_por_defecto(norma: str = "ASCE 7-16") -> dict[str, float]:
    """Factores de los casos del edificio que se convierten en masa para el análisis
    modal, según la norma de cargas ``norma`` (con ASCE 7-16, §12.7.2: toda la
    permanente ``D``; la parte de ``L`` la agrega quien proyecta).

    >>> masa_por_defecto()
    {'D': 1.0}
    """
    from . import normas

    modulo = normas.obtener("cargas", norma).cargar()
    return dict(getattr(modulo, "FACTORES_MASA", {"D": 1.0}))


#: Aceleración de la gravedad estándar, m/s² (CGPM 1901; la que usa ASCE 7).
GRAVEDAD = 9.80665


def __getattr__(nombre: str) -> dict[str, dict[str, float]]:
    # ``COMBINACIONES``: las de la norma de cargas por defecto (antes de la capa de
    # normas era un diccionario fijo con ``1.4D`` y ``1.2D+1.6L``, los mismos factores).
    if nombre == "COMBINACIONES":
        return combinaciones()
    raise AttributeError(f"module {__name__!r} has no attribute {nombre!r}")


#: Esfuerzos que resume :meth:`ModeloCalculo.resumen` por elemento físico.
ESFUERZOS = ("N", "Vy", "Vz", "T", "My", "Mz")

_MOTIVOS = {
    "viga_sobre_muro": "apoya en todo su largo sobre el muro {otro}: su carga pasa al muro",
    "brazos_sin_luz": "tiene un tramo sin luz flexible entre los brazos rígidos: va sin brazos",
}


def modulo_elasticidad(material: dict) -> float:
    """``E`` del material en MPa: el dado o, si falta, el de la norma.

    Hormigón: ``Ec = 4700 √f'c`` (ACI 318-19 §19.2.2.1(b)). Acero: 200 000 MPa
    (AISC 360-22, Glosario y Sección B4)."""
    if material.get("E") is not None:
        return float(material["E"])
    if material["tipo"] == "hormigon":
        return 4700.0 * math.sqrt(material["fc"])
    return 200_000.0


def peso_especifico(material: dict) -> float:
    """Peso específico en kN/m³: el dado o el habitual del tipo de material."""
    if material.get("peso") is not None:
        return float(material["peso"])
    return PESO_HORMIGON if material["tipo"] == "hormigon" else PESO_ACERO


@dataclass(frozen=True)
class OrigenBarra:
    """De qué elemento físico sale una barra: ``lista`` (``"columnas"``, ``"muros"`` o
    ``"vigas"``), ``id`` y tramo ``s0``-``s1`` de su eje (desde ``p1`` en vigas y muros,
    desde la base en columnas, en la unidad de longitud del modelo)."""

    lista: str
    id: int
    s0: float
    s1: float
    brazo_i: float
    brazo_j: float


@dataclass(frozen=True)
class AvisoModelo:
    viga: int
    otro: int | None
    motivo: str

    def texto(self, mf: ModeloFisico) -> str:
        nombre = mf.elemento("vigas", self.viga).get("nombre") or f"V{self.viga}"
        otro = ""
        if self.otro is not None:
            otro = mf.elemento("muros", self.otro).get("nombre") or f"M{self.otro}"
        return f"{nombre} " + _MOTIVOS[self.motivo].format(otro=otro)


class ModeloCalculo:
    """Modelo de cálculo generado: el :class:`Modelo3D` y de dónde sale cada barra."""

    def __init__(
        self,
        modelo: Modelo3D,
        origenes: list[OrigenBarra],
        nudos: np.ndarray,
        apoyos: list[int],
        maestros: dict[int, int],
        niveles: dict[int, float],
        avisos: list[AvisoModelo],
        longitud: str,
        casos: Sequence[str] = CASOS_BASE,
    ) -> None:
        #: El pórtico espacial, listo para :meth:`Modelo3D.resolver` o ``modal``.
        self.modelo: Modelo3D = modelo
        #: Casos de carga del modelo, en el orden de :data:`CASOS` (:func:`casos_de`).
        self.casos: list[str] = list(casos)
        #: ``origenes[barra]``: el elemento físico y el tramo de su eje.
        self.origenes: list[OrigenBarra] = origenes
        #: Coordenadas de los nudos (sin los maestros de los diafragmas).
        self.nudos: np.ndarray = nudos
        self.apoyos: list[int] = apoyos
        #: Piso (``id``) -> nudo maestro de su diafragma.
        self.maestros: dict[int, int] = maestros
        self.niveles: dict[int, float] = niveles
        self.avisos: list[AvisoModelo] = avisos
        self.longitud: str = longitud
        self._de: dict[tuple[str, int], list[int]] = {}
        for k, o in enumerate(origenes):
            self._de.setdefault((o.lista, o.id), []).append(k)
        #: Abscisa sobre el eje del elemento donde empieza la parte flexible de cada barra.
        self._inicio = np.array([o.s0 + o.brazo_i for o in origenes], dtype=np.float64)

    def centro_diafragma(self, piso: int) -> tuple[float, float] | None:
        """Planta ``(x, y)`` del nudo maestro del diafragma del piso ``piso``, donde se
        aplica su viento (``Wx`` y ``Wy``); ``None`` si el piso no tiene diafragma."""
        if piso not in self.maestros:
            return None
        x, y, _ = self.modelo.coordenadas(self.maestros[piso])
        return (x, y)

    @property
    def n_barras(self) -> int:
        return len(self.origenes)

    def resolver(
        self,
        combinaciones: dict[str, dict[str, float]] | None = None,
        n_estaciones: int = 11,
        envolvente: bool = False,
        grupos: Mapping[str, Sequence[str]] | None = None,
        segundo_orden: bool = False,
        sismo: ResultadoSismo3D | None = None,
    ) -> Resultados3D:
        """Resuelve los casos (:attr:`casos`) y las ``combinaciones`` (``{nombre:
        {caso: factor}}``; por omisión las de :func:`combinaciones` con los casos del
        modelo) en Rust, en una sola llamada. Los resultados de una combinación se piden con
        ``res[nombre]`` como los de un caso y sus diagramas son exactos
        (:meth:`nervi.Modelo3D.resolver`). Con ``envolvente=True`` calcula además
        la envolvente de las combinaciones en la misma llamada, para
        :meth:`envolvente`; ``grupos`` agrega la de cada grupo de combinaciones
        (:meth:`nervi.Modelo3D.resolver`). Con ``segundo_orden=True`` las
        combinaciones se resuelven con P-Δ y las lineales quedan en
        ``primer_orden``, de la misma llamada; sin combinaciones no hay segundo orden.

        Con ``sismo`` (:meth:`sismo`) las combinaciones pueden llevar el caso ``E``
        (:data:`CASO_SISMO`) con su factor con signo: cada una es el estado ``Σ f·caso
        + fE·|E|`` tal cual, así que las de la norma (``±E``) llegan ya como dos
        estados (:func:`expandir_sismo`). No va con segundo orden."""
        if combinaciones is None:
            combinaciones = globals()["combinaciones"](casos=self.casos)
        return self.modelo.resolver(
            n_estaciones,
            combinaciones=combinaciones,
            envolvente=envolvente,
            grupos=grupos,
            segundo_orden=segundo_orden and bool(combinaciones),
            sismo=None if sismo is None else {CASO_SISMO: sismo},
            expandir_sismo=False,
        )

    def sismo(
        self,
        datos: Mapping[str, object],
        modal: ResultadosModal3D,
        n_estaciones: int = 11,
    ) -> ResultadoSismo3D:
        """Sismo de diseño del edificio por análisis modal espectral (C11, #81), con
        los datos de ``edificio.json`` → ``sismo`` (``docs/formato-nrv.md`` §4g) y los
        modos ``modal`` de :meth:`modal`: el espectro de ASCE 7-16 (§11.4.6, dividido
        por ``R/Ie``), las ``direcciones`` con su ``regla`` y, con ``escalado``, las
        fuerzas escaladas al cortante basal ``V = Cs W`` (§12.9.1.4) con ``W`` el peso
        de la masa del modal en cada dirección (``masa_total · g``, §12.7.2). Los
        resultados quedan en kN y en las unidades del modelo; ``n_estaciones`` tiene
        que ser el de :meth:`resolver`."""
        from .dinamica import EscaladoASCE7_16, EspectroASCE7_16

        if datos.get("norma", "ASCE 7-16") != "ASCE 7-16":
            raise ValueError(f"el sismo de la norma {datos.get('norma')!r} no está en Nervi")
        g = GRAVEDAD / A_METROS[self.longitud]
        espectro = EspectroASCE7_16(
            SDS=_numero(datos, "SDS"),
            SD1=_numero(datos, "SD1"),
            TL=_numero(datos, "TL"),
            R=_numero(datos, "R"),
            Cd=_numero(datos, "Cd"),
            Ie=_numero(datos, "Ie", 1.0),
            g=g,
        )
        crudas = datos.get("direcciones", ("X", "Y"))
        if not isinstance(crudas, (list, tuple)):
            raise ValueError("las direcciones del sismo son una lista, p. ej. ['X', 'Y']")
        direcciones = [str(d) for d in crudas]
        escalado = None
        crudo = datos.get("escalado")
        if crudo is not None:
            if not isinstance(crudo, Mapping):
                raise ValueError("el escalado del sismo es un diccionario con S1 y periodo")
            periodo = crudo.get("periodo")
            if isinstance(periodo, Mapping):
                periodo = {str(d): float(t) for d, t in periodo.items()}
            elif isinstance(periodo, (int, float)) and not isinstance(periodo, bool):
                periodo = float(periodo)
            else:
                raise ValueError("el escalado del sismo necesita el periodo de cada dirección")
            eje = {"X": 0, "Y": 1}
            escalado = EscaladoASCE7_16(
                peso={d: float(modal.masa_total[eje[d]]) * g for d in direcciones if d in eje},
                S1=_numero(crudo, "S1"),
                periodo=periodo,
            )
        regla = datos.get("regla", "100-30")
        return modal.sismo(
            espectro,
            direcciones=direcciones,
            regla=regla if isinstance(regla, str) else _numero(datos, "regla"),
            escalado=escalado,
            amortiguamiento=_numero(datos, "amortiguamiento", 0.05),
            combinacion=str(datos.get("combinacion", "CQC")),
            n_estaciones=n_estaciones,
            nombre=CASO_SISMO,
        )

    def modal(
        self,
        masa: dict[str, float] | None = None,
        n_modos: int = 12,
        metodo: str = "automatico",
    ) -> ResultadosModal3D:
        """Análisis modal del edificio: la masa sale de las cargas verticales de los
        casos con los factores ``masa`` (por omisión :func:`masa_por_defecto`),
        ``m = Fz · factor / g``, y en cada piso con diafragma queda concentrada en
        su nudo maestro con su inercia de rotación (:meth:`nervi.Modelo3D.modal`).
        Devuelve :class:`nervi.dinamica.ResultadosModal3D`; las masas quedan en
        kN·s²/(unidad de longitud) y los periodos en s."""
        if masa is None:
            masa = masa_por_defecto()
        n_modos = min(int(n_modos), max(1, 6 * len(self.nudos)))
        self.modelo.masa_desde_casos(masa, gravedad=GRAVEDAD / A_METROS[self.longitud])
        return self.modelo.modal(n_modos, metodo=metodo)

    def barras_de(self, lista: str, id: int) -> list[int]:
        """Barras en que se idealizó un elemento, en el orden de su eje (vacía si no
        es una barra, como una viga apoyada sobre un muro)."""
        return list(self._de.get((lista, id), []))

    def diagrama(self, resultado: ResultadoCaso3D, lista: str, id: int) -> dict[str, np.ndarray]:
        """Diagramas de un elemento físico armados con los de sus barras, con ``s``
        (abscisa sobre su eje, desde ``p1`` o la base) en lugar de ``x``. Las barras
        dan sus diagramas en la parte flexible: entre brazos no hay estaciones."""
        partes = []
        for k in self.barras_de(lista, id):
            d = resultado.diagrama(k)
            o = self.origenes[k]
            partes.append({**d, "s": d["x"] + o.s0 + o.brazo_i, "barra": np.full(len(d["x"]), k)})
        if not partes:
            return {}
        claves = [c for c in partes[0] if c != "x"]
        return {c: np.concatenate([p[c] for p in partes]) for c in claves}

    def envolvente(self, resultados: Resultados3D, lista: str, id: int) -> dict[str, np.ndarray]:
        """Envolvente 3D de un elemento físico (viga, columna o muro) sobre las
        combinaciones, armada con la de sus barras en el orden de su eje.

        ``resultados`` viene de :meth:`resolver` con ``envolvente=True``. Devuelve
        lo mismo que :meth:`nervi.modelo3d.Resultados3D.envolvente` con ``s``
        (abscisa sobre el eje del elemento, desde ``p1`` o la base) en lugar de
        ``x`` y la ``barra`` de cada estación. Entre brazos rígidos no hay
        estaciones. Vacío si el elemento no tiene barras."""
        barras = self.barras_de(lista, id)
        if not barras:
            return {}
        env = resultados.envolvente_barras(barras)
        b = env.pop("barra")
        x = env.pop("x")
        inicio = np.array([self.origenes[k].s0 + self.origenes[k].brazo_i for k in barras])
        lugar = {k: i for i, k in enumerate(barras)}
        posicion = np.array([lugar[k] for k in b.tolist()], dtype=np.int64)
        return {"s": x + inicio[posicion], "barra": b, **env}

    def resumen(self, resultado: ResultadoCaso3D, lista: str) -> dict[str, np.ndarray]:
        """Esfuerzos de cada elemento físico de ``lista`` leídos sobre todas sus barras.

        Devuelve arreglos alineados por elemento, ordenados por ``id``: ``id``,
        ``barras`` (cuántas), y por cada esfuerzo ``E`` de :data:`ESFUERZOS` su valor
        al principio (``E_i``, en ``p1`` o en la base), al final (``E_j``), el máximo
        (``E_max``) y el mínimo (``E_min``) sobre el eje. ``V_max`` es el cortante
        resultante ``hypot(Vy, Vz)`` más grande. En vigas, ``Mz`` es el momento de
        flexión vertical (negativo sobre los apoyos). Lo recorre el motor en Rust."""
        r = self._resumir([resultado.diagramas], lista)
        salida = {"id": r["id"], "barras": r["barras"]}
        for e in ESFUERZOS:
            salida[e + "_i"] = r[e + "_i_max"]
            salida[e + "_j"] = r[e + "_j_max"]
            salida[e + "_max"] = r[e + "_max"]
            salida[e + "_min"] = r[e + "_min"]
        salida["V_max"] = r["V_max"]
        return salida

    def resumen_envolvente(
        self, resultados: Resultados3D, lista: str, combinaciones: Sequence[str] | None = None
    ) -> dict[str, np.ndarray]:
        """Los extremos de :meth:`resumen` sobre las ``combinaciones`` (por omisión todas
        las resueltas) y la combinación que da cada uno.

        Por elemento, ordenado por ``id``: ``id``, ``barras`` y, por cada esfuerzo ``E``,
        ``E_i_max`` y ``E_i_min`` (en el principio), ``E_j_max`` y ``E_j_min`` (en el
        final), ``E_max`` y ``E_min`` (sobre el eje), cada uno con su ``…_comb``, el
        nombre de la combinación; y ``V_max`` con ``V_max_comb``. A igual valor manda la
        primera. Compara los diagramas exactos de cada combinación, que tienen
        estaciones en sus máximos: no interpola ni compone cortantes de combinaciones
        distintas."""
        nombres = list(resultados.combinaciones if combinaciones is None else combinaciones)
        if not nombres:
            raise ValueError("la envolvente necesita al menos una combinación")
        r = self._resumir([resultados[n].diagramas for n in nombres], lista)
        de = np.array(nombres, dtype=object)
        return {k: de[v] if k.endswith("_comb") else v for k, v in r.items()}

    def _resumir(self, diagramas: list[dict[str, np.ndarray]], lista: str) -> dict[str, np.ndarray]:
        """:func:`nervi._core.resumir_elementos_3d` de los elementos de ``lista``."""
        ids = sorted({i for de_lista, i in self._de if de_lista == lista})
        elemento = np.full(self.n_barras, -1, dtype=np.int64)
        for k, i in enumerate(ids):
            elemento[self._de[(lista, i)]] = k
        crudo = _core.resumir_elementos_3d(diagramas, elemento, self._inicio, len(ids))
        con = crudo.pop("estaciones") > 0
        barras = np.array([len(self._de[(lista, i)]) for i in ids], dtype=np.int64)
        return {
            "id": np.array(ids, dtype=np.int64)[con],
            "barras": barras[con],
            **{k: v[con] for k, v in crudo.items()},
        }


def _tolerancia(mf: ModeloFisico) -> float:
    datos = mf._datos
    uno = 1.0 / A_METROS[mf.longitud]
    coords = [abs(x) for c in datos["columnas"] for x in c["punto"]]
    coords += [abs(x) for v in datos["vigas"] for x in (*v["p1"], *v["p2"])]
    coords += [abs(x) for m in datos["muros"] for x in (*m["p1"], *m["p2"])]
    coords += [abs(p["nivel"]) for p in datos["pisos"]]
    return TOL_RELATIVA * max(max(coords, default=0.0), uno)


def generar(
    mf: ModeloFisico, *, peso_propio: bool = True, tol: float | None = None
) -> ModeloCalculo:
    """Genera el modelo de cálculo de ``mf`` (:class:`nervi.fisico.ModeloFisico`).

    Unidades del modelo generado: kN y la unidad de longitud del modelo físico.
    ``peso_propio=False`` deja afuera el peso de las barras (no el de las losas, que
    viene del reparto)."""
    datos = mf._datos
    a_m = A_METROS[mf.longitud]
    mm = 1e-3 / a_m  # un mm en la unidad del modelo
    nivel = {p["id"]: p["nivel"] for p in datos["pisos"]}
    pisos = sorted(nivel, key=nivel.__getitem__)
    indice_nivel = {p: k for k, p in enumerate(pisos)}
    secciones = {s["id"]: s for s in datos["secciones"]}
    materiales = {m["id"]: m for m in datos["materiales"]}
    columnas, muros, vigas = datos["columnas"], datos["muros"], datos["vigas"]

    def dims(s: dict) -> tuple[float, float, float]:
        if s["forma"] == "circular":
            return s["d"] * mm, s["d"] * mm, 1.0
        return s["b"] * mm, s["h"] * mm, 0.0

    # Una fila por tramo de sección constante (Idea 6): una columna sin ``tramos`` es
    # una sola fila, igual que antes. ``tramo_col[k]`` es (índice de la columna,
    # sección, distancia del pie del tramo al pie de la columna).
    tramo_col: list[tuple[int, int, float]] = []
    filas_col = []
    for k, c in enumerate(columnas):
        for z1, z2, sid in _fisico_fmt.secciones_por_tramo(c, nivel):
            tramo_col.append((k, sid, z1 - nivel[c["desde"]]))
            filas_col.append(
                [
                    *c["punto"],
                    z1,
                    z2,
                    *dims(secciones[sid])[:2],
                    math.radians(c.get("angulo") or 0.0),
                    dims(secciones[sid])[2],
                    *_fisico_fmt.excentricidad_columna(c, sid, secciones, mm),
                ]
            )
    f_col = np.array(filas_col, dtype=float).reshape(-1, 10)
    f_muro = np.array(
        [
            [*m["p1"], *m["p2"], nivel[m["desde"]], nivel[m["hasta"]], m["espesor"] * mm]
            for m in muros
        ],
        dtype=float,
    ).reshape(-1, 7)
    f_viga = np.array([[*v["p1"], *v["p2"], nivel[v["piso"]]] for v in vigas], dtype=float).reshape(
        -1, 5
    )
    niveles = np.array([nivel[p] for p in pisos], dtype=float)
    con_losa = sorted({indice_nivel[losa["piso"]] for losa in datos["losas"]})

    # Cargas lineales (kN/m del reparto -> kN por unidad de longitud del modelo).
    reparto = mf.repartir_cargas()
    casos = casos_de(mf)
    # Casos que vienen del reparto de las losas (los demás no tienen cargas de losa).
    de_losas = [c for c in casos if CASOS[c]]
    piezas, lineales = reparto._piezas, reparto._lineales
    fila_viga = {v["id"]: k for k, v in enumerate(vigas)}
    fila_muro = {m["id"]: k for k, m in enumerate(muros)}
    # Por apoyo del reparto: tipo (0 viga, 1 muro), fila y nivel.
    destino = np.array(
        [
            [0, fila_viga[id], 0]
            if lista == "vigas"
            else [1, fila_muro[id], indice_nivel[reparto._pisos_apoyo[k]]]
            for k, (lista, id) in enumerate(reparto._apoyos)
        ],
        dtype=float,
    ).reshape(-1, 3)
    apoyo = piezas[:, 1].astype(np.int64) if len(piezas) else np.zeros(0, dtype=np.int64)
    f_tramos = (
        np.column_stack([destino[apoyo], piezas[:, 2:4]]) if len(piezas) else np.zeros((0, 5))
    )
    orden_casos = list(reparto.casos)
    f_cargas = (
        np.stack(
            [
                lineales[:, [orden_casos.index(x) for x in CASOS[c]], :].sum(axis=1)
                for c in de_losas
            ],
            axis=1,
        )
        * a_m
        if len(piezas)
        else np.zeros((0, len(de_losas), 2))
    )
    # Fuerzas concentradas de las cargas en planta (U19), en kN: tipo, fila, nivel y s.
    pu = reparto._puntuales
    a_puntual = pu[:, 0].astype(np.int64) if len(pu) else np.zeros(0, dtype=np.int64)
    f_puntuales = np.column_stack([destino[a_puntual], pu[:, 1]]) if len(pu) else np.zeros((0, 4))
    q_puntuales = (
        np.stack(
            [
                reparto._fuerzas_puntuales[:, [orden_casos.index(x) for x in CASOS[c]]].sum(axis=1)
                for c in de_losas
            ],
            axis=1,
        )
        if len(pu)
        else np.zeros((0, len(de_losas)))
    )
    props: dict[int, dict] = {}
    areas: dict[tuple[str, int], float] = {}
    pesos: dict[tuple[str, int], float] = {}
    # Peso por unidad de largo de cada viga y muro y de cada tramo de columna (fila).
    for lista, filas in (("columnas", columnas), ("vigas", vigas), ("muros", muros)):
        if lista == "columnas":
            secciones_de = [(fila, columnas[k], sid) for fila, (k, sid, _) in enumerate(tramo_col)]
        else:
            secciones_de = [(el["id"], el, el.get("seccion")) for el in filas]
        for clave, el, sid in secciones_de:
            if lista == "muros":
                area = el["espesor"] * mm * math.dist(el["p1"], el["p2"])
            else:
                if sid not in props:
                    b, h, circ = dims(secciones[sid])
                    props[sid] = circular(b) if circ else rectangular(b, h)
                area = props[sid]["A"]
            areas[lista, clave] = area
            # kN/m³ · (unidad)² -> kN por unidad de longitud: · a_m³
            pesos[lista, clave] = peso_especifico(materiales[el["material"]]) * area * a_m**3
    if peso_propio and vigas:
        w = np.array([pesos["vigas", v["id"]] for v in vigas])
        largos = np.hypot(f_viga[:, 2] - f_viga[:, 0], f_viga[:, 3] - f_viga[:, 1])
        n = len(vigas)
        pp = np.column_stack([np.zeros(n), np.arange(n), np.zeros(n), np.zeros(n), largos])
        q = np.zeros((n, len(de_losas), 2))
        q[:, de_losas.index("D"), :] = w[:, None]
        f_tramos = np.vstack([f_tramos, pp])
        f_cargas = np.concatenate([f_cargas, q])
    if tol is None:
        tol = _tolerancia(mf)
    s = _core.idealizar_edificio(
        _core.VERSION_CONTRATO_IDEALIZACION,
        f_col,
        f_muro,
        f_viga,
        niveles,
        float(niveles[0]) if len(niveles) else 0.0,
        np.array(con_losa, dtype=np.int64),
        f_tramos,
        f_cargas,
        f_puntuales,
        q_puntuales,
        float(tol),
    )

    m = Modelo3D()
    nudos = s["nudos"]
    for p in nudos:
        m.agregar_nudo(*p)
    for c in casos:
        m.caso(c)
    origenes: list[OrigenBarra] = []
    filas_de = {"columnas": columnas, "muros": muros, "vigas": vigas}
    for fila in s["barras"]:
        lista = TIPOS[int(fila[0])]
        if lista == "columnas":
            fila_col = int(fila[1])
            k_col, sid, dz = tramo_col[fila_col]
            el = columnas[k_col]
            # Abscisas desde el pie de la columna, no del tramo.
            s0, s1 = float(fila[4]) + dz, float(fila[5]) + dz
        else:
            el = filas_de[lista][int(fila[1])]
            sid = el.get("seccion")
            s0, s1 = float(fila[4]), float(fila[5])
        i, j = int(fila[2]), int(fila[3])
        mat = materiales[el["material"]]
        E = modulo_elasticidad(mat) * 1e3 * a_m**2  # MPa -> kN/(unidad)²
        G = E / (2 * (1 + POISSON[mat["tipo"]]))
        bi, bj = float(fila[6]), float(fila[7])
        # Columna ubicada por la cara o la esquina (#144): brazo horizontal del nudo
        # (el punto fijo) al eje en los dos extremos.
        ex, ey = float(fila[8]), float(fila[9])
        exc = (ex, ey, 0.0) if ex or ey else None
        if lista == "muros":
            largo = math.dist(el["p1"], el["p2"])
            dx, dy = (el["p2"][0] - el["p1"][0]) / largo, (el["p2"][1] - el["p1"][1]) / largo
            # Columna ancha: el largo del muro sobre y local (en su plano).
            k = m.agregar_barra(
                i, j, E, G, seccion=rectangular(el["espesor"] * mm, largo), referencia=(dx, dy, 0)
            )
        else:
            circ = secciones[sid]["forma"] == "circular"
            sec = props[sid]
            ref = None
            if lista == "columnas" and not circ:
                # h sobre y local: la dirección girada 90° de la del ancho b.
                a = math.radians(el.get("angulo") or 0.0)
                ref = (-math.sin(a), math.cos(a), 0.0)
            lib = None
            claves = _fisico_fmt.ARTICULACIONES[lista]
            if el.get(claves[0]) or el.get(claves[1]):
                if lista == "columnas":
                    largo = nivel[el["hasta"]] - nivel[el["desde"]]
                else:
                    largo = math.dist(el["p1"], el["p2"])
                # Solo en los extremos del elemento físico, no donde se partió.
                en_i = bool(el.get(claves[0])) and s0 <= tol
                en_j = bool(el.get(claves[1])) and s1 >= largo - tol
                if en_i or en_j:
                    lib = [False] * 12
                    lib[4] = lib[5] = en_i
                    lib[10] = lib[11] = en_j
            k = m.agregar_barra(
                i,
                j,
                E,
                G,
                seccion=sec,
                referencia=ref,
                liberaciones=lib,
                brazo_i=exc or bi or None,
                brazo_j=exc or bj or None,
            )
        if peso_propio and lista != "vigas":
            clave = fila_col if lista == "columnas" else el["id"]
            m.carga_uniforme("D", k, qz=-pesos[lista, clave], ejes="global")
        origenes.append(OrigenBarra(lista, el["id"], s0, s1, bi, bj))
    # Vínculo con la fundación: el del elemento que arranca en cada apoyo.
    # Resortes de kN/m y kN·m/rad a kN/(unidad) y kN·(unidad)/rad.
    escala_k = (a_m, a_m, a_m, 1.0 / a_m, 1.0 / a_m, 1.0 / a_m)
    apoyos: list[int] = []
    for n, (tipo, origen) in zip(s["apoyos"].tolist(), s["origen_apoyos"].tolist(), strict=True):
        if TIPOS[int(tipo)] == "columnas":
            el = columnas[tramo_col[int(origen)][0]]
        else:
            el = filas_de[TIPOS[int(tipo)]][int(origen)]
        vinculo = el.get("apoyo", "empotrado")
        if vinculo == "empotrado":
            m.apoyar(int(n))
        elif vinculo == "articulado":
            m.apoyar(int(n), rx=False, ry=False, rz=False)
        else:
            m.resorte(int(n), *(k * f for k, f in zip(el["resortes"], escala_k, strict=True)))
        apoyos.append(int(n))
    maestros = {}
    for k_nivel, del_piso in s["diafragmas"]:
        maestros[pisos[k_nivel]] = m.diafragma(list(del_piso))
    # Cargas de barra en bloque, con el mismo formato que Modelo3D.carga_trapezoidal.
    cb = s["cargas_barra"]
    if len(cb):
        filas = np.zeros((len(cb), 12))
        indices = np.array([m._indice_caso(c) for c in de_losas], dtype=float)
        filas[:, 0] = indices[cb[:, 1].astype(np.int64)]
        filas[:, 1] = cb[:, 0]
        filas[:, 2] = 2  # trapezoidal
        filas[:, 3] = 1  # ejes globales
        filas[:, 4:6] = cb[:, 2:4]
        filas[:, 8] = -cb[:, 4]
        filas[:, 11] = -cb[:, 5]
        m._cargas_barra.extend(map(tuple, filas.tolist()))
    # Fuerzas concentradas sobre las barras (U19), en el mismo formato.
    cp = s["cargas_puntuales"]
    if len(cp):
        filas = np.zeros((len(cp), 12))
        indices = np.array([m._indice_caso(c) for c in de_losas], dtype=float)
        filas[:, 0] = indices[cp[:, 1].astype(np.int64)]
        filas[:, 1] = cp[:, 0]
        filas[:, 2] = 1  # puntual
        filas[:, 3] = 1  # ejes globales
        filas[:, 4] = cp[:, 2]
        filas[:, 8] = -cp[:, 3]
        m._cargas_barra.extend(map(tuple, filas.tolist()))
    # Cargas en nudos: se suman por nudo y caso antes de pasarlas.
    cn = s["cargas_nudo"]
    if len(cn):
        n_nudos = len(nudos)
        clave = cn[:, 1].astype(np.int64) * n_nudos + cn[:, 0].astype(np.int64)
        unicas, inv = np.unique(clave, return_inverse=True)
        suma = np.zeros((len(unicas), 3))
        np.add.at(suma, inv, cn[:, 2:5])
        for k, (fz, mx, my) in zip(unicas.tolist(), suma.tolist(), strict=True):
            m.carga_nodal(de_losas[k // n_nudos], k % n_nudos, fz=fz, mx=mx, my=my)
    _viento(m, datos["pisos"], maestros)
    _empuje(m, muros, origenes, nudos, nivel, a_m)
    avisos = [
        AvisoModelo(vigas[v]["id"], None if o is None else muros[o]["id"], mot)
        for v, o, mot in s["avisos"]
    ]
    return ModeloCalculo(
        m,
        origenes,
        nudos,
        apoyos,
        maestros,
        {p: nivel[p] for p in pisos},
        avisos,
        mf.longitud,
        casos,
    )


def _viento(m: Modelo3D, pisos: list[dict], maestros: dict[int, int]) -> None:
    """Casos ``Wx`` y ``Wy``: la fuerza de viento de cada piso, ``[Fx, Fy]`` en kN, en
    el nudo maestro de su diafragma (el centroide de los nudos del piso). El viento
    llega al edificio por las losas, que lo reparten entre los elementos del piso
    según su rigidez; sin losa no hay diafragma y la fuerza no tiene dónde aplicarse."""
    for p in pisos:
        fx, fy = p.get("viento") or (0.0, 0.0)
        if not (fx or fy):
            continue
        if p["id"] not in maestros:
            raise ValueError(
                f"el piso {p['nombre']!r} tiene viento pero no tiene losas: sin diafragma "
                "no hay dónde aplicar la fuerza del piso"
            )
        if fx:
            m.carga_nodal("Wx", maestros[p["id"]], fx=fx)
        if fy:
            m.carga_nodal("Wy", maestros[p["id"]], fy=fy)


def _empuje(
    m: Modelo3D,
    muros: list[dict],
    origenes: list[OrigenBarra],
    nudos: np.ndarray,
    nivel: dict[int, float],
    a_m: float,
) -> None:
    """Caso ``H``: el empuje del suelo sobre cada muro con ``empuje = [p_cabeza,
    p_base]`` (kN/m²), lineal con la altura. Sobre la columna ancha equivalente es una
    carga horizontal trapezoidal ``q(z) = p(z) · largo`` (kN/m, estática exacta),
    perpendicular al muro y hacia la izquierda de ``p1`` → ``p2`` si es positiva."""
    por_id = {mu["id"]: mu for mu in muros}
    for k, o in enumerate(origenes):
        if o.lista != "muros":
            continue
        mu = por_id[o.id]
        empuje = mu.get("empuje")
        if not empuje or not any(empuje):
            continue
        p_cabeza, p_base = empuje
        z_base, z_cabeza = nivel[mu["desde"]], nivel[mu["hasta"]]
        dx, dy = mu["p2"][0] - mu["p1"][0], mu["p2"][1] - mu["p1"][1]
        largo = math.hypot(dx, dy)
        nx, ny = -dy / largo, dx / largo  # normal a la izquierda del eje

        # kN/m² · largo (m) = kN/m; · a_m: kN por unidad de longitud del modelo.
        escala = largo * a_m * a_m
        i, j = m._barras[k]["nudos"]
        qi, qj = (
            (p_base + (p_cabeza - p_base) * (float(nudos[n][2]) - z_base) / (z_cabeza - z_base))
            * escala
            for n in (i, j)
        )
        m.carga_trapezoidal("H", k, (qi * nx, qi * ny, 0.0), (qj * nx, qj * ny, 0.0), ejes="global")
