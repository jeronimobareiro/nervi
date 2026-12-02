# SPDX-License-Identifier: GPL-3.0-or-later
"""Ejecutor de la biblioteca de casos de verificación de ``verification/``.

Cada archivo ``*.toml`` es un caso: un modelo, los resultados esperados con su
tolerancia y la fuente citada. El formato está descrito en
``verification/README.md``. Esta prueba resuelve cada caso con la API Python y
compara cada valor esperado.
"""

from __future__ import annotations

import ast
import math
import operator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pytest

import nervi

try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10
    import tomli as tomllib

DIRECTORIO = Path(__file__).resolve().parent.parent / "verification"
CASOS = sorted(DIRECTORIO.rglob("*.toml"))

TOL_REL = 1e-9
TOL_ABS = 1e-12

_COMPONENTES_NUDO = {"ux": 0, "uy": 1, "rz": 2, "Rx": 0, "Ry": 1, "Mz": 2}
_COMPONENTES_SECCION = ("N", "V", "M", "u", "v")
_COMPONENTES_NUDO_3D = {
    **{k: i for i, k in enumerate(("ux", "uy", "uz", "rx", "ry", "rz"))},
    **{k: i for i, k in enumerate(("Rx", "Ry", "Rz", "Mx", "My", "Mz"))},
}
_COMPONENTES_SECCION_3D = ("N", "Vy", "Vz", "T", "My", "Mz", "u", "v", "w", "rx")
_COMPONENTES_EXTREMO_3D = ("Fx", "Fy", "Fz", "Mx", "My", "Mz")


# --- Expresiones ---------------------------------------------------------------
_BINARIOS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
}
_UNARIOS = {ast.USub: operator.neg, ast.UAdd: operator.pos}
_FUNCIONES = {
    "sqrt": math.sqrt,
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "radianes": math.radians,
    "abs": abs,
}
_CONSTANTES = {"pi": math.pi}


