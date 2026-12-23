# SPDX-License-Identifier: GPL-3.0-or-later
"""Operaciones de edición por lotes para agentes de IA (``nervi-mcp``).

Un agente arma o cambia un edificio o una estructura de barras con una lista de
operaciones, cada una ``{"operacion": "agregar_columna", ...argumentos}``. Cada
operación es una función de Python que Nervi ya usa en la interfaz:

* en un **edificio**, los métodos de :class:`nervi.fisico.ModeloFisico` (pisos,
  ejes, materiales, secciones, columnas, vigas, losas, muros, huecos, cargas en
  planta, grilla, vigas y
  losas automáticas, mover, copiar, quitar…);
* en una **estructura de barras**, las de :mod:`nervi.edicion` (nudos, barras,
  apoyos, cargas) más casos y combinaciones.

Las operaciones se aplican en orden sobre una copia, y el lote entra entero o no
entra: si una falla, el error dice cuál y por qué, y no cambia nada. Un argumento
puede usar lo que devolvió una operación anterior del mismo lote con ``"$k"`` (el
resultado de la operación ``k``, contando desde 0) o ``"$k[i]"`` (su elemento ``i``
si es una lista): por ejemplo, el ``id`` del piso recién creado. En el edificio,
pisos, materiales y secciones se nombran también por su nombre, que es único
(``piso="Piso 1"``, ``material="H-25"``).

Aquí no hay cálculo: solo se arman los datos, que se validan con
:mod:`nervi.formato` como cualquier edición de la persona.
"""

from __future__ import annotations

import copy
import dataclasses
import inspect
import math
import re
from collections.abc import Callable, Mapping, Sequence
from typing import Any

import numpy as np

from .. import edicion, generacion
from ..fisico import ModeloFisico


class ErrorOperacion(ValueError):
    """Una operación del lote no se pudo aplicar. El mensaje dice cuál y por qué."""


# --- Edificio (modelo físico) ------------------------------------------------------------


def _editar(mf: ModeloFisico, lista: str, id: int, cambios: dict[str, Any]) -> None:
    """Cambia claves de un elemento (``None`` quita una clave opcional)."""
    mf.editar(lista, id, **_objeto(cambios, "cambios"))


def _editar_varios(mf: ModeloFisico, lista: str, ids: list[int], cambios: dict[str, Any]) -> None:
    """Los mismos ``cambios`` en varios elementos de ``lista``: todos o ninguno."""
    mf.editar_varios(lista, ids, **_objeto(cambios, "cambios"))


def _pares(elementos: Sequence[Sequence[Any]]) -> list[tuple[str, int]]:
    try:
        return [(str(lista), int(id)) for lista, id in elementos]
    except (TypeError, ValueError):
        raise ErrorOperacion(
            'elementos es una lista de pares [lista, id], por ejemplo [["vigas", 3]]'
        ) from None


def _mover(mf: ModeloFisico, elementos: list[list[Any]], dx: float, dy: float) -> int:
    """Traslada en planta columnas, vigas, losas, muros, ejes, huecos y cargas (pares
    [lista, id])."""
    return mf.mover(_pares(elementos), dx, dy)


def _copiar(
    mf: ModeloFisico, elementos: list[list[Any]], dx: float, dy: float, veces: int = 1
) -> list[tuple[str, int]]:
    """Copia elementos (pares [lista, id]) trasladados k·(dx, dy), k = 1 … veces."""
    return mf.copiar(_pares(elementos), dx, dy, veces)


def _quitar_varios(mf: ModeloFisico, elementos: list[list[Any]]) -> int:
    """Quita varios elementos (pares [lista, id]) en un paso."""
    return mf.quitar_varios(_pares(elementos))


