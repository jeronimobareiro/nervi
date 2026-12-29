# SPDX-License-Identifier: GPL-3.0-or-later
"""Módulo ``calco`` del formato ``.nrv`` (``calco.json``, versión 1).

Guarda los **calcos** del edificio: las capas de un DXF (un plano de arquitectura,
por ejemplo) que se ven detrás de una planta como referencia para dibujar encima,
con enganche a sus líneas (Idea 5, M30). Un calco no es parte de la estructura: no
cambia el modelo físico ni el de cálculo. Va aparte de ``fisico.json`` porque lo
agrega una fase nueva (``docs/formato-nrv.md`` §4h).

Cada calco tiene su ``id``, su ``nombre`` (el del archivo de donde salió), la planta
donde se ve (``piso``: el ``id`` de un piso de ``fisico.json``, o ``None`` para
todas) y sus ``capas``, cada una con su ``nombre`` y sus ``segmentos``
``[x1, y1, x2, y2]`` en la unidad de longitud del modelo físico, ya llevados a su
lugar en la planta.

>>> validar({"calcos": [{"id": 1, "nombre": "arq.dxf", "piso": None,
...     "capas": [{"nombre": "MUROS", "segmentos": [[0, 0, 5, 0]]}]}]})
>>> segmentos({"calcos": []})
0
"""

from __future__ import annotations

import copy
import math

from .errores import FormatoError

MIEMBRO = "calco.json"
MAX_NOMBRE = 255
#: Segmentos en todo el módulo: un plano de arquitectura grande tiene decenas de miles.
MAX_SEGMENTOS = 2_000_000

_DEFECTO: dict = {"calcos": []}


def nuevo() -> dict:
    """Sin calcos."""
    return copy.deepcopy(_DEFECTO)


def segmentos(d: dict) -> int:
    """Cantidad de segmentos de todos los calcos."""
    return sum(len(c["segmentos"]) for calco in d["calcos"] for c in calco["capas"])


def _err(motivo: str, ruta: str) -> FormatoError:
    return FormatoError(motivo, MIEMBRO, ruta)


def _es_numero(v: object) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _es_id(v: object) -> bool:
    return isinstance(v, int) and not isinstance(v, bool) and v >= 1


def _nombre(v: object, ruta: str) -> None:
    if not isinstance(v, str) or not v.strip() or len(v) > MAX_NOMBRE:
        raise _err(f"tiene que ser un texto de 1 a {MAX_NOMBRE} caracteres", ruta)


def _claves(obj: object, validas: tuple[str, ...], requeridas: tuple[str, ...], ruta: str) -> None:
    if not isinstance(obj, dict):
        raise _err("tiene que ser un objeto", ruta)
    for clave in obj:
        if clave not in validas:
            raise _err("clave desconocida", f"{ruta}.{clave}" if ruta else clave)
    for clave in requeridas:
        if clave not in obj:
            raise _err("falta esta clave", f"{ruta}.{clave}" if ruta else clave)


def validar(d: dict) -> None:
    """Valida ``calco.json``. Lanza :class:`FormatoError` con la ruta del error.

    No comprueba que ``piso`` exista en ``fisico.json``: un calco de un piso que se
    quitó queda guardado y no se ve en ninguna planta."""
    _claves(d, ("calcos", "extensiones"), ("calcos",), "")
    calcos = d["calcos"]
    if not isinstance(calcos, list):
        raise _err("tiene que ser una lista", "calcos")
    ids: set[int] = set()
    total = 0
    for k, calco in enumerate(calcos):
        ruta = f"calcos[{k}]"
        _claves(calco, ("id", "nombre", "piso", "capas"), ("id", "nombre", "piso", "capas"), ruta)
        if not _es_id(calco["id"]):
            raise _err("tiene que ser un entero mayor o igual a 1", f"{ruta}.id")
        if calco["id"] in ids:
            raise _err("id repetido", f"{ruta}.id")
        ids.add(calco["id"])
        _nombre(calco["nombre"], f"{ruta}.nombre")
        if calco["piso"] is not None and not _es_id(calco["piso"]):
            raise _err("tiene que ser el id de un piso o null", f"{ruta}.piso")
        capas = calco["capas"]
        if not isinstance(capas, list) or not capas:
            raise _err("tiene que ser una lista con al menos una capa", f"{ruta}.capas")
        nombres: set[str] = set()
        for j, capa in enumerate(capas):
            rc = f"{ruta}.capas[{j}]"
            _claves(capa, ("nombre", "segmentos"), ("nombre", "segmentos"), rc)
            _nombre(capa["nombre"], f"{rc}.nombre")
            if capa["nombre"] in nombres:
                raise _err("nombre repetido", f"{rc}.nombre")
            nombres.add(capa["nombre"])
            segs = capa["segmentos"]
            if not isinstance(segs, list):
                raise _err("tiene que ser una lista", f"{rc}.segmentos")
            total += len(segs)
            if total > MAX_SEGMENTOS:
                raise _err(f"más de {MAX_SEGMENTOS} segmentos en el módulo", f"{rc}.segmentos")
            for i, s in enumerate(segs):
                if not (isinstance(s, list) and len(s) == 4 and all(_es_numero(v) for v in s)):
                    raise _err(
                        "tiene que ser [x1, y1, x2, y2] con números finitos", f"{rc}.segmentos[{i}]"
                    )
    if "extensiones" in d and not isinstance(d["extensiones"], dict):
        raise _err("tiene que ser un objeto", "extensiones")
