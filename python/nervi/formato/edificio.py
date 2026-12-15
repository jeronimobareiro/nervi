# SPDX-License-Identifier: GPL-3.0-or-later
"""Módulo ``edificio`` del formato ``.nrv`` (``edificio.json``, versión 2).

Guarda cómo se calcula el modelo generado desde el edificio (tarea C4, #74 y #21
en 3D): las **combinaciones** propias del edificio y los datos del **análisis
modal**. Va aparte de ``fisico.json`` (lo que es el edificio) y de
``modelo.json`` (el pórtico plano). Todo es opcional: sin ``combinaciones`` se
usan las de la norma de cargas del proyecto y sin ``modal``, la masa que indica
esa norma y 12 modos (``docs/formato-nrv.md`` §4g). La versión 2 admite en las
combinaciones y en la masa los casos ``Lr``, ``S``, ``H``, ``Wx`` y ``Wy`` (#150).

>>> validar({"combinaciones": [{"nombre": "1.2D+1.6L", "factores": {"D": 1.2, "L": 1.6}}]})
>>> validar({"modal": {"masa": {"D": 1.0, "L": 0.25}, "n_modos": 6}})
"""

from __future__ import annotations

import copy
import math

from .errores import FormatoError

MIEMBRO = "edificio.json"
#: Casos de carga del modelo generado desde el edificio (``nervi.idealizacion.CASOS``).
CASOS = ("D", "L", "Lr", "S", "H", "Wx", "Wy")
ESTADOS = ("resistencia", "servicio")
MAX_NOMBRE = 100
MAX_MODOS = 1000

_DEFECTO: dict = {}


def nuevo() -> dict:
    """Sin datos propios: combinaciones de la norma y masa por defecto."""
    return copy.deepcopy(_DEFECTO)


def _err(motivo: str, ruta: str) -> FormatoError:
    return FormatoError(motivo, MIEMBRO, ruta)


def _es_numero(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _factores(f, ruta: str, *, negativos: bool) -> None:
    if not isinstance(f, dict) or not f:
        raise _err("tiene que ser un objeto con al menos un caso", ruta)
    for caso, v in f.items():
        if caso not in CASOS:
            raise _err(f"caso desconocido; válidos {CASOS}", f"{ruta}.{caso}")
        if not _es_numero(v):
            raise _err("tiene que ser un número finito", f"{ruta}.{caso}")
        if not negativos and v < 0:
            raise _err("no puede ser negativo", f"{ruta}.{caso}")


def validar(d: dict) -> None:
    """Valida ``edificio.json``. Lanza :class:`FormatoError` con la ruta del error."""
    if not isinstance(d, dict):
        raise _err("tiene que ser un objeto", "")
    for clave in d:
        if clave not in ("combinaciones", "modal", "extensiones"):
            raise _err("clave desconocida", clave)
    if "combinaciones" in d:
        combs = d["combinaciones"]
        if not isinstance(combs, list):
            raise _err("tiene que ser una lista", "combinaciones")
        nombres: set[str] = set()
        for k, c in enumerate(combs):
            ruta = f"combinaciones[{k}]"
            if not isinstance(c, dict):
                raise _err("tiene que ser un objeto", ruta)
            for clave in c:
                if clave not in ("nombre", "factores", "estado"):
                    raise _err("clave desconocida", f"{ruta}.{clave}")
            for clave in ("nombre", "factores"):
                if clave not in c:
                    raise _err("falta esta clave", f"{ruta}.{clave}")
            nombre = c["nombre"]
            if not isinstance(nombre, str) or not nombre.strip() or len(nombre) > MAX_NOMBRE:
                raise _err(
                    f"tiene que ser un texto de 1 a {MAX_NOMBRE} caracteres", f"{ruta}.nombre"
                )
            if nombre in CASOS:
                raise _err("no puede llamarse como un caso", f"{ruta}.nombre")
            if nombre in nombres:
                raise _err("nombre repetido", f"{ruta}.nombre")
            nombres.add(nombre)
            _factores(c["factores"], f"{ruta}.factores", negativos=True)
            if "estado" in c and c["estado"] not in ESTADOS:
                raise _err(f"tiene que ser uno de {ESTADOS}", f"{ruta}.estado")
    if "modal" in d:
        modal = d["modal"]
        if not isinstance(modal, dict):
            raise _err("tiene que ser un objeto", "modal")
        for clave in modal:
            if clave not in ("masa", "n_modos"):
                raise _err("clave desconocida", f"modal.{clave}")
        if "masa" in modal:
            _factores(modal["masa"], "modal.masa", negativos=False)
        if "n_modos" in modal:
            n = modal["n_modos"]
            if not isinstance(n, int) or isinstance(n, bool) or not 1 <= n <= MAX_MODOS:
                raise _err(f"tiene que ser un entero de 1 a {MAX_MODOS}", "modal.n_modos")
    if "extensiones" in d and not isinstance(d["extensiones"], dict):
        raise _err("tiene que ser un objeto", "extensiones")