#: Operaciones del edificio: nombre → función que recibe el modelo físico.
OPERACIONES_EDIFICIO: dict[str, Callable[..., Any]] = {
    "agregar_piso": ModeloFisico.agregar_piso,
    "agregar_eje": ModeloFisico.agregar_eje,
    "agregar_grilla": generacion.agregar_grilla,
    "agregar_material": ModeloFisico.agregar_material,
    "agregar_seccion": ModeloFisico.agregar_seccion,
    "agregar_columna": ModeloFisico.agregar_columna,
    "agregar_viga": ModeloFisico.agregar_viga,
    "agregar_losa": ModeloFisico.agregar_losa,
    "agregar_muro": ModeloFisico.agregar_muro,
    "agregar_hueco": ModeloFisico.agregar_hueco,
    "agregar_carga": ModeloFisico.agregar_carga,
    "vigas_automaticas": ModeloFisico.vigas_automaticas,
    "losas_automaticas": ModeloFisico.losas_automaticas,
    "copiar_piso": ModeloFisico.copiar_piso,
    "cambiar_nivel": ModeloFisico.cambiar_nivel,
    "editar": _editar,
    "editar_varios": _editar_varios,
    "mover": _mover,
    "copiar": _copiar,
    "quitar": ModeloFisico.quitar,
    "quitar_varios": _quitar_varios,
    "quitar_piso": ModeloFisico.quitar_piso,
    "fusionar_nudos": ModeloFisico.fusionar_nudos,
}


#: Listas cuyos elementos se pueden nombrar por su nombre en vez de su id: las de
#: nombre único en el formato (``nervi.formato.fisico``), menos los ejes, que
#: ninguna operación referencia.
LISTAS_POR_NOMBRE = ("pisos", "materiales", "secciones")

#: Argumentos que referencian un piso, material o sección. ``"[pisos]"`` es una lista
#: de pisos; ``"tramos"``, los pares (piso, sección) de una columna.
_ARGUMENTOS_REF: dict[str, str] = {
    "piso": "pisos",
    "desde": "pisos",
    "hasta": "pisos",
    "material": "materiales",
    "seccion": "secciones",
    "tramos": "tramos",
}
#: Argumentos de cada operación que se traducen. Las que tienen ``lista`` e ``id``
#: (``editar``, ``quitar``…) traducen además el id si la lista es de
#: :data:`LISTAS_POR_NOMBRE`, y ``editar`` y ``editar_varios`` los ``cambios``.
_REFERENCIAS_EDIFICIO: dict[str, dict[str, str]] = {
    "agregar_columna": {
        k: _ARGUMENTOS_REF[k] for k in ("desde", "hasta", "seccion", "material", "tramos")
    },
    "agregar_viga": {k: _ARGUMENTOS_REF[k] for k in ("piso", "seccion", "material")},
    "agregar_losa": {k: _ARGUMENTOS_REF[k] for k in ("piso", "material")},
    "agregar_muro": {k: _ARGUMENTOS_REF[k] for k in ("desde", "hasta", "material")},
    "agregar_hueco": {"piso": "pisos"},
    "agregar_carga": {"piso": "pisos"},
    "vigas_automaticas": {k: _ARGUMENTOS_REF[k] for k in ("piso", "seccion", "material")},
    "losas_automaticas": {k: _ARGUMENTOS_REF[k] for k in ("piso", "material")},
    "copiar_piso": {"origen": "pisos", "destinos": "[pisos]"},
    "cambiar_nivel": {"piso": "pisos"},
    "quitar_piso": {"piso": "pisos"},
    "editar": {"cambios": "cambios"},
    "editar_varios": {"cambios": "cambios"},
}


def _id_por_nombre(mf: ModeloFisico, lista: str, valor: Any) -> Any:
    """El id del elemento de ``lista`` llamado ``valor``. Un valor que no es texto
    (un id, o lo que dé un error de formato más adelante) pasa tal cual."""
    if not isinstance(valor, str):
        return valor
    elementos = mf.lista(lista)
    for el in elementos:
        if el["nombre"] == valor:
            return int(el["id"])
    hay = ", ".join(repr(el["nombre"]) for el in elementos)
    raise ErrorOperacion(f"no existe {valor!r} en {lista}; hay: {hay or 'ninguno'}")


