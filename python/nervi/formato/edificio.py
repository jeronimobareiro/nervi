# SPDX-License-Identifier: GPL-3.0-or-later
"""Módulo ``edificio`` del formato ``.nrv`` (``edificio.json``, versión 4).

Guarda cómo se calcula el modelo generado desde el edificio (tarea C4, #74 y #21
en 3D): las **combinaciones** propias del edificio y los datos del **análisis
modal**. Va aparte de ``fisico.json`` (lo que es el edificio) y de
``modelo.json`` (el pórtico plano). Todo es opcional: sin ``combinaciones`` se
usan las de la norma de cargas del proyecto y sin ``modal``, la masa que indica
esa norma y 12 modos (``docs/formato-nrv.md`` §4g). La versión 2 admite en las
combinaciones y en la masa los casos ``Lr``, ``S``, ``H``, ``Wx`` y ``Wy`` (#150). La
versión 3 suma ``analisis``: si las combinaciones se resuelven con segundo orden P-Δ.
La versión 4 suma ``sismo`` (C11, #81): el sismo de diseño por análisis modal
espectral de ASCE 7-16, que entra en las combinaciones como el caso ``E``.

>>> validar({"combinaciones": [{"nombre": "1.2D+1.6L", "factores": {"D": 1.2, "L": 1.6}}]})
>>> validar({"modal": {"masa": {"D": 1.0, "L": 0.25}, "n_modos": 6}})
>>> validar({"analisis": {"segundo_orden": True}})
>>> segundo_orden({"analisis": {"segundo_orden": True}}), segundo_orden({})
(True, False)
>>> validar({"sismo": {"norma": "ASCE 7-16", "SDS": 1.0, "SD1": 0.6, "TL": 8.0,
...     "R": 8.0, "Cd": 5.5}})
"""

from __future__ import annotations

import copy
import math

from .errores import FormatoError

MIEMBRO = "edificio.json"
#: Casos de carga del modelo generado desde el edificio (``nervi.idealizacion.CASOS``).
CASOS = ("D", "L", "Lr", "S", "H", "Wx", "Wy")
#: El sismo de diseño en las combinaciones (no es un caso del modelo: no tiene cargas).
CASO_SISMO = "E"
ESTADOS = ("resistencia", "servicio")
#: Normas con sismo de diseño en Nervi y los datos del sismo.
NORMAS_SISMO = ("ASCE 7-16",)
DIRECCIONES_SISMO = ("X", "Y")
REGLAS_SISMO = ("100-30", "SRSS")
COMBINACIONES_MODALES = ("CQC", "SRSS")
_CLAVES_SISMO = (
    "norma", "SDS", "SD1", "TL", "R", "Cd", "Ie", "direcciones", "regla", "combinacion",
    "amortiguamiento", "redundancia", "vertical", "escalado",
)  # fmt: skip
MAX_NOMBRE = 100
MAX_MODOS = 1000

_DEFECTO: dict = {}


def nuevo() -> dict:
    """Sin datos propios: combinaciones de la norma y masa por defecto."""
    return copy.deepcopy(_DEFECTO)


def _err(motivo: str, ruta: str) -> FormatoError:
    return FormatoError(motivo, MIEMBRO, ruta)


def segundo_orden(d: dict) -> bool:
    """Si las combinaciones del edificio se resuelven con segundo orden P-Δ (sin la
    clave, no: análisis lineal)."""
    return bool(d.get("analisis", {}).get("segundo_orden", False))


def con_segundo_orden(d: dict, activo: bool) -> dict:
    """Copia de ``d`` con ``analisis.segundo_orden`` en ``activo``. Apagado no se
    escribe: un ``edificio.json`` sin la clave es el análisis lineal de siempre."""
    nuevo = copy.deepcopy(d)
    analisis = {k: v for k, v in nuevo.pop("analisis", {}).items() if k != "segundo_orden"}
    if activo:
        analisis["segundo_orden"] = True
    if analisis:
        nuevo["analisis"] = analisis
    return nuevo


def sismo(d: dict) -> dict | None:
    """Los datos del sismo de diseño (``sismo``), o ``None`` si el edificio no tiene."""
    s = d.get("sismo")
    return copy.deepcopy(s) if s is not None else None


def _es_numero(v: object) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _factores(f: object, ruta: str, *, negativos: bool, sismo: bool = False) -> None:
    if not isinstance(f, dict) or not f:
        raise _err("tiene que ser un objeto con al menos un caso", ruta)
    validos = (*CASOS, CASO_SISMO) if sismo else CASOS
    for caso, v in f.items():
        if caso == CASO_SISMO and not sismo and negativos:
            raise _err("el sismo E va con los datos del sismo (clave sismo)", f"{ruta}.{caso}")
        if caso not in validos:
            raise _err(f"caso desconocido; válidos {validos}", f"{ruta}.{caso}")
        if not _es_numero(v):
            raise _err("tiene que ser un número finito", f"{ruta}.{caso}")
        if not negativos and v < 0:
            raise _err("no puede ser negativo", f"{ruta}.{caso}")


