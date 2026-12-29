# SPDX-License-Identifier: GPL-3.0-or-later
"""Módulo ``fisico`` del formato ``.nrv`` (``fisico.json``, versión 9).

El modelo físico describe el edificio como lo dibuja quien proyecta: pisos con su
nivel, ejes, y vigas, columnas, losas y muros con su sección, material y
contorno (issue #73, Fase 7). La versión 2 suma las cargas de superficie de pisos
y losas y el peso específico de los materiales (issue #78). La versión 3 suma el
vínculo de columnas y muros con la fundación (``apoyo`` y ``resortes``) y las
articulaciones en los extremos de vigas y columnas (tarea C4). La versión 4 suma a
las columnas la sección por tramo (``tramos``), los coeficientes de pandeo
(``pandeo``) y el recubrimiento (``recubrimiento``), la entrada del dimensionamiento
de columnas (Idea 6, tarea U4). La versión 5 suma los casos de carga ``Lr``, ``S``,
``W`` y ``H`` (issue #150): sobrecarga de cubierta (``techo``) y nieve (``nieve``)
de pisos y losas, fuerzas de viento por piso (``viento``) y empuje de suelo sobre
los muros (``empuje``). La versión 6 suma la lista ``huecos``: aberturas en las
losas de un piso (issue #148). La versión 7 suma el punto fijo de las columnas
(``fijo``): el centro, el centro de una cara o una esquina de la sección, que es el
punto que marca ``punto`` y que se mantiene al cambiar la sección o el ángulo (issue
#144). La versión 8 suma la lista ``cargas``: cargas puntuales, lineales y en zonas
dibujadas en la planta de un piso, que se reparten a vigas y muros (U19, issue #78).
La versión 9 suma la lista ``destinos`` (el uso de los locales: vivienda, oficina,
cubierta…, con su sobrecarga) y la clave ``destino`` de pisos y losas (C8, issue #79).
Es independiente de
``modelo.json``, el modelo analítico de barras: el modelo de cálculo se generará
desde el físico (#74). Reglas en ``docs/formato-nrv.md`` §4f.

>>> d = nuevo()
>>> d["unidades"]
{'longitud': 'm'}
>>> validar(d)
"""

from __future__ import annotations

import copy
import math

from .errores import FormatoError

MIEMBRO = "fisico.json"

#: Unidades de longitud de coordenadas y niveles. Secciones y espesores van en mm.
UNIDADES_LONGITUD = ("mm", "cm", "m")
TIPOS_MATERIAL = ("hormigon", "acero")
FORMAS_SECCION = ("rectangular", "circular")
#: Tipos de losa de la versión 1. Los que siguen (nervadas, mixtas con steel deck y
#: pretensadas, decisión del 25/11/2026) suben la versión del módulo al entrar.
TIPOS_LOSA = ("maciza",)
MAX_NOMBRE = 100

#: Listas del módulo, en el orden en que se validan (las referencias van hacia atrás).
LISTAS = (
    "destinos",
    "pisos",
    "ejes",
    "materiales",
    "secciones",
    "columnas",
    "vigas",
    "losas",
    "muros",
    "huecos",
    "cargas",
)