def _traducir_tramos(mf: ModeloFisico, tramos: Any) -> Any:
    """Los pares ``[piso, seccion]`` o ``{"piso":, "seccion":}`` con nombres a ids."""
    if not isinstance(tramos, list):
        return tramos
    salida: list[Any] = []
    for t in tramos:
        if isinstance(t, Mapping):
            t = dict(t)
            if "piso" in t:
                t["piso"] = _id_por_nombre(mf, "pisos", t["piso"])
            if "seccion" in t:
                t["seccion"] = _id_por_nombre(mf, "secciones", t["seccion"])
        elif isinstance(t, list | tuple) and len(t) == 2:
            t = [_id_por_nombre(mf, "pisos", t[0]), _id_por_nombre(mf, "secciones", t[1])]
        salida.append(t)
    return salida


def _traducir(mf: ModeloFisico, tipo: str, valor: Any) -> Any:
    if tipo == "tramos":
        return _traducir_tramos(mf, valor)
    if tipo == "[pisos]":
        if isinstance(valor, list):
            return [_id_por_nombre(mf, "pisos", v) for v in valor]
        return valor
    if tipo == "cambios":
        if not isinstance(valor, Mapping):
            return valor
        return {
            k: _traducir(mf, _ARGUMENTOS_REF[k], v) if k in _ARGUMENTOS_REF else v
            for k, v in valor.items()
        }
    return _id_por_nombre(mf, tipo, valor)


def _nombres_a_ids(mf: ModeloFisico, operacion: str, argumentos: dict[str, Any]) -> dict[str, Any]:
    """Cambia los nombres de pisos, materiales y secciones de los argumentos por sus
    ids, sobre el modelo tal como quedó después de las operaciones anteriores del lote
    (así se nombra algo creado en el mismo lote)."""
    salida = dict(argumentos)
    for nombre, tipo in _REFERENCIAS_EDIFICIO.get(operacion, {}).items():
        if nombre in salida:
            salida[nombre] = _traducir(mf, tipo, salida[nombre])
    lista = salida.get("lista")
    if isinstance(lista, str) and lista in LISTAS_POR_NOMBRE:
        if "id" in salida:
            salida["id"] = _id_por_nombre(mf, lista, salida["id"])
        if isinstance(salida.get("ids"), list):
            salida["ids"] = [_id_por_nombre(mf, lista, v) for v in salida["ids"]]
    if operacion == "quitar_varios" and isinstance(salida.get("elementos"), list):
        salida["elementos"] = [
            [par[0], _id_por_nombre(mf, par[0], par[1])]
            if isinstance(par, list | tuple) and len(par) == 2 and par[0] in LISTAS_POR_NOMBRE
            else par
            for par in salida["elementos"]
        ]
    return salida


def aplicar_edificio(fisico: dict, operaciones: Sequence[Any]) -> tuple[dict, list[Any]]:
    """Aplica el lote a una copia de ``fisico.json``. Devuelve los datos nuevos y lo
    que devolvió cada operación (ids creados, cantidades). Lanza
    :class:`ErrorOperacion` si alguna falla; ``fisico`` no cambia nunca.

    Pisos, materiales y secciones se pueden nombrar por su nombre (único en el
    edificio) o por su id; los nombres se traducen antes de aplicar cada operación,
    así vale el de algo creado antes en el mismo lote."""
    mf = ModeloFisico.desde_json(fisico)
    resultados = _aplicar(OPERACIONES_EDIFICIO, mf, operaciones, _nombres_a_ids)
    return mf.a_json(), resultados


# --- Estructura de barras (modelo.json) ----------------------------------------------


def _id_caso(modelo: dict, caso: int | str) -> int:
    """El id del caso por nombre (lo crea si no existe) o por id."""
    if isinstance(caso, int) and not isinstance(caso, bool):
        if not any(c["id"] == caso for c in modelo.get("casos", [])):
            raise ErrorOperacion(f"no existe el caso con id {caso}")
        return caso
    return edicion.caso(modelo, str(caso))


