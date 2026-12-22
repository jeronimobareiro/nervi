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
las copias del modelo. La ventana *Resolver no cumplimientos* prepara una
:class:`Prueba` y llama a :func:`probar` con cada candidata en un hilo aparte, para
mostrar las soluciones a medida que salen sin bloquear la ventana.
"""

from __future__ import annotations

import copy
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from ..fisico import ModeloFisico

if TYPE_CHECKING:
    from ..formato import Documento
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


@dataclass
class Prueba:
    """Lo que hace falta para probar secciones de unos ``elementos`` sin tocar el
    proyecto: una copia de su documento y el diseño al día. :func:`probar` solo
    lee estos datos, así que se puede llamar fuera del hilo de la ventana."""

    doc: Documento
    diseno: DisenoEdificio
    elementos: list[tuple[str, int]]
    #: La sección actual (la de la viga o la del tramo de columna que no cumple).
    seccion: dict
    #: Lo que no cumplía antes de cambiar nada.
    antes: set[tuple[str, int]] = field(default_factory=set)

    @property
    def lista(self) -> str:
        return self.elementos[0][0]

    def candidatas(self) -> list[tuple[float, float]]:
        """Las secciones ``(b, h)`` en mm que se prueban, de menor a mayor
        aumento. Ninguna si la sección no es rectangular (se cambia a mano)."""
        if self.seccion["forma"] != "rectangular":
            return []
        b, h = float(self.seccion["b"]), float(self.seccion["h"])
        return [(b + db, h + dh) for db, dh in AUMENTOS[self.lista]]


def preparar(proyecto: Proyecto, lista: str, id: int, juntos: list[int] | None = None) -> Prueba:
    """La :class:`Prueba` del elemento ``id`` de ``lista`` y los ``juntos`` de la
    misma lista. ``proyecto`` tiene que tener el dimensionamiento al día."""
    diseno = proyecto.diseno_edificio
    if diseno is None or not proyecto.diseno_edificio_al_dia:
        raise ValueError("dimensioná el edificio antes de buscar soluciones")
    mf = ModeloFisico.desde_json(proyecto.fisico or {})
    return Prueba(
        doc=copy.deepcopy(proyecto.doc),
        diseno=diseno,
        elementos=[(lista, id)] + [(lista, i) for i in juntos or []],
        seccion=seccion_de(mf, diseno, lista, id),
        antes=set(diseno.no_cumplen),
    )


def probar(prueba: Prueba, b: float, h: float) -> Solucion:
    """La sección ``b x h`` en los elementos de ``prueba``, con el edificio
    calculado y dimensionado de nuevo sobre una copia."""
    from ..proyecto import Proyecto

    doc = copy.deepcopy(prueba.doc)
    doc.fisico = aplicar(prueba.doc.fisico or {}, prueba.diseno, prueba.elementos, b, h)
    nuevo = Proyecto(doc).disenar_edificio()
    fallas = [x for x in nuevo.no_cumplen if x not in prueba.antes and x not in prueba.elementos]
    return Solucion(b, h, prueba.elementos, nuevo, fallas)


def proponer(
    proyecto: Proyecto, lista: str, id: int, juntos: list[int] | None = None
) -> list[Solucion]:
    """Secciones más grandes para el elemento ``id`` de ``lista`` (y los ``juntos``
    de la misma lista), cada una con el edificio dimensionado de nuevo. Solo
    secciones rectangulares: una circular se cambia a mano. ``proyecto`` tiene que
    tener el dimensionamiento al día; no cambia."""
    prueba = preparar(proyecto, lista, id, juntos)
    return [probar(prueba, b, h) for b, h in prueba.candidatas()]


def recomendada(soluciones: list[Solucion]) -> Solucion | None:
    """La de menor sección (menos hormigón) entre las que cumplen; a igual área, la
    primera que se probó."""
    return min((s for s in soluciones if s.cumple), key=lambda s: s.b * s.h, default=None)


def grupos(mf: ModeloFisico, diseno: DisenoEdificio) -> list[tuple[str, list[int]]]:
    """Lo que no cumple agrupado por problema: cada grupo, los elementos de una
    lista con la misma sección (:func:`parecidos`), en el orden de
    ``diseno.no_cumplen``."""
    hechos: set[tuple[str, int]] = set()
    salida: list[tuple[str, list[int]]] = []
    for lista, i in diseno.no_cumplen:
        if (lista, i) in hechos:
            continue
        ids = [i] + [j for j in parecidos(mf, diseno, lista, i) if (lista, j) not in hechos]
        hechos.update((lista, j) for j in ids)
        salida.append((lista, ids))
    return salida


# --- Resolver todo -------------------------------------------------------------------
#: Rondas como máximo de :func:`resolver_todo`.
RONDAS = 5


@dataclass
class PasoTodo:
    """Lo que :func:`resolver_todo` hizo con un grupo: la sección que puso
    (``despues``) o ``None`` si ninguna de las ``probadas`` alcanzó."""

    elementos: list[tuple[str, int]]
    antes: tuple[float, float] | None
    despues: tuple[float, float] | None
    relacion: float | None
    probadas: list[tuple[float, float]]
    ronda: int


@dataclass
class Avance:
    """Dónde va :func:`resolver_todo`: ronda, grupo y candidata que se prueba."""

    ronda: int
    elementos: list[tuple[str, int]]
    candidata: int
    candidatas: int
    pasos: list[PasoTodo]


@dataclass
class ResultadoTodo:
    """El modelo físico con todo lo resuelto, el edificio dimensionado con él y lo
    que se hizo con cada grupo. ``detenido`` si se paró antes de terminar (lo
    aplicado hasta ahí queda)."""

    fisico: dict
    diseno: DisenoEdificio
    pasos: list[PasoTodo]
    detenido: bool = False

    @property
    def cambios(self) -> list[PasoTodo]:
        return [p for p in self.pasos if p.despues is not None]


def resolver_todo(
    doc: Documento,
    avisar: Callable[[Avance], None] | None = None,
    detener: Callable[[], bool] | None = None,
) -> ResultadoTodo:
    """Aplica la :func:`recomendada` a cada grupo de lo que no cumple (:func:`grupos`)
    y dimensiona de nuevo el edificio después de cada cambio; repite por rondas
    mientras algo cambie (un cambio puede hacer fallar otro elemento). Un grupo sin
    solución entre las secciones probadas se saltea. Trabaja sobre una copia de
    ``doc``: no cambia nada y se puede llamar fuera del hilo de la ventana.
    ``detener()`` se consulta antes de cada prueba."""
    from ..proyecto import Proyecto

    p = Proyecto(copy.deepcopy(doc))
    p.disenar_edificio()
    pasos: list[PasoTodo] = []
    sin_solucion: set[tuple[str, int]] = set()
    parado = False
    for ronda in range(1, RONDAS + 1):
        cambio = False
        for lista, ids in grupos(ModeloFisico.desde_json(p.fisico or {}), _diseno(p)):
            diseno = _diseno(p)
            ids = [i for i in ids if (lista, i) in diseno.no_cumplen]
            if not ids or (lista, ids[0]) in sin_solucion:
                continue
            prueba = preparar(p, lista, ids[0], ids[1:])
            candidatas = prueba.candidatas()
            sols: list[Solucion] = []
            for k, (b, h) in enumerate(candidatas):
                if detener is not None and detener():
                    parado = True
                    break
                if avisar is not None:
                    avisar(Avance(ronda, prueba.elementos, k, len(candidatas), list(pasos)))
                sols.append(probar(prueba, b, h))
            if parado:
                break
            sec = prueba.seccion
            antes = (float(sec["b"]), float(sec["h"])) if sec["forma"] == "rectangular" else None
            mejor = recomendada(sols)
            if mejor is None:
                sin_solucion.update(prueba.elementos)
                pasos.append(PasoTodo(prueba.elementos, antes, None, None, candidatas, ronda))
                continue
            p.aplicar_solucion(mejor)
            cambio = True
            pasos.append(
                PasoTodo(
                    prueba.elementos, antes, (mejor.b, mejor.h), mejor.relacion, candidatas, ronda
                )
            )
        if parado or not cambio:
            break
    return ResultadoTodo(p.fisico or {}, _diseno(p), pasos, parado)


def _diseno(p: Proyecto) -> DisenoEdificio:
    if p.diseno_edificio is None:
        raise ValueError("el edificio no se pudo dimensionar")
    return p.diseno_edificio
