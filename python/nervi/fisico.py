# SPDX-License-Identifier: GPL-3.0-or-later
"""Modelo físico del edificio (issue #73, Fase 7).

Representa la estructura como la dibuja quien proyecta: **pisos** con su nivel,
**ejes**, **materiales**, **secciones** y los elementos **columnas**, **vigas**,
**losas** y **muros**, cada uno con su sección o espesor, material y ubicación, más
los **huecos** de las losas de cada piso (#148) y las **cargas** dibujadas en la
planta de cada piso: puntuales, lineales y en zonas (U19). El
modelo de cálculo se genera desde él (#74). Se guarda en el módulo ``fisico`` del
``.nrv`` (``docs/formato-nrv.md`` §4f). :meth:`ModeloFisico.modelo_calculo` genera
el pórtico espacial desde él (:mod:`nervi.idealizacion`).

Unidades: coordenadas y niveles en la unidad de longitud del modelo físico
(``m`` por omisión); dimensiones de secciones y espesores en mm; resistencias y
módulos de elasticidad en MPa.

>>> mf = ModeloFisico()
>>> pb = mf.agregar_piso("Planta baja", 0.0)
>>> p1 = mf.agregar_piso("Piso 1", 3.0)
>>> h25 = mf.agregar_material("H-25", "hormigon", fc=25.0)
>>> c30 = mf.agregar_seccion("C 30x30", "rectangular", b=300.0, h=300.0)
>>> mf.agregar_columna((0.0, 0.0), pb, p1, c30, h25, nombre="C1")
1
>>> mf.altura_columna(1)
3.0
"""

from __future__ import annotations

import copy
import math
from collections.abc import Iterable, Sequence
from typing import TYPE_CHECKING, Any

from .formato import fisico as _formato
from .formato.errores import FormatoError
from .reparto import A_METROS as _A_METROS

if TYPE_CHECKING:
    from .idealizacion import ModeloCalculo
    from .reparto import RepartoCargas
    from .revision_geometria import Problema

Punto = Sequence[float]

#: Qué listas pueden referirse a cada lista, y con qué claves.
_REFERENCIAS: dict[str, tuple[tuple[str, tuple[str, ...]], ...]] = {
    "destinos": (("pisos", ("destino",)), ("losas", ("destino",))),
    "pisos": (
        ("columnas", ("desde", "hasta")),
        ("vigas", ("piso",)),
        ("losas", ("piso",)),
        ("muros", ("desde", "hasta")),
        ("huecos", ("piso",)),
        ("cargas", ("piso",)),
    ),
    "materiales": (
        ("columnas", ("material",)),
        ("vigas", ("material",)),
        ("losas", ("material",)),
        ("muros", ("material",)),
    ),
    "secciones": (("columnas", ("seccion",)), ("vigas", ("seccion",))),
}


def _tramos(tramos: Iterable[Sequence[int] | dict] | None) -> list[dict] | None:
    """``[(piso, seccion), ...]`` o ``[{"piso":, "seccion":}, ...]`` a la forma del
    ``.nrv``; vacío o ``None`` quedan sin la clave."""
    if not tramos:
        return None
    return [
        {"piso": int(t["piso"]), "seccion": int(t["seccion"])}
        if isinstance(t, dict)
        else {"piso": int(t[0]), "seccion": int(t[1])}
        for t in tramos
    ]


def _punto(p: Punto) -> list[float]:
    return [float(p[0]), float(p[1])] if len(p) == 2 else [*p]


#: Listas que se mueven y se copian en planta (Idea 5: M4 y M5).
_MOVIBLES = ("columnas", "vigas", "losas", "muros", "ejes", "huecos", "cargas")


def _trasladar(el: dict, d: tuple[float, float]) -> None:
    """Suma ``d`` a las coordenadas en planta de un elemento del modelo físico."""
    for clave in ("punto", "p1", "p2"):
        if clave in el:
            el[clave] = [el[clave][0] + d[0], el[clave][1] + d[1]]
    if "contorno" in el:
        el["contorno"] = [[q[0] + d[0], q[1] + d[1]] for q in el["contorno"]]