def validar(d: dict) -> None:
    """Valida ``edificio.json``. Lanza :class:`FormatoError` con la ruta del error."""
    if not isinstance(d, dict):
        raise _err("tiene que ser un objeto", "")
    for clave in d:
        if clave not in ("combinaciones", "modal", "analisis", "sismo", "extensiones"):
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
            if nombre in CASOS or nombre == CASO_SISMO:
                raise _err("no puede llamarse como un caso", f"{ruta}.nombre")
            if nombre in nombres:
                raise _err("nombre repetido", f"{ruta}.nombre")
            nombres.add(nombre)
            _factores(c["factores"], f"{ruta}.factores", negativos=True, sismo="sismo" in d)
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
    if "analisis" in d:
        analisis = d["analisis"]
        if not isinstance(analisis, dict):
            raise _err("tiene que ser un objeto", "analisis")
        for clave in analisis:
            if clave != "segundo_orden":
                raise _err("clave desconocida", f"analisis.{clave}")
        if "segundo_orden" in analisis and not isinstance(analisis["segundo_orden"], bool):
            raise _err("tiene que ser verdadero o falso", "analisis.segundo_orden")
    if "sismo" in d:
        _validar_sismo(d["sismo"])
    if "extensiones" in d and not isinstance(d["extensiones"], dict):
        raise _err("tiene que ser un objeto", "extensiones")


def _positivo(s: dict, clave: str, ruta: str, *, cero: bool = False) -> None:
    v = s[clave]
    if not _es_numero(v) or v < 0 or (v == 0 and not cero):
        raise _err("tiene que ser un número " + ("no negativo" if cero else "positivo"), ruta)


def _validar_sismo(s: object) -> None:
    """Valida ``sismo``: los parámetros del espectro de ASCE 7-16 (§11.4.6), del
    sistema (``R``, ``Cd``, ``Ie``) y del análisis modal espectral (§12.9.1)."""
    if not isinstance(s, dict):
        raise _err("tiene que ser un objeto", "sismo")
    for clave in s:
        if clave not in _CLAVES_SISMO:
            raise _err("clave desconocida", f"sismo.{clave}")
    for clave in ("norma", "SDS", "SD1", "TL", "R", "Cd"):
        if clave not in s:
            raise _err("falta esta clave", f"sismo.{clave}")
    if s["norma"] not in NORMAS_SISMO:
        raise _err(f"tiene que ser una de {NORMAS_SISMO}", "sismo.norma")
    for clave in ("SDS", "SD1", "TL", "R", "Cd", "Ie", "redundancia"):
        if clave in s:
            _positivo(s, clave, f"sismo.{clave}")
    if "direcciones" in s:
        dirs = s["direcciones"]
        if (
            not isinstance(dirs, list)
            or not dirs
            or any(x not in DIRECCIONES_SISMO for x in dirs)
            or len(set(dirs)) != len(dirs)
        ):
            raise _err(
                f"tiene que ser una lista sin repetidos de {DIRECCIONES_SISMO}",
                "sismo.direcciones",
            )
    for clave, validos in (("regla", REGLAS_SISMO), ("combinacion", COMBINACIONES_MODALES)):
        if clave in s and s[clave] not in validos:
            raise _err(f"tiene que ser uno de {validos}", f"sismo.{clave}")
    if "amortiguamiento" in s:
        xi = s["amortiguamiento"]
        if not _es_numero(xi) or not 0 < xi < 1:
            raise _err("tiene que ser un número entre 0 y 1", "sismo.amortiguamiento")
    if "vertical" in s and not isinstance(s["vertical"], bool):
        raise _err("tiene que ser verdadero o falso", "sismo.vertical")
    if "escalado" in s:
        e = s["escalado"]
        if not isinstance(e, dict):
            raise _err("tiene que ser un objeto", "sismo.escalado")
        for clave in e:
            if clave not in ("S1", "periodo"):
                raise _err("clave desconocida", f"sismo.escalado.{clave}")
        for clave in ("S1", "periodo"):
            if clave not in e:
                raise _err("falta esta clave", f"sismo.escalado.{clave}")
        _positivo(e, "S1", "sismo.escalado.S1", cero=True)
        periodo = e["periodo"]
        if not isinstance(periodo, dict):
            raise _err("tiene que ser un objeto con el periodo de cada dirección",
                       "sismo.escalado.periodo")  # fmt: skip
        for d in s.get("direcciones", list(DIRECCIONES_SISMO)):
            if d not in periodo:
                raise _err("falta el periodo de esta dirección", f"sismo.escalado.periodo.{d}")
        for d in periodo:
            if d not in DIRECCIONES_SISMO:
                raise _err("dirección desconocida", f"sismo.escalado.periodo.{d}")
            _positivo(periodo, d, f"sismo.escalado.periodo.{d}")
