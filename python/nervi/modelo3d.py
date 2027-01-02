# SPDX-License-Identifier: GPL-3.0-or-later
"""Modelo de pórtico espacial y resultados (Fase 2a, issues #11 y #12).

Convenciones (ver ``docs/convenciones.md``, «Pórtico espacial»):

* Ejes globales X, Y horizontales y Z vertical hacia arriba (terna derecha).
* 6 GDL por nudo: ``ux, uy, uz, rx, ry, rz``; giros por la regla de la mano derecha.
* Ejes locales de barra: ``x`` del nudo i al j; ``y`` en el plano que forman ``x``
  y el vector de referencia, del lado del vector; ``z = x ^ y`` (producto vectorial). Sin vector de
  referencia se usa ``+Z`` (en las vigas ``y`` apunta hacia arriba) y en las
  barras verticales ``z = -Y``.
* Esfuerzos: ``N`` positivo en tracción; ``Mz`` positivo si tracciona la fibra
  ``-y`` (como ``M`` del pórtico plano) y ``Vy = dMz/dx``; ``My`` positivo si
  tracciona la fibra ``+z`` y ``Vz = dMy/dx``; ``T`` por la regla de la mano
  derecha alrededor de ``+x``.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import numpy as np

from . import _core
from .deformada import Deformada3D, deformada

if TYPE_CHECKING:
    from .dinamica import ResultadoSismo3D, ResultadosModal3D

_EJES = {"local": 0, "global": 1}
_DIAGRAMA = ("N", "Vy", "Vz", "T", "My", "Mz", "u", "v", "w", "rx")


@dataclass
class _Caso:
    nombre: str
    nodales: dict[int, np.ndarray] = field(default_factory=dict)
    impuestos: dict[int, np.ndarray] = field(default_factory=dict)


def _tres(v: Sequence[float], nombre: str) -> tuple[float, float, float]:
    if len(v) != 3:
        raise ValueError(f"'{nombre}' debe tener 3 componentes")
    return (float(v[0]), float(v[1]), float(v[2]))


def _brazo(v: float | Sequence[float] | None, nombre: str) -> float | tuple[float, float, float]:
    """Un brazo rígido: longitud sobre el eje (número) o vector global."""
    if v is None:
        return 0.0
    if isinstance(v, (int, float, np.integer, np.floating)):
        if v < 0:
            raise ValueError(f"'{nombre}' no puede ser negativo")
        return float(v)
    return _tres(v, nombre)


class Modelo3D:
    """Pórtico espacial lineal elástico."""

    def __init__(self) -> None:
        self._nudos: list[tuple[float, float, float]] = []
        self._barras: list[dict] = []
        self._restricciones: dict[int, list[bool]] = {}
        self._resortes: dict[int, tuple[float, ...]] = {}
        self._casos: list[_Caso] = []
        self._cargas_barra: list[tuple[float, ...]] = []
        self._masas_nodales: dict[int, np.ndarray] = {}
        self._masas_lineales: dict[int, float] = {}
        self._masas_casos: dict[str, float] = {}
        self._gravedad = 9.80665
        self._diafragmas: list[tuple[int, list[int]]] = []

    # --- Geometría -------------------------------------------------------------
    def agregar_nudo(self, x: float, y: float, z: float) -> int:
        self._nudos.append((float(x), float(y), float(z)))
        return len(self._nudos) - 1

    def coordenadas(self, nudo: int) -> tuple[float, float, float]:
        """Coordenadas ``(x, y, z)`` del nudo ``nudo`` (también de un maestro de diafragma)."""
        if not 0 <= nudo < len(self._nudos):
            raise ValueError(f"nudo {nudo} fuera de rango (hay {len(self._nudos)})")
        return self._nudos[nudo]

    def agregar_barra(
        self,
        nudo_i: int,
        nudo_j: int,
        E: float,
        G: float,
        A: float | None = None,
        Iy: float | None = None,
        Iz: float | None = None,
        J: float | None = None,
        *,
        seccion: dict[str, float] | None = None,
        referencia: Sequence[float] | None = None,
        articulada_i: bool = False,
        articulada_j: bool = False,
        liberaciones: Sequence[bool] | None = None,
        brazo_i: float | Sequence[float] | None = None,
        brazo_j: float | Sequence[float] | None = None,
    ) -> int:
        """Agrega una barra.

        Las propiedades ``A, Iy, Iz, J`` se dan sueltas o con ``seccion`` (ver
        :mod:`nervi.secciones`); las sueltas tienen prioridad. ``referencia`` es
        el vector (en globales) que fija el plano ``x-y`` local.
        ``articulada_i/j`` liberan ``My`` y ``Mz`` en ese extremo;
        ``liberaciones`` da las doce fuerzas de extremo locales
        ``(N, Vy, Vz, T, My, Mz)`` del extremo i y luego las del j.

        ``brazo_i`` y ``brazo_j`` son brazos rígidos (zonas rígidas de la
        unión): un número es la longitud del brazo sobre el eje de la barra,
        desde el nudo hacia el otro extremo (por ejemplo, media columna en
        una viga); un vector ``(x, y, z)`` en globales va del nudo a la cara y
        puede ser excéntrico. Las cargas en el tramo, los diagramas, la masa
        lineal y las fuerzas de extremo se refieren a la parte flexible, entre
        las caras.
        """
        props = dict(seccion or {})
        for nombre, v in (("A", A), ("Iy", Iy), ("Iz", Iz), ("J", J)):
            if v is not None:
                props[nombre] = v
            if nombre not in props:
                raise ValueError(f"falta la propiedad {nombre} (o una 'seccion')")
        if liberaciones is None:
            liberaciones = [False] * 12
            if articulada_i:
                liberaciones[4] = liberaciones[5] = True
            if articulada_j:
                liberaciones[10] = liberaciones[11] = True
        if len(liberaciones) != 12:
            raise ValueError("'liberaciones' debe tener 12 valores")
        ref = (0.0, 0.0, 0.0) if referencia is None else _tres(referencia, "referencia")
        if referencia is not None and ref == (0.0, 0.0, 0.0):
            raise ValueError("el vector de referencia no puede ser nulo")
        self._barras.append(
            {
                "nudos": (int(nudo_i), int(nudo_j)),
                "props": tuple(
                    float(x) for x in (E, G, props["A"], props["Iy"], props["Iz"], props["J"])
                ),
                "referencia": ref,
                "liberaciones": tuple(map(bool, liberaciones)),
                "brazos": (_brazo(brazo_i, "brazo_i"), _brazo(brazo_j, "brazo_j")),
            }
        )
        return len(self._barras) - 1

    def agregar_biela(self, nudo_i: int, nudo_j: int, E: float, A: float) -> int:
        """Barra de cercha espacial: solo transmite axil (momentos liberados en
        ambos extremos y torsión liberada en el j). Las inercias no intervienen."""
        lib = [False] * 12
        lib[4] = lib[5] = lib[9] = lib[10] = lib[11] = True
        # Las inercias y G se condensan por completo; valen cualquier positivo.
        return self.agregar_barra(nudo_i, nudo_j, E, E, A, A * A, A * A, A * A, liberaciones=lib)

    # --- Apoyos ----------------------------------------------------------------
    def apoyar(
        self,
        nudo: int,
        ux: bool = True,
        uy: bool = True,
        uz: bool = True,
        rx: bool = True,
        ry: bool = True,
        rz: bool = True,
    ) -> None:
        """Restringe GDL del nudo. Por defecto, empotramiento; un apoyo fijo
        articulado es ``apoyar(n, rx=False, ry=False, rz=False)``."""
        r = self._restricciones.setdefault(int(nudo), [False] * 6)
        for k, v in enumerate((ux, uy, uz, rx, ry, rz)):
            r[k] |= bool(v)

    def diafragma(self, nudos: Sequence[int], maestro: int | None = None) -> int:
        """Declara un diafragma rígido en su plano (horizontal) con los
        ``nudos`` de un piso y devuelve su nudo maestro.

        Los nudos se mueven con el maestro como un cuerpo rígido en planta
        (``ux``, ``uy`` y ``rz``); ``uz``, ``rx`` y ``ry`` quedan libres. Si no
        se da ``maestro``, se crea un nudo en el centroide de los nudos (a su
        altura media) con ``uz``, ``rx`` y ``ry`` restringidos: ahí se leen los
        desplazamientos del piso y se pueden aplicar las fuerzas de piso. La
        masa de los nudos del diafragma se concentra en el maestro.
        """
        nudos = [int(k) for k in nudos]
        if not nudos:
            raise ValueError("el diafragma necesita al menos un nudo")
        for k in nudos:
            if not 0 <= k < len(self._nudos):
                raise ValueError(f"el diafragma referencia el nudo inexistente {k}")
        if maestro is None:
            c = np.mean([self._nudos[k] for k in nudos], axis=0)
            maestro = self.agregar_nudo(*c)
            self.apoyar(maestro, ux=False, uy=False, rz=False)
        maestro = int(maestro)
        self._diafragmas.append((maestro, [k for k in dict.fromkeys(nudos) if k != maestro]))
        return maestro

    @property
    def diafragmas(self) -> list[tuple[int, list[int]]]:
        """Diafragmas declarados: ``(maestro, nudos)`` de cada uno."""
        return [(m, list(n)) for m, n in self._diafragmas]

    def resorte(
        self,
        nudo: int,
        kx: float = 0.0,
        ky: float = 0.0,
        kz: float = 0.0,
        krx: float = 0.0,
        kry: float = 0.0,
        krz: float = 0.0,
    ) -> None:
        self._resortes[int(nudo)] = tuple(float(k) for k in (kx, ky, kz, krx, kry, krz))

    # --- Cargas ----------------------------------------------------------------
    def caso(self, nombre: str) -> int:
        """Crea un caso de carga (o devuelve el existente con ese nombre)."""
        for k, c in enumerate(self._casos):
            if c.nombre == nombre:
                return k
        self._casos.append(_Caso(nombre))
        return len(self._casos) - 1

    def _indice_caso(self, caso: str | int) -> int:
        return self.caso(caso) if isinstance(caso, str) else int(caso)

    def carga_nodal(
        self,
        caso: str | int,
        nudo: int,
        fx: float = 0.0,
        fy: float = 0.0,
        fz: float = 0.0,
        mx: float = 0.0,
        my: float = 0.0,
        mz: float = 0.0,
    ) -> None:
        """Fuerzas y momentos en un nudo, en ejes globales."""
        c = self._casos[self._indice_caso(caso)]
        c.nodales.setdefault(int(nudo), np.zeros(6))
        c.nodales[int(nudo)] += (fx, fy, fz, mx, my, mz)

    def _carga(
        self,
        caso: str | int,
        barra: int,
        tipo: int,
        ejes: str,
        a: float,
        b: float,
        q1: tuple[float, float, float],
        q2: tuple[float, float, float],
    ) -> None:
        if ejes not in _EJES:
            raise ValueError(f"ejes {ejes!r} desconocidos ('local' o 'global')")
        self._cargas_barra.append(
            (self._indice_caso(caso), barra, tipo, _EJES[ejes], a, b, *q1, *q2)
        )

    def carga_uniforme(
        self,
        caso: str | int,
        barra: int,
        qx: float = 0.0,
        qy: float = 0.0,
        qz: float = 0.0,
        ejes: str = "local",
    ) -> None:
        """Carga uniforme en toda la luz. En ejes globales se entiende por unidad
        de longitud de barra (no proyectada); el peso propio es ``qz < 0`` global."""
        self._carga(caso, barra, 0, ejes, 0.0, 0.0, (qx, qy, qz), (0.0, 0.0, 0.0))

    def carga_puntual(
        self,
        caso: str | int,
        barra: int,
        a: float,
        px: float = 0.0,
        py: float = 0.0,
        pz: float = 0.0,
        ejes: str = "local",
    ) -> None:
        """Carga puntual a la distancia ``a`` del nudo i."""
        self._carga(caso, barra, 1, ejes, a, 0.0, (px, py, pz), (0.0, 0.0, 0.0))

    def carga_trapezoidal(
        self,
        caso: str | int,
        barra: int,
        q1: Sequence[float],
        q2: Sequence[float],
        a: float = 0.0,
        b: float | None = None,
        ejes: str = "local",
    ) -> None:
        """Carga que varía linealmente de ``q1 = (qx, qy, qz)`` en ``a`` a ``q2`` en
        ``b`` (distancias desde el nudo i, ``0 <= a < b <= L``; ``b=None`` es
        hasta el nudo j)."""
        fin = float("nan") if b is None else float(b)
        self._carga(caso, barra, 2, ejes, a, fin, _tres(q1, "q1"), _tres(q2, "q2"))

    def desplazamiento_impuesto(
        self,
        caso: str | int,
        nudo: int,
        ux: float = 0.0,
        uy: float = 0.0,
        uz: float = 0.0,
        rx: float = 0.0,
        ry: float = 0.0,
        rz: float = 0.0,
    ) -> None:
        """Asentamiento de apoyo. Solo actúa en los GDL restringidos del nudo."""
        c = self._casos[self._indice_caso(caso)]
        c.impuestos[int(nudo)] = np.array([ux, uy, uz, rx, ry, rz], dtype=np.float64)

    # --- Masas (Fase 2b) -------------------------------------------------------
    def masa_nodal(
        self,
        nudo: int,
        m: float = 0.0,
        *,
        mx: float | None = None,
        my: float | None = None,
        mz: float | None = None,
        Jx: float = 0.0,
        Jy: float = 0.0,
        Jz: float = 0.0,
    ) -> None:
        """Suma una masa en el nudo: ``m`` en las tres traslaciones (o ``mx, my,
        mz`` por separado) e inercias de rotación ``Jx, Jy, Jz`` (ejes globales
        por el nudo). Se acumula con las anteriores."""
        v = np.array(
            [
                m if mx is None else mx,
                m if my is None else my,
                m if mz is None else mz,
                Jx,
                Jy,
                Jz,
            ],
            dtype=np.float64,
        )
        self._masas_nodales.setdefault(int(nudo), np.zeros(6))
        self._masas_nodales[int(nudo)] += v

    def masa_lineal(self, barra: int, m: float) -> None:
        """Masa por unidad de longitud de la barra (densidad por área, ``rho * A``); se
        acumula. Se reparte según ``masa`` de :meth:`modal`."""
        self._masas_lineales[int(barra)] = self._masas_lineales.get(int(barra), 0.0) + float(m)

    def masa_desde_casos(self, factores: dict[str, float], gravedad: float = 9.80665) -> None:
        """Convierte en masa las cargas verticales de los casos, p. ej.
        ``{"D": 1.0, "L": 0.25}``: ``m = -Fz · factor / g`` en los nudos (las
        cargas en barras se reparten a sus nudos por estática). ``gravedad`` en
        las unidades del modelo (9.80665 para m/s², 980.665 para cm/s²).
        Reemplaza lo dado antes con este método."""
        self._masas_casos = {str(k): float(v) for k, v in factores.items()}
        self._gravedad = float(gravedad)

    # --- Análisis --------------------------------------------------------------
    def arreglos(self) -> dict[str, np.ndarray]:
        """Arreglos del contrato de datos 3D (ver ``docs/contrato-datos.md``)."""
        n, m, nc = len(self._nudos), len(self._barras), len(self._casos)
        coords = np.array(self._nudos, dtype=np.float64).reshape(n, 3)
        conect = np.array([b["nudos"] for b in self._barras], dtype=np.int64).reshape(m, 2)
        props = np.array([b["props"] for b in self._barras], dtype=np.float64).reshape(m, 6)
        refs = np.array([b["referencia"] for b in self._barras], dtype=np.float64).reshape(m, 3)
        lib = np.array([b["liberaciones"] for b in self._barras], dtype=np.uint8).reshape(m, 12)
        restr = np.zeros((n, 6), dtype=np.uint8)
        for k, r in self._restricciones.items():
            restr[k] = r
        resortes = np.zeros((n, 6), dtype=np.float64)
        for k, resorte in self._resortes.items():
            resortes[k] = resorte
        nodales = np.zeros((nc, n, 6), dtype=np.float64)
        impuestos = np.zeros((nc, n, 6), dtype=np.float64)
        for c, caso in enumerate(self._casos):
            for k, f in caso.nodales.items():
                nodales[c, k] = f
            for k, u in caso.impuestos.items():
                impuestos[c, k] = u
        brazos = np.zeros((m, 6), dtype=np.float64)
        for k, b in enumerate(self._barras):
            i, j = b["nudos"]
            if not (0 <= i < n and 0 <= j < n):
                continue
            eje = coords[j] - coords[i]
            largo = float(np.linalg.norm(eje))
            for e, (bz, signo) in enumerate(zip(b["brazos"], (1.0, -1.0), strict=True)):
                if isinstance(bz, float):
                    if bz != 0.0 and largo > 0.0:
                        brazos[k, 3 * e : 3 * e + 3] = signo * bz * eje / largo
                else:
                    brazos[k, 3 * e : 3 * e + 3] = bz
        cargas_barra = np.array(self._cargas_barra, dtype=np.float64).reshape(-1, 12)
        for fila in cargas_barra:
            if fila[2] == 2 and np.isnan(fila[5]):
                k = int(fila[1])
                if 0 <= k < m:
                    i, j = conect[k]
                    if 0 <= i < n and 0 <= j < n:
                        pi, pj = coords[i] + brazos[k, :3], coords[j] + brazos[k, 3:]
                        fila[5] = float(np.linalg.norm(pj - pi))
        diafragmas = np.full(n, -1, dtype=np.int64)
        for d, (_, nudos) in enumerate(self._diafragmas):
            for k in nudos:
                if diafragmas[k] != -1:
                    raise ValueError(
                        f"el nudo {k} está en los diafragmas {diafragmas[k]} y {d}; "
                        "cada nudo puede estar en uno solo"
                    )
                diafragmas[k] = d
        maestros = np.array([mm for mm, _ in self._diafragmas], dtype=np.int64)
        return {
            "coords": coords,
            "conectividad": conect,
            "props": props,
            "referencias": refs,
            "liberaciones": lib,
            "restricciones": restr,
            "resortes": resortes,
            "cargas_nodales": nodales,
            "cargas_barra": cargas_barra,
            "despl_impuestos": impuestos,
            "brazos": brazos,
            "diafragmas": diafragmas,
            "maestros": maestros,
        }

    def resolver(
        self,
        n_estaciones: int = 11,
        combinaciones: dict[str, dict[str, float]] | None = None,
        envolvente: bool = False,
        segundo_orden: bool = False,
        grupos: Mapping[str, Sequence[str]] | None = None,
        sismo: Mapping[str, ResultadoSismo3D] | None = None,
        expandir_sismo: bool = True,
    ) -> Resultados3D:
        """Resuelve todos los casos de carga. Lanza ``ValueError`` si el modelo es
        inválido y ``MecanismoError`` si la estructura es inestable.

        ``combinaciones`` (opcional) es ``{nombre: {caso: factor}}``, por ejemplo
        ``{"1.2D+1.6L": {"D": 1.2, "L": 1.6}}``. Se resuelven en Rust junto con los
        casos y sus resultados se piden con ``res[nombre]`` como los de un caso.
        Son exactos por superposición: los diagramas se evalúan en cada sección,
        sin interpolar, e incluyen los puntos de carga de los casos que
        intervienen y los de cortante nulo de la combinación.

        Con ``envolvente=True`` calcula además, en la misma llamada, la
        envolvente de esfuerzos de cada barra sobre las ``combinaciones``
        (:meth:`Resultados3D.envolvente`): en la unión de las estaciones de todas
        ellas, cada combinación evaluada exacta. ``grupos`` (``{nombre:
        combinaciones}``) agrega la envolvente de cada grupo por separado, por ejemplo
        la de resistencia y la de servicio (:meth:`Resultados3D.envolvente_grupo`); la
        de un grupo con todas las combinaciones es la misma y no se calcula dos veces.
        Los grupos valen también en segundo orden.

        Con ``segundo_orden=True`` cada combinación se resuelve con un análisis
        P-Δ (matriz geométrica con los axiles de esa combinación, iterado hasta
        que no cambian; ``docs/convenciones.md`` §Segundo orden) en vez de por
        superposición. Los casos sueltos siguen siendo lineales. Las combinaciones
        también se resuelven por superposición en la misma llamada, con su
        envolvente y sus grupos, y quedan en :attr:`Resultados3D.primer_orden` para
        comparar: son exactamente las del análisis lineal. Lanza
        :class:`nervi.InestabilidadError` si las cargas de una combinación superan
        la crítica de pandeo.

        ``sismo`` (``{nombre: sismo}``, uno solo, de :meth:`nervi.dinamica.
        ResultadosModal3D.sismo` con este mismo modelo) deja usar el sismo de
        diseño como un caso más en ``combinaciones``, por ejemplo ``{"1.2D+L+E":
        {"D": 1.2, "L": 1.0, "E": 1.0}}``. Como el sismo es un valor absoluto, cada
        combinación que lo usa se resuelve dos veces, ``"1.2D+L+E (+E)"`` y
        ``"1.2D+L+E (-E)"``: en la primera cada magnitud suma ``|fE|·|E|`` y en la
        segunda lo resta. Las dos entran en la envolvente y en los grupos (que
        siguen nombrando la combinación original). No va con segundo orden. Con
        ``expandir_sismo=False`` cada combinación se resuelve tal cual, como el estado
        con ``fE·|E|`` (con su signo): sirve cuando quien llama ya armó los dos estados.
        """
        if not self._casos:
            raise ValueError("el modelo no tiene casos de carga")
        nombres = [c.nombre for c in self._casos]
        combinaciones = combinaciones or {}
        sismo_datos: dict | None = None
        factores_sismo: np.ndarray | None = None
        clave_sismo: str | None = None
        if sismo:
            combinaciones, grupos, sismo_datos, factores_sismo = self._con_sismo(
                combinaciones, grupos, sismo, segundo_orden, expandir_sismo
            )
            clave_sismo = next(iter(sismo))
        matriz = self._matriz_combinaciones(combinaciones, clave_sismo)
        if envolvente and not combinaciones:
            raise ValueError("la envolvente necesita al menos una combinación")
        if segundo_orden and not combinaciones:
            raise ValueError("el análisis de segundo orden necesita al menos una combinación")
        lugar = {nombre: k for k, nombre in enumerate(combinaciones)}
        propios: dict[str, list[int]] = {}
        for grupo, miembros in (grupos or {}).items():
            if not envolvente:
                raise ValueError("'grupos' va con 'envolvente=True'")
            if not miembros or any(n not in lugar for n in miembros):
                raise ValueError(f"el grupo {grupo!r} no lleva combinaciones del modelo")
            propios[grupo] = sorted({lugar[n] for n in miembros})
        # Un grupo con todas es la envolvente que ya se calcula.
        parciales = {g: k for g, k in propios.items() if len(k) < len(lugar)}
        arreglos = self.arreglos()
        extra = {"combinaciones": matriz, "envolvente": bool(envolvente)} if combinaciones else {}
        if sismo_datos is not None:
            extra["sismo"] = sismo_datos
            extra["factores_sismo"] = factores_sismo
        if parciales:
            extra["grupos"] = list(parciales.values())
        # El primer orden se resuelve siempre igual: con segundo orden queda en
        # ``Resultados3D.primer_orden``, para comparar, sin otro análisis lineal.
        crudo = _core.resolver_portico_3d(
            _core.VERSION_CONTRATO_3D, **arreglos, n_estaciones=n_estaciones, **extra
        )
        _poner_grupos(crudo, propios, parciales)
        pisos = _pisos(arreglos)
        con_sismo = None if not sismo or clave_sismo is None else (clave_sismo, sismo[clave_sismo])
        lineal = Resultados3D(
            nombres,
            crudo,
            pisos,
            combinaciones,
            None,
            n_estaciones,
            modelo=arreglos,
            sismo=con_sismo,
        )
        if not segundo_orden:
            return lineal
        pdelta = _core.pdelta_3d(
            _core.VERSION_CONTRATO_SEGUNDO_ORDEN,
            arreglos,
            matriz,
            n_estaciones=n_estaciones,
            envolvente=bool(envolvente),
            grupos=list(parciales.values()) or None,
        )
        nc = len(nombres)
        segundo = dict(crudo)
        for k in ("desplazamientos", "reacciones", "fuerzas_extremo"):
            segundo[k] = np.concatenate([crudo[k][:nc], pdelta[k]])
        segundo["diagramas"] = [*crudo["diagramas"][:nc], *pdelta["diagramas"]]
        segundo["envolvente"] = pdelta.get("envolvente")
        segundo.pop("grupos", None)
        segundo.pop("envolventes_grupo", None)
        if "envolventes_grupo" in pdelta:
            segundo["envolventes_grupo"] = pdelta["envolventes_grupo"]
        _poner_grupos(segundo, propios, parciales)
        iteraciones = dict(zip(combinaciones, pdelta["iteraciones"], strict=True))
        axiles = dict(zip(combinaciones, pdelta["axiles_geometricos"], strict=True))
        return Resultados3D(
            nombres,
            segundo,
            pisos,
            combinaciones,
            iteraciones,
            n_estaciones,
            primer_orden=lineal,
            modelo=arreglos,
            axiles=axiles,
        )

    def _con_sismo(
        self,
        combinaciones: dict[str, dict[str, float]],
        grupos: Mapping[str, Sequence[str]] | None,
        sismo: Mapping[str, ResultadoSismo3D],
        segundo_orden: bool,
        expandir: bool = True,
    ) -> tuple[dict[str, dict[str, float]], dict[str, list[str]] | None, dict, np.ndarray]:
        """Expande cada combinación con sismo en sus estados ``(+E)`` y ``(-E)`` y
        devuelve las combinaciones sin el sismo, los grupos con los nombres nuevos,
        el sismo para el motor y su factor con signo en cada combinación."""
        if len(sismo) != 1:
            raise ValueError("'sismo' lleva un solo sismo de diseño: {nombre: sismo}")
        if segundo_orden:
            raise ValueError("el sismo espectral todavía no va con segundo orden")
        ((clave, s),) = sismo.items()
        nombres = [c.nombre for c in self._casos]
        if clave in nombres:
            raise ValueError(f"el sismo {clave!r} tiene el nombre de un caso")
        if not s.es_del_modelo(self.arreglos()):
            raise ValueError(f"el sismo {clave!r} no se calculó con este modelo")
        expandidas: dict[str, dict[str, float]] = {}
        factores: list[float] = []
        nuevos: dict[str, list[str]] = {}
        for nombre, f in combinaciones.items():
            fe = float(f.get(clave, 0.0))
            resto = {c: v for c, v in f.items() if c != clave}
            if fe == 0.0 or not expandir:
                expandidas[nombre] = dict(f)
                factores.append(fe)
                nuevos[nombre] = [nombre]
                continue
            nuevos[nombre] = []
            for signo, rotulo in ((1.0, "+"), (-1.0, "-")):
                n = f"{nombre} ({rotulo}{clave})"
                if n in combinaciones:
                    raise ValueError(f"la combinación {n!r} ya existe")
                expandidas[n] = {**resto, clave: signo * abs(fe)}
                factores.append(signo * abs(fe))
                nuevos[nombre].append(n)
        grupos_nuevos = (
            None
            if grupos is None
            else {
                g: [n for m in miembros for n in nuevos.get(m, [m])]
                for g, miembros in grupos.items()
            }
        )
        return expandidas, grupos_nuevos, s.datos_motor(), np.array(factores, dtype=np.float64)

    def _matriz_combinaciones(
        self, combinaciones: dict[str, dict[str, float]], sismo: str | None = None
    ) -> np.ndarray:
        """Factores ``(n_combinaciones, n_casos)``, con los nombres validados. El
        factor del ``sismo`` (si lo hay) no va en la matriz."""
        nombres = [c.nombre for c in self._casos]
        matriz = np.zeros((len(combinaciones), len(nombres)), dtype=np.float64)
        for k, (nombre, factores) in enumerate(combinaciones.items()):
            if nombre in nombres:
                raise ValueError(f"la combinación {nombre!r} tiene el nombre de un caso")
            if not factores:
                raise ValueError(f"la combinación {nombre!r} no tiene casos")
            for caso, f in factores.items():
                if caso == sismo:
                    continue
                if caso not in nombres:
                    raise ValueError(f"la combinación {nombre!r} usa el caso inexistente {caso!r}")
                matriz[k, nombres.index(caso)] += float(f)
        return matriz

    def pandeo(
        self, factores: dict[str, float], n_modos: int = 1, matriz: str = "consistente"
    ) -> ResultadosPandeo3D:
        """Carga crítica elástica de la combinación ``factores`` (``{caso: factor}``):
        los ``n_modos`` menores factores ``λ`` por los que hay que multiplicarla para
        que la estructura pandee, ``([K] + λ[Kg]) {Δ} = 0`` con los axiles del
        análisis lineal, y sus formas de pandeo.

        ``matriz`` es ``"consistente"`` (con la curvatura de cada barra; converge a
        la carga de Euler al dividir las barras) o ``"p-delta"`` (la del análisis
        de :meth:`resolver` con ``segundo_orden=True``: solo el giro de la cuerda).
        Si nada pandea (todo en tracción) no hay factores.
        """
        opciones = {"p-delta": 0, "consistente": 1}
        if matriz not in opciones:
            raise ValueError(f"matriz geométrica {matriz!r} desconocida; válidas {tuple(opciones)}")
        fila = self._matriz_combinaciones({"referencia de pandeo": factores})[0]
        crudo = _core.pandeo_3d(
            _core.VERSION_CONTRATO_SEGUNDO_ORDEN,
            self.arreglos(),
            fila,
            int(n_modos),
            opciones[matriz],
        )
        return ResultadosPandeo3D(crudo["factores"], crudo["modos"], crudo["axiles"])

    def estabilidad(
        self,
        combinaciones: dict[str, dict[str, float]],
        laterales: dict[str, str] | None = None,
        factores_inercia: np.ndarray | None = None,
    ) -> EstabilidadPisos:
        """Índice de estabilidad de cada piso con diafragma, en cada combinación y en
        las dos direcciones: ``Q = ΣPu·Δo / (Vus·lc)``, con ``ΣPu`` la carga vertical
        que baja por el piso en la combinación y ``Δo/Vus`` la flexibilidad lateral
        del piso (deriva entre maestros sobre cortante, análisis lineal).

        ``laterales`` es ``{"x": caso, "y": caso}``, los casos de carga lateral de
        los que sale ``Δo/Vus``. En la dirección que falte se usa una fuerza igual en
        el maestro de cada piso (``Δo/Vus`` no depende del valor de las cargas,
        solo de su reparto en la altura). Las inercias son las del modelo,
        multiplicadas en cada barra por ``factores_inercia`` si se da (la reducción
        por fisuración que pida la norma). Un diafragma en la base no es un piso.
        """
        arreglos = self.arreglos()
        if factores_inercia is not None:
            f = np.asarray(factores_inercia, dtype=np.float64)
            if f.shape != (len(self._barras),) or not np.all(np.isfinite(f) & (f > 0.0)):
                raise ValueError("'factores_inercia' es un número positivo por barra")
            arreglos["props"][:, 3:5] *= f[:, None]
        pisos = _pisos(arreglos)
        sobre_base = pisos["h"] > 1e-9 * max(1.0, float(np.abs(pisos["z"]).max(initial=0.0)))
        pisos = {k: v[sobre_base] for k, v in pisos.items()}
        n = pisos["maestro"].size
        if n == 0:
            raise ValueError("el modelo no tiene diafragmas: no hay pisos para la estabilidad")
        laterales = dict(laterales or {})
        nombres = [c.nombre for c in self._casos]
        for eje, caso in laterales.items():
            if eje not in ("x", "y"):
                raise ValueError(f"dirección {eje!r} desconocida; válidas 'x' e 'y'")
            if caso not in nombres:
                raise ValueError(f"el caso lateral {caso!r} no existe")
        if not combinaciones:
            raise ValueError("la estabilidad necesita al menos una combinación")
        nc = len(nombres)
        # Dos casos de referencia: una fuerza unitaria por piso en X y en Y.
        extra = np.zeros((2, *arreglos["cargas_nodales"].shape[1:]))
        extra[0, pisos["maestro"], 0] = 1.0
        extra[1, pisos["maestro"], 1] = 1.0
        ampliado = dict(arreglos)
        ampliado["cargas_nodales"] = np.concatenate([arreglos["cargas_nodales"], extra])
        impuestos = arreglos["despl_impuestos"]
        ampliado["despl_impuestos"] = np.concatenate(
            [impuestos, np.zeros((2, *impuestos.shape[1:]))]
        )
        factores = np.zeros((len(combinaciones) + 2, nc + 2))
        factores[:-2, :nc] = self._matriz_combinaciones(combinaciones)
        columnas = [
            nombres.index(laterales[e]) if e in laterales else nc + d for d, e in enumerate("xy")
        ]
        factores[-2, columnas[0]] = 1.0
        factores[-1, columnas[1]] = 1.0
        crudo = _core.estabilidad_pisos_3d(
            _core.VERSION_CONTRATO_SEGUNDO_ORDEN,
            ampliado,
            factores,
            pisos["maestro"],
            pisos["z"],
            pisos["h"],
        )
        return EstabilidadPisos(
            list(combinaciones), pisos["maestro"], pisos["z"], pisos["h"],
            crudo["carga_vertical"], crudo["flexibilidad"], crudo["indice"],
        )  # fmt: skip

    def envolvente_amplificada(
        self,
        combinaciones: dict[str, dict[str, float]],
        laterales: Sequence[str],
        barras: Sequence[int],
        amplificacion: np.ndarray,
        n_estaciones: int = 11,
        sismo: tuple[str, ResultadoSismo3D] | None = None,
    ) -> dict[str, np.ndarray]:
        """Envolvente de las ``barras`` como :meth:`Resultados3D.envolvente_barras`,
        pero con los casos ``laterales`` multiplicados, en cada combinación y barra,
        por ``amplificacion (n_combinaciones, n_barras)``: ``Mns + δs·Ms`` de un piso
        desplazable, con todos los esfuerzos en equilibrio. Es exacta, por
        superposición lineal, y con amplificación 1 da lo mismo que la del análisis.
        Con ``sismo`` (``(nombre, sismo)``, el de :attr:`Resultados3D.sismo`) las
        combinaciones lo llevan con su factor con signo, como estados ya armados
        (``expandir_sismo=False`` de :meth:`resolver`), y su factor también se
        multiplica: el sismo es una carga lateral.
        """
        if not combinaciones:
            raise ValueError("la envolvente necesita al menos una combinación")
        nombres = [c.nombre for c in self._casos]
        for caso in laterales:
            if caso not in nombres:
                raise ValueError(f"el caso lateral {caso!r} no existe")
        ids = np.asarray(barras, dtype=np.int64)
        extra: dict[str, object] = {}
        clave = None
        if sismo is not None:
            clave, s = sismo
            if clave in nombres:
                raise ValueError(f"el sismo {clave!r} tiene el nombre de un caso")
            if not s.es_del_modelo(self.arreglos()):
                raise ValueError(f"el sismo {clave!r} no se calculó con este modelo")
            extra["sismo"] = s.datos_motor()
            extra["factores_sismo"] = np.array(
                [float(f.get(clave, 0.0)) for f in combinaciones.values()], dtype=np.float64
            )
        crudo = _core.envolvente_amplificada_3d(
            _core.VERSION_CONTRATO_SEGUNDO_ORDEN,
            self.arreglos(),
            self._matriz_combinaciones(combinaciones, clave),
            np.array([n in laterales for n in nombres], dtype=bool),
            ids,
            np.ascontiguousarray(amplificacion, dtype=np.float64),
            n_estaciones,
            **extra,
        )
        combs = np.array(list(combinaciones), dtype=object)
        return {
            k: ids[v] if k == "barra" else combs[v] if k.endswith("_comb") else v
            for k, v in crudo.items()
        }

    def modal(
        self,
        n_modos: int = 12,
        masa: str = "concentrada",
        metodo: str = "automatico",
    ) -> ResultadosModal3D:
        """Análisis modal: los ``n_modos`` modos de menor frecuencia.

        ``masa`` es ``"concentrada"`` (``m L/2`` en cada extremo, sin inercia
        rotacional) o ``"consistente"``; vale para las masas lineales (las
        nodales y las de los casos son siempre concentradas). ``metodo`` es
        ``"automatico"`` (denso exacto hasta 1500 GDL con masa, Lanczos por
        encima), ``"denso"`` o ``"lanczos"``. Devuelve
        :class:`nervi.dinamica.ResultadosModal3D`.
        """
        from .dinamica import ResultadosModal3D

        tipos = {"concentrada": 0, "consistente": 1}
        metodos = {"automatico": 0, "denso": 1, "lanczos": 2}
        if masa not in tipos:
            raise ValueError(f"masa {masa!r} desconocida ('concentrada' o 'consistente')")
        if metodo not in metodos:
            raise ValueError(f"método {metodo!r} desconocido ('automatico', 'denso' o 'lanczos')")
        if int(n_modos) < 1:
            raise ValueError("hay que pedir al menos un modo")
        n, m = len(self._nudos), len(self._barras)
        nodales = np.zeros((n, 6), dtype=np.float64)
        for k, v in self._masas_nodales.items():
            if not 0 <= k < n:
                raise ValueError(f"masa en el nudo inexistente {k}")
            nodales[k] = v
        lineales = np.zeros(m, dtype=np.float64)
        for k, masa_barra in self._masas_lineales.items():
            if not 0 <= k < m:
                raise ValueError(f"masa en la barra inexistente {k}")
            lineales[k] = masa_barra
        nombres = [c.nombre for c in self._casos]
        casos = np.zeros(len(nombres), dtype=np.float64)
        for nombre, f in self._masas_casos.items():
            if nombre not in nombres:
                raise ValueError(f"masa desde el caso inexistente {nombre!r}")
            casos[nombres.index(nombre)] = f
        arreglos = self.arreglos()
        crudo = _core.resolver_modal_3d(
            _core.VERSION_CONTRATO_DINAMICA,
            arreglos,
            nodales,
            lineales,
            casos,
            self._gravedad,
            tipos[masa],
            int(n_modos),
            metodos[metodo],
        )
        return ResultadosModal3D(arreglos, crudo)


@dataclass(frozen=True)
class ResultadosPandeo3D:
    """Carga crítica elástica (:meth:`Modelo3D.pandeo`)."""

    #: ``(k,)`` factores de carga crítica ``λ``, de menor a mayor.
    factores: np.ndarray
    #: ``(k, n_nudos, 6)`` formas de pandeo, con la mayor traslación igual a 1.
    modos: np.ndarray
    #: ``(n_barras,)`` axiles de la combinación de referencia, positivos en tracción.
    axiles: np.ndarray


@dataclass(frozen=True)
class EstabilidadPisos:
    """Índice de estabilidad de cada piso (:meth:`Modelo3D.estabilidad`), de abajo
    hacia arriba, en las direcciones globales X e Y."""

    combinaciones: list[str]
    #: ``(n_pisos,)`` maestro del diafragma de arriba, su cota y la altura ``lc``.
    maestro: np.ndarray
    z: np.ndarray
    h: np.ndarray
    #: ``(n_comb, n_pisos)`` carga vertical ``ΣPu`` que baja por el piso.
    carga_vertical: np.ndarray
    #: ``(n_pisos, 2)`` flexibilidad lateral ``Δo/Vus`` en X y en Y.
    flexibilidad: np.ndarray
    #: ``(n_comb, n_pisos, 2)`` índice ``Q`` en X y en Y.
    indice: np.ndarray


class ResultadoCaso3D:
    """Resultados de un caso de carga (o de una combinación) del pórtico espacial."""

    def __init__(
        self,
        nombre: str,
        desplazamientos: np.ndarray,
        reacciones: np.ndarray,
        fuerzas_extremo: np.ndarray,
        diagramas: dict[str, np.ndarray],
    ) -> None:
        self.nombre = nombre
        #: (n_nudos, 6) ``[ux, uy, uz, rx, ry, rz]`` en ejes globales.
        self.desplazamientos = desplazamientos
        #: (n_nudos, 6) ``[Rx, Ry, Rz, Mx, My, Mz]`` en ejes globales.
        self.reacciones = reacciones
        #: (n_barras, 12) fuerzas de extremo en ejes locales, sobre la barra:
        #: ``[Fx, Fy, Fz, Mx, My, Mz]`` en i y luego en j.
        self.fuerzas_extremo = fuerzas_extremo
        self._diagramas = diagramas

    @property
    def diagramas(self) -> dict[str, np.ndarray]:
        """Las estaciones de todas las barras juntas: ``barra``, ``x`` y los mismos
        arreglos que :meth:`diagrama`, ordenados por barra. Para recorrerlas en
        bloque con ``numpy`` sin filtrar barra por barra."""
        return self._diagramas

    def diagrama(self, barra: int) -> dict[str, np.ndarray]:
        """Arreglos ``x, N, Vy, Vz, T, My, Mz, u, v, w, rx`` de la barra
        (desplazamientos en ejes locales)."""
        sel = self._diagramas["barra"] == barra
        return {k: v[sel] for k, v in self._diagramas.items() if k != "barra"}

    def __repr__(self) -> str:
        return f"ResultadoCaso3D({self.nombre!r})"


def _poner_grupos(crudo: dict, propios: dict[str, list[int]], parciales: dict) -> None:
    """Pone en ``crudo["grupos"]`` la envolvente de cada grupo: la propia o, si el
    grupo lleva todas las combinaciones, la de todas."""
    if propios:
        de_grupo = dict(zip(parciales, crudo.get("envolventes_grupo", ()), strict=True))
        crudo["grupos"] = {g: de_grupo.get(g, crudo["envolvente"]) for g in propios}


class Resultados3D:
    """Resultados de todos los casos de carga del pórtico espacial."""

    def __init__(
        self,
        nombres: list[str],
        crudo: dict,
        pisos: dict | None = None,
        combinaciones: dict[str, dict[str, float]] | None = None,
        iteraciones_pdelta: dict[str, int] | None = None,
        n_estaciones: int = 11,
        primer_orden: Resultados3D | None = None,
        modelo: dict[str, np.ndarray] | None = None,
        axiles: dict[str, np.ndarray] | None = None,
        sismo: tuple[str, ResultadoSismo3D] | None = None,
    ) -> None:
        self._pisos = pisos
        #: El sismo de diseño con que se resolvieron las combinaciones (``(nombre,
        #: sismo)``; ver :meth:`Modelo3D.resolver`), o ``None``. Sus factores, con su
        #: signo, están en :meth:`factores` con la clave ``nombre``.
        self.sismo: tuple[str, ResultadoSismo3D] | None = sismo
        #: Arreglos del modelo resuelto (:meth:`Modelo3D.arreglos`), para pedirle al
        #: motor la deformada (:meth:`deformada`) sin resolver de nuevo.
        self._modelo = modelo
        self._nombres_casos = list(nombres)
        #: Con P-Δ, los axiles de la matriz geométrica de cada combinación.
        self._axiles: dict[str, np.ndarray] = dict(axiles or {})
        #: Con segundo orden, los resultados lineales de las mismas combinaciones
        #: (con su envolvente y sus grupos), para comparar; ``None`` en un análisis
        #: lineal.
        self.primer_orden: Resultados3D | None = primer_orden
        #: Estaciones equidistantes por barra con que se resolvió.
        self.n_estaciones = n_estaciones
        #: Pasos del análisis P-Δ de cada combinación (contando el lineal), o
        #: ``None`` si las combinaciones se resolvieron por superposición.
        self.iteraciones_pdelta: dict[str, int] | None = iteraciones_pdelta
        self._factores = {k: dict(v) for k, v in (combinaciones or {}).items()}
        self.gdl_sin_rigidez: list[tuple[int, str]] = list(crudo["gdl_sin_rigidez"])
        #: Número de condición estimado de la matriz de rigidez escalada por su
        #: diagonal (norma 1; no depende de las unidades). Cuenta cuántas cifras
        #: pueden perder los esfuerzos de las barras más rígidas, alrededor de
        #: ``log10(condicion)``. Con ``1e12`` o más el motor lanza
        #: :class:`nervi.CondicionamientoError` en vez de devolver resultados.
        self.condicion: float = float(crudo.get("condicion", float("nan")))
        #: (n_barras, 3, 3): filas ``x, y, z`` locales de cada barra en globales.
        self.ejes: np.ndarray = crudo["ejes"]
        self._casos = {
            nombre: ResultadoCaso3D(
                nombre,
                crudo["desplazamientos"][c],
                crudo["reacciones"][c],
                crudo["fuerzas_extremo"][c],
                crudo["diagramas"][c],
            )
            for c, nombre in enumerate(nombres)
        }
        n = len(nombres)
        self._combinaciones = {
            nombre: ResultadoCaso3D(
                nombre,
                crudo["desplazamientos"][n + k],
                crudo["reacciones"][n + k],
                crudo["fuerzas_extremo"][n + k],
                crudo["diagramas"][n + k],
            )
            for k, nombre in enumerate(self._factores)
        }
        self._envolvente: dict[str, np.ndarray] | None = crudo.get("envolvente")
        self._grupos: dict[str, dict[str, np.ndarray]] = crudo.get("grupos", {})

    @property
    def casos(self) -> list[str]:
        return list(self._casos)

    @property
    def combinaciones(self) -> list[str]:
        """Nombres de las combinaciones resueltas junto con el modelo."""
        return list(self._combinaciones)

    @property
    def segundo_orden(self) -> bool:
        """Si las combinaciones se resolvieron con análisis P-Δ."""
        return self.iteraciones_pdelta is not None

    @property
    def tiene_envolvente(self) -> bool:
        """Si se resolvió con ``envolvente=True``."""
        return self._envolvente is not None

    def envolvente(self, barra: int | None = None) -> dict[str, np.ndarray]:
        """Envolvente de esfuerzos sobre las combinaciones resueltas.

        Devuelve ``barra`` (sin ``barra``), ``x``, ``lado_derecho`` (en una carga
        puntual hay una estación a cada lado del salto) y, por cada esfuerzo
        ``E`` de ``N, Vy, Vz, T, My, Mz``, ``E_max`` y ``E_min`` con la
        combinación que los da, ``E_max_comb`` y ``E_min_comb``. Las estaciones
        son la unión de las de cada combinación, así que el máximo y el mínimo
        de cada una están entre ellas, y cada valor es exacto (calculado en Rust
        por superposición, sin interpolar). A igual valor manda la primera
        combinación. Se pide con ``Modelo3D.resolver(..., envolvente=True)``.
        """
        env = self._envolvente_calculada()
        if barra is None:
            return self._envolvente_en(env, slice(None), con_barra=True)
        return self._envolvente_en(env, self._rango_envolvente(env, barra), con_barra=False)

    def envolvente_barras(self, barras: Sequence[int]) -> dict[str, np.ndarray]:
        """:meth:`envolvente` de varias barras juntas, en el orden dado y con la
        columna ``barra``. Recorta por rangos (las estaciones vienen agrupadas
        por barra), sin recorrer toda la envolvente por cada pedido."""
        env = self._envolvente_calculada()
        if len(barras) == 0:
            return self._envolvente_en(env, slice(0, 0), con_barra=True)
        indices = np.concatenate(
            [np.arange(r.start, r.stop) for r in (self._rango_envolvente(env, b) for b in barras)]
        )
        return self._envolvente_en(env, indices, con_barra=True)

    @property
    def grupos(self) -> list[str]:
        """Grupos de combinaciones con envolvente propia."""
        return list(self._grupos)

    def envolvente_grupo(self, grupo: str) -> dict[str, np.ndarray]:
        """La envolvente de todas las barras sobre las combinaciones de ``grupo``, con
        las columnas de :meth:`envolvente`; ``E_max_comb`` y ``E_min_comb`` son la
        posición en :attr:`combinaciones`."""
        return dict(self._grupos[grupo])

    def _envolvente_calculada(self) -> dict[str, np.ndarray]:
        if self._envolvente is None:
            raise ValueError(
                "no se calculó la envolvente: resolvé con Modelo3D.resolver(..., envolvente=True)"
            )
        return self._envolvente

    @staticmethod
    def _rango_envolvente(env: dict[str, np.ndarray], barra: int) -> slice:
        b = env["barra"]
        return slice(
            int(np.searchsorted(b, barra, "left")), int(np.searchsorted(b, barra, "right"))
        )

    def _envolvente_en(
        self, env: dict[str, np.ndarray], sel: slice | np.ndarray, con_barra: bool
    ) -> dict[str, np.ndarray]:
        nombres = np.array(self.combinaciones, dtype=object)
        salida: dict[str, np.ndarray] = {}
        for k, v in env.items():
            if k == "barra" and not con_barra:
                continue
            v = v[sel]
            salida[k] = nombres[v] if k.endswith("_comb") else v
        return salida

    def factores(self, combinacion: str) -> dict[str, float]:
        """Factores ``{caso: factor}`` de una combinación resuelta."""
        return dict(self._factores[combinacion])

    def __getitem__(self, nombre: str) -> ResultadoCaso3D:
        if nombre in self._casos:
            return self._casos[nombre]
        return self._combinaciones[nombre]

    def derivas(self, nombre: str | ResultadoCaso3D) -> dict[str, np.ndarray]:
        """Desplazamientos y derivas de piso de un caso (o de una combinación
        dada como resultado) en los maestros de los diafragmas, de abajo
        hacia arriba. Ver :func:`derivas_de_piso`."""
        caso = nombre if isinstance(nombre, ResultadoCaso3D) else self[nombre]
        return derivas_de_piso(self._pisos, caso.desplazamientos[None])

    def deformada(
        self,
        nombre: str,
        factores: dict[str, float] | None = None,
        n_tramos: int = 12,
    ) -> Deformada3D:
        """Deformada de un caso o de una combinación resuelta, muestreada en
        ``n_tramos`` tramos por barra con la elástica exacta de cada elemento, sus
        variables (``|U|, Ux, Uy, Uz, θz`` y deriva), sus extremos y la deriva de
        cada columna, todo en Rust (:mod:`nervi.deformada`). Con ``factores`` arma
        una combinación lineal que no se resolvió con el modelo (por superposición,
        como :meth:`combinar`); en segundo orden eso no vale y lanza ``ValueError``.
        Las combinaciones P-Δ resueltas usan los axiles de su matriz geométrica."""
        if self._modelo is None:
            raise ValueError("estos resultados no guardan su modelo: resolvé de nuevo")
        orden = self._nombres_casos
        axiles = None
        if factores is not None and nombre not in self._combinaciones:
            if self.segundo_orden:
                raise ValueError("en segundo orden una combinación no se arma por superposición")
            desconocidos = set(factores) - set(orden)
            if desconocidos:
                raise ValueError(f"casos desconocidos: {sorted(desconocidos)}")
            f = np.array([float(factores.get(c, 0.0)) for c in orden])
            despl = sum(
                (f[k] * self._casos[c].desplazamientos for k, c in enumerate(orden) if f[k]),
                start=np.zeros_like(self._casos[orden[0]].desplazamientos),
            )
        elif nombre in self._casos:
            f = np.array([1.0 if c == nombre else 0.0 for c in orden])
            despl = self._casos[nombre].desplazamientos
        elif nombre in self._combinaciones:
            propios = self._factores[nombre]
            f = np.array([float(propios.get(c, 0.0)) for c in orden])
            despl = self._combinaciones[nombre].desplazamientos
            axiles = self._axiles.get(nombre)
        else:
            raise KeyError(nombre)
        return deformada(self._modelo, despl, f, axiles=axiles, n_tramos=n_tramos, nombre=nombre)

    def combinar(self, nombre: str, factores: dict[str, float]) -> ResultadoCaso3D:
        """Combinación lineal de casos, p. ej. ``{"D": 1.2, "L": 1.6}``, armada en
        Python después de resolver. Para combinaciones exactas y rápidas en
        modelos grandes, pasarlas a :meth:`Modelo3D.resolver` (se resuelven en
        Rust).

        Válida por superposición (siempre lineal, sin efecto P-Δ).
        Desplazamientos, reacciones y fuerzas de extremo son exactos; los diagramas
        también si todos los casos tienen las mismas estaciones, y si no se
        interpolan linealmente en la unión de estaciones (aproximado cerca de los
        saltos).
        """
        if not factores:
            raise ValueError("la combinación no tiene casos")
        if self.sismo is not None and self.sismo[0] in factores:
            raise ValueError(
                "una combinación con sismo se resuelve con Modelo3D.resolver(..., sismo=...)"
            )
        casos = [(self._casos[k], float(f)) for k, f in factores.items()]
        base = casos[0][0]
        despl = np.asarray(sum(f * c.desplazamientos for c, f in casos))
        reac = np.asarray(sum(f * c.reacciones for c, f in casos))
        fext = np.asarray(sum(f * c.fuerzas_extremo for c, f in casos))
        mismas = all(
            np.array_equal(c._diagramas["barra"], base._diagramas["barra"])
            and np.array_equal(c._diagramas["x"], base._diagramas["x"])
            for c, _ in casos
        )
        if mismas:
            diag = {"barra": base._diagramas["barra"], "x": base._diagramas["x"]}
            for k in _DIAGRAMA:
                diag[k] = np.asarray(sum(f * c._diagramas[k] for c, f in casos))
        else:
            barras = np.unique(np.concatenate([c._diagramas["barra"] for c, _ in casos]))
            partes: dict[str, list] = {k: [] for k in ("barra", "x", *_DIAGRAMA)}
            for b in barras:
                xs = np.unique(np.concatenate([c.diagrama(b)["x"] for c, _ in casos]))
                partes["barra"].append(np.full(xs.size, b))
                partes["x"].append(xs)
                for k in _DIAGRAMA:
                    total = np.zeros(xs.size)
                    for c, f in casos:
                        d = c.diagrama(b)
                        total += f * np.interp(xs, d["x"], d[k])
                    partes[k].append(total)
            diag = {k: np.concatenate(v) for k, v in partes.items()}
        return ResultadoCaso3D(nombre, despl, reac, fext, diag)


def _pisos(arreglos: dict[str, np.ndarray]) -> dict[str, np.ndarray]:
    """Maestros de los diafragmas ordenados por altura y alturas de entrepiso
    (el primero se mide desde la cota más baja del modelo)."""
    coords = arreglos["coords"]
    maestros = np.asarray(arreglos.get("maestros", np.zeros(0)), dtype=np.int64)
    if maestros.size == 0:
        return {"maestro": maestros, "z": np.zeros(0), "h": np.zeros(0)}
    z = coords[maestros, 2]
    orden = np.argsort(z, kind="stable")
    maestros, z = maestros[orden], z[orden]
    base = float(coords[:, 2].min())
    h = np.diff(np.concatenate([[base], z]))
    return {"maestro": maestros, "z": z, "h": h}


def derivas_de_piso(
    pisos: dict[str, np.ndarray] | None,
    desplazamientos: np.ndarray,
    correlacion: np.ndarray | None = None,
) -> dict[str, np.ndarray]:
    """Desplazamientos y derivas de cada piso con diafragma, de abajo hacia arriba.

    ``desplazamientos`` es ``(n_modos, n_nudos, 6)``: un solo caso con
    ``n_modos = 1``, o la respuesta de cada modo de un espectro, que se combina
    con ``correlacion`` (los valores salen en valor absoluto). La deriva es la
    diferencia de desplazamientos horizontales de los maestros de dos pisos
    consecutivos dividida por la altura de entrepiso; el primer piso se
    compara con la base (desplazamiento nulo en la cota más baja del modelo).
    Devuelve los arreglos ``maestro, z, h, ux, uy, rz, deriva_x, deriva_y``.
    """
    if pisos is None or pisos["maestro"].size == 0:
        raise ValueError("el modelo no tiene diafragmas: no hay pisos para calcular derivas")
    u = desplazamientos[:, pisos["maestro"], :]
    delta = np.diff(np.concatenate([np.zeros_like(u[:, :1]), u], axis=1), axis=1)
    deriva = delta[:, :, :2] / pisos["h"][None, :, None]

    def combinar(v: np.ndarray) -> np.ndarray:
        if correlacion is None:
            return v[0]
        return np.sqrt(np.maximum(np.einsum("i...,ij,j...->...", v, correlacion, v), 0.0))

    up, dp = combinar(u), combinar(deriva)
    return {
        "maestro": pisos["maestro"].copy(),
        "z": pisos["z"].copy(),
        "h": pisos["h"].copy(),
        "ux": up[:, 0],
        "uy": up[:, 1],
        "rz": up[:, 5],
        "deriva_x": dp[:, 0],
        "deriva_y": dp[:, 1],
    }