# lista -> (claves obligatorias, claves opcionales)
_CLAVES: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "destinos": (("id", "nombre", "caso"), ("clave", "valor", "reducible")),
    "pisos": (
        ("id", "nombre", "nivel"),
        ("permanente", "sobrecarga", "techo", "nieve", "viento", "destino"),
    ),
    "ejes": (("id", "nombre", "p1", "p2"), ()),
    "materiales": (("id", "nombre", "tipo"), ("fc", "fy", "fu", "E", "peso")),
    "secciones": (("id", "nombre", "forma"), ("b", "h", "d")),
    "columnas": (
        ("id", "punto", "desde", "hasta", "seccion", "material"),
        (
            "nombre",
            "angulo",
            "apoyo",
            "resortes",
            "articulada_base",
            "articulada_cabeza",
            "tramos",
            "pandeo",
            "recubrimiento",
            "fijo",
            "alinear",
        ),
    ),
    "vigas": (
        ("id", "piso", "p1", "p2", "seccion", "material"),
        ("nombre", "articulada_p1", "articulada_p2"),
    ),
    "losas": (
        ("id", "piso", "contorno", "espesor", "material"),
        ("nombre", "tipo", "permanente", "sobrecarga", "techo", "nieve", "destino"),
    ),
    "muros": (
        ("id", "p1", "p2", "desde", "hasta", "espesor", "material"),
        ("nombre", "apoyo", "resortes", "empuje"),
    ),
    "huecos": (("id", "piso", "contorno"), ("nombre",)),
    "cargas": (
        ("id", "piso", "caso", "valor"),
        ("nombre", "punto", "p1", "p2", "contorno", "valor_fin"),
    ),
}
#: Cargas en planta (versión 8, U19): la forma sale de la geometría que tienen.
#: ``punto`` es una fuerza ``valor`` en kN; ``p1`` y ``p2``, una carga lineal de
#: ``valor`` kN/m en ``p1`` a ``valor_fin`` en ``p2`` (si falta, uniforme); ``contorno``,
#: una carga de ``valor`` kN/m² sobre el polígono. ``caso`` es uno de
#: :data:`CARGAS_SUPERFICIE`. Hacia abajo, sin valores negativos.
FORMAS_CARGA = {"puntual": ("punto",), "lineal": ("p1", "p2"), "zona": ("contorno",)}
#: Vínculo con la fundación de una columna o un muro que arranca en la base (versión
#: 3): ``empotrado`` (por omisión) restringe los seis GDL, ``articulado`` las tres
#: traslaciones y ``elastico`` pone resortes con las rigideces de ``resortes``.
APOYOS = ("empotrado", "articulado", "elastico")
#: ``resortes``: ``[kx, ky, kz, krx, kry, krz]`` en ejes globales, en kN/m las
#: traslaciones y kN·m/rad los giros, cualquiera sea la unidad de longitud.
N_RESORTES = 6
#: Articulaciones en los extremos (versión 3): liberan los dos momentos de flexión en
#: ese extremo; el torsor se transmite.
ARTICULACIONES = {
    "columnas": ("articulada_base", "articulada_cabeza"),
    "vigas": ("articulada_p1", "articulada_p2"),
}
#: Datos de la columna para el diseño (versión 4, Idea 6): ``pandeo`` es ``[kx, ky]``,
#: el factor de longitud efectiva para el pandeo alrededor de cada eje de la sección
#: (ACI 318-19 §6.6.4.4.3; ausente, lo decide el diseño), y ``recubrimiento`` el
#: recubrimiento libre hasta el estribo en mm (ausente, el de los criterios de diseño
#: del proyecto). ``tramos`` cambia la sección desde un piso hacia arriba:
#: ``[{"piso": id, "seccion": id}, ...]``; abajo del primer cambio vale ``seccion``.
N_PANDEO = 2
#: _Punto fijo de la columna (versión 7, issue #144): qué punto de la sección está en
#: ``punto``. Clave → ``(u, v)`` en los ejes locales de la sección (``x`` sobre el ancho
#: ``b``, girado ``angulo`` desde X; ``y`` sobre el alto ``h``): el punto está en
#: ``(u·b/2, v·h/2)`` desde el centro. ``"x-"`` es el centro de la cara del lado ``-x``
#: y ``"x+y-"`` la esquina ``+x -y``. En una sección circular las caras y las esquinas
#: son las del cuadrado circunscrito (una esquina deja el círculo tangente a las dos
#: caras de la esquina). Ausente vale ``"centro"``: ``punto`` es el eje de la columna.
#: ``alinear`` dice cómo quedan los tramos de una columna con ``tramos``: ``"fijo"``
#: (por omisión) todos tienen el mismo punto fijo, así que la cara o la esquina sigue
#: a plomo y el eje de cada tramo queda donde su sección lo pone; ``"eje"`` todos
#: tienen el eje del tramo de abajo (el punto fijo vale para la sección de la base).
FIJOS: dict[str, tuple[int, int]] = {
    "centro": (0, 0),
    "x-": (-1, 0),
    "x+": (1, 0),
    "y-": (0, -1),
    "y+": (0, 1),
    "x-y-": (-1, -1),
    "x+y-": (1, -1),
    "x-y+": (-1, 1),
    "x+y+": (1, 1),
}
ALINEAR = ("fijo", "eje")
# Listas cuyos nombres no se pueden repetir (los usan las demás para referirse a ellos
# en los planos). Los elementos sí pueden repetir nombre: la columna C1 de cada piso.
_NOMBRES_UNICOS = ("destinos", "pisos", "ejes", "materiales", "secciones")

_DEFECTO: dict = {"unidades": {"longitud": "m"}, **{lista: [] for lista in LISTAS}}