def evaluar(valor: Any, parametros: dict[str, float]) -> float:
    """Convierte un número o una expresión aritmética (texto) en ``float``.

    Las expresiones admiten ``+ - * / **``, paréntesis, los parámetros del caso,
    ``pi`` y las funciones ``sqrt, sin, cos, tan, radianes, abs``. No se usa
    ``eval``: se recorre el árbol sintáctico y se rechaza cualquier otra cosa.
    """
    if isinstance(valor, bool):
        raise ValueError(f"se esperaba un número y se encontró {valor!r}")
    if isinstance(valor, (int, float)):
        return float(valor)
    if not isinstance(valor, str):
        raise ValueError(f"se esperaba un número o una expresión y se encontró {valor!r}")

    def nodo(n: ast.AST) -> float:
        if isinstance(n, ast.Expression):
            return nodo(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return float(n.value)
        if isinstance(n, ast.Name):
            if n.id in parametros:
                return parametros[n.id]
            if n.id in _CONSTANTES:
                return _CONSTANTES[n.id]
            raise ValueError(f"parámetro desconocido {n.id!r} en {valor!r}")
        if isinstance(n, ast.BinOp) and type(n.op) in _BINARIOS:
            return _BINARIOS[type(n.op)](nodo(n.left), nodo(n.right))
        if isinstance(n, ast.UnaryOp) and type(n.op) in _UNARIOS:
            return _UNARIOS[type(n.op)](nodo(n.operand))
        if (
            isinstance(n, ast.Call)
            and isinstance(n.func, ast.Name)
            and n.func.id in _FUNCIONES
            and not n.keywords
        ):
            return float(_FUNCIONES[n.func.id](*(nodo(a) for a in n.args)))
        raise ValueError(f"expresión no permitida en {valor!r}")

    return nodo(ast.parse(valor, mode="eval"))


# --- Casos ---------------------------------------------------------------------
def leer_caso(ruta: Path) -> dict:
    with open(ruta, "rb") as f:
        caso = tomllib.load(f)
    for clave in ("titulo", "fuente", "modelo", "esperado"):
        if clave not in caso:
            raise ValueError(f"{ruta.name}: falta la clave {clave!r}")
    return caso


def parametros_de(caso: dict) -> dict[str, float]:
    """Parámetros en orden: cada uno puede usar los anteriores."""
    salida: dict[str, float] = {}
    for nombre, valor in caso.get("parametros", {}).items():
        salida[nombre] = evaluar(valor, salida)
    return salida


def es_3d(caso: dict) -> bool:
    return caso["modelo"].get("dimension", 2) == 3


def construir_3d(caso: dict, p: dict[str, float]) -> tuple[nervi.Modelo3D, list[int]]:
    """Arma el pórtico espacial de un caso con ``dimension = 3``.

    Devuelve el modelo y los nudos maestros de sus diafragmas, en el orden en
    que se declararon (los esperados los nombran con ``diafragma = k``).
    """

    def num(v: Any) -> float:
        return evaluar(v, p)

    def vector(v: Any) -> tuple[float, float, float]:
        return tuple(num(c) for c in v)

    def brazo(v: Any) -> float | tuple[float, float, float] | None:
        if v is None:
            return None
        return vector(v) if isinstance(v, list) else num(v)

    mod = caso["modelo"]
    m = nervi.Modelo3D()
    for x, y, z in mod["nudos"]:
        m.agregar_nudo(num(x), num(y), num(z))
    for b in mod["barras"]:
        if b.get("biela", False):
            m.agregar_biela(b["i"], b["j"], num(b["E"]), num(b["A"]))
            continue
        m.agregar_barra(
            b["i"],
            b["j"],
            num(b["E"]),
            num(b["G"]),
            num(b["A"]),
            num(b["Iy"]),
            num(b["Iz"]),
            num(b["J"]),
            referencia=vector(b["referencia"]) if "referencia" in b else None,
            articulada_i=b.get("articulada_i", False),
            articulada_j=b.get("articulada_j", False),
            liberaciones=b.get("liberaciones"),
            brazo_i=brazo(b.get("brazo_i")),
            brazo_j=brazo(b.get("brazo_j")),
        )
    gdl = ("ux", "uy", "uz", "rx", "ry", "rz")
    for a in mod.get("apoyos", []):
        m.apoyar(a["nudo"], *(a.get(g, False) for g in gdl))
    for r in mod.get("resortes", []):
        m.resorte(r["nudo"], *(num(r.get(k, 0)) for k in ("kx", "ky", "kz", "krx", "kry", "krz")))
    maestros = [m.diafragma(d["nudos"], d.get("maestro")) for d in mod.get("diafragmas", [])]
    for c in caso.get("cargas", []):
        tipo, nombre = c["tipo"], c["caso"]
        ejes = c.get("ejes", "local")

        def g(k: str, defecto: float = 0.0, c: dict = c) -> float:
            return num(c[k]) if k in c else defecto

        if tipo == "nodal":
            m.carga_nodal(nombre, c["nudo"], *(g(k) for k in ("fx", "fy", "fz", "mx", "my", "mz")))
        elif tipo == "uniforme":
            m.carga_uniforme(nombre, c["barra"], g("qx"), g("qy"), g("qz"), ejes=ejes)
        elif tipo == "puntual":
            m.carga_puntual(nombre, c["barra"], g("a"), g("px"), g("py"), g("pz"), ejes=ejes)
        elif tipo == "trapezoidal":
            fin = num(c["b"]) if "b" in c else None
            m.carga_trapezoidal(
                nombre, c["barra"], vector(c["q1"]), vector(c["q2"]), g("a"), fin, ejes=ejes
            )
        elif tipo == "desplazamiento_impuesto":
            m.desplazamiento_impuesto(nombre, c["nudo"], *(g(k) for k in gdl))
        else:
            raise ValueError(f"tipo de carga 3D desconocido {tipo!r}")
    return m, maestros


def construir(caso: dict, p: dict[str, float]) -> nervi.Modelo:
    def num(v: Any) -> float:
        return evaluar(v, p)

    mod = caso["modelo"]
    m = nervi.Modelo()
    for x, y in mod["nudos"]:
        m.agregar_nudo(num(x), num(y))
    for b in mod["barras"]:
        m.agregar_barra(
            b["i"],
            b["j"],
            num(b["E"]),
            num(b["A"]),
            num(b["I"]),
            articulada_i=b.get("articulada_i", False),
            articulada_j=b.get("articulada_j", False),
        )
    for a in mod.get("apoyos", []):
        m.apoyar(a["nudo"], a.get("ux", False), a.get("uy", False), a.get("rz", False))
    for r in mod.get("resortes", []):
        m.resorte(r["nudo"], num(r.get("kx", 0)), num(r.get("ky", 0)), num(r.get("krz", 0)))
    for c in caso.get("cargas", []):
        tipo, nombre = c["tipo"], c["caso"]
        ejes = c.get("ejes", "local")
        g = {k: num(v) for k, v in c.items() if k not in ("tipo", "caso", "ejes", "nudo", "barra")}
        if tipo == "nodal":
            m.carga_nodal(nombre, c["nudo"], g.get("fx", 0.0), g.get("fy", 0.0), g.get("mz", 0.0))
        elif tipo == "uniforme":
            m.carga_uniforme(nombre, c["barra"], g.get("qx", 0.0), g.get("qy", 0.0), ejes=ejes)
        elif tipo == "puntual":
            m.carga_puntual(
                nombre, c["barra"], g["a"], g.get("px", 0.0), g.get("py", 0.0), ejes=ejes
            )
        elif tipo == "trapezoidal":
            m.carga_trapezoidal(
                nombre,
                c["barra"],
                g.get("qy1", 0.0),
                g.get("qy2", 0.0),
                g.get("a", 0.0),
                g.get("b"),
                g.get("qx1", 0.0),
                g.get("qx2", 0.0),
                ejes=ejes,
            )
        elif tipo == "momento":
            m.carga_momento(nombre, c["barra"], g["a"], g.get("mz", 0.0))
        elif tipo == "termica":
            m.carga_termica(
                nombre,
                c["barra"],
                g["alfa"],
                g.get("dt", 0.0),
                g.get("gradiente", 0.0),
                g.get("h"),
            )
        elif tipo == "desplazamiento_impuesto":
            m.desplazamiento_impuesto(
                nombre, c["nudo"], g.get("ux", 0.0), g.get("uy", 0.0), g.get("rz", 0.0)
            )
        else:
            raise ValueError(f"tipo de carga desconocido {tipo!r}")
    return m


@dataclass
class Comparacion:
    descripcion: str
    calculado: float
    esperado: float
    tolerancia: float

    @property
    def ok(self) -> bool:
        return abs(self.calculado - self.esperado) <= self.tolerancia


def valor_calculado(e: dict, res: nervi.Resultados, p: dict[str, float]) -> float:
    r = res[e["caso"]]
    que, comp = e["que"], e["componente"]
    if que == "reaccion":
        return float(r.reacciones[e["nudo"], _COMPONENTES_NUDO[comp]])
    if que == "desplazamiento":
        return float(r.desplazamientos[e["nudo"], _COMPONENTES_NUDO[comp]])
    if que == "seccion":
        if comp not in _COMPONENTES_SECCION:
            raise ValueError(f"componente de sección desconocida {comp!r}")
        d = r.diagrama(e["barra"])
        return _seccion(e, d, d[comp], p)
    raise ValueError(f"'que' desconocido {que!r} (reaccion, desplazamiento o seccion)")


def _seccion(e: dict, d: dict[str, np.ndarray], valores: np.ndarray, p: dict[str, float]) -> float:
    if "extremo" in e:
        return float(valores.max() if e["extremo"] == "max" else valores.min())
    x = evaluar(e["x"], p)
    cerca = np.flatnonzero(np.isclose(d["x"], x, rtol=0.0, atol=1e-9 * max(1.0, abs(x))))
    if cerca.size == 0:
        raise ValueError(
            f"x = {x} no es una estación del diagrama de la barra {e['barra']}; "
            "ajustá 'estaciones' del caso para que lo sea"
        )
    # En un salto hay dos estaciones: 'izquierda' toma la primera, 'derecha' la última.
    k = cerca[-1] if e.get("lado", "izquierda") == "derecha" else cerca[0]
    return float(valores[k])


def valor_calculado_3d(
    e: dict, res: nervi.Resultados3D, maestros: list[int], p: dict[str, float]
) -> float:
    r = res[e["caso"]]
    que, comp = e["que"], e["componente"]
    if que in ("reaccion", "desplazamiento"):
        nudo = maestros[e["diafragma"]] if "diafragma" in e else e["nudo"]
        arreglo = r.reacciones if que == "reaccion" else r.desplazamientos
        validas = (
            list(_COMPONENTES_NUDO_3D)[6:] if que == "reaccion" else list(_COMPONENTES_NUDO_3D)[:6]
        )
        if comp not in validas:
            raise ValueError(f"componente {comp!r} desconocida para {que!r}: {validas}")
        return float(arreglo[nudo, _COMPONENTES_NUDO_3D[comp]])
    if que == "seccion":
        if comp not in _COMPONENTES_SECCION_3D:
            raise ValueError(f"componente de sección 3D desconocida {comp!r}")
        d = r.diagrama(e["barra"])
        return _seccion(e, d, d[comp], p)
    if que == "fuerza_extremo":
        if comp not in _COMPONENTES_EXTREMO_3D or e.get("en") not in ("i", "j"):
            raise ValueError("fuerza_extremo lleva en = 'i' o 'j' y componente Fx…Mz")
        k = _COMPONENTES_EXTREMO_3D.index(comp) + (6 if e["en"] == "j" else 0)
        return float(r.fuerzas_extremo[e["barra"], k])
    raise ValueError(
        f"'que' desconocido {que!r} (reaccion, desplazamiento, seccion o fuerza_extremo)"
    )


def comparar(caso: dict) -> list[Comparacion]:
    p = parametros_de(caso)
    estaciones = caso.get("estaciones", 11)
    if es_3d(caso):
        modelo, maestros = construir_3d(caso, p)
        res3 = modelo.resolver(n_estaciones=estaciones)

        def calcular(e: dict) -> float:
            return valor_calculado_3d(e, res3, maestros, p)
    else:
        res = construir(caso, p).resolver(n_estaciones=estaciones)

        def calcular(e: dict) -> float:
            return valor_calculado(e, res, p)

    tol_rel = caso.get("tolerancia", TOL_REL)
    tol_abs = caso.get("tolerancia_abs", TOL_ABS)
    salida = []
    for e in caso["esperado"]:
        esperado = evaluar(e["valor"], p)
        calculado = calcular(e)
        rel = e.get("tolerancia", tol_rel)
        absoluta = e.get("tolerancia_abs", tol_abs)
        if "nudo" in e:
            donde = f"nudo {e['nudo']}"
        elif "diafragma" in e:
            donde = f"diafragma {e['diafragma']}"
        else:
            donde = f"barra {e.get('barra')}" + (f", extremo {e['en']}" if "en" in e else "")
        if "x" in e:
            donde += f", x = {e['x']}"
        if "extremo" in e:
            donde += f", {e['extremo']}"
        desc = e.get("descripcion", f"{e['que']} {e['componente']} ({donde})")
        salida.append(Comparacion(desc, calculado, esperado, rel * abs(esperado) + absoluta))
    return salida


# --- Ejemplos de libros ----------------------------------------------------------
LIBROS = DIRECTORIO / "libros"
ESPACIAL = DIRECTORIO / "espacial"
CASOS_LIBROS = sorted(LIBROS.rglob("*.toml"))
CASOS_ESPACIAL = sorted(ESPACIAL.rglob("*.toml"))


def errores_de_referencia(caso: dict, carpeta: Path = LIBROS) -> list[str]:
    """Revisa la tabla ``[referencia]`` de un ejemplo de libro (``verification/README.md``).

    ``datos = "libro"``: el ejemplo está tomado del libro y lleva ``pagina`` y
    ``ejemplo``. ``datos = "propios"``: los datos los eligió quien aportó el caso, se
    resolvió con el método de la sección citada y lleva ``derivacion``, la función de
    ``derivaciones.py`` de la ``carpeta`` del caso que lo resuelve a mano.
    """
    ref = caso.get("referencia")
    if not isinstance(ref, dict):
        return ["falta la tabla [referencia]"]
    errores = [f"falta {c!r}" for c in ("libro", "edicion", "seccion", "datos") if c not in ref]
    datos = ref.get("datos")
    if datos == "libro":
        errores += [f"falta {c!r}" for c in ("pagina", "ejemplo") if c not in ref]
    elif datos == "propios":
        if "derivacion" not in ref:
            errores.append("falta 'derivacion'")
        else:
            funcion = ref["derivacion"].split(",")[-1].strip().removesuffix("()")
            if funcion not in _funciones_de_derivaciones(carpeta):
                errores.append(f"derivaciones.py no define {funcion}()")
    elif datos is not None:
        errores.append(f'\'datos\' tiene que ser "libro" o "propios", no {datos!r}')
    return errores


def _funciones_de_derivaciones(carpeta: Path = LIBROS) -> set[str]:
    ruta = carpeta / "derivaciones.py"
    if not ruta.exists():
        return set()
    arbol = ast.parse(ruta.read_text(encoding="utf-8"))
    return {n.name for n in arbol.body if isinstance(n, ast.FunctionDef)}


# --- Pruebas -------------------------------------------------------------------
def test_hay_casos():
    assert len(CASOS) >= 5


def test_hay_ejemplos_de_libros():
    assert len(CASOS_LIBROS) >= 5


def test_hay_casos_espaciales():
    # Issue #15: ejemplos publicados del pórtico espacial, con parrilla, pórtico de
    # un piso y edificio con diafragma.
    assert len(CASOS_ESPACIAL) >= 4
    assert all(es_3d(leer_caso(r)) for r in CASOS_ESPACIAL)


@pytest.mark.parametrize("ruta", CASOS_LIBROS + CASOS_ESPACIAL, ids=lambda r: r.stem)
def test_referencia_de_libro(ruta: Path):
    errores = errores_de_referencia(leer_caso(ruta), ruta.parent)
    assert not errores, f"{ruta.name}: " + "; ".join(errores)


def test_referencia_incompleta_falla():
    base = {"libro": "Autor, Título", "edicion": "3.ª", "seccion": "cap. 4"}
    assert errores_de_referencia({}) == ["falta la tabla [referencia]"]
    assert errores_de_referencia({"referencia": {**base, "datos": "libro"}}) == [
        "falta 'pagina'",
        "falta 'ejemplo'",
    ]
    assert (
        errores_de_referencia(
            {"referencia": {**base, "datos": "libro", "pagina": 120, "ejemplo": "4.2"}}
        )
        == []
    )
    propios = {**base, "datos": "propios", "derivacion": "derivaciones.py, no_existe()"}
    assert errores_de_referencia({"referencia": propios}) == [
        "derivaciones.py no define no_existe()"
    ]
    assert errores_de_referencia({"referencia": {**base, "datos": "otro"}})


@pytest.mark.parametrize("ruta", CASOS, ids=lambda r: str(r.relative_to(DIRECTORIO)))
def test_caso(ruta: Path):
    fallas = [c for c in comparar(leer_caso(ruta)) if not c.ok]
    assert not fallas, "\n".join(
        f"{c.descripcion}: calculado {c.calculado:.12g}, esperado {c.esperado:.12g}" for c in fallas
    )


@pytest.mark.parametrize("ruta", CASOS[:3] + CASOS_ESPACIAL, ids=lambda r: r.stem)
def test_un_valor_alterado_falla(ruta: Path):
    # Control del propio ejecutor: si se altera un valor esperado, el caso falla.
    # La alteración supera la tolerancia del caso, para que también valga en los
    # ejemplos de libros con tolerancia de 1e-3.
    caso = leer_caso(ruta)
    for e in caso["esperado"]:
        factor = 1 + 10 * max(1e-4, e.get("tolerancia", caso.get("tolerancia", TOL_REL)))
        e["valor"] = f"({e['valor']}) * {factor} + 1e-6"
    assert not any(c.ok for c in comparar(caso))


def test_expresiones():
    p = {"L": 6.0, "q": 10.0}
    assert evaluar("q*L**2/8", p) == pytest.approx(45.0)
    assert evaluar("sqrt(2)*cos(radianes(45))", p) == pytest.approx(1.0)
    for malo in ("__import__('os')", "L.real", "[1]", "x"):
        with pytest.raises(ValueError):
            evaluar(malo, p)
