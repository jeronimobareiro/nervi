# SPDX-License-Identifier: GPL-3.0-or-later
"""Módulo ``armados`` del formato ``.nrv`` (``armados.json``, versión 1).

Guarda los **armados editados a mano** de las vigas del edificio (Idea 12, editor de
armados): barra por barra y los estribos por zonas. El diseño automático no se
guarda (se rehace con *Dimensionar*); lo que la persona cambió en la ventana *Armado
de viga*, sí. Va aparte de ``diseno.json`` porque lo agrega una fase nueva
(``docs/formato-nrv.md`` §4i).

Cada entrada de ``vigas`` tiene el ``id`` de la viga en ``fisico.json``, sus
``barras`` y sus ``estribos``. Las abscisas ``desde`` y ``hasta`` están en **metros**
sobre el eje de la viga, desde su punto ``p1``; los diámetros y la separación de los
estribos, en **mm**.

* ``barras[]``: ``marca`` (texto corto, por ejemplo ``"N2"``), ``tipo``
  (:data:`TIPOS`), ``cantidad``, ``diametro``, ``desde``, ``hasta``, ``capa`` (1 la
  más cercana a la cara, 2 la siguiente) y ``extremos`` (``["recto" | "gancho",
  "recto" | "gancho"]``, el de ``desde`` y el de ``hasta``).
* ``estribos[]``: ``desde``, ``hasta``, ``diametro``, ``ramas`` y ``s``.

>>> validar({"vigas": [{"viga": 3, "barras": [{"marca": "P1", "tipo": "positiva",
...     "cantidad": 2, "diametro": 16, "desde": 0.0, "hasta": 5.0, "capa": 1,
...     "extremos": ["gancho", "gancho"]}], "estribos": [{"desde": 0.2, "hasta": 4.8,
...     "diametro": 8, "ramas": 2, "s": 150}]}]})
"""

from __future__ import annotations

import copy
import math

from .errores import FormatoError

MIEMBRO = "armados.json"
#: Tipos de barra: la cara en que van sale del tipo.
TIPOS = ("positiva", "negativa", "montaje", "refuerzo_inferior", "refuerzo_superior")
INFERIORES = ("positiva", "refuerzo_inferior")
EXTREMOS = ("recto", "gancho")
MAX_MARCA = 16
MAX_BARRAS = 500

_DEFECTO: dict = {"vigas": []}


def nuevo() -> dict:
    """Sin armados editados."""
    return copy.deepcopy(_DEFECTO)


def _err(motivo: str, ruta: str) -> FormatoError:
    return FormatoError(motivo, MIEMBRO, ruta)


def _es_numero(v: object) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _es_entero(v: object, minimo: int) -> bool:
    return isinstance(v, int) and not isinstance(v, bool) and v >= minimo


def _claves(obj: object, claves: tuple[str, ...], ruta: str) -> dict:
    if not isinstance(obj, dict):
        raise _err("tiene que ser un objeto", ruta)
    for clave in obj:
        if clave not in claves:
            raise _err("clave desconocida", f"{ruta}.{clave}" if ruta else clave)
    for clave in claves:
        if clave not in obj:
            raise _err("falta esta clave", f"{ruta}.{clave}" if ruta else clave)
    return obj


def _positivo(v: object, ruta: str) -> None:
    if not (isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)) or v <= 0:
        raise _err("tiene que ser un número positivo", ruta)


def _tramo(d: dict, ruta: str) -> None:
    for k in ("desde", "hasta"):
        if not _es_numero(d[k]):
            raise _err("tiene que ser un número", f"{ruta}.{k}")
    if d["hasta"] <= d["desde"]:
        raise _err("tiene que ser mayor que desde", f"{ruta}.hasta")


def validar_viga(v: dict, ruta: str = "") -> None:
    """Valida el armado de una viga (una entrada de ``vigas``)."""
    _claves(v, ("viga", "barras", "estribos"), ruta)
    if not _es_entero(v["viga"], 1):
        raise _err("tiene que ser el id de una viga", f"{ruta}.viga")
    barras, estribos = v["barras"], v["estribos"]
    if not isinstance(barras, list) or len(barras) > MAX_BARRAS:
        raise _err(f"tiene que ser una lista de hasta {MAX_BARRAS} barras", f"{ruta}.barras")
    if not isinstance(estribos, list) or len(estribos) > MAX_BARRAS:
        raise _err(f"tiene que ser una lista de hasta {MAX_BARRAS} zonas", f"{ruta}.estribos")
    marcas: set[str] = set()
    for k, b in enumerate(barras):
        rb = f"{ruta}.barras[{k}]"
        _claves(
            b,
            ("marca", "tipo", "cantidad", "diametro", "desde", "hasta", "capa", "extremos"),
            rb,
        )
        m = b["marca"]
        if not isinstance(m, str) or not m.strip() or len(m) > MAX_MARCA:
            raise _err(f"tiene que ser un texto de 1 a {MAX_MARCA} caracteres", f"{rb}.marca")
        if m in marcas:
            raise _err("marca repetida", f"{rb}.marca")
        marcas.add(m)
        if b["tipo"] not in TIPOS:
            raise _err(f"tiene que ser uno de {', '.join(TIPOS)}", f"{rb}.tipo")
        if not _es_entero(b["cantidad"], 1):
            raise _err("tiene que ser un entero mayor o igual a 1", f"{rb}.cantidad")
        _positivo(b["diametro"], f"{rb}.diametro")
        _tramo(b, rb)
        if b["capa"] not in (1, 2) or isinstance(b["capa"], bool):
            raise _err("tiene que ser 1 o 2", f"{rb}.capa")
        ex = b["extremos"]
        if not (isinstance(ex, list) and len(ex) == 2 and all(e in EXTREMOS for e in ex)):
            raise _err('tiene que ser ["recto" | "gancho", "recto" | "gancho"]', f"{rb}.extremos")
    for k, z in enumerate(estribos):
        rz = f"{ruta}.estribos[{k}]"
        _claves(z, ("desde", "hasta", "diametro", "ramas", "s"), rz)
        _tramo(z, rz)
        _positivo(z["diametro"], f"{rz}.diametro")
        _positivo(z["s"], f"{rz}.s")
        if not _es_entero(z["ramas"], 2):
            raise _err("tiene que ser un entero mayor o igual a 2", f"{rz}.ramas")


def validar(d: dict) -> None:
    """Valida ``armados.json``. Lanza :class:`FormatoError` con la ruta del error.

    No comprueba que las vigas existan en ``fisico.json``: el armado de una viga que
    se quitó queda guardado y no se usa."""
    _claves(d, ("vigas",), "")
    vigas = d["vigas"]
    if not isinstance(vigas, list):
        raise _err("tiene que ser una lista", "vigas")
    ids: set[int] = set()
    for k, v in enumerate(vigas):
        validar_viga(v, f"vigas[{k}]")
        if v["viga"] in ids:
            raise _err("viga repetida", f"vigas[{k}].viga")
        ids.add(v["viga"])
