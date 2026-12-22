# SPDX-License-Identifier: GPL-3.0-or-later
"""Soluciones para lo que no cumple en el dimensionamiento del edificio (U7, paso 5).

Para una viga o una columna que no cumple, :func:`proponer` prueba secciones
rectangulares más grandes y **dimensiona de nuevo todo el edificio** con cada una
(:meth:`nervi.proyecto.Proyecto.disenar_edificio` sobre una copia del proyecto):
cambiar una sección cambia la rigidez y, con ella, los esfuerzos de los demás
elementos, así que no hay atajo exacto. Cada :class:`Solucion` dice si los elementos
cambiados cumplen, con qué relación y armadura, y si algún otro elemento deja de
cumplir. :func:`aplicar` devuelve el modelo físico con la solución, para
:meth:`~nervi.proyecto.Proyecto.editar_fisico` (un solo Ctrl+Z).

El cálculo y el diseño de cada prueba van en Rust (los de C5); acá solo se arman
las copias del modelo. La ventana *Resolver no cumplimientos* calcula las
soluciones del elemento elegido cuando se las pide.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from ..fisico import ModeloFisico

if TYPE_CHECKING:
    from ..proyecto import Proyecto
    from .edificio import DisenoColumnaFisica, DisenoEdificio, DisenoVigaFisica

#: Aumentos de ``(b, h)`` en mm que se prueban, de menor a mayor.
AUMENTOS = {
    "vigas": ((0.0, 100.0), (50.0, 100.0), (0.0, 200.0)),
    "columnas": ((100.0, 100.0), (200.0, 200.0), (100.0, 200.0)),
}
#: Prefijo del nombre de una sección nueva.
PREFIJO = {"vigas": "V", "columnas": "C"}


@dataclass
class Solucion:
    """Una sección ``b x h`` (mm) para los ``elementos`` (``(lista, id)``) y el
    edificio dimensionado con ella."""

    b: float
    h: float
    elementos: list[tuple[str, int]]
    diseno: DisenoEdificio
    #: Elementos que cumplían y con este cambio dejan de cumplir.
    nuevas_fallas: list[tuple[str, int]] = field(default_factory=list)

    @property
    def disenos(self) -> list[DisenoVigaFisica | DisenoColumnaFisica]:
        return [d for lista, i in self.elementos if (d := self.diseno.elemento(lista, i))]

    @property
    def cumple(self) -> bool:
        """Si los elementos cambiados cumplen y nada deja de cumplir."""
        return not self.nuevas_fallas and all(d.estado == "cumple" for d in self.disenos)

    @property
    def relacion(self) -> float | None:
        return max((r for d in self.disenos if (r := d.relacion) is not None), default=None)


def _tramo_que_falla(mf: ModeloFisico, d: DisenoColumnaFisica) -> int:
    """Índice, en :meth:`ModeloFisico.tramos_columna`, del primer tramo que no
    cumple (cada tramo de diseño va de un piso al siguiente)."""
    tramos = mf.tramos_columna(d.id)
    nivel = {p["id"]: p["nivel"] for p in mf.lista("pisos")}
    for t in d.tramos:
        if t.estado == "no cumple":
            z = nivel[t.hasta]
            return next(k for k, x in enumerate(tramos) if x["z1"] < z <= x["z2"])
    return 0


def seccion_de(mf: ModeloFisico, diseno: DisenoEdificio, lista: str, id: int) -> dict:
    """La sección del modelo físico de la viga, o la del tramo que no cumple de la
    columna."""
    if lista == "vigas":
        return mf.elemento("secciones", mf.elemento("vigas", id)["seccion"])
    d = diseno.columna(id)
    tramos = mf.tramos_columna(id)
    k = _tramo_que_falla(mf, d) if d is not None else 0
    return mf.elemento("secciones", tramos[k]["seccion"])


def parecidos(mf: ModeloFisico, diseno: DisenoEdificio, lista: str, id: int) -> list[int]:
    """Los otros elementos de ``lista`` que no cumplen con la misma sección: el mismo
    problema, que se puede resolver junto."""
    s = seccion_de(mf, diseno, lista, id)["id"]
    return [
        i
        for l2, i in diseno.no_cumplen
        if l2 == lista and i != id and seccion_de(mf, diseno, lista, i)["id"] == s
    ]


def aplicar(
    fisico: dict, diseno: DisenoEdificio, elementos: list[tuple[str, int]], b: float, h: float
) -> dict:
    """El modelo físico ``fisico`` con la sección rectangular ``b x h`` (mm) en los
    ``elementos``: en una viga, su sección; en una columna, la del tramo que no
    cumple. Usa una sección igual si ya existe; si no, agrega una (``V 25x60``)."""
    mf = ModeloFisico.desde_json(copy.deepcopy(fisico))
    lista0 = elementos[0][0]
    sid = next(
        (
            s["id"]
            for s in mf.lista("secciones")
            if s["forma"] == "rectangular" and s["b"] == b and s["h"] == h
        ),
        None,
    )
    if sid is None:
        nombre = f"{PREFIJO[lista0]} {b / 10:g}x{h / 10:g}"
        sid = mf.agregar_seccion(nombre, "rectangular", b=b, h=h)
    # Los cambios se hacen sobre los datos y el modelo se valida una sola vez al
    # final: editar elemento por elemento valida el modelo entero cada vez.
    datos = mf.a_json()
    por_id = {lista: {e["id"]: e for e in datos[lista]} for lista in ("vigas", "columnas")}
    for lista, i in elementos:
        el = por_id[lista][i]
        if lista == "vigas":
            el["seccion"] = sid
            continue
        d = diseno.columna(i)
        tramos = mf.tramos_columna(i)
        k = _tramo_que_falla(mf, d) if d is not None else 0
        secciones = [t["seccion"] for t in tramos]
        secciones[k] = sid
        nuevos = [(t["desde"], s) for t, s in zip(tramos[1:], secciones[1:], strict=True)]
        # Los tramos que quedan con la misma sección que el de abajo se unen.
        unidos: list[dict] = []
        anterior = secciones[0]
        for piso, s in nuevos:
            if s != anterior:
                unidos.append({"piso": piso, "seccion": s})
            anterior = s
        el["seccion"] = secciones[0]
        if unidos:
            el["tramos"] = unidos
        else:
            el.pop("tramos", None)
    return ModeloFisico.desde_json(datos).a_json()


def _probar(proyecto: Proyecto, fisico: dict) -> DisenoEdificio:
    from ..proyecto import Proyecto

    doc = copy.deepcopy(proyecto.doc)
    doc.fisico = fisico
    return Proyecto(doc).disenar_edificio()


def proponer(
    proyecto: Proyecto, lista: str, id: int, juntos: list[int] | None = None
) -> list[Solucion]:
    """Secciones más grandes para el elemento ``id`` de ``lista`` (y los ``juntos``
    de la misma lista), cada una con el edificio dimensionado de nuevo. Solo
    secciones rectangulares: una circular se cambia a mano. ``proyecto`` tiene que
    tener el dimensionamiento al día; no cambia."""
    diseno = proyecto.diseno_edificio
    if diseno is None or not proyecto.diseno_edificio_al_dia:
        raise ValueError("dimensioná el edificio antes de buscar soluciones")
    fisico = proyecto.fisico or {}
    mf = ModeloFisico.desde_json(fisico)
    s = seccion_de(mf, diseno, lista, id)
    if s["forma"] != "rectangular":
        return []
    elementos = [(lista, id)] + [(lista, i) for i in juntos or []]
    antes = set(diseno.no_cumplen)
    salida = []
    for db, dh in AUMENTOS[lista]:
        b, h = float(s["b"]) + db, float(s["h"]) + dh
        nuevo = _probar(proyecto, aplicar(fisico, diseno, elementos, b, h))
        fallas = [x for x in nuevo.no_cumplen if x not in antes and x not in elementos]
        salida.append(Solucion(b, h, elementos, nuevo, fallas))
    return salida