def nuevo(longitud: str = "m") -> dict:
    """Un modelo físico vacío, con coordenadas y niveles en ``longitud``."""
    d = copy.deepcopy(_DEFECTO)
    d["unidades"]["longitud"] = longitud
    return d


def _err(motivo: str, ruta: str) -> FormatoError:
    return FormatoError(motivo, MIEMBRO, ruta)


def _es_numero(v: object) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _es_id(v: object) -> bool:
    return isinstance(v, int) and not isinstance(v, bool) and v >= 1


def _numero(el: dict, clave: str, ruta: str, positivo: bool = False) -> float:
    v = el[clave]
    if not _es_numero(v):
        raise _err("tiene que ser un número finito", f"{ruta}.{clave}")
    if positivo and v <= 0:
        raise _err("tiene que ser mayor que 0", f"{ruta}.{clave}")
    return float(v)


#: Cargas de superficie de pisos y losas (kN/m², versión 2): ``permanente`` es la
#: permanente que se suma al peso propio de la losa (pisos, contrapiso, cielorraso,
#: tabiques repartidos) y ``sobrecarga`` la de uso. La de la losa reemplaza a la del piso.
#: La versión 5 suma ``techo`` (sobrecarga de cubierta, caso ``Lr``) y ``nieve`` (caso
#: ``S``), con la misma regla (issue #150).
CARGAS_SUPERFICIE = ("permanente", "sobrecarga", "techo", "nieve")
#: ``viento`` de un piso (versión 5, caso ``W``): ``[Fx, Fy]``, las fuerzas horizontales
#: en kN que el viento le da a ese nivel en cada dirección global. Van a los casos
#: ``Wx`` y ``Wy`` del modelo generado, en el nudo maestro del diafragma del piso.
#: ``empuje`` de un muro (versión 5, caso ``H``): ``[p_cabeza, p_base]``, la presión
#: del suelo en kN/m² arriba y abajo del muro, que varía linealmente con la altura.
#: Positiva empuja hacia la izquierda del eje ``p1`` → ``p2`` (el suelo está a la
#: derecha); negativa, hacia la derecha.
N_VIENTO = 2
N_EMPUJE = 2
#: Destinos (versión 9, C8): el uso de un local con su sobrecarga. ``caso`` dice a qué
#: carga de superficie va ``valor`` (kN/m²): ``"sobrecarga"`` (caso ``L``) o ``"techo"``
#: (cubiertas, caso ``Lr``). ``clave`` es la del catálogo de destinos de las normas de
#: cargas (:mod:`nervi.usos`), que da el artículo que se cita; un destino sin
#: ``clave`` es propio del proyecto. Sin ``valor`` el destino todavía no tiene su carga
#: y se ignora. ``reducible`` (por omisión, el del catálogo, o sí) dice si la
#: sobrecarga se puede reducir por área de influencia. Orden para la ``sobrecarga`` y
#: el ``techo`` de una losa: el valor propio de la losa; si no, el de su destino
#: (que da 0 al caso que no es el suyo); si no, el valor del piso; si no, el de su
#: destino (:func:`nervi.reparto.cargas_losa`).
CASOS_DESTINO = ("sobrecarga", "techo")


def _cargas(el: dict, ruta: str) -> None:
    for clave in CARGAS_SUPERFICIE:
        if clave in el:
            if _numero(el, clave, ruta) < 0:
                raise _err("no puede ser negativa", f"{ruta}.{clave}")


def _par(el: dict, clave: str, ruta: str) -> None:
    v = el.get(clave)
    if v is None:
        return
    if not isinstance(v, list) or len(v) != 2 or not all(_es_numero(x) for x in v):
        raise _err("tiene que ser una lista de 2 números finitos", f"{ruta}.{clave}")


def _punto(v: object, ruta: str) -> tuple[float, float]:
    if not isinstance(v, list) or len(v) != 2 or not all(_es_numero(c) for c in v):
        raise _err("tiene que ser un punto [x, y] de números finitos", ruta)
    return (float(v[0]), float(v[1]))


def _referencia(el: dict, clave: str, ids: dict[int, dict], que: str, ruta: str) -> dict:
    v = el[clave]
    if not _es_id(v):
        raise _err("tiene que ser un id entero ≥ 1", f"{ruta}.{clave}")
    if v not in ids:
        raise _err(f"no existe {que} {v}", f"{ruta}.{clave}")
    return ids[v]


_Punto = tuple[float, float]


