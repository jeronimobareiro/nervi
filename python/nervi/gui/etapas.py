# SPDX-License-Identifier: GPL-3.0-or-later
"""Etapas de trabajo de la ventana: Modelo › Cargas › Cálculo › Dimensionamiento › Memoria.

La etapa elegida arriba manda sobre toda la ventana (``docs/diseno-interfaz.md``
§Etapas): qué barra contextual, qué herramientas de dibujo, qué secciones del árbol,
qué datos de Propiedades y qué tablas se ven. Este módulo guarda las reglas, sin Qt;
la ventana (:mod:`nervi.gui.ventana`) las aplica.

- **Modelo**: la geometría. Es la única etapa del edificio con *Dibujar*.
- **Cargas**: casos, cargas por piso y de las losas, combinaciones y variables del
  proyecto. En el pórtico plano tiene las herramientas *Puntual* y *Repartida*.
- **Cálculo**: el análisis y sus resultados (antes, Análisis y Resultados). No se
  edita: un clic elige.
- **Dimensionamiento**: el diseño según norma. Tampoco se edita.
- **Memoria**: la memoria de cálculo en PDF (U10): capítulos, páginas y carátula
  (:mod:`nervi.gui.memoria`). Sin dibujo ni tablas.
"""

from __future__ import annotations

from . import arbol

#: Nombre de cada etapa, en orden. *Memoria* está encendida desde U10 (22/12/2026).
ETAPAS = ("Modelo", "Cargas", "Cálculo", "Dimensionamiento", "Memoria")
MODELO, CARGAS, CALCULO, DIMENSIONAMIENTO, MEMORIA = range(5)
#: Ícono del catálogo (``nervi.gui.iconos``) de cada etapa.
ICONOS = ("modelo", "cargas_planta", "momento_flector", "armadura", "memoria")
#: Título del panel izquierdo según la etapa; en Modelo depende de si es un edificio.
TITULOS_PANEL = {
    CARGAS: "Cargas",
    CALCULO: "Cálculo",
    DIMENSIONAMIENTO: "Dimensionamiento",
    MEMORIA: "Memoria",
}

#: Herramientas de la vista 2D del pórtico plano en cada etapa que se edita.
HERRAMIENTAS_PORTICO = {
    MODELO: ("seleccionar", "nudo", "barra", "apoyo"),
    CARGAS: ("seleccionar", "puntual", "repartida"),
}
#: Secciones del árbol del pórtico plano en cada etapa.
SECCIONES_PORTICO = {
    MODELO: ("nudos", "barras", "apoyos", "secciones"),
    CARGAS: ("cargas", "combinaciones"),
    CALCULO: ("combinaciones", "cargas", "barras", "nudos"),
    DIMENSIONAMIENTO: ("barras", "secciones"),
}
#: Controles propios de la barra contextual en cada etapa (además de los del visor).
#: ``"norma"``: ícono y desplegable de la norma de hormigón activa (capa de normas).
CONTROLES_BARRA = {
    # Calco (Idea 5, M30): el DXF detrás de la planta se ve y engancha donde se dibuja.
    MODELO: ("calco",),
    # Combinaciones del edificio (U5): botón que abre su ventana emergente.
    CARGAS: ("combinaciones",),
    DIMENSIONAMIENTO: ("norma",),
}
#: Tablas del edificio en cada etapa que se edita.
TABLAS_EDIFICIO = {
    MODELO: (
        "pisos",
        "ejes",
        "columnas",
        "vigas",
        "losas",
        "huecos",
        "muros",
        "materiales",
        "secciones",
        "revision",  # Revisión de geometría (M32, M33)
    ),
    CARGAS: ("pisos", "losas", "muros"),  # muros: empuje de suelo H (#150)
}
#: Ventanas emergentes de cada etapa que se abren desde un elemento (zona 10 de
#: ``docs/interfaz.md``). ``"columna"``: la ventana *Columna* de la Idea 6, con doble
#: clic sobre una columna de la planta o *Columna completa…* de Propiedades.
EMERGENTES = {MODELO: ("columna",), CARGAS: ("combinaciones",)}
#: Etapas en que la planta escribe la luz de cada viga con las cotas (Idea 1, U9). En
#: Cálculo no, porque ahí van los diagramas sobre las vigas.
LUCES_VIGAS = (MODELO, CARGAS, DIMENSIONAMIENTO, MEMORIA)
#: Columnas de las tablas del edificio que son cargas: se ven solo en Cargas. Las de
#: superficie de pisos y losas (D, L, Lr, S), el viento de cada piso (Wx, Wy) y el
#: empuje de suelo de los muros (H y el lado del suelo), issue #150.
COLUMNAS_CARGA = ("permanente", "sobrecarga", "techo", "nieve", "viento", "empuje")
#: Columnas que se ven en Cargas además de las cargas (para reconocer la fila).
COLUMNAS_EN_CARGAS = ("id", "nombre", "nivel", "espesor", "desde", "hasta", *COLUMNAS_CARGA)


def editable(etapa: int) -> bool:
    """En Modelo y Cargas se edita; en Cálculo y Dimensionamiento un clic solo elige."""
    return etapa in (MODELO, CARGAS)


