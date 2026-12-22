# SPDX-License-Identifier: GPL-3.0-or-later
"""Módulo ``proyecto`` del formato ``.nrv`` (``proyecto.json``, versión 2).

Guarda los datos que identifican el proyecto y salen en la carátula de la
memoria: nombre, ubicación, comitente, autor, fecha y revisión. Son textos libres
y todos opcionales. Desde la versión 2 (U10), también los capítulos que se quitan
de la memoria en la etapa *Memoria* (``memoria.excluir``). Ver
``docs/formato-nrv.md`` §4d.

>>> d = nuevo()
>>> d["datos"]
{}
>>> validar({"datos": {"nombre": "Edificio Sur", "revision": "B"}})
>>> validar({"datos": {}, "memoria": {"excluir": ["modelo", "resultados"]}})
"""

from __future__ import annotations

import copy

from .errores import FormatoError

MIEMBRO = "proyecto.json"
#: Clave de cada dato y su nombre en la carátula de la memoria, en orden.
CAMPOS = {
    "nombre": "Proyecto",
    "ubicacion": "Ubicación",
    "comitente": "Comitente",
    "autor": "Autor",
    "fecha": "Fecha",
    "revision": "Revisión",
}
MAX_CARACTERES = 500
#: Capítulos de la memoria que se pueden quitar (``memoria.excluir``): los del pórtico
#: plano (``nervi.memoria.CAPITULOS`` y los de diseño y dinámica) y los del edificio
#: (``nervi.memoria.edificio.CAPITULOS_EDIFICIO``).
CAPITULOS = (
    "alcance",
    "geometria",
    "materiales",
    "cargas",
    "combinaciones",
    "modelo",
    "resultados",
    "envolvente",
    "dinamica",
    "diseno",
    "dimensionamiento",
)

_DEFECTO: dict = {"datos": {}}


def nuevo() -> dict:
    """Sin datos: la memoria usa el nombre del archivo como nombre del proyecto."""
    return copy.deepcopy(_DEFECTO)


def _err(motivo: str, ruta: str) -> FormatoError:
    return FormatoError(motivo, MIEMBRO, ruta)


def validar(d: dict) -> None:
    """Valida ``proyecto.json``. Lanza :class:`FormatoError` con la ruta del error."""
    if not isinstance(d, dict):
        raise _err("tiene que ser un objeto", "")
    for clave in d:
        if clave not in ("datos", "memoria", "extensiones"):
            raise _err("clave desconocida", clave)
    if "datos" not in d:
        raise _err("falta esta clave", "datos")
    datos = d["datos"]
    if not isinstance(datos, dict):
        raise _err("tiene que ser un objeto", "datos")
    for clave, valor in datos.items():
        if clave not in CAMPOS:
            raise _err(f"clave desconocida; válidas {tuple(CAMPOS)}", f"datos.{clave}")
        if not isinstance(valor, str):
            raise _err("tiene que ser un texto", f"datos.{clave}")
        if len(valor) > MAX_CARACTERES:
            raise _err(f"tiene más de {MAX_CARACTERES} caracteres", f"datos.{clave}")
    if "memoria" in d:
        _validar_memoria(d["memoria"])
    if "extensiones" in d and not isinstance(d["extensiones"], dict):
        raise _err("tiene que ser un objeto", "extensiones")


def _validar_memoria(m: object) -> None:
    if not isinstance(m, dict):
        raise _err("tiene que ser un objeto", "memoria")
    for clave in m:
        if clave != "excluir":
            raise _err("clave desconocida; válidas ('excluir',)", f"memoria.{clave}")
    excluir = m.get("excluir", [])
    if not isinstance(excluir, list):
        raise _err("tiene que ser una lista", "memoria.excluir")
    for k, c in enumerate(excluir):
        if c not in CAPITULOS:
            raise _err(f"capítulo desconocido; válidos {CAPITULOS}", f"memoria.excluir[{k}]")
    if len(set(excluir)) != len(excluir):
        raise _err("tiene capítulos repetidos", "memoria.excluir")


def excluidos(d: dict | None) -> list[str]:
    """Los capítulos que se quitan de la memoria (vacío si no hay ninguno)."""
    return list((d or {}).get("memoria", {}).get("excluir", []))


def con_excluidos(d: dict | None, excluir: list[str]) -> dict | None:
    """``proyecto.json`` con ``memoria.excluir`` cambiado; ``None`` si queda sin nada
    (así un proyecto sin datos ni capítulos quitados no tiene el módulo). Lanza
    :class:`FormatoError` si ``excluir`` no es válido."""
    _validar_memoria({"excluir": list(excluir)})
    nuevo_d = copy.deepcopy(d) if d is not None else nuevo()
    orden = [c for c in CAPITULOS if c in excluir]
    if orden:
        nuevo_d["memoria"] = {"excluir": orden}
    else:
        nuevo_d.pop("memoria", None)
    if not nuevo_d["datos"] and "memoria" not in nuevo_d and "extensiones" not in nuevo_d:
        return None
    return nuevo_d


def para_caratula(d: dict | None) -> dict[str, str]:
    """Los datos cargados, con el nombre que llevan en la carátula de la memoria."""
    datos = (d or {}).get("datos", {})
    return {CAMPOS[k]: datos[k].strip() for k in CAMPOS if datos.get(k, "").strip()}