def _orientacion(a: _Punto, b: _Punto, c: _Punto) -> float:
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _en_segmento(a: _Punto, b: _Punto, p: _Punto) -> bool:
    return min(a[0], b[0]) <= p[0] <= max(a[0], b[0]) and min(a[1], b[1]) <= p[1] <= max(a[1], b[1])


def _se_tocan(a: _Punto, b: _Punto, c: _Punto, d: _Punto) -> bool:
    """Si los segmentos ``ab`` y ``cd`` tienen algún punto en común (prueba exacta
    de orientaciones; Cormen et al., *Introduction to Algorithms*, §33.1)."""
    o1, o2 = _orientacion(c, d, a), _orientacion(c, d, b)
    o3, o4 = _orientacion(a, b, c), _orientacion(a, b, d)
    if ((o1 > 0 and o2 < 0) or (o1 < 0 and o2 > 0)) and (
        (o3 > 0 and o4 < 0) or (o3 < 0 and o4 > 0)
    ):
        return True
    return (
        (o1 == 0 and _en_segmento(c, d, a))
        or (o2 == 0 and _en_segmento(c, d, b))
        or (o3 == 0 and _en_segmento(a, b, c))
        or (o4 == 0 and _en_segmento(a, b, d))
    )


def area_poligono(puntos: list[tuple[float, float]]) -> float:
    """Área con signo de un polígono (fórmula del agrimensor o de Gauss):
    positiva si el contorno va en sentido antihorario."""
    n = len(puntos)
    return 0.5 * sum(
        puntos[k][0] * puntos[(k + 1) % n][1] - puntos[(k + 1) % n][0] * puntos[k][1]
        for k in range(n)
    )


def _contorno(v: object, ruta: str) -> list[tuple[float, float]]:
    if not isinstance(v, list) or len(v) < 3:
        raise _err("tiene que ser una lista de al menos 3 puntos", ruta)
    puntos = [_punto(p, f"{ruta}[{k}]") for k, p in enumerate(v)]
    n = len(puntos)
    if len(set(puntos)) != n:
        raise _err("tiene puntos repetidos (el contorno se cierra solo)", ruta)
    # Polígono simple: lados no consecutivos sin puntos en común.
    for k in range(n):
        a, b = puntos[k], puntos[(k + 1) % n]
        for m in range(k + 2, n):
            if k == 0 and m == n - 1:
                continue
            if _se_tocan(a, b, puntos[m], puntos[(m + 1) % n]):
                raise _err(f"el contorno se corta a sí mismo (lados {k} y {m})", ruta)
    if area_poligono(puntos) == 0:
        raise _err("el contorno no encierra área", ruta)
    return puntos


def _dentro(p: tuple[float, float], poligono: list[tuple[float, float]]) -> bool:
    """¿Está ``p`` dentro del polígono simple ``poligono``? (regla par-impar; los
    puntos justo sobre el borde pueden dar cualquiera de las dos respuestas)."""
    adentro = False
    n = len(poligono)
    for k in range(n):
        (xa, ya), (xb, yb) = poligono[k], poligono[(k + 1) % n]
        if (ya > p[1]) != (yb > p[1]) and p[0] < xa + (p[1] - ya) / (yb - ya) * (xb - xa):
            adentro = not adentro
    return adentro


def se_tocan_poligonos(a: list[tuple[float, float]], b: list[tuple[float, float]]) -> bool:
    """¿Se tocan o se superponen dos polígonos simples? Si ningún lado de uno toca un
    lado del otro, o están separados o uno está entero dentro del otro, y basta con
    mirar un vértice de cada uno."""
    xa, ya = [q[0] for q in a], [q[1] for q in a]
    xb, yb = [q[0] for q in b], [q[1] for q in b]
    if max(xa) < min(xb) or max(xb) < min(xa) or max(ya) < min(yb) or max(yb) < min(ya):
        return False
    na, nb = len(a), len(b)
    for i in range(na):
        for j in range(nb):
            if _se_tocan(a[i], a[(i + 1) % na], b[j], b[(j + 1) % nb]):
                return True
    return _dentro(a[0], b) or _dentro(b[0], a)


def _nombre(el: dict, ruta: str) -> None:
    if "nombre" not in el:
        return
    v = el["nombre"]
    if not isinstance(v, str) or not v.strip():
        raise _err("tiene que ser un texto no vacío", f"{ruta}.nombre")
    if len(v) > MAX_NOMBRE:
        raise _err(f"tiene más de {MAX_NOMBRE} caracteres", f"{ruta}.nombre")