def etapa_de_herramienta(clave: str, edificio: bool) -> int:
    """Etapa en la que está la herramienta de dibujo ``clave``."""
    if not edificio and clave in HERRAMIENTAS_PORTICO[CARGAS] and clave != "seleccionar":
        return CARGAS
    return MODELO


def filtrar_secciones(filas: list[arbol.Fila], claves: tuple[str, ...]) -> list[arbol.Fila]:
    """Las filas de las secciones ``claves`` del árbol, en ese orden."""
    return [f for clave in claves for f in filas if f.clave == clave]


def filas_cargas(
    mf, piso: int | None, combinaciones=None, norma: str = "", propias: bool = False
) -> list[arbol.Fila]:
    """Panel *Cargas* de un edificio: casos, cargas por piso, losas del piso que se ve,
    combinaciones (las de la norma de cargas ``norma`` o, con ``propias``, las del
    proyecto) y variables del proyecto."""
    from .. import normas
    from ..idealizacion import casos_de
    from ..idealizacion import combinaciones as generar

    casos = casos_de(mf)
    norma = norma or normas.POR_DEFECTO["cargas"]
    combinaciones = combinaciones if combinaciones is not None else generar(norma, casos)

    F = arbol.Fila
    detalle = {
        "D": ("Permanente", "con el peso propio"),
        "L": ("Sobrecarga", ""),
        "Lr": ("Sobrecarga de techo", ""),
        "S": ("Nieve", ""),
        "H": ("Empuje de suelo", "sobre los muros"),
        "Wx": ("Viento en X", ""),
        "Wy": ("Viento en Y", ""),
    }
    s = [F("cargas", "Casos de carga", grupo=True, cantidad=len(casos))]
    s += [F("cargas", c, *detalle.get(c, ("", ""))) for c in casos]
    pisos = list(reversed(mf.pisos_ordenados()))
    s.append(F("pisos", "Cargas por piso", grupo=True, cantidad=len(pisos)))
    for p in pisos:
        d, l_ = p.get("permanente"), p.get("sobrecarga")
        if d is None and l_ is None:
            dato = "sin cargas"
        else:
            dato = f"D {_n(d)} · L {_n(l_)} kN/m²"
        extra = [f"{k} {_n(p[c])} kN/m²" for k, c in (("Lr", "techo"), ("S", "nieve")) if p.get(c)]
        if any(p.get("viento") or ()):
            fx, fy = p["viento"]
            extra.append(f"W {_n(fx)} · {_n(fy)} kN")
        if extra:
            dato = (
                " · ".join([dato, *extra]) if d is not None or l_ is not None else " · ".join(extra)
            )
        s.append(F("pisos", p["nombre"], dato=dato, ref=p["id"]))
    losas = mf.en_piso(piso)["losas"] if piso is not None else []
    s.append(F("losas", "Losas del piso", grupo=True, cantidad=len(losas)))
    for losa in losas:
        con_cargas = any(losa.get(k) is not None for k in COLUMNAS_CARGA)
        nombre = losa.get("nombre") or f"L{losa['id']}"
        s.append(F("losas", nombre, "propias" if con_cargas else "del piso", ref=losa["id"]))
    s.append(F("combinaciones", "Combinaciones", grupo=True, cantidad=len(combinaciones)))
    s += [F("combinaciones", nombre, "propia" if propias else norma) for nombre in combinaciones]
    s.append(F("preferencias", "Variables del proyecto", grupo=True, cantidad=2))
    s += [
        F("preferencias", "Unidades", f"{mf.longitud} · kN · MPa"),
        F("preferencias", "Peso propio", "desde el material"),
    ]
    return s


def filas_calculo(sesion) -> list[arbol.Fila]:
    """Panel *Cálculo* de un edificio: estado, combinaciones (eligen el diagrama),
    casos y el modelo de cálculo generado."""
    F = arbol.Fila
    if sesion.edificio_al_dia:
        estado = ("Al día", "resultados de todas las combinaciones")
    elif sesion.resultados_edificio is not None:
        estado = ("Desactualizado", "calculá de nuevo con F5")
    else:
        estado = ("Sin calcular", "calculá con F5")
    s = [F("ok", "Estado", grupo=True), F("ok", *estado)]
    casos, combinaciones = sesion.casos_edificio(), list(sesion.combinaciones_edificio())
    s.append(F("combinaciones", "Combinaciones", grupo=True, cantidad=len(combinaciones)))
    s += [F("combinaciones", n) for n in combinaciones]
    s.append(F("cargas", "Casos", grupo=True, cantidad=len(casos)))
    s += [F("cargas", n, arbol.NOMBRES_CASO.get(n.upper(), "")) for n in casos]
    try:
        mc = sesion.modelo_calculo()
    except (ValueError, KeyError):
        mc = None
    s.append(F("modelo", "Modelo de cálculo", grupo=True))
    if mc is None:
        s.append(F("modelo", "Sin generar", "revisá el edificio"))
    else:
        s += [
            F("modelo", "Nudos", dato=str(len(mc.nudos))),
            F("modelo", "Barras", dato=str(mc.n_barras)),
        ]
    return s


def _n(v) -> str:
    return "0" if v is None else f"{v:g}"
