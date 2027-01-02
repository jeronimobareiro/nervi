# SPDX-License-Identifier: GPL-3.0-or-later
"""Visor 3D del modelo y de los resultados (issue #30), con PyVista y VTK.

PyVista y pyvistaqt (MIT) y VTK (BSD-3-Clause) son dependencias opcionales,
compatibles con GPL-3.0: se instalan con ``pip install nervi[visor3d]``. Sin
ellas la interfaz sigue funcionando y la pestaña 3D explica cómo instalarlas.

La geometría sale de ``escena3d`` (sin VTK); este módulo solo la dibuja. El
mismo ``dibujar`` sirve para la ventana y para ``capturar``, que renderiza a una
imagen sin pantalla (pruebas del CI y capturas para la documentación).

Aspecto (Idea 9, estilo A · Técnico lineal, decidido el 02/12/2026): todo en trazos
finos sin luces, como un plano de cálculo. Barras de 2,2 px, nudos como cuadraditos,
apoyos con su símbolo (empotramiento con rayado, pirámide articulada, deslizante con
placa), cargas finas con su valor, diagramas con relleno suave, contorno y ordenadas,
deformada en trazo discontinuo y ejes de proyecto con burbujas. Los rótulos usan la
misma fuente y el mismo tamaño que la vista de frente (8 pt) y la etiqueta del
diagrama es la misma etiqueta chica con borde, abajo a la izquierda. El estilo B
(Sólido CAD, para las barras ya dimensionadas) queda para la etapa Dimensionamiento.
"""

from __future__ import annotations

import functools
import os
import shutil
import subprocess
import sys
from collections.abc import Callable, Iterable, Sequence
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, TypedDict