def _b_agregar_nudo(modelo: dict, x: float, y: float) -> int:
    """Nudo en (x, y); si cae sobre una barra la parte; si ya hay uno ahí, lo usa."""
    return edicion.agregar_nudo(modelo, (float(x), float(y)))


def _b_agregar_barra(
    modelo: dict,
    a: list[float],
    b: list[float],
    E: float | None = None,
    A: float | None = None,
    I: float | None = None,
) -> list[int]:
    """Barra de a=[x, y] a b=[x, y] con E, A e I (sin ellos, los de la interfaz).
    Usa o crea los nudos de los extremos y se parte en los nudos por los que pasa."""
    propiedades = edicion.propiedades_por_omision(modelo["unidades"])
    for clave, valor in (("E", E), ("A", A), ("I", I)):
        if valor is not None:
            propiedades[clave] = float(valor)
    return edicion.agregar_barra(modelo, a, b, propiedades)


def _b_partir_barra(modelo: dict, barra: int, nudo: int) -> list[int]:
    """Parte la barra en un nudo que está sobre ella."""
    return list(edicion.partir_barra(modelo, barra, nudo))


def _b_poner_apoyo(modelo: dict, nudo: int, tipo: str | None) -> None:
    """Apoyo en el nudo: empotrado, articulado, movil_x o movil_y (null lo quita)."""
    if tipo is not None and tipo not in edicion.APOYOS:
        raise ErrorOperacion(f"tipo de apoyo {tipo!r}; válidos {', '.join(edicion.APOYOS)}")
    edicion.poner_apoyo(modelo, nudo, tipo)


def _b_agregar_caso(modelo: dict, nombre: str) -> int:
    """Caso de carga (D, L, W…); si ya existe devuelve su id."""
    return edicion.caso(modelo, nombre)


def _b_carga_nudo(
    modelo: dict, caso: int | str, nudo: int, fx: float = 0.0, fy: float = 0.0, mz: float = 0.0
) -> None:
    """Carga en el nudo (ejes globales) en el caso (nombre o id)."""
    edicion.agregar_carga_nodal(modelo, _id_caso(modelo, caso), nudo, fx, fy, mz)


def _b_carga_barra(modelo: dict, caso: int | str, barra: int, carga: dict[str, Any]) -> None:
    """Carga en la barra en el caso (nombre o id); ``carga`` como en modelo.json
    (por ejemplo {"tipo": "uniforme", "ejes": "global", "qy": -20})."""
    edicion.agregar_carga_barra(modelo, _id_caso(modelo, caso), barra, _objeto(carga, "carga"))


def _b_combinacion(modelo: dict, nombre: str, factores: dict[str, float]) -> None:
    """Agrega o reemplaza la combinación ``nombre`` con sus factores {caso: factor}."""
    factores = {str(k): float(v) for k, v in _objeto(factores, "factores").items()}
    lista = [c for c in modelo.setdefault("combinaciones", []) if c["nombre"] != nombre]
    lista.append({"nombre": nombre, "factores": factores})
    modelo["combinaciones"] = lista


def _b_quitar_combinacion(modelo: dict, nombre: str) -> None:
    """Quita la combinación ``nombre``."""
    antes = modelo.get("combinaciones", [])
    despues = [c for c in antes if c["nombre"] != nombre]
    if len(despues) == len(antes):
        raise ErrorOperacion(f"no existe la combinación {nombre!r}")
    modelo["combinaciones"] = despues


def _b_editar(modelo: dict, lista: str, id: int, cambios: dict[str, Any]) -> None:
    """Cambia claves de un nudo o una barra (``lista`` ``nudos`` o ``barras``), como
    en modelo.json (x, y; E, A, I, articulaciones…). ``None`` quita una clave."""
    if lista not in ("nudos", "barras"):
        raise ErrorOperacion("se editan nudos o barras")
    cambios = _objeto(cambios, "cambios")
    if "id" in cambios:
        raise ErrorOperacion("el id no se cambia")
    el = next((e for e in modelo[lista] if e["id"] == id), None)
    if el is None:
        raise ErrorOperacion(f"no existe {id} en {lista}")
    for clave, valor in cambios.items():
        if valor is None:
            el.pop(clave, None)
        else:
            el[clave] = valor