class ModeloFisico:
    """Pisos, ejes, materiales, secciones y elementos del edificio.

    Guarda los datos tal cual van en ``fisico.json``: :meth:`a_json` y
    :meth:`desde_json` dan una ida y vuelta exacta. Cada ``agregar_*`` valida el
    elemento contra lo que ya hay y devuelve su ``id``; si algo no es válido lanza
    :class:`nervi.formato.FormatoError` con la ruta y el motivo, y el modelo no cambia.
    """

    def __init__(self, longitud: str = "m") -> None:
        datos = _formato.nuevo(longitud)
        _formato.validar(datos)
        self._datos = datos
        self._ctx = _formato.contexto(datos)

    # --- Ida y vuelta con fisico.json ------------------------------------------------
    @classmethod
    def desde_json(cls, datos: dict) -> ModeloFisico:
        """Toma una copia de ``fisico.json`` (por ejemplo ``Documento.fisico``)."""
        datos = copy.deepcopy(datos)
        ctx = _formato.contexto(datos)
        for lista in _formato.LISTAS:
            datos.setdefault(lista, [])
        mf = cls.__new__(cls)
        mf._datos, mf._ctx = datos, ctx
        return mf

    def a_json(self) -> dict:
        """Una copia de los datos, lista para ``Documento.fisico``."""
        return copy.deepcopy(self._datos)

    # --- Consulta ----------------------------------------------------------------------
    @property
    def longitud(self) -> str:
        """Unidad de las coordenadas y los niveles."""
        return self._datos["unidades"]["longitud"]

    def lista(self, nombre: str) -> list[dict]:
        """Copia de una lista (``"pisos"``, ``"vigas"``…), en el orden en que se agregó."""
        if nombre not in _formato.LISTAS:
            raise KeyError(f"no hay una lista {nombre!r}; válidas {_formato.LISTAS}")
        return copy.deepcopy(self._datos[nombre])

    def elemento(self, lista: str, id: int) -> dict:
        """Copia del elemento ``id`` de ``lista``."""
        try:
            return copy.deepcopy(self._ctx.ids[lista][id])
        except KeyError:
            raise KeyError(f"no existe {id} en {lista}") from None

    def pisos_ordenados(self) -> list[dict]:
        """Los pisos de abajo hacia arriba."""
        return sorted(self.lista("pisos"), key=lambda p: p["nivel"])

    def nivel(self, piso: int) -> float:
        return self._ctx.ids["pisos"][piso]["nivel"]

    def en_piso(self, piso: int) -> dict[str, list[dict]]:
        """Vigas, losas, huecos y cargas de un piso, y columnas y muros que llegan a él
        desde abajo o lo atraviesan (los de varios tramos se ven en la planta de cada piso
        que cruzan)."""
        if piso not in self._ctx.ids["pisos"]:
            raise KeyError(f"no existe el piso {piso}")
        nivel = {p["id"]: p["nivel"] for p in self._datos["pisos"]}
        z = nivel[piso]

        def llega(e: dict) -> bool:
            # Nace abajo y llega al piso o lo atraviesa (columna de varios tramos).
            return nivel[e["desde"]] < z <= nivel[e["hasta"]]

        return {
            "columnas": [e for e in self.lista("columnas") if llega(e)],
            "vigas": [e for e in self.lista("vigas") if e["piso"] == piso],
            "losas": [e for e in self.lista("losas") if e["piso"] == piso],
            "muros": [e for e in self.lista("muros") if llega(e)],
            "huecos": [e for e in self.lista("huecos") if e["piso"] == piso],
            "cargas": [e for e in self.lista("cargas") if e["piso"] == piso],
        }

    def huecos_en_piso(self, piso: int) -> list[dict]:
        """Huecos de las losas del piso (#148)."""
        if piso not in self._ctx.ids["pisos"]:
            raise KeyError(f"no existe el piso {piso}")
        return [e for e in self.lista("huecos") if e["piso"] == piso]

    def altura_columna(self, id: int) -> float:
        c = self._ctx.ids["columnas"][id]
        return self.nivel(c["hasta"]) - self.nivel(c["desde"])

    def tramos_columna(self, id: int) -> list[dict]:
        """Tramos de sección constante de la columna, de abajo hacia arriba: cada uno
        con ``desde`` y ``hasta`` (pisos), ``z1`` y ``z2`` (niveles) y ``seccion``.
        Una columna sin ``tramos`` tiene uno solo."""
        c = self._ctx.ids["columnas"][id]
        nivel = {p["id"]: p["nivel"] for p in self._datos["pisos"]}
        por_nivel = {p["nivel"]: p["id"] for p in self._datos["pisos"]}
        return [
            {"desde": por_nivel[z1], "hasta": por_nivel[z2], "z1": z1, "z2": z2, "seccion": s}
            for z1, z2, s in _formato.secciones_por_tramo(c, nivel)
        ]

    def seccion_columna(self, id: int, piso: int | None = None) -> int:
        """Sección de la columna en el tramo que llega a ``piso`` desde abajo (por
        omisión, el de su cabeza): la que se ve en la planta de ese piso."""
        c = self._ctx.ids["columnas"][id]
        if not c.get("tramos"):
            return c["seccion"]
        tramos = self.tramos_columna(id)
        if piso is None:
            return tramos[-1]["seccion"]
        z = self.nivel(piso)
        for t in tramos:
            if t["z1"] < z <= t["z2"]:
                return t["seccion"]
        raise KeyError(f"la columna {id} no llega al piso {piso}")

    def centro_columna(self, id: int, piso: int | None = None) -> tuple[float, float]:
        """Centro en planta (el eje) de la columna en el tramo que llega a ``piso``
        desde abajo (por omisión, el de su base): ``punto`` más la excentricidad de su
        punto fijo con la sección de ese tramo (issue #144)."""
        c = self._ctx.ids["columnas"][id]
        sid = c["seccion"] if piso is None else self.seccion_columna(id, piso)
        return self._centro(c, sid)

    def _centro(self, c: dict, seccion: int) -> tuple[float, float]:
        x, y = c["punto"]
        mm = 1e-3 / _A_METROS[self.longitud]  # un mm en la unidad del modelo
        ex, ey = _formato.excentricidad_columna(c, seccion, self._ctx.ids["secciones"], mm)
        return (x + ex, y + ey)

    def largo_viga(self, id: int) -> float:
        v = self._ctx.ids["vigas"][id]
        return math.dist(v["p1"], v["p2"])

    def area_losa(self, id: int) -> float:
        """Área neta en planta de la losa (siempre positiva): la de su contorno menos
        la parte que cae dentro de los huecos de su piso (#148)."""
        from .reparto import area_en_huecos

        losa = self._ctx.ids["losas"][id]
        bruta = abs(_formato.area_poligono([tuple(p) for p in losa["contorno"]]))
        return bruta - area_en_huecos(self, losa)

    def cargas_losa(self, id: int) -> dict[str, float]:
        """Cargas de superficie de la losa en kN/m² (``peso_propio``, ``permanente`` y
        ``sobrecarga``), con las del piso donde la losa no da las suyas."""
        from .reparto import cargas_losa

        return cargas_losa(self, self.elemento("losas", id))

    def repartir_cargas(self, tol: float | None = None) -> RepartoCargas:
        """Reparte las cargas de las losas a sus vigas y muros por áreas tributarias
        (:mod:`nervi.reparto`). Devuelve un :class:`nervi.reparto.RepartoCargas`."""
        from .reparto import repartir

        return repartir(self, tol)

    def modelo_calculo(
        self, *, peso_propio: bool = True, tol: float | None = None
    ) -> ModeloCalculo:
        """Genera el modelo de cálculo (pórtico espacial) desde este edificio
        (:mod:`nervi.idealizacion`, #74). Devuelve un
        :class:`nervi.idealizacion.ModeloCalculo`."""
        from .idealizacion import generar

        return generar(self, peso_propio=peso_propio, tol=tol)

    # --- Generación automática (Idea 5: M14, M15 y M16) ------------------------------
    def agregar_grilla(
        self,
        separaciones_x: Sequence[float],
        separaciones_y: Sequence[float],
        *,
        origen: Sequence[float] = (0.0, 0.0),
        vuelo: float = 1.0,
        nombres_x: Sequence[str] | None = None,
        nombres_y: Sequence[str] | None = None,
    ) -> list[int]:
        """Grilla de ejes en un paso (M14): ver :func:`nervi.generacion.agregar_grilla`."""
        from .generacion import agregar_grilla

        return agregar_grilla(
            self,
            separaciones_x,
            separaciones_y,
            origen=origen,
            vuelo=vuelo,
            nombres_x=nombres_x,
            nombres_y=nombres_y,
        )

    def vigas_automaticas(
        self, piso: int, seccion: int, material: int, *, tol: float | None = None
    ) -> list[int]:
        """Vigas sobre los ejes entre columnas (M15): ver
        :func:`nervi.generacion.vigas_automaticas`."""
        from .generacion import vigas_automaticas

        return vigas_automaticas(self, piso, seccion, material, tol=tol)

    def losas_automaticas(
        self, piso: int, espesor: float, material: int, *, tol: float | None = None
    ) -> list[int]:
        """Losas en los paños cerrados sin losa (M16): ver
        :func:`nervi.generacion.losas_automaticas`."""
        from .generacion import losas_automaticas

        return losas_automaticas(self, piso, espesor, material, tol=tol)

    # --- Control de calidad (Idea 5: M32 y M33) --------------------------------------
    def revisar_geometria(
        self, tolerancia: float | None = None, largo_minimo: float | None = None
    ) -> list[Problema]:
        """Problemas de geometría (M32): ver :func:`nervi.revision_geometria.revisar`."""
        from .revision_geometria import revisar

        return revisar(self, tolerancia, largo_minimo)

    def fusionar_nudos(self, tolerancia: float | None = None) -> dict[str, int]:
        """Fusionar nudos cercanos (M33): ver
        :func:`nervi.revision_geometria.fusionar_nudos`."""
        from .revision_geometria import fusionar_nudos

        return fusionar_nudos(self, tolerancia)

    def __len__(self) -> int:
        """Cantidad de elementos estructurales (columnas, vigas, losas y muros)."""
        return sum(len(self._datos[k]) for k in ("columnas", "vigas", "losas", "muros"))

    # --- Edición ----------------------------------------------------------------------
    def _agregar(self, lista: str, el: dict) -> int:
        el = {k: v for k, v in el.items() if v is not None}
        el = {"id": max(self._ctx.ids[lista], default=0) + 1, **el}
        _formato.validar_elemento(lista, el, self._ctx, f"{lista}[{len(self._datos[lista])}]")
        self._datos[lista].append(el)
        return el["id"]

    def agregar_piso(
        self,
        nombre: str,
        nivel: float,
        *,
        permanente: float | None = None,
        sobrecarga: float | None = None,
        techo: float | None = None,
        nieve: float | None = None,
        viento: Sequence[float] | None = None,
        destino: int | None = None,
    ) -> int:
        """Piso con su ``nivel`` (cota de la cara superior de la losa). ``permanente``,
        ``sobrecarga``, ``techo`` (sobrecarga de cubierta, caso ``Lr``) y ``nieve``
        (caso ``S``), en kN/m², son las cargas de superficie de sus losas, salvo las que
        den las suyas (:mod:`nervi.reparto`). ``viento`` es ``(Fx, Fy)``: las fuerzas
        horizontales del viento en ese nivel, en kN (casos ``Wx`` y ``Wy``). ``destino``
        es el id de un destino (:meth:`agregar_destino`): sus losas toman la sobrecarga
        de ese uso salvo que el piso o la losa den la suya."""
        return self._agregar(
            "pisos",
            {
                "nombre": nombre,
                "nivel": nivel,
                "permanente": permanente,
                "sobrecarga": sobrecarga,
                "techo": techo,
                "nieve": nieve,
                "viento": None if viento is None else [float(f) for f in viento],
                "destino": destino,
            },
        )

    def agregar_destino(
        self,
        nombre: str,
        caso: str = "sobrecarga",
        *,
        clave: str | None = None,
        valor: float | None = None,
        reducible: bool | None = None,
    ) -> int:
        """Destino (uso de los locales, C8): ``caso`` es ``"sobrecarga"`` (``L``) o
        ``"techo"`` (cubiertas, ``Lr``) y ``valor`` su carga en kN/m², que da quien
        proyecta. ``clave`` lo une al catálogo de destinos de las normas de cargas
        (:mod:`nervi.usos`, que cita el artículo); ``reducible`` dice si la sobrecarga
        se puede reducir por área de influencia (sin darlo, lo dice el catálogo). Para
        sumar uno del catálogo con su nombre, :func:`nervi.usos.agregar_destino`."""
        return self._agregar(
            "destinos",
            {
                "nombre": nombre,
                "caso": caso,
                "clave": clave,
                "valor": None if valor is None else float(valor),
                "reducible": reducible,
            },
        )

    def agregar_eje(self, nombre: str, p1: Punto, p2: Punto) -> int:
        return self._agregar("ejes", {"nombre": nombre, "p1": _punto(p1), "p2": _punto(p2)})

    def agregar_material(
        self,
        nombre: str,
        tipo: str,
        *,
        fc: float | None = None,
        fy: float | None = None,
        fu: float | None = None,
        E: float | None = None,
        peso: float | None = None,
    ) -> int:
        """``tipo="hormigon"`` con ``fc`` o ``tipo="acero"`` con ``fy`` (y ``fu``), en MPa.
        ``E`` es opcional; sin ``E`` lo dará la norma que se use. ``peso`` es el peso
        específico en kN/m³ (sin él, el peso propio de las losas de hormigón toma
        :data:`nervi.reparto.PESO_HORMIGON`)."""
        return self._agregar(
            "materiales",
            {"nombre": nombre, "tipo": tipo, "fc": fc, "fy": fy, "fu": fu, "E": E, "peso": peso},
        )

    def agregar_seccion(
        self,
        nombre: str,
        forma: str,
        *,
        b: float | None = None,
        h: float | None = None,
        d: float | None = None,
    ) -> int:
        """``forma="rectangular"`` con ``b`` y ``h`` o ``"circular"`` con ``d``, en mm."""
        return self._agregar(
            "secciones", {"nombre": nombre, "forma": forma, "b": b, "h": h, "d": d}
        )

    def agregar_columna(
        self,
        punto: Punto,
        desde: int,
        hasta: int,
        seccion: int,
        material: int,
        *,
        nombre: str | None = None,
        angulo: float | None = None,
        apoyo: str | None = None,
        resortes: Sequence[float] | None = None,
        articulada_base: bool = False,
        articulada_cabeza: bool = False,
        tramos: Sequence[tuple[int, int]] | None = None,
        pandeo: Sequence[float] | None = None,
        recubrimiento: float | None = None,
        fijo: str | None = None,
        alinear: str | None = None,
    ) -> int:
        """Columna en ``punto`` (planta) entre los pisos ``desde`` y ``hasta``.
        ``angulo``: giro de la sección en planta, en grados, antihorario desde X.

        ``fijo`` dice qué punto de la sección está en ``punto`` (issue #144):
        ``"centro"`` (por omisión), el centro de una cara (``"x-"``, ``"x+"``, ``"y-"``,
        ``"y+"``) o una esquina (``"x-y-"``, ``"x+y-"``, ``"x-y+"``, ``"x+y+"``), en los
        ejes de la sección. Ese punto se mantiene al cambiar la sección, el ángulo o el
        mismo ``fijo`` (con :meth:`editar`, la columna se acomoda alrededor de
        ``punto``, que es el nudo adonde llegan las vigas); ver
        :data:`nervi.formato.fisico.FIJOS` y :meth:`centro_columna`. ``alinear``
        dice cómo quedan los tramos: ``"fijo"`` (por omisión) con el mismo punto fijo,
        la cara o la esquina a plomo, o ``"eje"`` con el eje del tramo de abajo.

        ``apoyo`` es el vínculo con la fundación si la columna arranca en la base:
        ``"empotrado"`` (por omisión), ``"articulado"`` o ``"elastico"`` con
        ``resortes`` ``[kx, ky, kz, krx, kry, krz]`` (kN/m y kN·m/rad, ejes
        globales). ``articulada_base`` y ``articulada_cabeza`` liberan los dos
        momentos de flexión en ese extremo de la columna (el torsor pasa).

        Datos para el diseño (Idea 6): ``tramos`` son pares ``(piso, seccion)``: desde
        ese piso hacia arriba la columna cambia a esa sección (abajo del primero vale
        ``seccion``); ``pandeo`` es ``[kx, ky]``, el factor de longitud efectiva
        alrededor de cada eje de la sección, y ``recubrimiento`` el recubrimiento
        libre hasta el estribo en mm. Sin ellos valen los del diseño del proyecto."""
        return self._agregar(
            "columnas",
            {
                "nombre": nombre,
                "punto": _punto(punto),
                "desde": desde,
                "hasta": hasta,
                "seccion": seccion,
                "material": material,
                "angulo": angulo,
                "apoyo": apoyo,
                "resortes": None if resortes is None else [float(k) for k in resortes],
                "articulada_base": articulada_base or None,
                "articulada_cabeza": articulada_cabeza or None,
                "tramos": _tramos(tramos),
                "pandeo": None if pandeo is None else [float(k) for k in pandeo],
                "recubrimiento": None if recubrimiento is None else float(recubrimiento),
                "fijo": None if fijo in (None, "centro") else fijo,
                "alinear": None if alinear in (None, "fijo") else alinear,
            },
        )

    def agregar_viga(
        self,
        piso: int,
        p1: Punto,
        p2: Punto,
        seccion: int,
        material: int,
        *,
        nombre: str | None = None,
        articulada_p1: bool = False,
        articulada_p2: bool = False,
    ) -> int:
        """Viga del ``piso`` entre ``p1`` y ``p2`` (planta), con la cara superior en
        el nivel del piso. ``articulada_p1`` y ``articulada_p2`` liberan los dos
        momentos de flexión en ese extremo, en la cara del apoyo (el torsor pasa)."""
        return self._agregar(
            "vigas",
            {
                "nombre": nombre,
                "piso": piso,
                "p1": _punto(p1),
                "p2": _punto(p2),
                "seccion": seccion,
                "material": material,
                "articulada_p1": articulada_p1 or None,
                "articulada_p2": articulada_p2 or None,
            },
        )

    def agregar_losa(
        self,
        piso: int,
        contorno: Iterable[Punto],
        espesor: float,
        material: int,
        *,
        nombre: str | None = None,
        tipo: str | None = None,
        permanente: float | None = None,
        sobrecarga: float | None = None,
        techo: float | None = None,
        nieve: float | None = None,
        destino: int | None = None,
    ) -> int:
        """Losa del ``piso`` con su ``contorno`` en planta (polígono simple, sin repetir
        el primer punto) y ``espesor`` en mm. ``tipo`` por omisión ``"maciza"``.
        ``permanente``, ``sobrecarga``, ``techo`` y ``nieve`` (kN/m²) reemplazan a las
        del piso; ``destino`` reemplaza al destino del piso."""
        return self._agregar(
            "losas",
            {
                "nombre": nombre,
                "piso": piso,
                "contorno": [_punto(p) for p in contorno],
                "espesor": espesor,
                "material": material,
                "tipo": tipo,
                "permanente": permanente,
                "sobrecarga": sobrecarga,
                "techo": techo,
                "nieve": nieve,
                "destino": destino,
            },
        )

    def agregar_hueco(
        self,
        piso: int,
        contorno: Iterable[Punto],
        *,
        nombre: str | None = None,
    ) -> int:
        """Hueco en las losas del ``piso`` (#148): escalera, ascensor, ducto o rampa.
        ``contorno`` es un polígono simple en planta (sin repetir el primer punto).
        Donde hay un hueco no hay losa: el reparto de cargas le descuenta a cada losa
        que toca el área, el peso propio y las cargas de superficie de esa parte, y
        *Losas automáticas* no crea losas en los paños que tapa. Los huecos de un
        mismo piso no se tocan ni se superponen."""
        return self._agregar(
            "huecos",
            {"nombre": nombre, "piso": piso, "contorno": [_punto(p) for p in contorno]},
        )

    def agregar_carga(
        self,
        piso: int,
        caso: str,
        valor: float,
        *,
        punto: Punto | None = None,
        p1: Punto | None = None,
        p2: Punto | None = None,
        contorno: Iterable[Punto] | None = None,
        valor_fin: float | None = None,
        nombre: str | None = None,
    ) -> int:
        """Carga dibujada en la planta del ``piso`` (U19), en el ``caso`` de superficie
        (``"permanente"``, ``"sobrecarga"``, ``"techo"`` o ``"nieve"``). Con ``punto`` es
        una fuerza de ``valor`` kN; con ``p1`` y ``p2``, una carga lineal de ``valor``
        kN/m en ``p1`` a ``valor_fin`` en ``p2`` (uniforme si falta), por ejemplo un
        tabique o un cerramiento; con ``contorno``, una carga de ``valor`` kN/m² sobre
        ese polígono. Sobre el eje de una viga o un muro la recibe ese elemento; sobre
        una losa se reparte a sus bordes apoyados como la carga de la losa
        (:mod:`nervi.reparto`)."""
        return self._agregar(
            "cargas",
            {
                "nombre": nombre,
                "piso": piso,
                "caso": caso,
                "punto": None if punto is None else _punto(punto),
                "p1": None if p1 is None else _punto(p1),
                "p2": None if p2 is None else _punto(p2),
                "contorno": None if contorno is None else [_punto(p) for p in contorno],
                "valor": valor,
                "valor_fin": valor_fin,
            },
        )

    def agregar_muro(
        self,
        p1: Punto,
        p2: Punto,
        desde: int,
        hasta: int,
        espesor: float,
        material: int,
        *,
        nombre: str | None = None,
        apoyo: str | None = None,
        resortes: Sequence[float] | None = None,
        empuje: Sequence[float] | None = None,
    ) -> int:
        """Muro sobre el eje ``p1``-``p2`` (planta) entre los pisos ``desde`` y
        ``hasta``, de ``espesor`` en mm. ``apoyo`` y ``resortes``: el vínculo con la
        fundación, como en :meth:`agregar_columna`. ``empuje`` es ``(p_cabeza,
        p_base)``: la presión del suelo en kN/m² arriba y abajo del muro (caso ``H``),
        positiva hacia la izquierda del eje ``p1`` → ``p2``."""
        return self._agregar(
            "muros",
            {
                "nombre": nombre,
                "p1": _punto(p1),
                "p2": _punto(p2),
                "desde": desde,
                "hasta": hasta,
                "espesor": espesor,
                "material": material,
                "apoyo": apoyo,
                "resortes": None if resortes is None else [float(k) for k in resortes],
                "empuje": None if empuje is None else [float(p) for p in empuje],
            },
        )

    def quitar(self, lista: str, id: int) -> None:
        """Quita un elemento. Un piso, material o sección que algo usa no se quita."""
        if id not in self._ctx.ids.get(lista, {}):
            raise KeyError(f"no existe {id} en {lista}")
        clave_tramo = {"pisos": "piso", "secciones": "seccion"}.get(lista)
        for otra, claves in _REFERENCIAS.get(lista, ()):
            for el in self._datos[otra]:
                if any(el.get(c) == id for c in claves) or (
                    clave_tramo and any(t[clave_tramo] == id for t in el.get("tramos", ()))
                ):
                    raise FormatoError(
                        f"no se puede quitar: lo usa {otra} {el['id']}",
                        _formato.MIEMBRO,
                        f"{lista}[id={id}]",
                    )
        self._datos[lista] = [e for e in self._datos[lista] if e["id"] != id]
        self._ctx = _formato.contexto(self._datos)

    # --- Cambios de varios elementos a la vez ------------------------------------------
    def _agrupar_elementos(self, elementos: Iterable[tuple[str, int]]) -> dict[str, set[int]]:
        por_lista: dict[str, set[int]] = {}
        for lista, id in elementos:
            if lista not in _MOVIBLES:
                raise ValueError(f"no se mueven ni copian elementos de {lista!r}")
            if id not in self._ctx.ids.get(lista, {}):
                raise KeyError(f"no existe {id} en {lista}")
            por_lista.setdefault(lista, set()).add(int(id))
        return por_lista

    def mover(self, elementos: Iterable[tuple[str, int]], dx: float, dy: float) -> int:
        """Traslada en planta los ``elementos`` (pares ``(lista, id)`` de columnas,
        vigas, losas, muros, ejes, huecos y cargas) en ``(dx, dy)`` (Idea 5, M4). Todo o
        nada; devuelve cuántos movió."""
        por_lista = self._agrupar_elementos(elementos)
        d = (float(dx), float(dy))
        datos = copy.deepcopy(self._datos)
        for lista, ids in por_lista.items():
            for el in datos[lista]:
                if el["id"] in ids:
                    _trasladar(el, d)
        self._probar(datos)
        return sum(len(ids) for ids in por_lista.values())

    def copiar(
        self, elementos: Iterable[tuple[str, int]], dx: float, dy: float, veces: int = 1
    ) -> list[tuple[str, int]]:
        """Copia los ``elementos`` trasladados ``k·(dx, dy)`` para ``k = 1 … veces``
        (Idea 5, M5), en el mismo piso. Las copias de un eje llevan el nombre con
        prima (``A'``) porque los ejes no repiten nombre. Todo o nada; devuelve las
        copias como pares ``(lista, id)``."""
        if int(veces) < 1:
            raise ValueError("veces tiene que ser 1 o más")
        por_lista = self._agrupar_elementos(elementos)
        datos = copy.deepcopy(self._datos)
        nuevos: list[tuple[str, int]] = []
        for lista in _MOVIBLES:
            ids = por_lista.get(lista)
            if not ids:
                continue
            originales = [e for e in datos[lista] if e["id"] in ids]
            siguiente = max((e["id"] for e in datos[lista]), default=0) + 1
            nombres = {e["nombre"] for e in datos[lista]} if lista == "ejes" else set()
            for k in range(1, int(veces) + 1):
                d = (float(dx) * k, float(dy) * k)
                for el in originales:
                    nuevo = copy.deepcopy(el)
                    nuevo["id"] = siguiente
                    siguiente += 1
                    _trasladar(nuevo, d)
                    if lista == "ejes":
                        nombre = nuevo["nombre"] + "'"
                        while nombre in nombres:
                            nombre += "'"
                        nombres.add(nombre)
                        nuevo["nombre"] = nombre
                    datos[lista].append(nuevo)
                    nuevos.append((lista, nuevo["id"]))
        self._probar(datos)
        return nuevos

    def quitar_varios(self, elementos: Iterable[tuple[str, int]]) -> int:
        """Quita los ``elementos`` (pares ``(lista, id)``) de columnas, vigas, losas,
        muros, ejes y huecos en un paso: todos o ninguno. Devuelve cuántos quitó."""
        por_lista: dict[str, set[int]] = {}
        for lista, id in elementos:
            if lista not in _MOVIBLES:
                raise ValueError(f"no se quitan varios de {lista!r} a la vez")
            if id not in self._ctx.ids.get(lista, {}):
                raise KeyError(f"no existe {id} en {lista}")
            por_lista.setdefault(lista, set()).add(int(id))
        if not por_lista:
            return 0
        datos = dict(self._datos)
        for lista, ids in por_lista.items():
            datos[lista] = [e for e in self._datos[lista] if e["id"] not in ids]
        self._probar(datos)
        return sum(len(ids) for ids in por_lista.values())

    def _probar(self, datos: dict) -> None:
        """Valida ``datos`` completos y, si son válidos, los toma; si no, no cambia nada."""
        ctx = _formato.contexto(datos)
        self._datos, self._ctx = datos, ctx

    def editar(self, lista: str, id: int, /, **cambios: Any) -> None:
        """Cambia claves de un elemento (``None`` quita una clave opcional). Se valida
        todo el modelo: si el cambio deja algo inválido, el modelo no cambia."""
        if id not in self._ctx.ids.get(lista, {}):
            raise KeyError(f"no existe {id} en {lista}")
        if "id" in cambios:
            raise ValueError("el id de un elemento no se cambia")
        datos = copy.deepcopy(self._datos)
        el = next(e for e in datos[lista] if e["id"] == id)
        for clave, valor in cambios.items():
            if valor is None:
                el.pop(clave, None)
            else:
                el[clave] = _punto(valor) if clave in ("p1", "p2", "punto") else valor
        self._probar(datos)

    def editar_varios(self, lista: str, ids: Iterable[int], /, **cambios: Any) -> None:
        """Como :meth:`editar`, con los mismos ``cambios`` en todos los ``ids`` de
        ``lista`` (Idea 5, M3): se valida una sola vez y cambian todos o ninguno."""
        ids = {int(i) for i in ids}
        faltan = ids - set(self._ctx.ids.get(lista, {}))
        if faltan:
            raise KeyError(f"no existe {min(faltan)} en {lista}")
        if "id" in cambios:
            raise ValueError("el id de un elemento no se cambia")
        datos = copy.deepcopy(self._datos)
        for el in datos[lista]:
            if el["id"] not in ids:
                continue
            for clave, valor in cambios.items():
                if valor is None:
                    el.pop(clave, None)
                else:
                    el[clave] = _punto(valor) if clave in ("p1", "p2", "punto") else valor
        self._probar(datos)

    def elementos_en_piso(self, piso: int) -> int:
        """Cantidad de elementos que se dibujan en la planta del piso: vigas, losas y
        huecos del piso, y columnas y muros que llegan a él desde abajo."""
        return sum(len(v) for v in self.en_piso(piso).values())

    def _usan_piso(self, piso: int) -> list[tuple[str, dict]]:
        return [
            (lista, el)
            for lista, claves in (
                ("columnas", ("desde", "hasta")),
                ("vigas", ("piso",)),
                ("losas", ("piso",)),
                ("muros", ("desde", "hasta")),
                ("huecos", ("piso",)),
                ("cargas", ("piso",)),
            )
            for el in self._datos[lista]
            if any(el[c] == piso for c in claves)
        ]

    def quitar_piso(self, piso: int) -> int:
        """Quita un piso y todo lo que lo usa (vigas, losas, huecos y cargas del piso,
        columnas y muros que nacen o terminan en él). Devuelve cuántos elementos se
        quitaron."""
        if piso not in self._ctx.ids["pisos"]:
            raise KeyError(f"no existe el piso {piso}")
        usan = {(lista, el["id"]) for lista, el in self._usan_piso(piso)}
        datos = copy.deepcopy(self._datos)
        for lista in ("columnas", "vigas", "losas", "muros", "huecos", "cargas"):
            datos[lista] = [e for e in datos[lista] if (lista, e["id"]) not in usan]
        # Una columna que pasa por el piso pierde el cambio de sección de ese piso: el
        # tramo de abajo sigue hasta el cambio siguiente.
        for c in datos["columnas"]:
            if any(t["piso"] == piso for t in c.get("tramos", ())):
                c["tramos"] = [t for t in c["tramos"] if t["piso"] != piso]
                if not c["tramos"]:
                    del c["tramos"]
        datos["pisos"] = [p for p in datos["pisos"] if p["id"] != piso]
        self._probar(datos)
        return len(usan)

    def cambiar_nivel(self, piso: int, nivel: float, mover_arriba: bool = False) -> None:
        """Pone el piso en ``nivel``. Con ``mover_arriba``, los pisos que estaban más
        arriba se corren lo mismo, así las alturas de entrepiso de arriba no cambian."""
        viejo = self.nivel(piso)
        delta = float(nivel) - viejo
        datos = copy.deepcopy(self._datos)
        for p in datos["pisos"]:
            if p["id"] == piso or (mover_arriba and p["nivel"] > viejo):
                p["nivel"] = p["nivel"] + delta
        self._probar(datos)

    def piso_de_abajo(self, piso: int) -> int | None:
        """El piso inmediatamente más bajo (``None`` si es el más bajo)."""
        orden = [p["id"] for p in self.pisos_ordenados()]
        k = orden.index(piso)
        return orden[k - 1] if k else None

    def copiar_piso(
        self,
        origen: int,
        destinos: Iterable[int],
        listas: Iterable[str] = ("columnas", "vigas", "losas", "muros", "huecos", "cargas"),
    ) -> int:
        """Copia los elementos de la planta ``origen`` a cada piso de ``destinos``.

        Vigas, losas, huecos y cargas van al piso de destino; columnas y muros que llegan al origen
        desde abajo van del piso de abajo del destino al destino. Lo que ya había en
        el destino se conserva; un hueco que toca uno que el destino ya tiene no se
        copia. Devuelve cuántos elementos se agregaron."""
        listas = tuple(listas)
        for lista in listas:
            if lista not in ("columnas", "vigas", "losas", "muros", "huecos", "cargas"):
                raise ValueError(f"no se copia la lista {lista!r}")
        en_origen = self.en_piso(origen)
        datos = copy.deepcopy(self._datos)
        agregados = 0
        for destino in destinos:
            if destino == origen:
                continue
            abajo = self.piso_de_abajo(destino)
            for lista in listas:
                for el in en_origen[lista]:
                    if lista == "huecos" and any(
                        h["piso"] == destino
                        and _formato.se_tocan_poligonos(
                            [tuple(q) for q in el["contorno"]], [tuple(q) for q in h["contorno"]]
                        )
                        for h in datos["huecos"]
                    ):
                        continue  # el destino ya tiene un hueco ahí
                    nuevo = copy.deepcopy(el)
                    if lista in ("vigas", "losas", "huecos", "cargas"):
                        nuevo["piso"] = destino
                    elif abajo is None:
                        continue  # el piso más bajo no tiene de dónde nacer
                    else:
                        nuevo["desde"], nuevo["hasta"] = abajo, destino
                        if lista == "columnas" and "tramos" in nuevo:
                            # La copia es de un piso: lleva la sección que se ve.
                            nuevo["seccion"] = self.seccion_columna(el["id"], origen)
                            del nuevo["tramos"]
                    nuevo["id"] = max((e["id"] for e in datos[lista]), default=0) + 1
                    datos[lista].append(nuevo)
                    agregados += 1
        self._probar(datos)
        return agregados