import numpy as np
from numpy.typing import ArrayLike
from PySide6.QtCore import QEvent, QObject, QPointF, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QCloseEvent, QKeyEvent, QMouseEvent, QResizeEvent, QWheelEvent
from PySide6.QtWidgets import (
    QButtonGroup,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from . import camara3d, escena3d, estilo
from .brujula import Brujula
from .navegacion import FACTOR_RUEDA, METROS, BotonesNavegacion
from .sesion import Seleccion, Sesion

if TYPE_CHECKING:
    import pyvista as pv

    from ..formato.modelo import Indices
    from ..modelo import ResultadoCaso

UNIDAD = {"M": "{f}·{l}", "V": "{f}", "N": "{f}"}
INSTALAR = "pip install nervi[visor3d]"

# --- Estilo A · Técnico lineal (Idea 9), en píxeles ----------------------------------
ANCHO_BARRA = 2.2
ANCHO_ELEGIDA = 3.5
LADO_NUDO = 7
ANCHO_SIMBOLO = 1.2  # apoyos
ANCHO_CARGA = 1.0
ANCHO_DIAGRAMA = 1.3  # contorno
ANCHO_DEFORMADA = 1.75
OPACIDAD_RELLENO = 0.10
OPACIDAD_ORDENADAS = 0.55
# --- Vista sólida del edificio (26/12/2026, muestra gui/volumenes-material/) ---------
#: Aristas de las piezas sólidas, un tono más oscuro que el hormigón en cada tema.
ARISTA_SOLIDA = "#5B6270"
ARISTA_SOLIDA_OSCURO = "#2A3346"
#: Opacidad de las piezas sólidas en Cálculo, para ver las barras y los diagramas.
OPACIDAD_SOLIDA_CALCULO = 0.35
#: Cuánto suben las losas en el dibujo, como fracción del tamaño del modelo (4 mm en
#: 40 m): no se ve, pero separa su cara de arriba de la de vigas y columnas.
ELEVACION_LOSAS = 1e-4
#: Tamaño de los rótulos y de la etiqueta del diagrama, en puntos: el de la vista de frente.
PUNTOS_TEXTO = 8
#: Píxeles de 8 pt a 96 ppp, para las capturas sin pantalla.
PIXELES_TEXTO = round(PUNTOS_TEXTO * 96 / 72)
# Medidas de los símbolos, como fracción del tamaño del modelo.
APOYO = 0.035
PUNTA_CARGA = 0.022
BURBUJA = 0.03
#: Raya y hueco de la deformada, y raya, hueco, punto, hueco de los ejes de proyecto.
PATRON_DEFORMADA = (0.014, 0.009)
PATRON_EJE = (0.035, 0.008, 0.004, 0.008)


def color_carga() -> str:
    """Color de las flechas de carga: el del texto, como en la maqueta aprobada."""
    return estilo.TEXTO


def disponible() -> str | None:
    """``None`` si se puede usar el visor; si no, el motivo."""
    try:
        import pyvista  # noqa: F401
        import pyvistaqt  # noqa: F401
    except ImportError as e:
        return f"Falta {e.name}. Para usar el visor 3D instalá: {INSTALAR}"
    return None


def _fmt(v: float) -> str:
    return f"{v:.2f}".replace(".", ",").replace("-", "−")


@functools.lru_cache(maxsize=4)
def archivo_fuente(familia: str, negrita: bool = False) -> str | None:
    """Archivo de la fuente ``familia`` del sistema, para que VTK escriba los rótulos
    con la misma letra que la interfaz. ``None`` si no se encuentra (VTK usa la suya)."""
    if not familia:
        return None
    if sys.platform == "win32":
        import winreg

        carpeta = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
        buscado = f"{familia} Bold" if negrita else familia
        for raiz in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
            try:
                clave = winreg.OpenKey(raiz, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts")
            except OSError:
                continue
            with clave:
                k = 0
                while True:
                    try:
                        nombre, archivo, _ = winreg.EnumValue(clave, k)
                    except OSError:
                        break
                    k += 1
                    if nombre.split(" (")[0].strip().lower() == buscado.lower():
                        ruta = archivo if os.path.isabs(archivo) else os.path.join(carpeta, archivo)
                        if os.path.exists(ruta):
                            return ruta
        return None
    fc = shutil.which("fc-match")
    if fc is None:
        return None
    try:
        ruta = subprocess.run(
            [fc, "-f", "%{file}", f"{familia}:weight={200 if negrita else 80}"],
            capture_output=True,
            text=True,
            timeout=2,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None
    # VTK lee TrueType y OpenType con FreeType.
    return ruta if ruta and os.path.exists(ruta) else None


def _familia() -> str:
    from PySide6.QtGui import QGuiApplication

    app = QGuiApplication.instance()
    return app.font().family() if isinstance(app, QGuiApplication) else ""


# --- Dibujo con PyVista --------------------------------------------------------------
def _lineas(polilineas: list[np.ndarray]) -> pv.PolyData:
    """``PolyData`` con una polilínea por arreglo ``(n, 3)``. Arma las celdas en
    bloque: el edificio tiene miles de barras."""
    import pyvista as pv

    puntos = np.vstack(polilineas)
    largos = np.array([len(p) for p in polilineas], dtype=np.int64)
    inicio = np.concatenate([[0], np.cumsum(largos)[:-1]])
    # Cada celda: [n, base, base + 1, …, base + n - 1].
    celdas = np.empty(len(puntos) + len(largos), dtype=np.int64)
    pos = inicio + np.arange(len(largos))
    celdas[pos] = largos
    resto = np.ones(len(celdas), dtype=bool)
    resto[pos] = False
    celdas[resto] = np.arange(len(puntos))
    return pv.PolyData(puntos, lines=celdas)


def _franjas(rellenos: list[escena3d.Relleno]) -> pv.PolyData:
    """Superficie de cuadriláteros entre el eje y el borde de cada relleno."""
    import pyvista as pv

    largos = np.array([len(r.eje) for r in rellenos], dtype=np.int64)
    base = np.concatenate([[0], np.cumsum(2 * largos)[:-1]])
    puntos = np.vstack([p for r in rellenos for p in (r.eje, r.borde)])
    # Un cuadrilátero por tramo k de cada relleno: eje k, eje k+1, borde k+1, borde k.
    n = np.repeat(largos, largos - 1)
    b = np.repeat(base, largos - 1)
    k = np.arange(int((largos - 1).sum())) - np.repeat(
        np.cumsum(largos - 1) - (largos - 1), largos - 1
    )
    a = b + k
    caras = np.column_stack([np.full(len(a), 4), a, a + 1, a + n + 1, a + n]).ravel()
    return pv.PolyData(puntos, faces=caras)


#: Caras de un prisma de :func:`escena3d.cajas` (índices de sus 8 esquinas).
CARAS_CAJA = np.array(
    [[0, 1, 2, 3], [4, 5, 6, 7], [0, 1, 5, 4], [1, 2, 6, 5], [2, 3, 7, 6], [3, 0, 4, 7]]
)


def _cajas(cajas: np.ndarray) -> pv.PolyData:
    """``PolyData`` con los seis lados de cada prisma ``(n, 8, 3)``."""
    import pyvista as pv

    n = len(cajas)
    idx = (np.arange(n)[:, None, None] * 8 + CARAS_CAJA[None]).reshape(-1, 4)
    caras = np.column_stack([np.full(len(idx), 4), idx]).ravel()
    return pv.PolyData(cajas.reshape(-1, 3), faces=caras)


def _losas_solidas(
    contornos: list[np.ndarray], espesores: list[float]
) -> tuple[pv.PolyData, list[int]]:
    """``PolyData`` con cada losa extruida hacia abajo desde su nivel en su espesor:
    la cara de arriba, la de abajo y un cuadrilátero por lado. Devuelve también la
    cantidad de celdas de cada losa, para darles color."""
    import pyvista as pv

    puntos, caras, celdas, base = [], [], [], 0
    for c, e in zip(contornos, espesores, strict=True):
        k = len(c)
        abajo = c - np.array([0.0, 0.0, e])
        puntos += [c, abajo]
        caras += [k, *range(base, base + k), k, *range(base + 2 * k - 1, base + k - 1, -1)]
        for i in range(k):
            j = (i + 1) % k
            caras += [4, base + i, base + k + i, base + k + j, base + j]
        celdas.append(2 + k)
        base += 2 * k
    return pv.PolyData(np.vstack(puntos), faces=np.array(caras)), celdas


class _Luz(TypedDict):
    """Opciones de ``add_mesh`` de la luz de la vista sólida."""

    lighting: bool
    ambient: float
    diffuse: float
    specular: float


def _piezas_solidas(plotter: pv.BasePlotter, escena: escena3d.Escena) -> None:
    """Vista sólida del edificio (por defecto desde el 26/12/2026, muestra
    ``gui/volumenes-material/``): cada pieza con su sección real, sombreado plano con
    la luz de la escena y el color de su material (o el de su estado en
    Dimensionamiento); la elegida, en el color de acento."""

    def rgb(colores: list[str]) -> np.ndarray:
        return (np.array([_rgb(c) for c in colores]) * 255).round().astype(np.uint8)

    def color(material: str, elemento: tuple[str, int] | None, estado: str) -> str:
        if elemento is not None and elemento in escena.elegidos:
            return estilo.ACENTO
        return estado or estilo.color_material(material)

    arista = ARISTA_SOLIDA_OSCURO if estilo.actual.oscuro else ARISTA_SOLIDA
    luz: _Luz = {"lighting": True, "ambient": 0.25, "diffuse": 0.65, "specular": 0.0}
    # Las losas suben un pelo, solo en el dibujo: su cara de arriba coincide con la de
    # vigas y columnas y, sin esto, las dos se mezclan a pedazos (z-fighting).
    arriba = np.array([0.0, 0.0, ELEVACION_LOSAS * escena.tamano])
    n = len(escena.cajas)
    if n:
        estados = escena.colores_cajas if len(escena.colores_cajas) == n else [""] * n
        materiales = escena.material_cajas if len(escena.material_cajas) == n else [""] * n
        elementos = escena.elemento_cajas if len(escena.elemento_cajas) == n else [None] * n
        por_caja = [color(materiales[k], elementos[k], estados[k]) for k in range(n)]
        malla = _cajas(escena.cajas)
        malla.cell_data["color"] = rgb([c for c in por_caja for _ in range(len(CARAS_CAJA))])
        plotter.add_mesh(
            malla,
            scalars="color",
            rgb=True,
            opacity=escena.opacidad_piezas,
            show_edges=True,
            edge_color=arista,
            line_width=1,
            pickable=False,
            **luz,
        )
    m = len(escena.losas)
    if m:
        espesores = escena.espesor_losas if len(escena.espesor_losas) == m else [0.0] * m
        materiales = escena.material_losas if len(escena.material_losas) == m else [""] * m
        elementos = escena.elemento_losas if len(escena.elemento_losas) == m else [None] * m
        malla, celdas = _losas_solidas([c + arriba for c in escena.losas], espesores)
        malla.cell_data["color"] = rgb(
            [color(materiales[k], elementos[k], "") for k in range(m) for _ in range(celdas[k])]
        )
        # Sin aristas propias: las piezas de una losa con huecos son triángulos. Las
        # aristas son las de la losa entera (escena.aristas_losas).
        plotter.add_mesh(
            malla,
            scalars="color",
            rgb=True,
            opacity=escena.opacidad_piezas,
            pickable=False,
            **luz,
        )
    if escena.aristas_losas:
        plotter.add_mesh(
            _lineas([a + arriba for a in escena.aristas_losas]),
            color=arista,
            line_width=1,
            lighting=False,
            pickable=False,
        )


def _poligonos(poligonos: list[np.ndarray]) -> pv.PolyData:
    import pyvista as pv

    puntos = np.vstack(poligonos)
    caras, base = [], 0
    for p in poligonos:
        caras += [len(p), *range(base, base + len(p))]
        base += len(p)
    return pv.PolyData(puntos, faces=np.array(caras))


def _segmentos(a: np.ndarray, b: np.ndarray) -> pv.PolyData:
    """``PolyData`` con un segmento de ``a[k]`` a ``b[k]`` (arreglos ``(n, 3)``)."""
    import pyvista as pv

    n = len(a)
    puntos = np.empty((2 * n, 3))
    puntos[0::2], puntos[1::2] = a, b
    celdas = np.column_stack([np.full(n, 2), np.arange(0, 2 * n, 2), np.arange(1, 2 * n, 2)])
    return pv.PolyData(puntos, lines=celdas.ravel())


def trazos(polilineas: list[np.ndarray], patron: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Línea discontinua: los tramos ``(a, b)`` de ``polilineas`` que caen en las rayas
    de ``patron`` (largos alternados de raya y hueco, en unidades del modelo). VTK no
    dibuja líneas discontinuas con OpenGL moderno, por eso se cortan acá. Cada tramo se
    parte en pedazos de a lo sumo medio elemento del patrón, todo con ``numpy``."""
    polilineas = [p for p in polilineas if len(p) > 1]
    if not polilineas:
        return np.zeros((0, 3)), np.zeros((0, 3))
    a = np.concatenate([p[:-1] for p in polilineas])
    b = np.concatenate([p[1:] for p in polilineas])
    largo = np.linalg.norm(b - a, axis=1)
    cuantos = np.array([len(p) - 1 for p in polilineas])
    # Distancia desde el comienzo de su polilínea hasta el comienzo de cada tramo.
    acum = np.cumsum(largo) - largo
    acum -= np.repeat(acum[np.cumsum(cuantos) - cuantos], cuantos)
    fino = min(patron) / 2
    m = np.maximum(1, np.ceil(largo / fino)).astype(np.int64)
    idx = np.repeat(np.arange(len(a)), m)
    t0 = (np.arange(int(m.sum())) - np.repeat(np.cumsum(m) - m, m)) / m[idx]
    t1 = t0 + 1.0 / m[idx]
    fase = (acum[idx] + largo[idx] * (t0 + t1) / 2) % sum(patron)
    raya = np.searchsorted(np.cumsum(patron), fase, side="right") % 2 == 0
    d = (b - a)[idx]
    return (a[idx] + d * t0[:, None])[raya], (a[idx] + d * t1[:, None])[raya]


def _flechas(
    flechas: list[escena3d.Flecha], tamano: float
) -> tuple[pv.PolyData, pv.PolyData, list[tuple[np.ndarray, float, bool]]]:
    """Flechas finas de las cargas: el cuerpo como segmentos, la punta como un cono chico
    sin luz y, en las distribuidas, la línea que une las colas. Devuelve
    ``(cuerpos, puntas, rótulos)``, donde cada rótulo es ``(punto, valor, distribuida)``
    un poco más allá de la cola de la flecha que lleva el valor (para no tapar la línea)."""
    import pyvista as pv

    maximos = {
        d: max((f.valor for f in flechas if f.distribuida == d), default=1.0) for d in (False, True)
    }
    punta = PUNTA_CARGA * tamano
    puntas = np.array([f.punta for f in flechas])
    dirs = np.array([f.direccion for f in flechas])
    largos = np.array(
        [
            escena3d.LARGO_CARGA * tamano * (0.45 + 0.55 * f.valor / maximos[f.distribuida])
            for f in flechas
        ]
    )
    colas = puntas - dirs * largos[:, None]
    rotulo = colas - dirs * (2.5 * punta)
    a, b = [colas], [puntas - dirs * punta]
    rotulos = []
    por_barra: dict = {}
    for k, f in enumerate(flechas):
        if f.distribuida:
            por_barra.setdefault(f.barra, []).append(k)
        else:
            rotulos.append((rotulo[k], f.valor, False))
    for ks in por_barra.values():
        # Las colas en orden a lo largo de la barra.
        p = puntas[ks]
        eje = p[-1] - p[0]
        orden = np.argsort(p @ eje) if np.linalg.norm(eje) > 0 else np.arange(len(ks))
        ks = [ks[i] for i in orden]
        a.append(colas[ks[:-1]])
        b.append(colas[ks[1:]])
        valores = np.array([flechas[i].valor for i in ks])
        mayores = np.flatnonzero(valores >= valores.max() * (1 - 1e-9))
        k = ks[mayores[len(mayores) // 2]]
        rotulos.append((rotulo[k], flechas[k].valor, True))
    cuerpos = _segmentos(np.concatenate(a), np.concatenate(b))
    conos = pv.PolyData(puntas - dirs * (punta / 2))
    conos["dir"] = dirs
    cono = pv.Cone(direction=(1, 0, 0), height=1.0, radius=0.28, resolution=12)
    puntas_malla = conos.glyph(orient="dir", scale=False, factor=punta, geom=cono)
    return cuerpos, puntas_malla, rotulos


def _apoyos(apoyos: list[escena3d.Apoyo], tamano: float) -> pv.PolyData:
    """Símbolos de los apoyos en trazo fino: empotramiento como placa horizontal con
    rayado hacia abajo, articulación como pirámide con la punta en el nudo y apoyo
    deslizante como pirámide sobre una placa (los símbolos habituales, P10)."""
    s = APOYO * tamano
    a, b = [], []

    def cuadrado(c: np.ndarray, m: float) -> list[np.ndarray]:
        return [c + np.array([x * m, y * m, 0.0]) for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1))]

    for apoyo in apoyos:
        p = apoyo.punto
        if apoyo.tipo == "empotrado":
            esquinas = cuadrado(p, s)
            for k in range(4):
                e1, e2 = esquinas[k], esquinas[(k + 1) % 4]
                a.append(e1)
                b.append(e2)
                lado = (e2 - e1) / np.linalg.norm(e2 - e1)
                for t in np.linspace(0.15, 1.0, 4):
                    q = e1 + (e2 - e1) * t
                    a.append(q)
                    b.append(q - lado * 0.4 * s + np.array([0.0, 0.0, -0.45 * s]))
            continue
        base = p - np.array([0.0, 0.0, 1.2 * s])
        esquinas = cuadrado(base, 0.75 * s)
        for k in range(4):
            a += [p, esquinas[k]]
            b += [esquinas[k], esquinas[(k + 1) % 4]]
        if apoyo.tipo == "deslizante":
            bajo = cuadrado(base - np.array([0.0, 0.0, 0.3 * s]), s)
            for k in range(4):
                a.append(bajo[k])
                b.append(bajo[(k + 1) % 4])
    return _segmentos(np.array(a), np.array(b))


def _ejes_proyecto(
    ejes: list[tuple[str, np.ndarray]], tamano: float
) -> tuple[list[np.ndarray], list[np.ndarray], list[np.ndarray], list[str]]:
    """Ejes de proyecto en trazo y punto, alargados por los dos lados, con una burbuja
    (círculo en el plano del terreno) en el comienzo. Devuelve ``(trazos, burbujas,
    centros, nombres)``."""
    r = BURBUJA * tamano
    extra = 0.06 * tamano
    lineas, circulos, centros, nombres = [], [], [], []
    giro = np.linspace(0.0, 2 * np.pi, 33)
    for nombre, (p1, p2) in ejes:
        d = p2 - p1
        if np.linalg.norm(d) < 1e-12:
            continue
        d = d / np.linalg.norm(d)
        c = p1 - d * (extra + r)
        lineas.append(np.array([p1 - d * extra, p2 + d * extra]))
        circulos.append(c + r * np.column_stack([np.cos(giro), np.sin(giro), np.zeros(len(giro))]))
        centros.append(c)
        nombres.append(nombre)
    return lineas, circulos, centros, nombres


#: Líneas de grilla del terreno como mucho, por dirección.
LINEAS_GRILLA = 60


def _grilla_terreno(escena: escena3d.Escena, paso: float) -> list:
    """Grilla en el plano del nudo más bajo, alrededor del modelo: fina cada ``paso``
    (agrandado de a 5 si salen demasiadas líneas) y marcada cada 5 pasos."""

    puntos = np.array(list(escena.nudos.values()))
    z = float(puntos[:, 2].min())
    margen = 0.25 * escena.tamano
    lo = puntos[:, :2].min(axis=0) - margen
    hi = puntos[:, :2].max(axis=0) + margen
    while ((hi - lo) / paso).max() > LINEAS_GRILLA:
        paso *= 5
    lo = np.floor(lo / paso) * paso
    hi = np.ceil(hi / paso) * paso
    finas: list[np.ndarray] = []
    marcadas: list[np.ndarray] = []
    for eje in (0, 1):
        n = round((hi[eje] - lo[eje]) / paso)
        for k in range(n + 1):
            v = lo[eje] + k * paso
            a, b = [0.0, 0.0, z], [0.0, 0.0, z]
            a[eje] = b[eje] = v
            a[1 - eje], b[1 - eje] = lo[1 - eje], hi[1 - eje]
            marcada = abs(round(v / paso) % 5) == 0
            (marcadas if marcada else finas).append(np.array([a, b]))
    salida = []
    for lineas, color in ((finas, estilo.BORDE), (marcadas, estilo.actual.borde_fuerte)):
        if lineas:
            salida.append((_lineas(lineas), color))
    return salida


def leyenda(
    escena: escena3d.Escena,
    clave: str,
    nombre: str,
    unidades: dict,
    plano: str = "",
    eje: str = "",
) -> str:
    """Etiqueta del diagrama. En el edificio, ``plano`` (:data:`escena3d.PLANOS`)
    agrega el esfuerzo local que se dibuja (``Mz``, ``My``…) y ``eje``, el pórtico."""
    u = {"f": unidades.get("fuerza", ""), "l": unidades.get("longitud", "")}
    if not nombre:
        return ""
    lugar = f"Pórtico {eje} · " if eje else ""
    if clave == "D":
        if escena.amplificacion:
            return f"{lugar}Deformada × {escena.amplificacion:.4g} · {nombre}"
        return f"Cargas · {nombre}"
    if escena.escala_diagrama:
        simbolo = ""
        if plano and not eje and clave != "N":
            simbolo = " " + escena3d.ESFUERZO_PLANO[plano][clave]
        return (
            f"{lugar}{escena3d.DIAGRAMAS[clave]}{simbolo} [{UNIDAD[clave].format(**u)}] · {nombre}"
        )
    return f"Cargas · {nombre}"


def _rotulos(
    plotter: pv.BasePlotter,
    puntos: ArrayLike,
    textos: list[str],
    color: str,
    tam: int,
    negrita: bool = False,
    caja: bool = True,
    centrado: bool = False,
) -> None:
    """Rótulos 2D sobre puntos del modelo, con la fuente de la interfaz y, con ``caja``,
    sobre una caja del color del panel (como los valores de la vista de frente). Con
    ``centrado``, el texto queda centrado en el punto (letra de las burbujas)."""
    if not len(textos):
        return
    plotter.add_point_labels(
        np.asarray(puntos, dtype=float).reshape(-1, 3),
        textos,
        font_size=tam,
        font_file=archivo_fuente(_familia(), negrita),
        bold=negrita,
        text_color=color,
        shape_color=estilo.PANEL,
        shape_opacity=0.86 if caja else 0.0,
        shape="rect" if caja else None,
        show_points=False,
        always_visible=True,
        margin=2,
        pickable=False,
        justification_horizontal="center" if centrado else None,
        justification_vertical="center" if centrado else None,
    )


def _texto_etiqueta(plotter: pv.BasePlotter, texto: str, tam: int) -> None:
    """Etiqueta del diagrama para las capturas sin ventana: chica, con borde y abajo a
    la izquierda, como la de la vista de frente (en la ventana es un ``QLabel``)."""
    actor = plotter.add_text(texto, position=(10, 10), font_size=tam, color=estilo.TEXTO)
    prop = actor.GetTextProperty()
    archivo = archivo_fuente(_familia())
    if archivo:
        prop.SetFontFamily(4)  # VTK_FONT_FILE
        prop.SetFontFile(archivo)
    prop.SetFontSize(tam)
    prop.SetFrame(True)
    prop.SetFrameColor(*_rgb(estilo.BORDE))
    prop.SetBackgroundColor(*_rgb(estilo.PANEL))
    prop.SetBackgroundOpacity(1.0)


def _rgb(color: str) -> tuple[float, float, float]:
    r, g, b = (int(color[k : k + 2], 16) / 255 for k in (1, 3, 5))
    return r, g, b


class _Lineal(TypedDict):
    """Opciones de ``add_mesh`` de lo que se dibuja sin luz ni selección."""

    lighting: bool
    pickable: bool


def dibujar(
    plotter: pv.BasePlotter,
    escena: escena3d.Escena,
    seleccion: Seleccion | None = None,
    texto: str = "",
    paso_grilla: float | None = None,
    ejes: bool = True,
    vacio: str = "Agregá nudos y barras en la tabla de Geometría",
    tam_texto: int = PIXELES_TEXTO,
) -> dict:
    """Dibuja ``escena`` en un ``pyvista.Plotter`` (o ``QtInteractor``) vacío, en el
    estilo A · Técnico lineal (Idea 9).
    Con ``paso_grilla`` (en unidades del modelo) dibuja la grilla del terreno debajo;
    sin ``ejes`` no dibuja el triedro (el visor tiene su brújula de vistas). ``texto``
    es la etiqueta del diagrama (la ventana la pone como ``QLabel``, fuera de VTK) y
    ``tam_texto`` el alto de los rótulos en píxeles.
    Devuelve los actores con nombre, para elegir barras con el mouse."""
    import pyvista as pv

    plotter.clear()
    plotter.set_background(estilo.PANEL)  # type: ignore[arg-type]  # PyVista anota mal sus métodos con functools.wraps
    actores: dict = {}
    if not escena.barras:
        plotter.add_text(
            vacio,
            position="upper_left",
            font_size=10,
            color=estilo.TEXTO_3,
        )
        return actores

    t = escena.tamano
    u = {"f": escena.unidades.get("f", ""), "l": escena.unidades.get("l", "")}
    lineal: _Lineal = {"lighting": False, "pickable": False}
    if paso_grilla:
        grilla = _grilla_terreno(escena, paso_grilla)
        for lineas, color in grilla:
            plotter.add_mesh(lineas, color=color, line_width=1, **lineal)
    if escena.ejes_proyecto:
        lineas, circulos, centros, nombres = _ejes_proyecto(escena.ejes_proyecto, t)
        if lineas:
            plotter.add_mesh(
                _segmentos(*trazos(lineas, np.array(PATRON_EJE) * t)),
                color=estilo.TEXTO_3,
                line_width=1,
                **lineal,
            )
            plotter.add_mesh(_lineas(circulos), color=estilo.TEXTO_3, line_width=1, **lineal)
            _rotulos(
                plotter,
                centros,
                nombres,
                estilo.TEXTO_2,
                tam_texto,
                True,
                caja=False,
                centrado=True,
            )
    if escena.rellenos:
        for signo, color in ((1, estilo.POSITIVO), (-1, estilo.NEGATIVO)):
            partes = [r for r in escena.rellenos if r.signo == signo]
            if not partes:
                continue
            plotter.add_mesh(_franjas(partes), color=color, opacity=OPACIDAD_RELLENO, **lineal)
            plotter.add_mesh(
                _lineas([r.borde for r in partes]),
                color=color,
                line_width=ANCHO_DIAGRAMA,
                **lineal,
            )
        o, signos = escena.ordenadas, escena.signo_ordenadas
        for signo, color in ((1, estilo.POSITIVO), (-1, estilo.NEGATIVO)):
            sel = signos == signo
            if sel.any():
                plotter.add_mesh(
                    _segmentos(o[sel, 0], o[sel, 1]),
                    color=color,
                    line_width=1,
                    opacity=OPACIDAD_ORDENADAS,
                    **lineal,
                )
    if escena.etiquetas:
        for signo, color in ((1, estilo.POSITIVO), (-1, estilo.NEGATIVO)):
            et = [e for e in escena.etiquetas if (e.valor > 0) == (signo > 0)]
            _rotulos(
                plotter,
                [e.punto for e in et],
                [_fmt(e.valor) for e in et],
                color,
                tam_texto,
                negrita=True,
            )
    if escena.deformada:
        plotter.add_mesh(
            _segmentos(*trazos(list(escena.deformada), np.array(PATRON_DEFORMADA) * t)),
            color=estilo.ACENTO,
            line_width=ANCHO_DEFORMADA,
            **lineal,
        )
    if escena.cargas:
        cuerpos, puntas, rotulos = _flechas(escena.cargas, t)
        color = color_carga()
        plotter.add_mesh(cuerpos, color=color, line_width=ANCHO_CARGA, **lineal)
        plotter.add_mesh(puntas, color=color, **lineal)
        _rotulos(
            plotter,
            [p for p, _, _ in rotulos],
            [
                f"q = {_fmt(v)} {u['f']}/{u['l']}" if d else f"P = {_fmt(v)} {u['f']}"
                for _, v, d in rotulos
            ],
            color,
            tam_texto,
        )
    # Piezas del edificio (#74): sólidas con el color de su material (por defecto) o,
    # en la vista alámbrica, volúmenes tenues con aristas finas detrás del modelo.
    if escena.solida:
        _piezas_solidas(plotter, escena)
    elif len(escena.cajas) and len(escena.colores_cajas) == len(escena.cajas):
        # Etapa Dimensionamiento (U7): cada pieza con el color de su estado.
        for color in dict.fromkeys(escena.colores_cajas):
            idx = [k for k, c in enumerate(escena.colores_cajas) if c == color]
            plotter.add_mesh(
                _cajas(escena.cajas[idx]),
                color=color,
                opacity=0.35,
                show_edges=True,
                edge_color=color,
                line_width=1,
                **lineal,
            )
    elif len(escena.cajas):
        plotter.add_mesh(
            _cajas(escena.cajas),
            color=estilo.TEXTO_3,
            opacity=0.12,
            show_edges=True,
            edge_color=estilo.TEXTO_3,
            line_width=1,
            **lineal,
        )
    if escena.losas and not escena.solida:
        plotter.add_mesh(_poligonos(escena.losas), color=estilo.TEXTO_3, opacity=0.08, **lineal)
    if escena.huecos:
        # Borde de los huecos de las losas (#148), fino como las aristas de las piezas.
        plotter.add_mesh(_lineas(escena.huecos), color=estilo.TEXTO_3, line_width=1, **lineal)
    if escena.brazos:
        plotter.add_mesh(_lineas(escena.brazos), color=estilo.ACENTO, line_width=4, **lineal)
    if escena.diafragmas:
        plotter.add_mesh(
            _lineas(escena.diafragmas),
            color=estilo.ACENTO,
            line_width=1,
            opacity=0.5,
            **lineal,
        )
        maestros = np.array([c for _, c in escena.maestros])
        plotter.add_points(
            pv.PolyData(maestros),
            color=estilo.ACENTO,
            point_size=LADO_NUDO + 1,
            render_points_as_spheres=False,
            **lineal,
        )

    barras = _lineas([np.vstack([b.p_i, b.p_j]) for b in escena.barras])
    barras.cell_data["barra"] = np.array([b.id for b in escena.barras])
    actores["barras"] = plotter.add_mesh(
        barras,
        color=estilo.ESTRUCTURA,
        line_width=ANCHO_BARRA,
        lighting=False,
        pickable=True,
    )
    marcadas = set(escena.resaltadas)
    if seleccion is not None and seleccion.tipo == "barra":
        marcadas.add(seleccion.id)
    if marcadas:
        elegida = [np.vstack([b.p_i, b.p_j]) for b in escena.barras if b.id in marcadas]
        if elegida:
            plotter.add_mesh(
                _lineas(elegida), color=estilo.ACENTO, line_width=ANCHO_ELEGIDA, **lineal
            )
    if escena.apoyos:
        plotter.add_mesh(
            _apoyos(escena.apoyos, t), color=estilo.TEXTO_2, line_width=ANCHO_SIMBOLO, **lineal
        )
    ids = list(escena.nudos) if escena.ver_nudos else []
    if ids:
        # Cuadradito hueco, como en la vista de frente: el borde y, encima, el relleno.
        puntos = np.array([escena.nudos[i] for i in ids])
        elegido = np.array([seleccion == Seleccion("nudo", i) for i in ids])
        lado = LADO_NUDO if escena.rotulos_nudos else LADO_NUDO - 2
        for tam, colores in (
            (lado, (estilo.ACENTO, estilo.ESTRUCTURA)),
            (lado - 3, (estilo.ACENTO_SUAVE, estilo.PANEL)),
        ):
            rgb = np.array([_rgb(colores[0]), _rgb(colores[1])])[np.where(elegido, 0, 1)]
            plotter.add_points(
                pv.PolyData(puntos),
                scalars=(rgb * 255).round().astype(np.uint8),
                rgb=True,
                point_size=tam,
                render_points_as_spheres=False,
                **lineal,
            )
    if ids and escena.rotulos_nudos:
        _rotulos(
            plotter,
            puntos + np.array([0.02, 0.0, 0.03]) * t,
            [f"N{i}" for i in ids],
            estilo.TEXTO_3,
            tam_texto,
            caja=False,
        )
    if texto:
        _texto_etiqueta(plotter, texto, tam_texto)
    if ejes:
        plotter.add_axes(color=estilo.TEXTO_2, line_width=2, labels_off=False)  # type: ignore[call-arg]  # PyVista anota mal sus métodos con functools.wraps
    return actores


def poner_camara(plotter: pv.BasePlotter, camara: camara3d.Camara3D, alto: float) -> None:
    """Pasa la cámara de Nervi a la de VTK (``alto``: alto del lienzo en píxeles)."""
    p = camara.a_vtk(alto)
    cam = plotter.renderer.GetActiveCamera()
    cam.SetFocalPoint(*p["focal_point"])
    cam.SetPosition(*p["position"])
    cam.SetViewUp(*p["up"])
    cam.SetParallelScale(p["parallel_scale"])
    cam.SetViewAngle(p["view_angle"])
    cam.SetParallelProjection(p["parallel_projection"])
    plotter.renderer.ResetCameraClippingRange()
    # Sin esto, PyVista vuelve a encuadrar a su manera en el primer dibujo.
    plotter.camera_set = True


def camara_de_encuadre(
    escena: escena3d.Escena,
    ancho: float,
    alto: float,
    vista: str | tuple[float, float] = "isometrica",
    perspectiva: bool = False,
) -> camara3d.Camara3D:
    """Cámara que muestra todo el modelo desde ``vista`` (ver ``camara3d.encuadre``)."""
    return camara3d.encuadre(puntos_visibles(escena), ancho, alto, vista, perspectiva=perspectiva)


def puntos_visibles(escena: escena3d.Escena) -> np.ndarray:
    """Nudos, bordes de los diagramas, deformada, colas de las flechas de carga y ejes de
    proyecto con sus burbujas: lo que tiene que entrar en el encuadre."""
    partes = [np.array(list(escena.nudos.values()))] if escena.nudos else []
    partes += [r.borde for r in escena.rellenos]
    partes += list(escena.deformada)
    largo = escena3d.LARGO_CARGA * escena.tamano
    partes += [np.array([f.punta - f.direccion * largo]) for f in escena.cargas]
    if escena.ejes_proyecto:
        lineas, circulos, _, _ = _ejes_proyecto(escena.ejes_proyecto, escena.tamano)
        partes += lineas + circulos
    return np.vstack(partes) if partes else np.zeros((0, 3))


def encuadrar(plotter: pv.BasePlotter, escena: escena3d.Escena, vista: str = "frente") -> None:
    """Cámara de frente al pórtico (mirando hacia +Y, con X a la derecha, como
    la vista de frente) o isométrica, con Z hacia arriba."""
    ancho, alto = plotter.window_size
    poner_camara(plotter, camara_de_encuadre(escena, ancho, alto, vista), alto)


def capturar(
    modelo: dict,
    ruta: str | Path,
    resultado: ResultadoCaso | None = None,
    indices: Indices | None = None,
    clave: str = "M",
    nombre: str = "",
    vista: str = "isometrica",
    tamano: tuple[int, int] = (1200, 800),
    seleccion: Seleccion | None = None,
    cargas: bool = True,
) -> Path:
    """Renderiza el modelo y sus resultados a una imagen PNG, sin pantalla."""
    import pyvista as pv

    escena = escena3d.armar(modelo, resultado, indices, clave, nombre if cargas else "")
    plotter = pv.Plotter(off_screen=True, window_size=list(tamano))
    try:
        dibujar(plotter, escena, seleccion, leyenda(escena, clave, nombre, modelo["unidades"]))
        encuadrar(plotter, escena, vista)
        ruta = Path(ruta)
        plotter.screenshot(str(ruta))
    finally:
        plotter.close()
    return ruta


def barra_en(plotter: pv.BasePlotter, actores: dict, x: int, y: int) -> int | None:
    """``id`` de la barra dibujada por ``dibujar`` bajo el punto ``(x, y)`` de la
    ventana de VTK (origen abajo a la izquierda), o ``None``."""
    from vtkmodules.vtkRenderingCore import vtkCellPicker

    actor = actores.get("barras")
    if actor is None:
        return None
    picker = vtkCellPicker()
    picker.SetTolerance(0.01)
    picker.PickFromListOn()
    picker.AddPickList(actor)
    if not picker.Pick(x, y, 0, plotter.renderer):
        return None
    celda = picker.GetCellId()
    ids = actor.mapper.dataset.cell_data["barra"]
    return int(ids[celda]) if 0 <= celda < len(ids) else None


def a_pantalla(plotter: pv.BasePlotter, punto: Sequence[float] | np.ndarray) -> tuple[int, int]:
    """Punto global -> píxel de VTK (origen abajo a la izquierda)."""
    r = plotter.renderer
    r.SetWorldPoint(*punto, 1.0)
    r.WorldToDisplay()
    x, y, _ = r.GetDisplayPoint()
    return round(x), round(y)


# --- Widget ----------------------------------------------------------------------------
class Vista3D(QWidget):
    """Vista 3D del visor único. Nervi maneja el mouse y el teclado; VTK solo dibuja.

    - Arrastrar con el botón derecho (o el izquierdo): girar alrededor del punto que
      está bajo el cursor, con Z siempre arriba (:mod:`nervi.gui.camara3d`).
    - Botón del medio, o Mayús + botón izquierdo, arrastrado: desplazar.
    - Rueda: acercar o alejar hacia el cursor. ``F`` o ``Inicio``: encuadrar.
    - Clic en una barra: la elige, igual que en la vista de frente.
    - Brújula de vistas abajo a la derecha: mirar desde un eje.

    Con :attr:`edificio` muestra el edificio (#74): el modelo de cálculo generado,
    sus piezas o los dos (*Mostrar*, arriba a la izquierda) y los resultados del
    último cálculo del edificio. Un clic en una barra avisa con :attr:`barra_pulsada`
    (la ventana elige el elemento del edificio del que sale).
    """

    diagrama_cambiado = Signal(str)
    #: Clic en el edificio: la barra del modelo de cálculo (``None``: en el vacío).
    barra_pulsada = Signal(object)

    #: Duración de la transición de la cámara, en milisegundos (0: sin animación).
    DURACION_MS = 220
    #: Píxeles que hay que mover el mouse para que un clic pase a ser un arrastre.
    UMBRAL_ARRASTRE = 4
    #: Cómo se maneja el visor: la ventana lo muestra en la barra de estado al entrar
    #: en 3D (nada más flota sobre el dibujo, docs/interfaz.md zona 6 y §3.1).
    AYUDA = "Arrastrar: girar · Medio: desplazar · Rueda: zoom · F: encuadrar"

    def __init__(self, sesion: Sesion, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        from pyvistaqt import QtInteractor
        from vtkmodules.vtkInteractionStyle import vtkInteractorStyleUser

        self.sesion = sesion
        self.diagrama = "M"
        #: Plano local de los diagramas del edificio (:data:`escena3d.PLANOS`).
        self.plano = "xy"
        #: Eje del pórtico del edificio que se mira de frente; ``""``, todo el edificio.
        self.eje = ""
        self.mostrar_valores = True
        #: Los diagramas de resultados se ven solo en la etapa Cálculo.
        self.ver_resultados = True
        self.mostrar_cargas = True
        self.perspectiva = False
        #: Muestra el edificio (modelo de cálculo generado) en vez del pórtico plano.
        self.edificio = False
        #: Qué se ve del edificio: ``"edificio"``, ``"calculo"`` o ``"ambos"``.
        self.mostrar = "ambos"
        #: Barras resaltadas en el edificio (las del elemento elegido).
        self.resaltadas: set[int] = set()
        #: Elemento elegido del edificio ``(lista, id)``: en la vista sólida se pinta
        #: su pieza, porque las barras quedan dentro de los volúmenes.
        self.eleccion: tuple[str, int] | None = None
        #: Vista sólida del edificio (por defecto) o alámbrica: *Ver > Vista alámbrica*
        #: y *Preferencias > Interfaz > Vista alámbrica* (26/12/2026).
        self.solida = True
        #: Etapa Dimensionamiento (U7): ``(lista, id, piso) -> (estado, relación)`` del
        #: diseño al día, o ``None``. Pinta las piezas del edificio según cumplan.
        self.estados = None
        self.escena: escena3d.Escena | None = None
        self.camara: camara3d.Camara3D | None = None
        #: Documento que se está mostrando: al abrir otro, la cámara se encuadra de nuevo.
        self._doc = sesion.doc
        self._actores: dict = {}
        self._animacion: QVariantAnimation | None = None
        #: Arrastre en curso: ("girar" | "desplazar" | "clic", último punto, punto inicial)
        self._arrastre: tuple[str, QPointF, QPointF] | None = None
        self._pivote: np.ndarray | None = None

        capa = QVBoxLayout(self)
        capa.setContentsMargins(0, 0, 0, 0)
        capa.setSpacing(0)
        self.plotter = QtInteractor(self, auto_update=False)
        self.lienzo = self.plotter.interactor
        capa.addWidget(self.lienzo, 1)
        # Sin estilo de interacción de VTK: los eventos los maneja eventFilter.
        self.plotter.iren.interactor.SetInteractorStyle(vtkInteractorStyleUser())
        self.lienzo.installEventFilter(self)

        self.botones_navegacion = BotonesNavegacion(self)
        self.b_cargas = estilo.nombrado(QPushButton("Cargas"), "segmento")
        self.b_cargas.setCheckable(True)
        self.b_cargas.setChecked(True)
        self.b_cargas.setToolTip("Mostrar las cargas de la combinación")
        self.b_cargas.toggled.connect(self._cargas)
        self.botones_navegacion.capa_grupo.addWidget(self.b_cargas)
        # Vista alámbrica del edificio (26/12/2026): mismo ajuste que Ver > Vista alámbrica.
        self.b_alambrica = self.botones_navegacion.agregar_alambrica()
        self.b_alambrica.hide()
        # Cubo de vistas (Idea 8): la ventana atiende sus pedidos (y decide si un clic
        # en el Frente de un pórtico vuelve a la vista plana).
        self.brujula = Brujula(self)
        # Etiqueta del diagrama: la misma etiqueta chica con borde de la vista de frente,
        # abajo a la izquierda, con la fuente de la interfaz (Idea 9).
        self.etiqueta = estilo.nombrado(QLabel(self), "etiqueta_lienzo")
        self.etiqueta.hide()
        # Mostrar: Físico · Analítico · Ambos, solo con el edificio y en Cálculo (Idea 10).
        self.grupo_mostrar = QWidget(self)
        m = QHBoxLayout(self.grupo_mostrar)
        m.setContentsMargins(0, 0, 0, 0)
        m.setSpacing(8)
        m.addWidget(estilo.nombrado(QLabel("Mostrar"), "tenue"))
        segmentos = estilo.nombrado(QWidget(), "grupo")
        g = QHBoxLayout(segmentos)
        g.setContentsMargins(2, 2, 2, 2)
        g.setSpacing(2)
        grupo = QButtonGroup(self)
        self.botones_mostrar: dict[str, QPushButton] = {}
        for clave, texto in escena3d.MOSTRAR.items():
            b = estilo.nombrado(QPushButton(texto), "segmento")
            b.setCheckable(True)
            b.clicked.connect(lambda _=False, c=clave: self.elegir_mostrar(c))
            grupo.addButton(b)
            self.botones_mostrar[clave] = b
            g.addWidget(b)
        self.botones_mostrar[self.mostrar].setChecked(True)
        m.addWidget(segmentos)
        self.grupo_mostrar.adjustSize()
        self.grupo_mostrar.hide()

        # Antes que ``actualizar``, que encuadra si no hay cámara.
        for senal in (sesion.modelo_cambiado, sesion.fisico_cambiado):
            senal.connect(self._cambio_geometria)
        for senal in (
            sesion.modelo_cambiado,
            sesion.resultados_cambiados,
            sesion.seleccion_cambiada,
            sesion.fisico_cambiado,
        ):
            senal.connect(self.actualizar)
        sesion.archivo_cambiado.connect(self._nuevo_archivo)
        self.actualizar()

    # --- Lo que se muestra ------------------------------------------------------------
    def elegir_diagrama(self, clave: str) -> None:
        if clave in escena3d.DIAGRAMAS and clave != self.diagrama:
            self.diagrama = clave
            self.diagrama_cambiado.emit(clave)
            self.actualizar()

    def _cargas(self, activo: bool) -> None:
        self.mostrar_cargas = activo
        self.actualizar()

    def elegir_plano(self, plano: str) -> None:
        """Plano local de los diagramas del edificio (:data:`escena3d.PLANOS`)."""
        if plano in escena3d.PLANOS and plano != self.plano:
            self.plano = plano
            self.actualizar()

    def elegir_eje(self, eje: str) -> None:
        """Muestra solo el pórtico del eje ``eje`` del edificio, de frente; ``""``
        vuelve al edificio entero, en isométrica."""
        if eje == self.eje:
            return
        self.eje = eje
        self.actualizar()
        if not self.edificio or self.escena is None or not self.escena.nudos:
            return

        normal = escena3d.ejes_portico(self.sesion.modelo_fisico()).get(eje)
        vista = (escena3d.acimut_portico(normal), 0.0) if normal is not None else "isometrica"
        self.animar_a(self.encuadre(vista))

    def mostrar_edificio(self, activo: bool) -> None:
        """Pasa a mostrar el edificio (``True``) o el pórtico plano."""
        if activo != self.edificio:
            self.edificio = activo
            self.camara = None
        self.grupo_mostrar.setVisible(activo and self.ver_resultados)
        # Las cargas del pórtico no van en el edificio: se ven en la planta.
        self.b_cargas.setVisible(not activo)
        self.b_alambrica.setVisible(activo)
        self.botones_navegacion.adjustSize()
        self.actualizar()

    def elegir_mostrar(self, clave: str) -> None:
        """*Mostrar* del edificio en Cálculo: ``"edificio"`` (*Físico*), ``"calculo"``
        (*Analítico*) o ``"ambos"``."""
        self.mostrar = clave
        self.botones_mostrar[clave].setChecked(True)
        self.actualizar()

    def resaltar(self, barras: Iterable[int], eleccion: tuple[str, int] | None = None) -> None:
        """Resalta las barras del elemento elegido del edificio y, en la vista sólida,
        su pieza (``eleccion``, ``(lista, id)``)."""
        barras = set(barras)
        if barras != self.resaltadas or eleccion != self.eleccion:
            self.resaltadas = barras
            self.eleccion = eleccion
            if self.edificio:
                self.actualizar()

    def poner_solida(self, solida: bool) -> None:
        """Vista sólida (``True``, por defecto) o alámbrica del edificio. Lo llama la
        ventana al aplicar el ajuste; el botón queda marcado sin avisar."""
        self.b_alambrica.blockSignals(True)
        self.b_alambrica.setChecked(not solida)
        self.b_alambrica.blockSignals(False)
        if solida != self.solida:
            self.solida = solida
            if self.edificio:
                self.actualizar()

    def _nuevo_archivo(self) -> None:
        """Olvida la cámara solo si se abrió otro proyecto. ``archivo_cambiado`` también
        avisa cada edición y cada guardado, que no tienen que mover la vista."""
        if self.sesion.doc is not self._doc:
            self._doc = self.sesion.doc
            self.detener_animacion()
            self.camara = None

    def _cambio_geometria(self) -> None:
        """Si se dibujó con el 3D tapado (en la planta o de frente), al volver se
        encuadra todo; si se está mirando, la vista queda donde está."""
        if not self.isVisible():
            self.camara = None

    def _paso_grilla(self) -> float:
        """Un metro en las unidades del modelo."""
        return 1.0 / METROS.get(self.sesion.modelo["unidades"]["longitud"], 1.0)

    def _actualizar_edificio(self) -> None:
        s = self.sesion
        texto = ""
        # Idea 10: el modelo analítico del edificio se mira en Cálculo; en Modelo y
        # Cargas (sin resultados) se ve solo el edificio que se dibuja.
        self.grupo_mostrar.setVisible(self.ver_resultados)
        try:
            mc = s.modelo_calculo() if s.es_edificio else None
        except (ValueError, KeyError) as e:
            mc, texto = None, f"No se pudo generar el modelo de cálculo: {e}"
        if mc is None or mc.n_barras == 0:
            self.escena = escena3d.Escena({}, [], [], 1.0)
            vacio = texto or "Dibujá columnas, vigas y muros en la planta del edificio"
            self._actores = dibujar(self.plotter, self.escena, None, "", ejes=False, vacio=vacio)
            self._poner_etiqueta("")
            self._poner_camara()
            return

        res = (s.envolvente_edificio() or s.resultado_edificio()) if self.ver_resultados else None
        mf = s.modelo_fisico()
        if self.eje and self.eje not in escena3d.ejes_portico(mf):
            self.eje = ""
        eje = self.eje if self.ver_resultados else ""
        self.escena = escena3d.armar_edificio(
            mc,
            mf,
            s.resultados_edificio if s.edificio_al_dia and self.ver_resultados else None,
            res,
            self.diagrama,
            self.mostrar if self.ver_resultados else "edificio",
            self.mostrar_valores,
            self.plano,
            eje,
        )
        self.escena.resaltadas = set(self.resaltadas)
        self.escena.solida = self.solida
        self.escena.elegidos = {self.eleccion} if self.eleccion is not None else set()
        if self.ver_resultados:
            self.escena.opacidad_piezas = OPACIDAD_SOLIDA_CALCULO
        if self.estados is not None and len(self.escena.cajas):
            colores = {"cumple": estilo.OK, "no cumple": estilo.NEGATIVO}
            self.escena.colores_cajas = [
                colores.get(self.estados(lista, i, piso)[0], estilo.TEXTO_3)
                for lista, i, piso in escena3d.orden_piezas(s.modelo_fisico())
            ]
        if res is None:
            texto = "Sin resultados: calculá con F5" if self.ver_resultados else ""
        else:
            texto = leyenda(
                self.escena,
                self.diagrama,
                s.rotulo_resultado(),
                {"fuerza": "kN", "longitud": mc.longitud},
                self.plano,
                eje,
            )
        self._actores = dibujar(
            self.plotter,
            self.escena,
            None,
            paso_grilla=1.0 / METROS.get(mc.longitud, 1.0),
            ejes=False,
            tam_texto=self.tam_texto(),
        )
        self._poner_etiqueta(texto)
        if self.camara is None:
            self.camara = self.encuadre("isometrica")
        self._poner_camara()

    def actualizar(self) -> None:
        if self.edificio:
            self._actualizar_edificio()
            return
        s = self.sesion
        res = s.resultado() if self.ver_resultados else None
        nombre = s.combinacion or (s.nombres_resultado() or [""])[0]
        self.escena = escena3d.armar(
            s.modelo,
            res,
            s.indices,
            self.diagrama,
            nombre if self.mostrar_cargas else "",
            self.mostrar_valores,
        )
        if res is None and not self.ver_resultados:
            texto = f"Cargas · {nombre}" if nombre and self.mostrar_cargas else ""
        elif res is None and s.modelo["barras"]:
            texto = "Sin resultados: calculá con F5"
            if nombre and self.mostrar_cargas:
                texto = f"Cargas · {nombre} · {texto[0].lower()}{texto[1:]}"
        else:
            texto = leyenda(self.escena, self.diagrama, nombre, s.modelo["unidades"])
        self._actores = dibujar(
            self.plotter,
            self.escena,
            s.seleccion,
            paso_grilla=self._paso_grilla(),
            ejes=False,
            tam_texto=self.tam_texto(),
        )
        self._poner_etiqueta(texto if self.escena.barras else "")
        if self.camara is None and self.escena.barras:
            self.camara = self.encuadre("isometrica")
        self._poner_camara()

    def tam_texto(self) -> int:
        """Alto en píxeles de VTK de un texto de :data:`PUNTOS_TEXTO` puntos, como el de la
        vista de frente (VTK cuenta píxeles físicos)."""
        dpi = self.logicalDpiY() or 96
        return max(1, round(PUNTOS_TEXTO * dpi / 72 * self.devicePixelRatioF()))

    def _poner_etiqueta(self, texto: str) -> None:
        self.etiqueta.setText(texto)
        self.etiqueta.setVisible(bool(texto))
        self._acomodar_etiqueta()

    def _acomodar_etiqueta(self) -> None:
        e = self.etiqueta
        e.adjustSize()
        e.move(10, self.height() - e.height() - 10)
        e.raise_()

    # --- Cámara -----------------------------------------------------------------------
    def _tamano(self) -> tuple[float, float]:
        return float(max(self.lienzo.width(), 1)), float(max(self.lienzo.height(), 1))

    def encuadre(self, vista: str | tuple[float, float] = "isometrica") -> camara3d.Camara3D:
        """Cámara que muestra todo el modelo desde ``vista``."""
        if self.escena is None:
            raise ValueError("no hay nada dibujado que encuadrar")
        w, h = self._tamano()
        return camara_de_encuadre(self.escena, w, h, vista, self.perspectiva)

    def _poner_camara(self) -> None:
        if self.camara is not None:
            poner_camara(self.plotter, self.camara, self._tamano()[1])
            self.brujula.mostrar(self.camara)
        self.plotter.render()

    def poner(self, camara: camara3d.Camara3D) -> None:
        """Cambia la cámara sin transición."""
        self.detener_animacion()
        self.camara = camara
        self._poner_camara()

    def animar_a(
        self, destino: camara3d.Camara3D, al_terminar: Callable[[], object] | None = None
    ) -> None:
        """Lleva la cámara a ``destino`` con una transición corta."""
        self.detener_animacion()
        origen = self.camara
        if origen is None or self.DURACION_MS <= 0 or not self.isVisible():
            self.poner(destino)
            if al_terminar is not None:
                al_terminar()
            return

        anim = QVariantAnimation(self)
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.setDuration(self.DURACION_MS)

        def paso(t: float) -> None:
            self.camara = camara3d.interpolar(origen, destino, float(t))
            self._poner_camara()

        def fin() -> None:
            self._animacion = None
            self.camara = destino
            self._poner_camara()
            if al_terminar is not None:
                al_terminar()

        anim.valueChanged.connect(paso)
        anim.finished.connect(fin)
        self._animacion = anim
        anim.start()

    def detener_animacion(self) -> None:
        if self._animacion is not None:
            anim, self._animacion = self._animacion, None
            anim.finished.disconnect()
            anim.stop()

    def ir_a(self, vista: str | tuple[float, float]) -> None:
        """Encuadra el modelo desde ``vista``: un nombre de ``camara3d.VISTAS``, un
        extremo de la brújula (``"+Z"``…) o ``(acimut, elevación)``."""
        if self.escena is None or not self.escena.nudos:
            return
        if isinstance(vista, str) and vista in camara3d.EXTREMOS:
            vista = camara3d.EXTREMOS[vista]
        self.animar_a(self.encuadre(vista))

    def orientar(self, acimut: float, elevacion: float) -> None:
        """Gira la cámara a ``(acimut, elevación)`` sin cambiar el zoom, alrededor del
        centro del modelo (la órbita del cubo de vistas)."""
        if self.camara is None:
            return
        self.detener_animacion()
        pivote = self.escena.centro if self.escena is not None and self.escena.nudos else None
        self.poner(self.camara.orientar(acimut, elevacion, pivote))

    def encuadrar(self, vista: str | tuple[float, float] | None = None) -> None:
        """Muestra todo el modelo; sin ``vista``, desde la orientación actual."""
        if self.camara is not None and vista is None:
            vista = (self.camara.acimut, self.camara.elevacion)
        self.ir_a(vista or "isometrica")

    def elegir_perspectiva(self, activa: bool) -> None:
        self.perspectiva = activa
        if self.camara is not None:
            self.poner(replace(self.camara, perspectiva=activa))

    def zoom(self, factor: float, cursor: QPointF | None = None) -> None:
        if self.camara is None:
            return
        w, h = self._tamano()
        x, y = (w / 2, h / 2) if cursor is None else (cursor.x(), cursor.y())
        self.poner(self.camara.acercar(factor, x, y, w, h))

    # --- Giro y desplazamiento --------------------------------------------------------
    def punto_en(self, x: float, y: float) -> np.ndarray | None:
        """Punto del modelo dibujado bajo el píxel ``(x, y)`` del lienzo, o ``None``."""
        from vtkmodules.vtkRenderingCore import vtkCellPicker

        r = self.lienzo.devicePixelRatioF()
        picker = vtkCellPicker()
        picker.SetTolerance(0.005)
        if not picker.Pick(x * r, (self._tamano()[1] - y) * r, 0, self.plotter.renderer):
            return None
        return np.array(picker.GetPickPosition())

    def empezar_giro(self, pos: QPointF, pivote: ArrayLike | None = None) -> None:
        """Empieza a girar desde ``pos``, alrededor de ``pivote`` (o del punto del modelo
        bajo el cursor; si no hay, del centro del modelo)."""
        self.detener_animacion()
        if pivote is None:
            pivote = self.punto_en(pos.x(), pos.y())
        if pivote is None and self.escena is not None and self.escena.nudos:
            pivote = self.escena.centro
        self._pivote = None if pivote is None else np.asarray(pivote, float)
        self._arrastre = ("girar", pos, pos)
        self._marcar_pivote()

    def girar(self, dx: float, dy: float) -> None:
        if self.camara is not None:
            self.poner(self.camara.girar(dx, dy, self._pivote))

    def terminar_arrastre(self) -> None:
        self._arrastre = None
        self._pivote = None
        self._marcar_pivote()
        self.lienzo.unsetCursor()

    def _marcar_pivote(self) -> None:
        """Marca el centro de giro mientras se gira."""
        self.plotter.remove_actor("centro_giro", render=False)  # type: ignore[arg-type]  # PyVista anota mal sus métodos con functools.wraps
        if self._pivote is not None and self._arrastre is not None:
            import pyvista as pv

            self.plotter.add_mesh(
                pv.PolyData(self._pivote.reshape(1, 3)),
                color=estilo.ACENTO,
                point_size=14,
                render_points_as_spheres=True,
                pickable=False,
                name="centro_giro",
            )
        self.plotter.render()

    # --- Eventos del lienzo de VTK ----------------------------------------------------
    def eventFilter(self, objeto: QObject, evento: QEvent) -> bool:
        if objeto is not self.lienzo:
            return False
        tipo = evento.type()
        # Cada tipo de evento llega con su clase de Qt; ``isinstance`` se lo dice a mypy.
        if tipo == QEvent.Type.MouseButtonPress and isinstance(evento, QMouseEvent):
            self._presionar(evento)
        elif tipo == QEvent.Type.MouseMove and isinstance(evento, QMouseEvent):
            self._mover(evento)
        elif tipo == QEvent.Type.MouseButtonRelease and isinstance(evento, QMouseEvent):
            self._soltar(evento)
        elif tipo == QEvent.Type.MouseButtonDblClick and isinstance(evento, QMouseEvent):
            if evento.button() == Qt.MouseButton.MiddleButton:
                self.encuadrar()
        elif tipo == QEvent.Type.Wheel and isinstance(evento, QWheelEvent):
            pasos = evento.angleDelta().y() / 120
            if pasos:
                self.zoom(FACTOR_RUEDA**pasos, evento.position())
        elif tipo == QEvent.Type.KeyPress and isinstance(evento, QKeyEvent):
            return self._tecla(evento)
        elif tipo in (QEvent.Type.KeyRelease, QEvent.Type.ContextMenu):
            pass
        else:
            return False
        return True

    def _presionar(self, evento: QMouseEvent) -> None:
        self.lienzo.setFocus()
        pos, boton = evento.position(), evento.button()
        if boton == Qt.MouseButton.MiddleButton or (
            boton == Qt.MouseButton.LeftButton
            and evento.modifiers() & Qt.KeyboardModifier.ShiftModifier
        ):
            self.detener_animacion()
            self._arrastre = ("desplazar", pos, pos)
            self.lienzo.setCursor(Qt.CursorShape.ClosedHandCursor)
        elif boton == Qt.MouseButton.RightButton:
            self.empezar_giro(pos)
        elif boton == Qt.MouseButton.LeftButton:
            # Clic o giro: se sabe al mover más que el umbral.
            self._arrastre = ("clic", pos, pos)

    def _mover(self, evento: QMouseEvent) -> None:
        if self._arrastre is None:
            # El giro empezó en la vista de frente y sigue acá con el botón apretado.
            return
        modo, ultimo, inicio = self._arrastre
        pos = evento.position()
        if modo == "clic":
            d = pos - inicio
            if abs(d.x()) + abs(d.y()) <= self.UMBRAL_ARRASTRE:
                return
            self.empezar_giro(inicio)
            modo, ultimo = "girar", inicio
        d = pos - ultimo
        if modo == "girar":
            self.girar(d.x(), d.y())
        elif self.camara is not None:  # sin nada dibujado no hay cámara que mover
            self.poner(self.camara.desplazar(d.x(), d.y()))
        self._arrastre = (modo, pos, inicio)

    def _soltar(self, evento: QMouseEvent) -> None:
        if self._arrastre is None:
            return
        modo, _ultimo, inicio = self._arrastre
        self.terminar_arrastre()
        if modo == "clic" and evento.button() == Qt.MouseButton.LeftButton:
            barra = self.barra_en_lienzo(inicio.x(), inicio.y())
            if self.edificio:
                self.barra_pulsada.emit(barra)
                return
            self.sesion.seleccionar(Seleccion("barra", barra) if barra is not None else None)

    def _tecla(self, evento: QKeyEvent) -> bool:
        tecla = evento.key()
        if tecla in (Qt.Key.Key_F, Qt.Key.Key_Home) and not evento.modifiers():
            self.encuadrar()
        elif tecla in (Qt.Key.Key_Plus, Qt.Key.Key_Equal):
            self.zoom(FACTOR_RUEDA)
        elif tecla == Qt.Key.Key_Minus:
            self.zoom(1 / FACTOR_RUEDA)
        # Las demás teclas no llegan a VTK (sus atajos, como "q", cierran o cambian el
        # dibujo); los atajos de la ventana se resuelven antes.
        return True

    def resizeEvent(self, evento: QResizeEvent) -> None:
        super().resizeEvent(evento)
        self.botones_navegacion.acomodar()
        self.brujula.acomodar()
        self.grupo_mostrar.move(12, 12)
        self.grupo_mostrar.raise_()
        self._acomodar_etiqueta()
        self.botones_navegacion.raise_()
        self.brujula.raise_()

    # --- Selección con el mouse ---------------------------------------------------------
    def barra_en(self, x: int, y: int) -> int | None:
        """``id`` de la barra bajo el punto ``(x, y)`` de VTK (origen abajo a la izquierda)."""
        return barra_en(self.plotter, self._actores, x, y)

    def barra_en_lienzo(self, x: float, y: float) -> int | None:
        """``id`` de la barra bajo el píxel ``(x, y)`` del lienzo (origen arriba)."""
        r = self.lienzo.devicePixelRatioF()
        return self.barra_en(round(x * r), round((self._tamano()[1] - y) * r))

    def closeEvent(self, evento: QCloseEvent) -> None:
        self.detener_animacion()
        self.plotter.close()
        super().closeEvent(evento)


class SinVisor3D(QWidget):
    """Lo que se ve en la pestaña 3D cuando faltan PyVista o VTK."""

    def __init__(self, motivo: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        capa = QVBoxLayout(self)
        capa.addStretch()
        lbl = QLabel(motivo)
        lbl.setWordWrap(True)
        lbl.setObjectName("tenue")
        lbl.setStyleSheet("padding: 24px;")
        capa.addWidget(lbl)
        capa.addStretch()


def crear(sesion: Sesion, parent: QWidget | None = None) -> QWidget:
    """``Vista3D`` si hay PyVista y OpenGL; si no, un aviso con lo que falta."""
    motivo = disponible()
    if motivo is None and os.environ.get("NERVI_SIN_3D"):
        motivo = "Visor 3D desactivado (NERVI_SIN_3D)."
    if motivo is not None:
        return SinVisor3D(motivo, parent)
    try:
        return Vista3D(sesion, parent)
    except Exception as e:  # noqa: BLE001 sin OpenGL, por ejemplo: se muestra el motivo
        return SinVisor3D(f"No se pudo iniciar el visor 3D: {e}", parent)
