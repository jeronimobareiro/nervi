# SPDX-License-Identifier: GPL-3.0-or-later
"""Análisis modal y espectro de respuesta del pórtico espacial (Fase 2b).

Issues #16 (masas), #17 (modal) y #18 (espectro). Las masas se cargan en
:class:`nervi.Modelo3D` con ``masa_nodal``, ``masa_lineal`` y
``masa_desde_casos``; ``Modelo3D.modal`` devuelve :class:`ResultadosModal3D` y
su método :meth:`ResultadosModal3D.espectro` hace el análisis por espectro de
respuesta en una dirección.

Unidades: las del modelo. Con fuerzas en kN y longitudes en m, la masa va en t
(kN·s²/m), la gravedad en m/s² y la aceleración espectral en m/s².

Convenciones (ver ``docs/convenciones.md``, «Dinámica»):

* Modos normalizados a masa (``φᵀ M φ = 1``) y con la traslación de mayor valor
  absoluto positiva.
* ``Γ = φᵀ M r`` con ``r`` la dirección de la excitación; masa efectiva ``Γ²``.
* La respuesta espectral de cada modo es la estática con ``u = Γ Sa(T)/ω² φ``;
  las magnitudes se combinan con SRSS o CQC y son **valores absolutos**: no se
  suman a otros casos con signo.

Sismo normativo (C11, issue #81): :class:`EspectroASCE7_16` es el espectro de
diseño de ASCE 7-16 §11.4.6 dividido por ``R/Ie`` (§12.9.1.2), evaluado en Rust
con su fórmula cerrada; :meth:`EspectroASCE7_16.coeficiente_sismico` da el ``Cs``
del método estático (§12.8.1.1) y :meth:`ResultadosModal3D.sismo` arma el sismo de
diseño: la respuesta de cada dirección, escalada al cortante basal de la norma
(§12.9.1.4, con :class:`EscaladoASCE7_16`) y con los desplazamientos por
``Cd/Ie``, combinada entre direcciones con 100 % + 30 % (§12.5.3.1(a)) o SRSS. El
resultado (:class:`ResultadoSismo3D`) entra como un caso más en
``Modelo3D.resolver(combinaciones=..., sismo={"E": sismo})``.

>>> import nervi
>>> m = nervi.Modelo3D()
>>> a, b = m.agregar_nudo(0, 0, 0), m.agregar_nudo(0, 0, 3)
>>> _ = m.agregar_barra(a, b, E=2.5e7, G=1e7, A=0.16, Iy=3e-3, Iz=2e-3, J=3e-3)
>>> m.apoyar(a)
>>> m.masa_nodal(b, 10.0)
>>> modal = m.modal(n_modos=2)
>>> float(round(modal.periodos[0], 4))
0.2666
>>> r = modal.espectro([(0.0, 5.0), (1.0, 5.0)], direccion="X")
>>> float(round(r.cortante_basal[0], 6))
50.0
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import numpy as np

from . import _core
from .deformada import Deformada3D, deformada
from .modelo3d import ResultadoCaso3D, _pisos, derivas_de_piso

_DIRECCIONES = {"X": (1.0, 0.0, 0.0), "Y": (0.0, 1.0, 0.0), "Z": (0.0, 0.0, 1.0)}
_COMBINACIONES = {"SRSS": 0, "CQC": 1}


def _direccion(direccion: str | Sequence[float]) -> np.ndarray:
    if isinstance(direccion, str):
        clave = direccion.upper()
        if clave not in _DIRECCIONES:
            raise ValueError(f"dirección {direccion!r} desconocida ('X', 'Y', 'Z' o un vector)")
        return np.array(_DIRECCIONES[clave])
    v = np.asarray(direccion, dtype=np.float64)
    if v.shape != (3,):
        raise ValueError("la dirección debe ser 'X', 'Y', 'Z' o un vector de 3 componentes")
    return v


#: Gravedad estándar en m/s² (con el modelo en kN, m y t).
GRAVEDAD = 9.80665


@dataclass(frozen=True)
class EspectroASCE7_16:
    """Espectro de respuesta de diseño de ASCE/SEI 7-16 §11.4.6 para el análisis
    modal espectral (§12.9.1).

    ``SDS`` y ``SD1`` (en ``g``, §11.4.5) y ``TL`` (s, §11.4.6) son del sitio;
    ``R`` y ``Cd`` del sistema estructural (tabla 12.2-1) e ``Ie`` de la categoría
    de riesgo (§11.5.1). Los da quien proyecta: Nervi no trae los mapas ni las
    tablas de la norma. ``g`` es la gravedad en las unidades del modelo. La
    aceleración espectral del análisis es ``Sa(T)·g·Ie/R`` y los desplazamientos
    del sismo se multiplican por ``Cd/Ie`` (§12.9.1.2).

    >>> e = EspectroASCE7_16(SDS=1.0, SD1=0.6, TL=8.0, R=8.0, Cd=5.5)
    >>> [float(round(v, 6)) for v in e.sa_elastica([0.0, 0.3, 1.2, 10.0])]
    [0.4, 1.0, 0.5, 0.048]
    >>> c = e.coeficiente_sismico(periodo=1.2, S1=0.5)
    >>> (c.Cs, c.ecuacion)
    (0.0625, '12.8-3')
    """

    SDS: float
    SD1: float
    TL: float
    R: float
    Cd: float
    Ie: float = 1.0
    g: float = GRAVEDAD

    def a_dict(self) -> dict[str, float | str]:
        """Diccionario del contrato de dinámica para el motor."""
        return {
            "tipo": "ASCE 7-16",
            "SDS": float(self.SDS),
            "SD1": float(self.SD1),
            "TL": float(self.TL),
            "R": float(self.R),
            "Cd": float(self.Cd),
            "Ie": float(self.Ie),
            "g": float(self.g),
        }

    def _evaluar(self, periodos: float | Sequence[float] | np.ndarray) -> dict:
        t = np.atleast_1d(np.asarray(periodos, dtype=np.float64))
        return _core.espectro_asce7_16_sa(self.a_dict(), np.ascontiguousarray(t))

    def sa(self, periodos: float | Sequence[float] | np.ndarray) -> np.ndarray:
        """Aceleración espectral del análisis ``Sa(T)·g·Ie/R``, en las unidades
        del modelo."""
        return self._evaluar(periodos)["sa"]

    def sa_elastica(self, periodos: float | Sequence[float] | np.ndarray) -> np.ndarray:
        """``Sa(T)`` en ``g`` sin dividir por ``R/Ie`` (ecuaciones 11.4-5 a 11.4-8)."""
        return self._evaluar(periodos)["sa_elastica"]

    @property
    def T0(self) -> float:
        """``0,2 SD1/SDS``."""
        return 0.2 * self.SD1 / self.SDS

    @property
    def TS(self) -> float:
        """``SD1/SDS``."""
        return self.SD1 / self.SDS

    def coeficiente_sismico(self, periodo: float, S1: float) -> CoeficienteSismico:
        """``Cs`` de §12.8.1.1 (ecuaciones 12.8-2 a 12.8-6) para el ``periodo``
        de la norma (§12.8.2, que lo acota con ``Cu Ta``; lo indica quien
        proyecta) y ``S1`` en ``g`` (§11.4.2)."""
        crudo = _core.coeficiente_sismico_asce7_16(self.a_dict(), float(periodo), float(S1))
        return CoeficienteSismico(
            float(crudo["Cs"]), str(crudo["ecuacion"]), float(crudo["Cs_campo_cercano"])
        )


@dataclass(frozen=True)
class CoeficienteSismico:
    """Coeficiente sísmico del método estático equivalente."""

    #: ``Cs`` que rige.
    Cs: float
    #: Ecuación de ASCE 7-16 que lo da (``"12.8-2"`` a ``"12.8-6"``).
    ecuacion: str
    #: ``Cs`` de la ecuación 12.8-6 si ``S1 ≥ 0,6 g`` (cero si no), el que usa
    #: §12.9.1.4.2 para las derivas.
    Cs_campo_cercano: float


@dataclass(frozen=True)
class EscaladoASCE7_16:
    """Datos para escalar el sismo modal al cortante basal de ASCE 7-16
    (§12.9.1.4): el peso sísmico efectivo ``W`` (§12.7.2, en unidades de fuerza),
    ``S1`` en ``g`` y el periodo con que se calcula ``Cs``. ``peso`` y ``periodo``
    son un número para todas las direcciones o uno por dirección (``{"X": Tx,
    "Y": Ty}``)."""

    peso: float | Mapping[str, float]
    S1: float
    periodo: float | Mapping[str, float]

    def periodo_de(self, direccion: str) -> float:
        return _de_direccion(self.periodo, direccion, "el periodo")

    def peso_de(self, direccion: str) -> float:
        return _de_direccion(self.peso, direccion, "el peso")


def _de_direccion(valor: float | Mapping[str, float], direccion: str, que: str) -> float:
    if isinstance(valor, Mapping):
        if direccion not in valor:
            raise ValueError(f"falta {que} de la dirección {direccion!r} para el escalado")
        return float(valor[direccion])
    return float(valor)


Espectro = Sequence[tuple[float, float]] | np.ndarray | EspectroASCE7_16


def _espectro(espectro: Espectro) -> dict:
    """Diccionario del contrato de dinámica para un espectro por puntos o de norma."""
    if isinstance(espectro, EspectroASCE7_16):
        return espectro.a_dict()
    puntos = np.asarray(espectro, dtype=np.float64)
    if puntos.ndim != 2 or puntos.shape[1] != 2 or puntos.shape[0] == 0:
        raise ValueError("el espectro es una lista de pares (T, Sa) o un espectro de norma")
    return {
        "tipo": "puntos",
        "periodos": np.ascontiguousarray(puntos[:, 0]),
        "aceleraciones": np.ascontiguousarray(puntos[:, 1]),
    }


_REGLAS = {"100-30": 0.3, "SRSS": None}
_CARGAS = ("cargas_nodales", "cargas_barra", "despl_impuestos")


class ResultadosModal3D:
    """Resultados del análisis modal (``Modelo3D.modal``)."""

    def __init__(self, modelo: dict[str, np.ndarray], crudo: dict) -> None:
        self._modelo = modelo
        #: Frecuencias circulares ω (rad/s), de menor a mayor.
        self.omegas: np.ndarray = crudo["omegas"]
        #: Periodos T = 2π/ω.
        self.periodos: np.ndarray = crudo["periodos"]
        #: Frecuencias f = 1/T.
        self.frecuencias: np.ndarray = crudo["frecuencias"]
        #: (n_modos, n_nudos, 6) formas modales normalizadas a masa, en globales.
        self.modos: np.ndarray = crudo["modos"]
        #: (n_modos, n_nudos, 6) fuerzas de inercia unitarias ``M φ``.
        self.inercias: np.ndarray = crudo["inercias"]
        #: (n_modos, 3) factores de participación Γ en X, Y y Z.
        self.factores_participacion: np.ndarray = crudo["factores_participacion"]
        #: (n_modos, 3) masas modales efectivas Γ² en X, Y y Z.
        self.masas_efectivas: np.ndarray = crudo["masas_efectivas"]
        #: (3,) masa que puede participar en X, Y y Z (la de los GDL libres).
        self.masa_total: np.ndarray = crudo["masa_total"]
        #: Cantidad de GDL libres con masa (cota de la cantidad de modos).
        self.n_gdl_masa: int = crudo["n_gdl_masa"]
        #: ``"denso"`` o ``"lanczos"``.
        self.metodo: str = crudo["metodo"]
        self.gdl_sin_rigidez: list[tuple[int, str]] = list(crudo["gdl_sin_rigidez"])
        #: Número de condición estimado de la matriz de rigidez escalada por su
        #: diagonal (norma 1; no depende de las unidades). Cuenta cuántas cifras
        #: pueden perder los esfuerzos de las barras más rígidas, alrededor de
        #: ``log10(condicion)``. Con ``1e12`` o más el motor lanza
        #: :class:`nervi.CondicionamientoError` en vez de devolver resultados.
        self.condicion: float = float(crudo.get("condicion", float("nan")))
        #: Masa de cada diafragma rígido, concentrada en su maestro: diccionarios
        #: con ``maestro``, ``masa`` ``[mx, my]``, ``centro_masa`` ``[x, y]`` e
        #: ``inercia`` (alrededor del eje vertical por el centro de masa).
        self.diafragmas: list[dict] = [
            {
                "maestro": int(d["maestro"]),
                "masa": np.asarray(d["masa"]),
                "centro_masa": np.asarray(d["centro_masa"]),
                "inercia": float(d["inercia"]),
            }
            for d in crudo.get("diafragmas", [])
        ]

    @property
    def n_modos(self) -> int:
        return int(self.omegas.size)

    @property
    def masa_participante(self) -> np.ndarray:
        """(n_modos, 3) fracción de la masa total que moviliza cada modo."""
        total = np.where(self.masa_total > 0, self.masa_total, np.inf)
        return self.masas_efectivas / total

    @property
    def masa_participante_acumulada(self) -> np.ndarray:
        """(n_modos, 3) suma acumulada de :attr:`masa_participante`. Las normas
        sísmicas suelen pedir al menos 90 % en cada dirección horizontal."""
        return np.cumsum(self.masa_participante, axis=0)

    def tabla(self) -> str:
        """Tabla de texto con periodo, frecuencia y masa participante."""
        filas = [
            "modo   T [s]    f [Hz]   %Mx    %My    %Mz    ΣMx    ΣMy    ΣMz",
        ]
        p = 100 * self.masa_participante
        a = 100 * self.masa_participante_acumulada
        for k in range(self.n_modos):
            filas.append(
                f"{k + 1:4d} {self.periodos[k]:8.4f} {self.frecuencias[k]:8.3f} "
                + " ".join(f"{v:6.1f}" for v in (*p[k], *a[k]))
            )
        return "\n".join(filas)

    def espectro(
        self,
        espectro: Espectro,
        direccion: str | Sequence[float] = "X",
        amortiguamiento: float = 0.05,
        combinacion: str = "CQC",
        n_estaciones: int = 11,
        nombre: str | None = None,
    ) -> ResultadoEspectro3D:
        """Análisis por espectro de respuesta.

        ``espectro`` es una lista de pares ``(T, Sa)`` con periodos crecientes
        (entre puntos se interpola linealmente y fuera del rango se toma el
        extremo más cercano) o un espectro de norma (:class:`EspectroASCE7_16`,
        evaluado con su fórmula). ``direccion`` es ``"X"``, ``"Y"``, ``"Z"`` o un
        vector en globales (se usa tal cual). ``combinacion`` es ``"CQC"`` o
        ``"SRSS"``; ``amortiguamiento`` es la fracción del crítico de todos los
        modos (solo interviene en CQC). Para el sismo de diseño, escalado y
        combinado entre direcciones, ver :meth:`sismo`.
        """
        clave = combinacion.upper()
        if clave not in _COMBINACIONES:
            raise ValueError(f"combinación {combinacion!r} desconocida ('CQC' o 'SRSS')")
        d = _direccion(direccion)
        crudo = _core.espectro_3d(
            _core.VERSION_CONTRATO_DINAMICA,
            self._modelo,
            self.omegas,
            self.modos,
            self.inercias,
            _espectro(espectro),
            d,
            float(amortiguamiento),
            _COMBINACIONES[clave],
            n_estaciones=n_estaciones,
        )
        if nombre is None:
            nombre = f"Espectro {direccion}" if isinstance(direccion, str) else "Espectro"
        res = ResultadoEspectro3D(nombre, clave, crudo)
        escala = res.factores * res.aceleraciones / self.omegas**2
        res._pisos = _pisos(self._modelo)
        res._u_modal = self.modos * escala[:, None, None]
        return res

    def sismo(
        self,
        espectro: Espectro,
        direcciones: Sequence[str] = ("X", "Y"),
        regla: str | float = "100-30",
        escalado: EscaladoASCE7_16 | None = None,
        amortiguamiento: float = 0.05,
        combinacion: str = "CQC",
        n_estaciones: int = 11,
        nombre: str = "E",
    ) -> ResultadoSismo3D:
        """Sismo de diseño por análisis modal espectral.

        Resuelve el ``espectro`` en cada una de las ``direcciones`` (``"X"``,
        ``"Y"``), combina los modos con ``combinacion`` (CQC o SRSS) y las
        direcciones con ``regla``: ``"100-30"`` (100 % de una más 30 % de la
        otra, ASCE 7-16 §12.5.3.1(a)), ``"SRSS"`` (EN 1998-1 §4.3.3.5.1) o la
        fracción de la otra dirección como número. Con un espectro de ASCE 7-16
        los desplazamientos se multiplican por ``Cd/Ie`` (§12.9.1.2) y, con
        ``escalado``, las fuerzas de cada dirección suben a ``V = Cs W`` si el
        cortante basal modal es menor (§12.9.1.4.1) y las derivas a ``Cs W`` de
        la ecuación 12.8-6 (§12.9.1.4.2). Todo el cálculo va en Rust.

        El resultado son valores absolutos; entra en las combinaciones de
        ``Modelo3D.resolver(..., sismo={nombre: resultado})``.
        """
        if not direcciones:
            raise ValueError("el sismo necesita al menos una dirección")
        if len(set(direcciones)) != len(direcciones):
            raise ValueError("las direcciones del sismo se repiten")
        if isinstance(regla, str):
            if regla.upper() not in _REGLAS:
                raise ValueError(f"regla {regla!r} desconocida ('100-30', 'SRSS' o un número)")
            porcentaje = _REGLAS[regla.upper()]
        else:
            porcentaje = float(regla)
        norma = espectro if isinstance(espectro, EspectroASCE7_16) else None
        if escalado is not None and norma is None:
            raise ValueError("el escalado de ASCE 7-16 va con su espectro (EspectroASCE7_16)")
        clave = combinacion.upper()
        if clave not in _COMBINACIONES:
            raise ValueError(f"combinación {combinacion!r} desconocida ('CQC' o 'SRSS')")
        respuestas = [
            self.espectro(espectro, d, amortiguamiento, clave, n_estaciones, nombre=f"{nombre} {d}")
            for d in direcciones
        ]
        f_despl = 1.0 if norma is None else norma.Cd / norma.Ie
        escalados: list[dict[str, float | str]] = []
        ff = np.ones(len(direcciones))
        fd = np.full(len(direcciones), f_despl)
        if escalado is not None and norma is not None:
            for k, (d, r) in enumerate(zip(direcciones, respuestas, strict=True)):
                e = dict(
                    _core.escalado_asce7_16(
                        norma.a_dict(),
                        escalado.periodo_de(d),
                        float(escalado.S1),
                        escalado.peso_de(d),
                        float(r.cortante_basal_direccion),
                    )
                )
                escalados.append(e)
                ff[k] = float(e["factor_fuerzas"])
                fd[k] = float(e["factor_desplazamientos"])
        datos = {
            "omegas": self.omegas,
            "modos": self.modos,
            "inercias": self.inercias,
            "espectro": _espectro(espectro),
            "direcciones": np.array([_direccion(d) for d in direcciones], dtype=np.float64),
            "factores_fuerzas": ff,
            "factores_desplazamientos": fd,
            "amortiguamiento": float(amortiguamiento),
            "combinacion": _COMBINACIONES[clave],
            "regla": 0 if porcentaje is None else 1,
            "porcentaje": 0.0 if porcentaje is None else porcentaje,
        }
        crudo = _core.sismo_3d(
            _core.VERSION_CONTRATO_DINAMICA, self._modelo, datos, n_estaciones=n_estaciones
        )
        return ResultadoSismo3D(
            nombre,
            crudo,
            list(direcciones),
            respuestas,
            escalados or None,
            "SRSS" if porcentaje is None else f"100-{round(100 * porcentaje):d}",
            datos,
            self._modelo,
        )

    def deformada(self, modo: int, n_tramos: int = 12) -> Deformada3D:
        """Forma del modo ``modo`` (desde 0, normalizada a masa) muestreada a lo largo
        de las barras, sin cargas en el tramo: la interpolación cúbica del elemento
        entre sus extremos, en Rust (:mod:`nervi.deformada`)."""
        if not 0 <= modo < self.n_modos:
            raise IndexError(f"el modelo tiene {self.n_modos} modos, no el {modo}")
        return deformada(
            self._modelo, self.modos[modo], None, n_tramos=n_tramos, nombre=f"Modo {modo + 1}"
        )

    def __repr__(self) -> str:
        return f"ResultadosModal3D({self.n_modos} modos, T1 = {self.periodos[0]:.4g})"


class ResultadoEspectro3D(ResultadoCaso3D):
    """Respuesta combinada por espectro (valores absolutos).

    Tiene la misma forma que un caso de carga (``desplazamientos``,
    ``reacciones``, ``fuerzas_extremo`` y ``diagrama``), pero cada magnitud es
    la combinación modal de su valor absoluto: no se puede sumar con signo a
    otros casos ni usar en ``Resultados3D.combinar``.
    """

    def __init__(self, nombre: str, combinacion: str, crudo: dict) -> None:
        super().__init__(
            nombre,
            crudo["desplazamientos"],
            crudo["reacciones"],
            crudo["fuerzas_extremo"],
            crudo["diagramas"],
        )
        self.combinacion = combinacion
        #: (3,) cortante basal combinado ``[Vx, Vy, Vz]``.
        self.cortante_basal: np.ndarray = crudo["cortante_basal"]
        #: Cortante basal combinado en la dirección de la excitación (la
        #: proyección de cada modo, combinada): el ``Vt`` de ASCE 7-16 §12.9.1.4.
        self.cortante_basal_direccion: float = float(crudo["cortante_basal_direccion"])
        #: (n_modos, 3) cortante basal de cada modo, con signo.
        self.cortante_basal_modal: np.ndarray = crudo["cortante_basal_modal"]
        #: Aceleración espectral Sa(T) de cada modo.
        self.aceleraciones: np.ndarray = crudo["aceleraciones"]
        #: Factor de participación de cada modo en la dirección de excitación.
        self.factores: np.ndarray = crudo["factores"]
        #: (n_modos, n_modos) coeficientes de correlación (identidad en SRSS).
        self.correlacion: np.ndarray = crudo["correlacion"]
        self._pisos: dict | None = None
        self._u_modal: np.ndarray | None = None

    def derivas(self) -> dict[str, np.ndarray]:
        """Desplazamientos y derivas de piso combinados (valores absolutos):
        la deriva de cada modo se calcula con signo y después se combina, como
        corresponde (no es la diferencia de los desplazamientos combinados)."""
        if self._pisos is None or self._u_modal is None:
            raise ValueError("el modelo no tiene diafragmas: no hay pisos para calcular derivas")
        return derivas_de_piso(self._pisos, self._u_modal, self.correlacion)

    def __repr__(self) -> str:
        return f"ResultadoEspectro3D({self.nombre!r}, {self.combinacion})"


class ResultadoSismo3D(ResultadoCaso3D):
    """Sismo de diseño (:meth:`ResultadosModal3D.sismo`): la respuesta modal
    espectral de cada dirección, escalada y combinada entre direcciones. Cada
    magnitud es un **valor absoluto**.

    Tiene la forma de un caso de carga (``desplazamientos``, ``reacciones``,
    ``fuerzas_extremo`` y ``diagrama``). Para sumarlo a otros casos se pasa a
    ``Modelo3D.resolver(combinaciones=..., sismo={nombre: sismo})``: cada
    combinación que lo usa se resuelve con ``+E`` y con ``-E``.
    """

    def __init__(
        self,
        nombre: str,
        crudo: dict,
        direcciones: list[str],
        respuestas: list[ResultadoEspectro3D],
        escalados: list[dict[str, float | str]] | None,
        regla: str,
        datos: dict,
        modelo: dict[str, np.ndarray],
    ) -> None:
        super().__init__(
            nombre,
            crudo["desplazamientos"],
            crudo["reacciones"],
            crudo["fuerzas_extremo"],
            crudo["diagramas"],
        )
        #: Direcciones de la excitación.
        self.direcciones = direcciones
        #: Respuesta de cada dirección sin escalar (:class:`ResultadoEspectro3D`).
        self.respuestas = respuestas
        #: Por dirección, el escalado de ASCE 7-16 §12.9.1.4: ``Cs``, la
        #: ``ecuacion`` que lo da, ``V``, ``Vt``, ``factor_fuerzas``,
        #: ``factor_derivas`` y ``factor_desplazamientos``; ``None`` sin escalado.
        self.escalados = escalados
        #: Regla de direcciones (``"100-30"`` o ``"SRSS"``).
        self.regla = regla
        #: (n_direcciones,) factores de las fuerzas y de los desplazamientos.
        self.factores_fuerzas: np.ndarray = datos["factores_fuerzas"]
        self.factores_desplazamientos: np.ndarray = datos["factores_desplazamientos"]
        #: (n_direcciones, 3) cortante basal de cada dirección, ya escalado.
        self.cortante_basal: np.ndarray = crudo["cortante_basal"]
        self._datos = datos
        self._modelo = modelo

    def datos_motor(self) -> dict:
        """Diccionario del sismo para el motor (``resolver_portico_3d``)."""
        return self._datos

    def es_del_modelo(self, arreglos: Mapping[str, np.ndarray | None]) -> bool:
        """Si el sismo se calculó con la misma estructura (geometría, secciones,
        vínculos, brazos y diafragmas; las cargas pueden ser otras)."""
        for k, v in self._modelo.items():
            if k in _CARGAS:
                continue
            otro = arreglos.get(k)
            if v is None or otro is None:
                if (v is None) != (otro is None):
                    return False
            elif not np.array_equal(v, otro):
                return False
        return True

    def __repr__(self) -> str:
        return f"ResultadoSismo3D({self.nombre!r}, {'+'.join(self.direcciones)}, {self.regla})"