def _b_quitar_barra(modelo: dict, barra: int) -> None:
    """Quita la barra y sus cargas (los nudos quedan)."""
    if not any(b["id"] == barra for b in modelo["barras"]):
        raise ErrorOperacion(f"no existe la barra {barra}")
    edicion.quitar_barra(modelo, barra)


def _b_quitar_nudo(modelo: dict, nudo: int) -> None:
    """Quita el nudo con sus barras, su apoyo y sus cargas."""
    if not any(n["id"] == nudo for n in modelo["nudos"]):
        raise ErrorOperacion(f"no existe el nudo {nudo}")
    edicion.quitar_nudo(modelo, nudo)


#: Operaciones de la estructura de barras: nombre → función que recibe ``modelo.json``.
OPERACIONES_BARRAS: dict[str, Callable[..., Any]] = {
    "agregar_nudo": _b_agregar_nudo,
    "agregar_barra": _b_agregar_barra,
    "partir_barra": _b_partir_barra,
    "poner_apoyo": _b_poner_apoyo,
    "agregar_caso": _b_agregar_caso,
    "agregar_carga_nudo": _b_carga_nudo,
    "agregar_carga_barra": _b_carga_barra,
    "poner_combinacion": _b_combinacion,
    "quitar_combinacion": _b_quitar_combinacion,
    "editar": _b_editar,
    "quitar_barra": _b_quitar_barra,
    "quitar_nudo": _b_quitar_nudo,
}


def aplicar_barras(modelo: dict, operaciones: Sequence[Any]) -> tuple[dict, list[Any]]:
    """Como :func:`aplicar_edificio`, sobre una copia de ``modelo.json``."""
    nuevo = copy.deepcopy(modelo)
    resultados = _aplicar(OPERACIONES_BARRAS, nuevo, operaciones)
    return nuevo, resultados


# --- Motor de lotes ------------------------------------------------------------------

_REFERENCIA = re.compile(r"^\$(\d+)(?:\[(\d+)\])?$")


def _objeto(valor: Any, nombre: str) -> dict[str, Any]:
    if not isinstance(valor, Mapping):
        raise ErrorOperacion(f"{nombre} tiene que ser un objeto")
    return dict(valor)


def _resolver(valor: Any, previos: list[Any]) -> Any:
    """Cambia ``"$k"`` y ``"$k[i]"`` por lo que devolvieron las operaciones anteriores."""
    if isinstance(valor, str):
        m = _REFERENCIA.match(valor)
        if m is None:
            return valor
        k = int(m.group(1))
        if k >= len(previos):
            raise ErrorOperacion(f"{valor} se refiere a una operación que todavía no se hizo")
        r = previos[k]
        if m.group(2) is not None:
            i = int(m.group(2))
            if not isinstance(r, list | tuple) or i >= len(r):
                raise ErrorOperacion(f"{valor}: la operación {k} no devolvió esa posición")
            r = r[i]
        return copy.deepcopy(r)
    if isinstance(valor, list):
        return [_resolver(v, previos) for v in valor]
    if isinstance(valor, dict):
        return {k: _resolver(v, previos) for k, v in valor.items()}
    return valor