class _Contexto:
    """Lo ya validado de cada lista, para resolver referencias."""

    def __init__(self) -> None:
        self.ids: dict[str, dict[int, dict]] = {lista: {} for lista in LISTAS}
        self.nombres: dict[str, set[str]] = {lista: set() for lista in _NOMBRES_UNICOS}


def _validar_material(el: dict, ruta: str) -> None:
    tipo = el["tipo"]
    if tipo not in TIPOS_MATERIAL:
        raise _err(f"tiene que ser uno de {TIPOS_MATERIAL}", f"{ruta}.tipo")
    propias = {"hormigon": ("fc", "E"), "acero": ("fy", "fu", "E")}[tipo]
    if "peso" in el:
        _numero(el, "peso", ruta, positivo=True)
    for clave in ("fc", "fy", "fu", "E"):
        if clave in el and clave not in propias:
            raise _err(f"no corresponde a un material de tipo {tipo!r}", f"{ruta}.{clave}")
    obligatoria = "fc" if tipo == "hormigon" else "fy"
    if obligatoria not in el:
        raise _err("falta esta clave", f"{ruta}.{obligatoria}")
    for clave in propias:
        if clave in el:
            _numero(el, clave, ruta, positivo=True)
    if "fu" in el and el["fu"] < el["fy"]:
        raise _err("tiene que ser mayor o igual que fy", f"{ruta}.fu")


def _validar_seccion(el: dict, ruta: str) -> None:
    forma = el["forma"]
    if forma not in FORMAS_SECCION:
        raise _err(f"tiene que ser una de {FORMAS_SECCION}", f"{ruta}.forma")
    propias = {"rectangular": ("b", "h"), "circular": ("d",)}[forma]
    for clave in ("b", "h", "d"):
        if clave in el and clave not in propias:
            raise _err(f"no corresponde a una sección {forma}", f"{ruta}.{clave}")
        if clave in propias:
            if clave not in el:
                raise _err("falta esta clave", f"{ruta}.{clave}")
            _numero(el, clave, ruta, positivo=True)


def _vinculo(el: dict, ruta: str) -> None:
    apoyo = el.get("apoyo", "empotrado")
    if apoyo not in APOYOS:
        raise _err(f"tiene que ser uno de {APOYOS}", f"{ruta}.apoyo")
    if apoyo == "elastico":
        if "resortes" not in el:
            raise _err("un apoyo elástico necesita sus 'resortes'", f"{ruta}.resortes")
        k = el["resortes"]
        if not isinstance(k, list) or len(k) != N_RESORTES:
            raise _err(f"tiene que ser una lista de {N_RESORTES} números", f"{ruta}.resortes")
        for i, v in enumerate(k):
            if not _es_numero(v) or v < 0:
                raise _err("tiene que ser un número finito ≥ 0", f"{ruta}.resortes[{i}]")
        if not any(k):
            raise _err("al menos una rigidez tiene que ser mayor que 0", f"{ruta}.resortes")
    elif "resortes" in el:
        raise _err("solo va con 'apoyo': 'elastico'", f"{ruta}.resortes")


def _articulaciones(lista: str, el: dict, ruta: str) -> None:
    for clave in ARTICULACIONES.get(lista, ()):
        if clave in el and not isinstance(el[clave], bool):
            raise _err("tiene que ser true o false", f"{ruta}.{clave}")


def _tramo_vertical(el: dict, ctx: _Contexto, ruta: str) -> None:
    desde = _referencia(el, "desde", ctx.ids["pisos"], "el piso", ruta)
    hasta = _referencia(el, "hasta", ctx.ids["pisos"], "el piso", ruta)
    if hasta["nivel"] <= desde["nivel"]:
        raise _err("el piso 'hasta' tiene que estar más arriba que 'desde'", f"{ruta}.hasta")


def _hormigon(el: dict, ctx: _Contexto, ruta: str) -> None:
    mat = _referencia(el, "material", ctx.ids["materiales"], "el material", ruta)
    if mat["tipo"] != "hormigon":
        raise _err("tiene que ser un material de hormigón", f"{ruta}.material")


