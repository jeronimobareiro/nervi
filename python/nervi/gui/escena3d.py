# SPDX-License-Identifier: GPL-3.0-or-later
"""Geometría del visor 3D, sin dependencias gráficas (issue #30).

Arma, con ``numpy`` y a partir de ``modelo.json`` y de un ``ResultadoCaso``, todo
lo que dibuja el visor: barras, nudos, apoyos, cargas, diagramas N/V/M y
deformada, en coordenadas globales 3D. ``vista3d`` solo traduce esto a PyVista.
Separarlo permite probar la geometría sin VTK ni pantalla.

Ejes del visor: Z hacia arriba. El pórtico plano (``portico_2d``) vive en el
plano XZ: el nudo ``(x, y)`` del modelo va a ``(x, 0, y)``. Así, el día que el
modelo tenga nudos con ``z`` (Fase 2a, issue #11), la geometría ya se dibuja en
su lugar sin cambiar el visor; solo falta sumar los diagramas en los dos planos
locales de la barra (ver ``ejes_locales``).

Convenciones de dibujo, las mismas que la vista 2D (``docs/convenciones.md``):
el momento positivo tracciona la fibra ``-y`` local y se dibuja de ese lado; N y
V positivos se dibujan del lado ``+y`` local.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import numpy as np
from numpy.typing import ArrayLike

from .. import _core
from ..envolvente import CurvaEnvolvente, EnvolventeEdificio

if TYPE_CHECKING:
    from ..fisico import ModeloFisico
    from ..formato.modelo import Indices
    from ..idealizacion import ModeloCalculo
    from ..modelo import ResultadoCaso
    from ..modelo3d import ResultadoCaso3D, Resultados3D

DIAGRAMAS = {"M": "Momento", "V": "Cortante", "N": "Axil", "D": "Deformada"}
#: lado del eje ``y`` local hacia el que se dibuja el valor positivo
LADO = {"M": -1.0, "V": 1.0, "N": 1.0}
#: altura del diagrama más grande, como fracción del tamaño del modelo
ALTURA_DIAGRAMA = 0.16
#: desplazamiento más grande de la deformada, como fracción del tamaño del modelo
ALTURA_DEFORMADA = 0.10
#: largo de la flecha de la carga más grande, como fracción del tamaño del modelo
LARGO_CARGA = 0.12
#: separación de las ordenadas (rayado) de los diagramas, en metros (Idea 9, estilo A)
PASO_ORDENADAS = 0.5
#: Estilos del visor (Idea 9, decidida el 02/12/2026). Cada barra se dibuja según su
#: estado: las no dimensionadas en A y las ya dimensionadas en B. Hoy se dibuja todo en
#: A; B espera a que la etapa Dimensionamiento diga qué barras están dimensionadas.
ESTILOS = {"A": "Técnico lineal", "B": "Sólido CAD"}


@dataclass
class Barra:
    id: int
    #: índice de la barra en el motor (``Indices.barras``), ``None`` sin calcular
    indice: int | None
    i: int
    j: int
    p_i: np.ndarray
    p_j: np.ndarray
    #: ejes locales en coordenadas globales (filas x, y, z)
    ejes: np.ndarray

    @property
    def largo(self) -> float:
        return float(np.linalg.norm(self.p_j - self.p_i))


@dataclass
class Apoyo:
    nudo: int
    punto: np.ndarray
    tipo: str  # "empotrado", "articulado" o "deslizante"


@dataclass
class Flecha:
    """Carga dibujada como flecha: ``punta`` es el punto de aplicación."""

    punta: np.ndarray
    #: dirección unitaria de la fuerza
    direccion: np.ndarray
    valor: float
    #: carga distribuida (fuerza por unidad de longitud) o concentrada
    distribuida: bool = False
    #: barra de la carga distribuida (para unir sus flechas y rotularla)
    barra: int | None = None


@dataclass
class Relleno:
    """Parte de un diagrama de un solo signo: franja entre el eje de la barra y el
    borde del diagrama (puntos correspondientes, ``(n, 3)`` cada uno)."""

    barra: int
    signo: int
    eje: np.ndarray
    borde: np.ndarray


@dataclass
class Etiqueta:
    punto: np.ndarray
    valor: float


@dataclass
class Escena:
    nudos: dict[int, np.ndarray]
    barras: list[Barra]
    apoyos: list[Apoyo]
    #: tamaño característico del modelo (mayor lado de la caja que lo contiene)
    tamano: float
    cargas: list[Flecha] = field(default_factory=list)
    rellenos: list[Relleno] = field(default_factory=list)
    etiquetas: list[Etiqueta] = field(default_factory=list)
    deformada: list[np.ndarray] = field(default_factory=list)
    #: ordenadas del diagrama (rayado del eje al borde): ``(n, 2, 3)``
    ordenadas: np.ndarray = field(default_factory=lambda: np.zeros((0, 2, 3)))
    #: signo del valor de cada ordenada (``1`` o ``-1``)
    signo_ordenadas: np.ndarray = field(default_factory=lambda: np.zeros(0, dtype=np.int8))
    #: unidades de los rótulos: ``{"f": "kN", "l": "m"}``
    unidades: dict[str, str] = field(default_factory=dict)
    #: ejes de proyecto (edificio): nombre y extremos ``(2, 3)`` a la altura del terreno
    ejes_proyecto: list[tuple[str, np.ndarray]] = field(default_factory=list)
    #: barras ya dimensionadas, que irán en el estilo B (:data:`ESTILOS`); hoy vacío
    dimensionadas: set[int] = field(default_factory=set)
    #: valor del diagrama por unidad de longitud dibujada
    escala_diagrama: float = 0.0
    #: factor de amplificación de la deformada
    amplificacion: float = 0.0
    # --- Solo en el edificio (modelo de cálculo generado, #74) ---
    #: piezas del edificio con volumen: ``(n, 8, 3)``, cuatro esquinas de cada
    #: punta (ver :func:`cajas`); columnas, vigas y muros
    cajas: np.ndarray = field(default_factory=lambda: np.zeros((0, 8, 3)))
    #: etapa Dimensionamiento (U7): color de cada caja según su elemento cumpla, no
    #: cumpla o no tenga diseño; vacío fuera de esa etapa
    colores_cajas: list[str] = field(default_factory=list)
    #: contorno de cada losa, ``(k, 3)``, a la altura de su piso; una losa con huecos
    #: va en piezas convexas que dejan afuera los huecos (#148)
    losas: list[np.ndarray] = field(default_factory=list)
    #: contorno cerrado de cada hueco, ``(k + 1, 3)``, a la altura de su piso
    huecos: list[np.ndarray] = field(default_factory=list)
    #: vista sólida (por defecto, pedido del 26/12/2026): tipo de material de cada caja
    #: y de cada pieza de losa (``"hormigon"``, ``"acero"``), espesor de cada pieza de
    #: losa (en la unidad del modelo) y el elemento del que sale cada caja y cada pieza
    material_cajas: list[str] = field(default_factory=list)
    material_losas: list[str] = field(default_factory=list)
    espesor_losas: list[float] = field(default_factory=list)
    elemento_cajas: list[tuple[str, int]] = field(default_factory=list)
    elemento_losas: list[tuple[str, int]] = field(default_factory=list)
    aristas_losas: list[np.ndarray] = field(default_factory=list)
    #: piezas sólidas con luz y el color de su material; ``False``, la vista alámbrica
    #: del estilo A (piezas translúcidas con aristas finas)
    solida: bool = False
    #: opacidad de las piezas sólidas: 1 al dibujar, menos en Cálculo para que se
    #: vean las barras y los diagramas
    opacidad_piezas: float = 1.0
    #: elementos del edificio elegidos ``(lista, id)``, que en la vista sólida se
    #: pintan en el color de acento
    elegidos: set[tuple[str, int]] = field(default_factory=set)
    #: brazos rígidos: segmento del nudo a la cara, ``(2, 3)`` cada uno
    brazos: list[np.ndarray] = field(default_factory=list)
    #: maestro de cada diafragma y las líneas que lo unen a sus nudos
    maestros: list[tuple[str, np.ndarray]] = field(default_factory=list)
    diafragmas: list[np.ndarray] = field(default_factory=list)
    #: barras que se ven (un pórtico del edificio, :func:`portico`); ``None``, todas
    visibles: set[int] | None = None
    #: barras resaltadas (las del elemento elegido del edificio)
    resaltadas: set[int] = field(default_factory=set)
    #: rótulos ``N1``, ``N2``… junto a los nudos (no en el edificio: son miles)
    rotulos_nudos: bool = True
    #: dibujar los nudos (en el edificio con *Mostrar: Edificio* no se dibujan, pero
    #: siguen en :attr:`nudos` para el encuadre y la grilla)
    ver_nudos: bool = True

    @property
    def centro(self) -> np.ndarray:
        if not self.nudos:
            return np.zeros(3)
        p = np.array(list(self.nudos.values()))
        return (p.min(axis=0) + p.max(axis=0)) / 2

    @property
    def es_plano(self) -> bool:
        """Todos los nudos en el plano XZ (pórtico plano)."""
        return all(abs(p[1]) < 1e-12 for p in self.nudos.values())


def punto_3d(nudo: dict) -> np.ndarray:
    """Coordenadas globales del visor. Sin ``z``, el pórtico plano va al plano XZ."""
    if "z" in nudo:
        return np.array([nudo["x"], nudo["y"], nudo["z"]], dtype=float)
    return np.array([nudo["x"], 0.0, nudo["y"]], dtype=float)


def ejes_locales(p_i: np.ndarray, p_j: np.ndarray, plano: bool = True) -> np.ndarray:
    """Ejes locales ``x, y, z`` de la barra, como filas, en coordenadas globales.

    En el pórtico plano, ``y`` local es ``x`` local girado 90° antihorario en el
    plano del pórtico, igual que en el motor (``docs/convenciones.md``), y ``z``
    local sale del plano. Para barras espaciales se usa por ahora la regla
    habitual (``y`` local horizontal; en barras verticales, sobre el eje Y
    global). El eje de referencia definitivo lo fija la barra 3D (issue #11).
    """
    ex = p_j - p_i
    ex = ex / max(float(np.linalg.norm(ex)), 1e-15)
    if plano:
        # (x, y) del modelo -> (X, Z) del visor; giro antihorario en ese plano
        ey = np.array([-ex[2], 0.0, ex[0]])
    else:
        ref = np.array([0.0, 0.0, 1.0])
        if abs(float(ex @ ref)) > 1 - 1e-9:
            ref = np.array([0.0, 1.0, 0.0])
        ey = np.cross(ref, ex)
        ey /= np.linalg.norm(ey)
    ez = np.cross(ex, ey)
    return np.vstack([ex, ey, ez])


def _vector_global(modelo: dict, x: float, y: float) -> np.ndarray:
    """Vector global ``(x, y)`` del modelo plano en ejes del visor."""
    return np.array([x, 0.0, y])


def geometria(modelo: dict, indices: Indices | None = None) -> Escena:
    """Barras, nudos y apoyos de ``modelo.json``. ``indices`` es el
    ``formato.modelo.Indices`` del último cálculo (para ubicar resultados)."""
    nudos = {n["id"]: punto_3d(n) for n in modelo.get("nudos", [])}
    plano = all("z" not in n for n in modelo.get("nudos", []))
    barras = []
    for b in modelo.get("barras", []):
        if b["i"] not in nudos or b["j"] not in nudos or b["i"] == b["j"]:
            continue
        p_i, p_j = nudos[b["i"]], nudos[b["j"]]
        indice = indices.barras.get(b["id"]) if indices is not None else None
        barras.append(
            Barra(b["id"], indice, b["i"], b["j"], p_i, p_j, ejes_locales(p_i, p_j, plano))
        )
    apoyos = []
    for a in modelo.get("apoyos", []):
        if a["nudo"] not in nudos:
            continue
        if a.get("ux") and a.get("uy") and a.get("rz"):
            tipo = "empotrado"
        elif a.get("ux") and a.get("uy"):
            tipo = "articulado"
        else:
            tipo = "deslizante"
        apoyos.append(Apoyo(a["nudo"], nudos[a["nudo"]], tipo))
    if nudos:
        p = np.array(list(nudos.values()))
        tamano = float(max((p.max(axis=0) - p.min(axis=0)).max(), 1e-9))
    else:
        tamano = 1.0
    return Escena(nudos, barras, apoyos, tamano)


def factores_de(modelo: dict, nombre: str) -> dict[str, float]:
    """Factor de cada caso en el caso o la combinación ``nombre``."""
    for c in modelo.get("combinaciones", []):
        if c["nombre"] == nombre:
            return dict(c["factores"])
    return {nombre: 1.0} if any(c["nombre"] == nombre for c in modelo.get("casos", [])) else {}


def cargas(escena: Escena, modelo: dict, nombre: str) -> list[Flecha]:
    """Flechas de las cargas nodales y en barra del caso o la combinación
    ``nombre``, ya multiplicadas por sus factores y sumadas cuando caen en el
    mismo punto. Las cargas distribuidas se dibujan como una fila de flechas;
    térmicas y momentos no llevan flecha."""
    factores = factores_de(modelo, nombre)
    por_id = {
        c["id"]: factores[c["nombre"]] for c in modelo.get("casos", []) if c["nombre"] in factores
    }
    barras = {b.id: b for b in escena.barras}
    # (punto, vector, distribuida, barra de la distribuida)
    crudas: list[tuple[np.ndarray, np.ndarray, bool, int | None]] = []
    for c in modelo.get("cargas_nodales", []):
        f = por_id.get(c["caso"])
        if f is None or c["nudo"] not in escena.nudos:
            continue
        v = _vector_global(modelo, c.get("fx", 0.0), c.get("fy", 0.0)) * f
        crudas.append((escena.nudos[c["nudo"]], v, False, None))
    for c in modelo.get("cargas_barra", []):
        f = por_id.get(c["caso"])
        b = barras.get(c["barra"])
        if f is None or b is None or c["tipo"] in ("termica", "momento"):
            continue
        bid = b.id

        def vector(qx: float, qy: float, b: Barra = b, c: dict = c, f: float = f) -> np.ndarray:
            if c["ejes"] == "local":
                return (qx * b.ejes[0] + qy * b.ejes[1]) * f
            return _vector_global(modelo, qx, qy) * f

        L = b.largo
        if c["tipo"] == "puntual":
            a = c.get("a", 0.0)
            crudas.append(
                (b.p_i + b.ejes[0] * a, vector(c.get("px", 0.0), c.get("py", 0.0)), False, None)
            )
            continue
        if c["tipo"] == "uniforme":
            a, fin = 0.0, L
            q1 = q2 = (c.get("qx", 0.0), c.get("qy", 0.0))
        else:  # trapezoidal
            a, fin = c.get("a", 0.0), c.get("b", L)
            q1 = (c.get("qx1", 0.0), c.get("qy1", 0.0))
            q2 = (c.get("qx2", 0.0), c.get("qy2", 0.0))
        n = max(2, round(9 * (fin - a) / max(L, 1e-12)) + 1)
        for s in np.linspace(0.0, 1.0, n):
            qx = q1[0] + (q2[0] - q1[0]) * s
            qy = q1[1] + (q2[1] - q1[1]) * s
            crudas.append((b.p_i + b.ejes[0] * (a + (fin - a) * s), vector(qx, qy), True, bid))
    # Cargas en el mismo punto (por ejemplo D y L en la misma viga) se suman en una flecha.
    # Las distribuidas de dos barras que llegan al mismo nudo quedan aparte (cada una
    # es parte del rótulo de su barra).
    suma: dict[tuple, list] = {}
    for punto, v, distribuida, de_barra in crudas:
        clave = (*np.round(punto / escena.tamano, 9), distribuida, de_barra)
        if clave in suma:
            suma[clave][1] = suma[clave][1] + v
        else:
            suma[clave] = [punto, v, distribuida, de_barra]
    flechas = []
    for punto, v, distribuida, de_barra in suma.values():
        valor = float(np.linalg.norm(v))
        if valor > 1e-12:
            flechas.append(Flecha(punto, v / valor, valor, distribuida, de_barra))
    return flechas


def _paso(longitud: str) -> float:
    """:data:`PASO_ORDENADAS` en la unidad de longitud del modelo."""
    from ..reparto import A_METROS

    return PASO_ORDENADAS / A_METROS.get(longitud, 1.0)


def ordenadas(
    escena: Escena,
    eje: np.ndarray,
    borde: np.ndarray,
    valores: np.ndarray,
    barra: np.ndarray,
    x: np.ndarray,
    paso: float,
) -> None:
    """Guarda en ``escena`` el rayado del diagrama: segmentos ``(n, 2, 3)`` del eje al
    borde en las estaciones de cada barra separadas al menos ``paso`` (cada tantas
    estaciones como haga falta), sin los de valor nulo, y el signo de cada uno.
    ``barra`` y ``x`` dicen de qué barra es cada estación y su abscisa; las estaciones de
    una barra van juntas y en orden. Todo con ``numpy``, sin un bucle por barra."""
    if len(eje) == 0:
        escena.ordenadas = np.zeros((0, 2, 3))
        escena.signo_ordenadas = np.zeros(0, dtype=np.int8)
        return
    barra = np.asarray(barra)
    x = np.asarray(x, dtype=float)
    inicio = np.r_[0, np.flatnonzero(np.diff(barra)) + 1]
    n = np.diff(np.r_[inicio, len(barra)])
    largo = x[np.r_[inicio[1:] - 1, len(x) - 1]] - x[inicio]
    dx = largo / np.maximum(n - 1, 1)
    cada = np.maximum(1, np.ceil(paso / np.maximum(dx, 1e-12) - 1e-9)).astype(np.int64)
    k = np.arange(len(barra)) - np.repeat(inicio, n)
    valores = np.asarray(valores, dtype=float)
    usar = (k % np.repeat(cada, n) == 0) & (valores != 0)
    escena.ordenadas = np.stack([eje[usar], borde[usar]], axis=1)
    escena.signo_ordenadas = np.where(valores[usar] > 0, 1, -1).astype(np.int8)


def diagrama(
    escena: Escena,
    resultado: ResultadoCaso,
    clave: str,
    valores: bool = True,
    paso: float = PASO_ORDENADAS,
) -> None:
    """Agrega a ``escena`` el diagrama ``clave`` (``N``, ``V`` o ``M``) del
    resultado, con la misma escala para todas las barras y sus ordenadas cada ``paso``
    (en la unidad del modelo)."""
    diagramas = _diagramas(escena, resultado)
    maximo = max((float(np.abs(d[clave]).max()) for _, d in diagramas), default=0.0)
    escena.rellenos, escena.etiquetas = [], []
    ordenadas(escena, *(np.zeros((0, 3)),) * 2, *(np.zeros(0),) * 3, paso)
    if maximo <= 1e-12:
        escena.escala_diagrama = 0.0
        return
    largo = ALTURA_DIAGRAMA * escena.tamano / maximo
    escena.escala_diagrama = largo
    lado = LADO[clave]
    rayas: list[tuple] = []
    for b, d in diagramas:
        xs = d["x"] / max(float(d["x"][-1]), 1e-12) * b.largo
        vals = np.asarray(d[clave], dtype=float)
        eje = b.p_i + np.outer(xs, b.ejes[0])
        rayas.append((eje, eje + np.outer(lado * vals * largo, b.ejes[1]), vals, xs, b.id))
        for signo in (1, -1):
            parte = np.where(signo * vals > 0, vals, 0.0)
            if not np.any(parte):
                continue
            borde = eje + np.outer(lado * parte * largo, b.ejes[1])
            escena.rellenos.append(Relleno(b.id, signo, eje, borde))
        if valores:
            for idx in sorted({int(np.argmax(vals)), int(np.argmin(vals)), 0, len(vals) - 1}):
                v = float(vals[idx])
                if abs(v) < 0.005 * maximo:
                    continue
                punto = eje[idx] + b.ejes[1] * (lado * v * largo)
                escena.etiquetas.append(Etiqueta(punto, v))
    if rayas:
        ordenadas(
            escena,
            np.concatenate([r[0] for r in rayas]),
            np.concatenate([r[1] for r in rayas]),
            np.concatenate([r[2] for r in rayas]),
            np.concatenate([np.full(len(r[3]), r[4]) for r in rayas]),
            np.concatenate([r[3] for r in rayas]),
            paso,
        )


def _diagramas(
    escena: Escena, resultado: ResultadoCaso
) -> list[tuple[Barra, dict[str, np.ndarray]]]:
    """Cada barra de ``escena`` que tiene resultado, con sus diagramas."""
    return [(b, resultado.diagrama(b.indice)) for b in escena.barras if b.indice is not None]


def deformada(escena: Escena, resultado: ResultadoCaso) -> None:
    """Agrega a ``escena`` la deformada amplificada de cada barra."""
    diagramas = _diagramas(escena, resultado)
    maximo = max((float(np.hypot(d["u"], d["v"]).max()) for _, d in diagramas), default=0.0)
    escena.deformada = []
    if maximo <= 1e-15:
        escena.amplificacion = 0.0
        return
    amplif = ALTURA_DEFORMADA * escena.tamano / maximo
    escena.amplificacion = amplif
    for b, d in diagramas:
        xs = d["x"] / max(float(d["x"][-1]), 1e-12) * b.largo
        puntos = (
            b.p_i + np.outer(xs + d["u"] * amplif, b.ejes[0]) + np.outer(d["v"] * amplif, b.ejes[1])
        )
        escena.deformada.append(puntos)


def armar(
    modelo: dict,
    resultado: ResultadoCaso | None = None,
    indices: Indices | None = None,
    clave: str = "M",
    nombre: str = "",
    valores: bool = True,
) -> Escena:
    """Escena completa: geometría, cargas de ``nombre`` y, si hay resultado,
    el diagrama ``clave`` o la deformada (``"D"``)."""
    escena = geometria(modelo, indices if resultado is not None else None)
    u = modelo.get("unidades", {})
    escena.unidades = {"f": u.get("fuerza", ""), "l": u.get("longitud", "")}
    if nombre:
        escena.cargas = cargas(escena, modelo, nombre)
    if resultado is not None:
        if clave == "D":
            deformada(escena, resultado)
        elif clave in LADO:
            diagrama(escena, resultado, clave, valores, _paso(u.get("longitud", "m")))
    return escena


# --- Edificio: el modelo de cálculo generado y sus piezas (#74) ------------------------
#: *Mostrar* del edificio en Cálculo (Idea 10): el modelo físico, el analítico generado
#: desde él o los dos superpuestos.
MOSTRAR = {"edificio": "Físico", "calculo": "Analítico", "ambos": "Ambos"}
#: Esfuerzo del pórtico espacial que dibuja cada diagrama: el del plano ``x-y`` local,
#: que en las vigas es el de flexión vertical (``y`` local hacia arriba).
ESFUERZO_3D = {"M": "Mz", "V": "Vy", "N": "N"}
#: Esfuerzo que dibuja cada diagrama en cada plano local (:data:`PLANOS`).
ESFUERZO_PLANO = {"xy": ESFUERZO_3D, "xz": {"M": "My", "V": "Vz", "N": "N"}}
#: Con más barras que esto, los diagramas del edificio van sin rótulos.
MAX_ROTULOS = 300
#: Elementos del edificio cuyos diagramas llevan rótulos (los demás quedan sin
#: números para que se lean): momento y cortante en vigas, axil en columnas y muros.
ROTULOS_EN: dict[str, dict[str, tuple[str, ...]]] = {
    "xy": {"M": ("vigas",), "V": ("vigas",), "N": ("columnas", "muros")},
    "xz": {"M": ("columnas", "muros"), "V": ("columnas", "muros"), "N": ("columnas", "muros")},
    "portico": {"M": ("vigas", "columnas"), "V": ("vigas",), "N": ("columnas", "muros")},
}
#: Plano local de los diagramas del edificio: ``x-y`` (``Mz``, ``Vy``; en las vigas,
#: la flexión vertical) o ``x-z`` (``My``, ``Vz``).
PLANOS = {"xy": "Plano x-y local (Mz, Vy)", "xz": "Plano x-z local (My, Vz)"}


def cajas(a: np.ndarray, b: np.ndarray, u: np.ndarray, v: np.ndarray) -> np.ndarray:
    """Prismas de eje ``a`` -> ``b`` (``(n, 3)``) con medio ancho ``u`` y medio alto
    ``v`` (vectores ``(n, 3)``): ``(n, 8, 3)``, las cuatro esquinas en ``a`` y luego
    las cuatro en ``b``, en el mismo orden."""
    esquinas = (-u - v, u - v, u + v, -u + v)
    return np.stack([a + e for e in esquinas] + [b + e for e in esquinas], axis=1)


def orden_piezas(mf: ModeloFisico) -> list[tuple[str, int, int]]:
    """``(lista, id, piso)`` de cada caja de :func:`piezas_edificio`, en su orden: un
    tramo de columna por caja (``piso`` es el de su cabeza), las vigas (su piso) y los
    muros (el de su cabeza)."""
    salida = [
        ("columnas", int(c["id"]), int(t["hasta"]))
        for c in mf.lista("columnas")
        for t in mf.tramos_columna(c["id"])
    ]
    salida += [("vigas", int(v["id"]), int(v["piso"])) for v in mf.lista("vigas")]
    salida += [("muros", int(m["id"]), int(m["hasta"])) for m in mf.lista("muros")]
    return salida


@dataclass
class Piezas:
    """Piezas del edificio con volumen (:func:`piezas`)."""

    #: cajas de columnas, vigas y muros ``(n, 8, 3)``, en el orden de :func:`orden_piezas`
    cajas: np.ndarray
    #: contorno de cada pieza de losa a la altura de su piso (sin los huecos, #148)
    losas: list[np.ndarray]
    #: tipo de material de cada caja y de cada pieza de losa
    material_cajas: list[str]
    material_losas: list[str]
    #: espesor de cada pieza de losa, en la unidad del modelo
    espesor_losas: list[float]
    #: ``(lista, id)`` del elemento de cada caja y de cada pieza de losa
    elemento_cajas: list[tuple[str, int]]
    elemento_losas: list[tuple[str, int]]
    #: aristas de cada losa entera, ``(2, 3)`` cada una: su contorno arriba y abajo y
    #: los lados verticales (las piezas de una losa con huecos son triángulos, y sus
    #: lados no se dibujan)
    aristas_losas: list[np.ndarray]


def piezas_edificio(mf: ModeloFisico) -> tuple[np.ndarray, list[np.ndarray]]:
    """Cajas de columnas, vigas y muros y contornos de las losas de ``mf``
    (:class:`nervi.fisico.ModeloFisico`), en su unidad de longitud. Las columnas
    circulares se dibujan como un prisma de lado ``d``; la viga cuelga de su nivel."""
    todo = piezas(mf)
    return todo.cajas, todo.losas


def piezas(mf: ModeloFisico) -> Piezas:
    """Lo de :func:`piezas_edificio` más el material, el espesor de las losas y el
    elemento del que sale cada pieza, para la vista sólida."""
    from ..reparto import A_METROS

    mm = 1e-3 / A_METROS[mf.longitud]
    nivel = {p["id"]: p["nivel"] for p in mf.lista("pisos")}
    secs = {s["id"]: s for s in mf.lista("secciones")}
    tipos = {m["id"]: str(m.get("tipo", "hormigon")) for m in mf.lista("materiales")}

    def tipo(el: dict) -> str:
        return tipos.get(el.get("material"), "hormigon")

    def bh(sid: int) -> tuple[float, float]:
        s = secs[sid]
        return (s["d"], s["d"]) if s["forma"] == "circular" else (s["b"], s["h"])

    partes = []
    material_cajas: list[str] = []
    elemento_cajas: list[tuple[str, int]] = []
    # Un prisma por tramo de sección constante (Idea 6).
    cols = [(c, t) for c in mf.lista("columnas") for t in mf.tramos_columna(c["id"])]
    if cols:
        # El eje de cada tramo: el punto fijo más su excentricidad (#144).
        p = np.array([mf.centro_columna(c["id"], t["hasta"]) for c, t in cols], dtype=float)
        z1 = np.array([t["z1"] for _, t in cols])
        z2 = np.array([t["z2"] for _, t in cols])
        d = np.array([bh(t["seccion"]) for _, t in cols], dtype=float) * mm / 2
        a = np.radians([c.get("angulo") or 0.0 for c, _ in cols])
        u = np.column_stack([np.cos(a), np.sin(a), np.zeros(len(a))]) * d[:, :1]
        v = np.column_stack([-np.sin(a), np.cos(a), np.zeros(len(a))]) * d[:, 1:]
        partes.append(cajas(np.column_stack([p, z1]), np.column_stack([p, z2]), u, v))
        material_cajas += [tipo(c) for c, _ in cols]
        elemento_cajas += [("columnas", int(c["id"])) for c, _ in cols]
    for lista, alto in (("vigas", True), ("muros", False)):
        els = mf.lista(lista)
        if not els:
            continue
        material_cajas += [tipo(e) for e in els]
        elemento_cajas += [(lista, int(e["id"])) for e in els]
        p1 = np.array([e["p1"] for e in els], dtype=float)
        p2 = np.array([e["p2"] for e in els], dtype=float)
        t = p2 - p1
        t /= np.maximum(np.linalg.norm(t, axis=1), 1e-12)[:, None]
        n = np.column_stack([-t[:, 1], t[:, 0], np.zeros(len(t))])
        if alto:
            z = np.array([nivel[e["piso"]] for e in els], dtype=float)
            d = np.array([bh(e["seccion"]) for e in els], dtype=float) * mm
            u = n * (d[:, :1] / 2)
            # Del nivel hacia abajo: medio alto alrededor de z - h/2.
            v = np.column_stack([np.zeros((len(z), 2)), d[:, 1] / 2])
            zc = z - d[:, 1] / 2
            a, b = np.column_stack([p1, zc]), np.column_stack([p2, zc])
        else:
            z1 = np.array([nivel[e["desde"]] for e in els], dtype=float)
            z2 = np.array([nivel[e["hasta"]] for e in els], dtype=float)
            esp = np.array([e["espesor"] for e in els], dtype=float) * mm
            u = n * (esp[:, None] / 2)
            v = np.column_stack([np.zeros((len(z1), 2)), (z2 - z1) / 2])
            zc = (z1 + z2) / 2
            a, b = np.column_stack([p1, zc]), np.column_stack([p2, zc])
        partes.append(cajas(a, b, u, v))

    def a_3d(contorno: ArrayLike, z: float) -> np.ndarray:
        c = np.asarray(contorno, dtype=float).reshape(-1, 2)
        return np.column_stack([c, np.full(len(c), z)])

    huecos_piso: dict[int, list] = {}
    for h in mf.lista("huecos"):
        huecos_piso.setdefault(h["piso"], []).append([tuple(q) for q in h["contorno"]])
    losas: list[np.ndarray] = []
    material_losas: list[str] = []
    espesor_losas: list[float] = []
    elemento_losas: list[tuple[str, int]] = []
    aristas_losas: list[np.ndarray] = []
    for lo in mf.lista("losas"):
        z = nivel[lo["piso"]]
        arriba = a_3d(lo["contorno"], z)
        abajo = arriba - np.array([0.0, 0.0, float(lo.get("espesor") or 0.0) * mm])
        for k in range(len(arriba)):
            j = (k + 1) % len(arriba)
            aristas_losas += [arriba[[k, j]], abajo[[k, j]], np.vstack([arriba[k], abajo[k]])]
        huecos = huecos_piso.get(lo["piso"])
        if not huecos:
            nuevas = [a_3d(lo["contorno"], z)]
        else:
            # La losa sin sus huecos, en piezas convexas (Rust, nervi_core::huecos).
            tol = 1e-9 / A_METROS[mf.longitud]
            (cortes,) = _core.restar_huecos([[tuple(q) for q in lo["contorno"]]], huecos, tol)
            nuevas = [a_3d(pieza, z) for pieza in cortes]
        losas += nuevas
        material_losas += [tipo(lo)] * len(nuevas)
        espesor_losas += [float(lo.get("espesor") or 0.0) * mm] * len(nuevas)
        elemento_losas += [("losas", int(lo["id"]))] * len(nuevas)
    todas = np.concatenate(partes) if partes else np.zeros((0, 8, 3))
    return Piezas(
        todas,
        losas,
        material_cajas,
        material_losas,
        espesor_losas,
        elemento_cajas,
        elemento_losas,
        aristas_losas,
    )


def contornos_huecos(mf: ModeloFisico) -> list[np.ndarray]:
    """Contorno cerrado de cada hueco (#148), a la altura de su piso."""
    nivel = {p["id"]: p["nivel"] for p in mf.lista("pisos")}
    salida = []
    for h in mf.lista("huecos"):
        c = np.asarray(h["contorno"], dtype=float)
        c = np.vstack([c, c[:1]])
        salida.append(np.column_stack([c, np.full(len(c), nivel[h["piso"]])]))
    return salida


def edificio(
    mc: ModeloCalculo,
    mf: ModeloFisico | None = None,
    resultados: Resultados3D | None = None,
    mostrar: str = "ambos",
) -> Escena:
    """Escena del edificio: el modelo de cálculo generado ``mc``
    (:class:`nervi.idealizacion.ModeloCalculo`) con sus brazos rígidos, diafragmas y
    empotramientos, y las piezas de ``mf`` según ``mostrar`` (:data:`MOSTRAR`). Con
    ``resultados`` (``Resultados3D``), los ejes locales de cada barra son los del
    motor; si no, los de la regla habitual."""
    coords = mc.modelo.arreglos()["coords"] if mc.n_barras else np.zeros((0, 3))
    conect = np.array([b["nudos"] for b in mc.modelo._barras], dtype=np.int64).reshape(-1, 2)
    n_fisicos = len(mc.nudos)
    calculo = mostrar in ("calculo", "ambos")
    nudos = {k: coords[k] for k in range(n_fisicos)}
    barras = []
    for k, (i, j) in enumerate(conect.tolist()):
        p_i, p_j = coords[i], coords[j]
        ejes = resultados.ejes[k] if resultados is not None else ejes_locales(p_i, p_j, plano=False)
        barras.append(Barra(k, k, i, j, p_i, p_j, ejes))
    apoyos = [Apoyo(n, coords[n], "empotrado") for n in mc.apoyos] if calculo else []
    todos = coords[:n_fisicos] if n_fisicos else np.zeros((1, 3))
    tamano = float(max((todos.max(axis=0) - todos.min(axis=0)).max(), 1e-9))
    escena = Escena(nudos, barras, apoyos, tamano, rotulos_nudos=False, ver_nudos=calculo)
    if calculo:
        for k, o in enumerate(mc.origenes):
            b = barras[k]
            for brazo, p, signo in ((o.brazo_i, b.p_i, 1.0), (o.brazo_j, b.p_j, -1.0)):
                if brazo > 0:
                    escena.brazos.append(np.vstack([p, p + signo * brazo * b.ejes[0]]))
        nombres = {nudo: piso for piso, nudo in mc.maestros.items()}
        for maestro, del_piso in mc.modelo.diafragmas:
            centro = coords[maestro]
            escena.maestros.append((str(nombres.get(maestro, "")), centro))
            for n in del_piso:
                escena.diafragmas.append(np.vstack([centro, coords[n]]))
    if mf is not None and mostrar in ("edificio", "ambos"):
        todo = piezas(mf)
        escena.cajas, escena.losas = todo.cajas, todo.losas
        escena.material_cajas, escena.material_losas = todo.material_cajas, todo.material_losas
        escena.espesor_losas = todo.espesor_losas
        escena.elemento_cajas, escena.elemento_losas = todo.elemento_cajas, todo.elemento_losas
        escena.aristas_losas = todo.aristas_losas
        escena.huecos = contornos_huecos(mf)
    if mf is not None and n_fisicos:
        z = float(todos[:, 2].min())
        escena.ejes_proyecto = [
            (str(e["nombre"]), np.array([[*e["p1"], z], [*e["p2"], z]], dtype=float))
            for e in mf.lista("ejes")
        ]
    escena.unidades = {"f": "kN", "l": mc.longitud}
    return escena


def _por_barra(barra: np.ndarray) -> list[int]:
    """Dónde empieza cada barra en un arreglo de estaciones ordenado por barra."""
    return (np.flatnonzero(np.diff(barra)) + 1).tolist()


def _estaciones(
    escena: Escena, mc: ModeloCalculo, resultado: ResultadoCaso3D | CurvaEnvolvente
) -> tuple[dict, np.ndarray, np.ndarray]:
    """Diagramas de todas las barras, el punto de cada estación sobre el eje y los
    ejes locales de su barra (``(n, 3, 3)``). Las estaciones están en la parte
    flexible: se corren el brazo rígido del extremo ``i``."""
    d = resultado.diagramas
    barra = np.asarray(d["barra"], dtype=np.int64)
    # Por índice de barra del motor: un pórtico (:func:`portico`) deja solo algunas.
    n = len(mc.origenes)
    p_i, ejes = np.zeros((n, 3)), np.tile(np.eye(3), (n, 1, 1))
    for b in escena.barras:
        p_i[b.id], ejes[b.id] = b.p_i, b.ejes
    brazo_i = np.array([o.brazo_i for o in mc.origenes], dtype=float)
    x = np.asarray(d["x"], dtype=float) + brazo_i[barra]
    eje = p_i[barra] + x[:, None] * ejes[barra, 0]
    return d, eje, ejes[barra]


def _direcciones(
    d: dict, ejes: np.ndarray, clave: str, plano: str, normal: np.ndarray | None
) -> tuple[np.ndarray, np.ndarray]:
    """Valor de ``clave`` en cada estación y la dirección (unitaria, ``(n, 3)``) hacia
    la que se dibuja su valor positivo.

    - ``plano="xy"``: ``Mz`` y ``Vy``, sobre ``y`` local (el momento del lado de la
      fibra traccionada, ``-y``).
    - ``plano="xz"``: ``My`` y ``Vz``, sobre ``z`` local (``My`` positivo tracciona
      ``+z``).
    - Con ``normal`` (un pórtico): el esfuerzo de flexión en el plano del pórtico, de
      normal horizontal ``normal``. En cada barra se toma el eje local (``y`` o ``z``)
      más cercano a la normal con su signo, ``m``; el momento es la proyección del
      vector ``My·y + Mz·z`` sobre ``m`` y se dibuja del lado traccionado
      (``x × m``), y el cortante es el del plano. Con barras alineadas da exactamente
      ``Mz`` y ``Vy`` (o ``My`` y ``Vz``), con su signo.
    El axil se dibuja sobre la misma dirección que el cortante."""
    ex, ey, ez = ejes[:, 0], ejes[:, 1], ejes[:, 2]
    if normal is None:
        if plano == "xz":
            v = {"M": d["My"], "V": d["Vz"], "N": d["N"]}[clave]
            return np.asarray(v, dtype=float), ez.copy()
        v = {"M": d["Mz"], "V": d["Vy"], "N": d["N"]}[clave]
        return np.asarray(v, dtype=float), (LADO[clave] * ey)
    ny, nz = ey @ normal, ez @ normal
    de_z = np.abs(nz) >= np.abs(ny)
    s = np.where(np.where(de_z, nz, ny) < 0, -1.0, 1.0)
    m = s[:, None] * normal[None, :]
    if clave == "M":
        my, mz = np.asarray(d["My"], dtype=float), np.asarray(d["Mz"], dtype=float)
        return my * np.einsum("nk,nk->n", ey, m) + mz * np.einsum("nk,nk->n", ez, m), np.cross(
            ex, m
        )
    p = np.where(de_z[:, None], np.cross(m, ex), np.cross(ex, m))
    if clave == "N":
        return np.asarray(d["N"], dtype=float), p
    vy, vz = np.asarray(d["Vy"], dtype=float), np.asarray(d["Vz"], dtype=float)
    return vy * np.einsum("nk,nk->n", ey, p) + vz * np.einsum("nk,nk->n", ez, p), p


def diagrama_edificio(
    escena: Escena,
    mc: ModeloCalculo,
    resultado: ResultadoCaso3D | EnvolventeEdificio,
    clave: str,
    valores: bool = True,
    plano: str = "xy",
    normal: np.ndarray | None = None,
) -> None:
    """Agrega a ``escena`` el diagrama ``clave`` (``N``, ``V`` o ``M``) de todas las
    barras del edificio, con una sola escala, en el ``plano`` local de cada barra
    (:data:`PLANOS`) o, con ``normal``, en el plano de un pórtico (ver
    :func:`_direcciones`). Si la escena es la de un pórtico (:func:`portico`), solo
    las barras que quedan. Arma todas las estaciones juntas con ``numpy`` (sin un bucle
    por barra).

    Con una envolvente (:class:`nervi.envolvente.EnvolventeEdificio`) dibuja sus dos
    curvas: la parte positiva de los máximos y la negativa de los mínimos. En un pórtico
    quedan afuera las barras oblicuas a su plano, cuyo esfuerzo en el plano no sale de
    las envolventes de cada componente (como en la memoria)."""
    escena.rellenos, escena.etiquetas = [], []
    paso = _paso(mc.longitud)
    ordenadas(escena, *(np.zeros((0, 3)),) * 2, *(np.zeros(0),) * 3, paso)
    env = resultado if isinstance(resultado, EnvolventeEdificio) else None
    d, eje, ejes = _estaciones(
        escena, mc, resultado.maxima if isinstance(resultado, EnvolventeEdificio) else resultado
    )
    vals, direccion = _direcciones(d, ejes, clave, plano, normal)
    otros = vals
    if env is not None:
        otros, _ = _direcciones(env.minima.diagramas, ejes, clave, plano, normal)
    barra = np.asarray(d["barra"], dtype=np.int64)
    x = np.asarray(d["x"], dtype=float)
    quedan = np.ones(barra.shape, dtype=bool)
    if escena.visibles is not None:
        quedan &= np.isin(barra, np.fromiter(escena.visibles, dtype=np.int64))
    if env is not None and normal is not None:
        # Alineada: el eje ``y`` o el ``z`` local coincide con la normal del pórtico.
        cerca = np.maximum(np.abs(ejes[:, 1] @ normal), np.abs(ejes[:, 2] @ normal))
        quedan &= cerca > 1.0 - 1e-9
    vals, otros, direccion, barra, x, eje = (
        v[quedan] for v in (vals, otros, direccion, barra, x, eje)
    )
    # Con el eje al revés que la normal, el máximo local es el mínimo en el plano.
    vals, otros = np.maximum(vals, otros), np.minimum(vals, otros)
    maximo = float(max(np.abs(vals).max(), np.abs(otros).max())) if vals.size else 0.0
    if maximo <= 1e-12:
        escena.escala_diagrama = 0.0
        return
    largo = ALTURA_DIAGRAMA * escena.tamano / maximo
    escena.escala_diagrama = largo
    cortes = _por_barra(barra)
    if env is None:
        ordenadas(escena, eje, eje + direccion * (vals * largo)[:, None], vals, barra, x, paso)
    else:  # el rayado de cada curva, como si fueran barras distintas
        v = np.concatenate([np.maximum(vals, 0.0), np.minimum(otros, 0.0)])
        ejes_2, hacia = np.tile(eje, (2, 1)), np.tile(direccion, (2, 1))
        ids = np.concatenate([barra, barra + mc.n_barras])
        ordenadas(
            escena, ejes_2, ejes_2 + hacia * (v * largo)[:, None], v, ids, np.tile(x, 2), paso
        )
    for signo, curva in ((1, vals), (-1, otros)):
        parte = np.where(signo * curva > 0, curva, 0.0)
        borde = eje + direccion * (parte * largo)[:, None]
        ids = barra[np.r_[0, cortes]] if barra.size else []
        for b, e, bo, tiene in zip(
            ids,
            np.split(eje, cortes),
            np.split(borde, cortes),
            np.split(parte != 0, cortes),
            strict=True,
        ):
            if tiene.any():
                escena.rellenos.append(Relleno(int(b), signo, e, bo))
    if not valores or len(escena.barras) > MAX_ROTULOS:
        return
    rotuladas = ROTULOS_EN["portico" if normal is not None else plano][clave]
    primeras = barra[np.r_[0, cortes]]
    for b, idx in zip(primeras, np.split(np.arange(len(vals)), cortes), strict=True):
        if mc.origenes[int(b)].lista not in rotuladas:
            continue
        ultimo = len(idx) - 1
        puntos = {(cual, k) for cual in (0, 1) for k in (0, ultimo)}
        puntos |= {(0, int(np.argmax(vals[idx]))), (1, int(np.argmin(otros[idx])))}
        vistos = set()
        for cual, k in sorted(puntos):
            pos = int(idx[k])
            valor = float((vals, otros)[cual][pos])
            # La misma curva (un solo resultado) se rotula una vez; en una envolvente, cada
            # curva lleva los valores de su signo.
            if (
                abs(valor) < 0.05 * maximo
                or (k, valor) in vistos
                or (env and (valor > 0) == bool(cual))
            ):
                continue
            vistos.add((k, valor))
            escena.etiquetas.append(Etiqueta(eje[pos] + direccion[pos] * valor * largo, valor))


def ejes_portico(mf: ModeloFisico) -> dict[str, np.ndarray]:
    """Los pórticos que se pueden mirar de frente: uno por eje de proyecto, con su
    nombre y la normal horizontal unitaria de su plano."""
    salida = {}
    for e in mf.lista("ejes"):
        t = np.asarray(e["p2"], dtype=float) - np.asarray(e["p1"], dtype=float)
        largo = float(np.hypot(*t))
        if largo > 0:
            salida[str(e["nombre"])] = np.array([-t[1], t[0], 0.0]) / largo
    return salida


def acimut_portico(normal: np.ndarray) -> float:
    """Acimut de la cámara que mira el pórtico de normal ``normal`` de frente (en
    ``[-90, 90)``): ``0`` es la vista *Frente* (eje en X) y ``90`` la *Lateral*."""
    a = float(np.degrees(np.arctan2(-normal[0], normal[1])))
    return (a + 90.0) % 180.0 - 90.0


def portico(escena: Escena, mc: ModeloCalculo, mf: ModeloFisico, nombre: str) -> np.ndarray | None:
    """Deja en ``escena`` solo el pórtico del eje ``nombre``: las barras con los dos
    extremos en el plano vertical del eje, sus nudos y apoyos, sus brazos rígidos y las
    piezas del edificio de las que salen. Devuelve la normal del plano, o ``None`` si
    el eje no está."""
    normal = ejes_portico(mf).get(nombre)
    if normal is None:
        return None
    eje = next(e for e in mf.lista("ejes") if str(e["nombre"]) == nombre)
    origen = np.array([*eje["p1"], 0.0], dtype=float)
    tol = 1e-6 * escena.tamano
    dentro = {
        b.id
        for b in escena.barras
        if abs((b.p_i - origen) @ normal) <= tol and abs((b.p_j - origen) @ normal) <= tol
    }
    escena.visibles = dentro
    escena.barras = [b for b in escena.barras if b.id in dentro]
    nudos = {n for b in escena.barras if b.id in dentro for n in (b.i, b.j)}
    escena.nudos = {k: p for k, p in escena.nudos.items() if k in nudos}
    escena.apoyos = [a for a in escena.apoyos if a.nudo in nudos]
    escena.brazos = [br for br in escena.brazos if abs((br[0] - origen) @ normal) <= tol]
    escena.maestros, escena.diafragmas, escena.losas, escena.huecos = [], [], [], []
    escena.material_losas, escena.espesor_losas, escena.elemento_losas = [], [], []
    escena.aristas_losas = []
    de_ellas = {(o.lista, o.id) for k, o in enumerate(mc.origenes) if k in dentro}
    if len(escena.cajas):
        orden = orden_piezas(mf)
        quedan = [k for k, (lista, i, _) in enumerate(orden) if (lista, i) in de_ellas]
        escena.cajas = escena.cajas[quedan]
        if escena.colores_cajas:
            escena.colores_cajas = [escena.colores_cajas[k] for k in quedan]
        if escena.material_cajas:
            escena.material_cajas = [escena.material_cajas[k] for k in quedan]
            escena.elemento_cajas = [escena.elemento_cajas[k] for k in quedan]
    escena.ejes_proyecto = [(n, p) for n, p in escena.ejes_proyecto if n == nombre]
    return normal


def deformada_edificio(escena: Escena, mc: ModeloCalculo, resultado: ResultadoCaso3D) -> None:
    """Agrega a ``escena`` la deformada amplificada de todas las barras del edificio
    (desplazamientos locales ``u, v, w`` de cada estación)."""
    escena.deformada = []
    d, eje, ejes = _estaciones(escena, mc, resultado)
    u = np.column_stack([d["u"], d["v"], d["w"]])
    barra = np.asarray(d["barra"], dtype=np.int64)
    if escena.visibles is not None:
        quedan = np.isin(barra, np.fromiter(escena.visibles, dtype=np.int64))
        u, eje, ejes, barra = u[quedan], eje[quedan], ejes[quedan], barra[quedan]
    maximo = float(np.linalg.norm(u, axis=1).max()) if len(u) else 0.0
    if maximo <= 1e-15:
        escena.amplificacion = 0.0
        return
    amplif = ALTURA_DEFORMADA * escena.tamano / maximo
    escena.amplificacion = amplif
    puntos = eje + amplif * np.einsum("nk,nkj->nj", u, ejes)
    escena.deformada = np.split(puntos, _por_barra(barra))


def armar_edificio(
    mc: ModeloCalculo,
    mf: ModeloFisico | None = None,
    resultados: Resultados3D | None = None,
    resultado: ResultadoCaso3D | EnvolventeEdificio | None = None,
    clave: str = "M",
    mostrar: str = "ambos",
    valores: bool = True,
    plano: str = "xy",
    eje: str = "",
) -> Escena:
    """Escena completa del edificio (:func:`edificio`) con el diagrama ``clave`` o la
    deformada (``"D"``) de ``resultado`` (``ResultadoCaso3D``), si hay, en el
    ``plano`` local de las barras (:data:`PLANOS`). Con ``eje``, solo el pórtico de
    ese eje (:func:`portico`), con los diagramas en su plano."""
    escena = edificio(mc, mf, resultados, mostrar)
    normal = portico(escena, mc, mf, eje) if eje and mf is not None else None
    if resultado is not None and escena.barras:
        if clave == "D":
            # Una envolvente no tiene deformada: cada combinación tiene la suya.
            if not isinstance(resultado, EnvolventeEdificio):
                deformada_edificio(escena, mc, resultado)
        elif clave in ESFUERZO_3D:
            diagrama_edificio(escena, mc, resultado, clave, valores, plano, normal)
    return escena