def _aplicar(
    catalogo: Mapping[str, Callable[..., Any]],
    destino: Any,
    operaciones: Sequence[Any],
    preparar: Callable[[Any, str, dict[str, Any]], dict[str, Any]] | None = None,
) -> list[Any]:
    """Aplica cada operación en orden. ``preparar(destino, nombre, argumentos)``, si
    se da, ajusta los argumentos (ya con las referencias ``"$k"`` resueltas) antes de
    llamar a la operación."""
    from ..formato import FormatoError

    if isinstance(operaciones, str | bytes) or not isinstance(operaciones, Sequence):
        raise ErrorOperacion("operaciones tiene que ser una lista")
    if not operaciones:
        raise ErrorOperacion("la lista de operaciones está vacía")
    resultados: list[Any] = []
    for k, op in enumerate(operaciones):
        if not isinstance(op, Mapping):
            raise ErrorOperacion(f"operación {k}: tiene que ser un objeto")
        argumentos = dict(op)
        nombre = argumentos.pop("operacion", None)
        funcion = catalogo.get(nombre) if isinstance(nombre, str) else None
        if funcion is None:
            raise ErrorOperacion(
                f"operación {k}: {nombre!r} no existe; válidas: {', '.join(catalogo)}"
            )
        try:
            argumentos = _resolver(argumentos, resultados)
            if preparar is not None:
                argumentos = preparar(destino, nombre, argumentos)
            firma = inspect.signature(funcion)
            firma.bind(destino, **argumentos)
        except ErrorOperacion as e:
            raise ErrorOperacion(f"operación {k} ({nombre}): {e}") from None
        except TypeError as e:
            raise ErrorOperacion(
                f"operación {k} ({nombre}): argumentos que no corresponden ({e}). "
                f"Se usa {nombre}{firma_publica(funcion)}"
            ) from None
        try:
            resultados.append(a_json(funcion(destino, **argumentos)))
        except (ErrorOperacion, FormatoError, KeyError, ValueError, TypeError, IndexError) as e:
            texto = e.args[0] if isinstance(e, KeyError) and e.args else e
            raise ErrorOperacion(f"operación {k} ({nombre}): {texto}") from None
    return resultados


def firma_publica(funcion: Callable[..., Any]) -> str:
    """``(punto, desde, hasta, seccion, material, nombre=None, …)`` sin el primer
    parámetro (el modelo) ni anotaciones, para las descripciones."""
    partes = []
    for i, p in enumerate(inspect.signature(funcion).parameters.values()):
        if i == 0 or p.kind is inspect.Parameter.VAR_KEYWORD:
            continue
        partes.append(p.name if p.default is inspect.Parameter.empty else f"{p.name}={p.default!r}")
    return "(" + ", ".join(partes) + ")"


def catalogo_texto(catalogo: Mapping[str, Callable[..., Any]]) -> str:
    """Una línea por operación con su firma, para la descripción de la herramienta."""
    return "\n".join(f"- {nombre}{firma_publica(f)}" for nombre, f in catalogo.items())


# --- Resultados a JSON -----------------------------------------------------------------

#: Propiedades que se suman al pasar un resultado de diseño a JSON.
_PROPIEDADES = ("descripcion", "relacion", "cumple")


def a_json(valor: Any) -> Any:
    """Pasa resultados de Nervi (dataclasses, arreglos de NumPy, tuplas) a JSON sin
    redondear. Un número que no es finito queda como texto (``"inf"``), porque JSON
    no lo admite."""
    if isinstance(valor, bool) or valor is None or isinstance(valor, str):
        return valor
    if isinstance(valor, int | np.integer):
        return int(valor)
    if isinstance(valor, float | np.floating):
        x = float(valor)
        return x if math.isfinite(x) else str(x)
    if isinstance(valor, np.ndarray):
        return a_json(valor.tolist())
    if dataclasses.is_dataclass(valor) and not isinstance(valor, type):
        salida = {f.name: a_json(getattr(valor, f.name)) for f in dataclasses.fields(valor)}
        for nombre in _PROPIEDADES:
            if isinstance(getattr(type(valor), nombre, None), property):
                salida[nombre] = a_json(getattr(valor, nombre))
        return salida
    if isinstance(valor, Mapping):
        return {str(k): a_json(v) for k, v in valor.items()}
    if isinstance(valor, list | tuple | set | frozenset):
        return [a_json(v) for v in valor]
    raise TypeError(f"no se puede pasar a JSON un {type(valor).__name__}")