def _datos_columna(el: dict, ctx: _Contexto, ruta: str) -> None:
    """Claves de la versión 4 (``tramos``, ``pandeo`` y ``recubrimiento``) y de la 7
    (``fijo``)."""
    if "fijo" in el and el["fijo"] not in FIJOS:
        raise _err(f"tiene que ser uno de {', '.join(FIJOS)}", f"{ruta}.fijo")
    if "alinear" in el and el["alinear"] not in ALINEAR:
        raise _err(f"tiene que ser uno de {', '.join(ALINEAR)}", f"{ruta}.alinear")
    if "pandeo" in el:
        k = el["pandeo"]
        if not isinstance(k, list) or len(k) != N_PANDEO:
            raise _err(f"tiene que ser una lista de {N_PANDEO} números [kx, ky]", f"{ruta}.pandeo")
        for i, v in enumerate(k):
            if not _es_numero(v) or v <= 0:
                raise _err("tiene que ser un número finito > 0", f"{ruta}.pandeo[{i}]")
    if "recubrimiento" in el:
        _numero(el, "recubrimiento", ruta, positivo=True)
    if "tramos" in el:
        tramos = el["tramos"]
        if not isinstance(tramos, list):
            raise _err("tiene que ser una lista", f"{ruta}.tramos")
        z1 = ctx.ids["pisos"][el["desde"]]["nivel"]
        z2 = ctx.ids["pisos"][el["hasta"]]["nivel"]
        vistos: set[int] = set()
        for k, t in enumerate(tramos):
            rt = f"{ruta}.tramos[{k}]"
            if not isinstance(t, dict):
                raise _err("tiene que ser un objeto", rt)
            for clave in t:
                if clave not in ("piso", "seccion"):
                    raise _err("clave desconocida", f"{rt}.{clave}")
            for clave in ("piso", "seccion"):
                if clave not in t:
                    raise _err("falta esta clave", f"{rt}.{clave}")
            piso = _referencia(t, "piso", ctx.ids["pisos"], "el piso", rt)
            _referencia(t, "seccion", ctx.ids["secciones"], "la sección", rt)
            if not z1 < piso["nivel"] < z2:
                raise _err(
                    "tiene que ser un piso entre 'desde' y 'hasta' de la columna (sin incluirlos)",
                    f"{rt}.piso",
                )
            if t["piso"] in vistos:
                raise _err("piso repetido en los tramos", f"{rt}.piso")
            vistos.add(t["piso"])


def forma_carga(el: dict) -> str:
    """``"puntual"``, ``"lineal"`` o ``"zona"``, según la geometría de la carga."""
    for forma, claves in FORMAS_CARGA.items():
        if claves[0] in el:
            return forma
    raise KeyError("la carga no tiene punto, p1 y p2 ni contorno")


def _validar_carga(el: dict, ctx: _Contexto, ruta: str) -> None:
    _referencia(el, "piso", ctx.ids["pisos"], "el piso", ruta)
    if el["caso"] not in CARGAS_SUPERFICIE:
        raise _err(f"tiene que ser uno de {CARGAS_SUPERFICIE}", f"{ruta}.caso")
    geometria = [c for c in ("punto", "p1", "p2", "contorno") if c in el]
    formas = [f for f, claves in FORMAS_CARGA.items() if sorted(claves) == sorted(geometria)]
    if not formas:
        raise _err("tiene que tener 'punto', 'p1' y 'p2', o 'contorno' (una sola forma)", ruta)
    forma = formas[0]
    if forma == "puntual":
        _punto(el["punto"], f"{ruta}.punto")
    elif forma == "lineal":
        if _punto(el["p1"], f"{ruta}.p1") == _punto(el["p2"], f"{ruta}.p2"):
            raise _err("tiene que ser distinto de p1", f"{ruta}.p2")
    else:
        _contorno(el["contorno"], f"{ruta}.contorno")
    if "valor_fin" in el and forma != "lineal":
        raise _err("solo una carga lineal tiene valor al final", f"{ruta}.valor_fin")
    for clave in ("valor", "valor_fin"):
        if clave in el and _numero(el, clave, ruta) < 0:
            raise _err("no puede ser negativa", f"{ruta}.{clave}")


def dimensiones(seccion: dict) -> tuple[float, float]:
    """Ancho ``b`` y alto ``h`` de una sección en mm; en una circular, el diámetro dos
    veces (el cuadrado circunscrito)."""
    if seccion["forma"] == "circular":
        return float(seccion["d"]), float(seccion["d"])
    return float(seccion["b"]), float(seccion["h"])


def excentricidad(fijo: str, b: float, h: float, angulo: float) -> tuple[float, float]:
    """Vector en planta del punto fijo al centro de una sección de ``b`` por ``h``
    girada ``angulo`` grados, en las unidades de ``b`` y ``h``: el centro está en
    ``punto + excentricidad``. ``(0, 0)`` para ``"centro"``.

    >>> excentricidad("x-y-", 400.0, 300.0, 0.0)
    (200.0, 150.0)
    """
    u, v = FIJOS[fijo]
    if u == 0 and v == 0:
        return (0.0, 0.0)
    lx, ly = -0.5 * u * b, -0.5 * v * h
    a = math.radians(angulo)
    c, s = math.cos(a), math.sin(a)
    return (c * lx - s * ly, s * lx + c * ly)


def excentricidad_columna(
    el: dict, seccion: int, secciones: dict[int, dict], mm: float
) -> tuple[float, float]:
    """Del punto fijo de la columna ``el`` al eje de su tramo de sección ``seccion``, en
    la unidad del modelo (``mm`` es un milímetro en esa unidad). Con ``alinear="eje"``
    vale la de la sección de la base en todos los tramos."""
    fijo = el.get("fijo", "centro")
    if fijo == "centro":
        return (0.0, 0.0)
    if el.get("alinear", "fijo") == "eje":
        seccion = el["seccion"]
    b, h = dimensiones(secciones[seccion])
    return excentricidad(fijo, b * mm, h * mm, el.get("angulo") or 0.0)


def secciones_por_tramo(el: dict, nivel: dict[int, float]) -> list[tuple[float, float, int]]:
    """Tramos de sección constante de la columna ``el``, de abajo hacia arriba:
    ``(z1, z2, seccion)``. ``nivel`` da el nivel de cada piso por ``id``. Dos tramos
    seguidos con la misma sección quedan en uno solo."""
    z1, z2 = nivel[el["desde"]], nivel[el["hasta"]]
    cambios = sorted((nivel[t["piso"]], t["seccion"]) for t in el.get("tramos", ()))
    salida = [(z1, z2, el["seccion"])]
    for z, s in cambios:
        if s == salida[-1][2]:
            continue
        a, _, prev = salida[-1]
        salida[-1] = (a, z, prev)
        salida.append((z, z2, s))
    return salida


def validar_elemento(lista: str, el: dict, ctx: _Contexto, ruta: str) -> None:
    """Valida un elemento de ``lista`` contra lo ya validado en ``ctx`` y lo suma."""
    if not isinstance(el, dict):
        raise _err("tiene que ser un objeto", ruta)
    obligatorias, opcionales = _CLAVES[lista]
    for clave in el:
        if clave not in obligatorias and clave not in opcionales:
            raise _err("clave desconocida", f"{ruta}.{clave}")
    for clave in obligatorias:
        if clave not in el:
            raise _err("falta esta clave", f"{ruta}.{clave}")
    if not _es_id(el["id"]):
        raise _err("tiene que ser un entero ≥ 1", f"{ruta}.id")
    if el["id"] in ctx.ids[lista]:
        raise _err(f"id repetido en {lista}", f"{ruta}.id")
    _nombre(el, ruta)
    if lista in _NOMBRES_UNICOS:
        if el["nombre"] in ctx.nombres[lista]:
            raise _err(f"nombre repetido en {lista}", f"{ruta}.nombre")

    if lista == "destinos":
        if el["caso"] not in CASOS_DESTINO:
            raise _err(f"tiene que ser uno de {CASOS_DESTINO}", f"{ruta}.caso")
        if "clave" in el and (not isinstance(el["clave"], str) or not el["clave"]):
            raise _err("tiene que ser un texto no vacío", f"{ruta}.clave")
        if "valor" in el and _numero(el, "valor", ruta) < 0:
            raise _err("no puede ser negativa", f"{ruta}.valor")
        if "reducible" in el and not isinstance(el["reducible"], bool):
            raise _err("tiene que ser true o false", f"{ruta}.reducible")
    if lista in ("pisos", "losas") and "destino" in el:
        _referencia(el, "destino", ctx.ids["destinos"], "el destino", ruta)
    if lista == "pisos":
        nivel = _numero(el, "nivel", ruta)
        if any(p["nivel"] == nivel for p in ctx.ids["pisos"].values()):
            raise _err("ya hay un piso en este nivel", f"{ruta}.nivel")
        _cargas(el, ruta)
        _par(el, "viento", ruta)
    elif lista == "ejes":
        if _punto(el["p1"], f"{ruta}.p1") == _punto(el["p2"], f"{ruta}.p2"):
            raise _err("tiene que ser distinto de p1", f"{ruta}.p2")
    elif lista == "materiales":
        _validar_material(el, ruta)
    elif lista == "secciones":
        _validar_seccion(el, ruta)
    elif lista == "columnas":
        _punto(el["punto"], f"{ruta}.punto")
        _tramo_vertical(el, ctx, ruta)
        _referencia(el, "seccion", ctx.ids["secciones"], "la sección", ruta)
        _referencia(el, "material", ctx.ids["materiales"], "el material", ruta)
        if "angulo" in el:
            _numero(el, "angulo", ruta)
        _vinculo(el, ruta)
        _articulaciones(lista, el, ruta)
        _datos_columna(el, ctx, ruta)
    elif lista == "vigas":
        _referencia(el, "piso", ctx.ids["pisos"], "el piso", ruta)
        if _punto(el["p1"], f"{ruta}.p1") == _punto(el["p2"], f"{ruta}.p2"):
            raise _err("tiene que ser distinto de p1", f"{ruta}.p2")
        _referencia(el, "seccion", ctx.ids["secciones"], "la sección", ruta)
        _referencia(el, "material", ctx.ids["materiales"], "el material", ruta)
        _articulaciones(lista, el, ruta)
    elif lista == "losas":
        _referencia(el, "piso", ctx.ids["pisos"], "el piso", ruta)
        _contorno(el["contorno"], f"{ruta}.contorno")
        _numero(el, "espesor", ruta, positivo=True)
        _hormigon(el, ctx, ruta)
        if "tipo" in el and el["tipo"] not in TIPOS_LOSA:
            raise _err(f"tiene que ser uno de {TIPOS_LOSA}", f"{ruta}.tipo")
        _cargas(el, ruta)
    elif lista == "huecos":
        _referencia(el, "piso", ctx.ids["pisos"], "el piso", ruta)
        contorno = _contorno(el["contorno"], f"{ruta}.contorno")
        for otro in ctx.ids["huecos"].values():
            if otro["piso"] == el["piso"] and se_tocan_poligonos(
                contorno, [tuple(q) for q in otro["contorno"]]
            ):
                raise _err(
                    f"toca o se superpone con el hueco {otro['id']} del mismo piso "
                    "(unilos en un solo hueco)",
                    f"{ruta}.contorno",
                )
    elif lista == "cargas":
        _validar_carga(el, ctx, ruta)
    elif lista == "muros":
        if _punto(el["p1"], f"{ruta}.p1") == _punto(el["p2"], f"{ruta}.p2"):
            raise _err("tiene que ser distinto de p1", f"{ruta}.p2")
        _tramo_vertical(el, ctx, ruta)
        _numero(el, "espesor", ruta, positivo=True)
        _hormigon(el, ctx, ruta)
        _vinculo(el, ruta)
        _par(el, "empuje", ruta)

    ctx.ids[lista][el["id"]] = el
    if lista in _NOMBRES_UNICOS:
        ctx.nombres[lista].add(el["nombre"])


def contexto(d: dict) -> _Contexto:
    """Valida ``fisico.json`` y devuelve las tablas ``id → elemento`` de cada lista."""
    if not isinstance(d, dict):
        raise _err("tiene que ser un objeto", "")
    for clave in d:
        if clave not in ("unidades", *LISTAS, "extensiones"):
            raise _err("clave desconocida", clave)
    if "unidades" not in d:
        raise _err("falta esta clave", "unidades")
    unidades = d["unidades"]
    if not isinstance(unidades, dict) or set(unidades) != {"longitud"}:
        raise _err("tiene que ser un objeto con la clave 'longitud'", "unidades")
    if unidades["longitud"] not in UNIDADES_LONGITUD:
        raise _err(f"tiene que ser una de {UNIDADES_LONGITUD}", "unidades.longitud")
    ctx = _Contexto()
    for lista in LISTAS:
        elementos = d.get(lista, [])
        if not isinstance(elementos, list):
            raise _err("tiene que ser una lista", lista)
        for k, el in enumerate(elementos):
            validar_elemento(lista, el, ctx, f"{lista}[{k}]")
    if "extensiones" in d and not isinstance(d["extensiones"], dict):
        raise _err("tiene que ser un objeto", "extensiones")
    return ctx


def validar(d: dict) -> None:
    """Valida ``fisico.json``. Lanza :class:`FormatoError` con la ruta del error."""
    contexto(d)
