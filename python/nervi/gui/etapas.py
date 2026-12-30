# SPDX-License-Identifier: GPL-3.0-or-later
"""Etapas de trabajo de la ventana: Modelo › Cargas › Cálculo › Dimensionamiento › Memoria.

La etapa elegida arriba manda sobre toda la ventana (``docs/diseno-interfaz.md``
§Etapas): qué barra contextual, qué herramientas de dibujo, qué secciones del árbol,
qué datos de Propiedades y qué tablas se ven. Este módulo guarda las reglas, sin Qt;
la ventana (:mod:`nervi.gui.ventana`) las aplica.

- **Modelo**: la geometría. Es la única etapa que cambia la geometría.
- **Cargas**: casos, cargas por piso y de las losas, cargas en planta, combinaciones y
  variables del proyecto. En el pórtico plano tiene las herramientas *Puntual* y
  *Repartida*; en el edificio, *Carga puntual*, *Carga lineal* y *Carga en zona*, que se
  dibujan en la planta y se reparten a vigas y muros (U19).
- **Cálculo**: el análisis y sus resultados (antes, Análisis y Resultados). No se
  edita: un clic elige.
- **Dimensionamiento**: el diseño según norma. Tampoco se edita.
- **Memoria**: la memoria de cálculo en PDF (U10): capítulos, páginas y carátula
  (:mod:`nervi.gui.memoria`). Sin dibujo ni tablas.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import TYPE_CHECKING

from .. import amplificacion, rotulos
from . import arbol

if TYPE_CHECKING:
    from ..fisico import ModeloFisico
    from .sesion import Sesion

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
#: Herramientas de la planta del edificio que son de la etapa Cargas (U19). Las demás,
#: menos Seleccionar, son de Modelo.
HERRAMIENTAS_CARGAS_EDIFICIO = ("carga_puntual", "carga_lineal", "carga_zona", "asignar_destino")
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
    # Predimensionado (C8, U11): botón que prende la capa en la planta y *Aplicar
    # propuestas (N)*.
    MODELO: ("calco", "predimensionado"),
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
        "predimensionado",  # Predimensionado (C8, U11)
    ),
    # muros: empuje de suelo H (#150); cargas: las cargas en planta (U19).
    # destinos: los usos de los locales con su valor (C8, U11).
    CARGAS: ("pisos", "losas", "muros", "cargas", "destinos"),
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
COLUMNAS_CARGA = (
    "destino",
    "permanente",
    "sobrecarga",
    "techo",
    "nieve",
    "viento",
    "empuje",
)
#: Columnas que se ven en Cargas además de las cargas (para reconocer la fila).
COLUMNAS_EN_CARGAS = ("id", "nombre", "nivel", "espesor", "desde", "hasta", *COLUMNAS_CARGA)


def editable(etapa: int) -> bool:
    """En Modelo y Cargas se edita; en Cálculo y Dimensionamiento un clic solo elige."""
    return etapa in (MODELO, CARGAS)


def etapa_de_herramienta(clave: str, edificio: bool) -> int:
    """Etapa en la que está la herramienta de dibujo ``clave``."""
    if not edificio and clave in HERRAMIENTAS_PORTICO[CARGAS] and clave != "seleccionar":
        return CARGAS
    if edificio and clave in HERRAMIENTAS_CARGAS_EDIFICIO:
        return CARGAS
    return MODELO


def herramienta_visible(clave: str, etapa: int) -> bool:
    """Si la herramienta ``clave`` de la planta del edificio se ve en ``etapa``:
    Seleccionar siempre, las de cargas en Cargas y las demás en Modelo."""
    if clave == "seleccionar":
        return True
    return (clave in HERRAMIENTAS_CARGAS_EDIFICIO) == (etapa == CARGAS)


def filtrar_secciones(filas: list[arbol.Fila], claves: tuple[str, ...]) -> list[arbol.Fila]:
    """Las filas de las secciones ``claves`` del árbol, en ese orden."""
    return [f for clave in claves for f in filas if f.clave == clave]


def filas_cargas(
    mf: ModeloFisico,
    piso: int | None,
    combinaciones: Mapping[str, Mapping[str, float]] | None = None,
    norma: str = "",
    propias: Sequence[Mapping] | None = None,
) -> list[arbol.Fila]:
    """Panel *Cargas* de un edificio: casos, cargas por piso, losas y cargas en planta
    del piso que se ve, combinaciones (las de la norma de cargas ``norma`` o las
    ``propias`` del proyecto) y variables del proyecto."""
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
    # Destinos (C8, U11): cada uno con su valor y cuántas losas lo usan.
    from .destinos import efectivo
    from .destinos import texto_valor as valor_destino

    destinos = mf.lista("destinos")
    usadas = [efectivo(mf, losa) for losa in mf.lista("losas")]
    s.append(F("destinos", "Destinos", grupo=True, cantidad=len(destinos)))
    for d in destinos:
        n = usadas.count(d["id"])
        valor = valor_destino(d)
        s.append(
            F(
                "destinos",
                d["nombre"],
                f"{SIMBOLO_CASO[d['caso']]} {valor}" + (" kN/m²" if "valor" in d else ""),
                f"{n} losa{'s' * (n != 1)}",
            )
        )
    losas = mf.en_piso(piso)["losas"] if piso is not None else []
    s.append(F("losas", "Losas del piso", grupo=True, cantidad=len(losas)))
    for losa in losas:
        con_cargas = any(losa.get(k) is not None for k in COLUMNAS_CARGA)
        nombre = losa.get("nombre") or f"L{losa['id']}"
        s.append(F("losas", nombre, "propias" if con_cargas else "del piso", ref=losa["id"]))
    cargas = mf.en_piso(piso)["cargas"] if piso is not None else []
    s.append(F("cargas_planta", "Cargas en planta", grupo=True, cantidad=len(cargas)))
    for c in cargas:
        s.append(
            F(
                "cargas_planta",
                nombre_carga(c),
                f"{TIPO_CARGA[forma_carga(c)]} · {SIMBOLO_CASO[c['caso']]}",
                texto_valor(c),
                ref=c["id"],
            )
        )
    s.append(F("combinaciones", "Combinaciones", grupo=True, cantidad=len(combinaciones)))
    s += filas_combinaciones(
        rotulos.combinaciones(combinaciones, propias or ()), norma if propias is None else "propia"
    )
    s.append(F("preferencias", "Variables del proyecto", grupo=True, cantidad=2))
    s += [
        F("preferencias", "Unidades", f"{mf.longitud} · kN · MPa"),
        F("preferencias", "Peso propio", "desde el material"),
    ]
    return s


def filas_combinaciones(
    combinaciones: Mapping[str, rotulos.RotuloCombinacion], origen: str = ""
) -> list[arbol.Fila]:
    """Las combinaciones del edificio con su rótulo corto («ELU 2» · «1,2 D + 1,6 L»); el
    artículo de la norma va en la ayuda emergente."""
    return [
        arbol.Fila("combinaciones", r.corto, r.nombre, origen, interno=nombre, ayuda=r.ayuda)
        for nombre, r in combinaciones.items()
    ]


def filas_calculo(sesion: Sesion) -> list[arbol.Fila]:
    """Panel *Cálculo* de un edificio: estado, combinaciones (eligen el diagrama),
    casos y el modelo de cálculo generado."""
    F = arbol.Fila
    if sesion.edificio_al_dia:
        estado = ("Al día", rotulos.cantidad(len(sesion.combinaciones_edificio())))
    elif sesion.resultados_edificio is not None:
        estado = ("Desactualizado", "calculá de nuevo con F5")
    else:
        estado = ("Sin calcular", "calculá con F5")
    s = [F("ok", "Estado", grupo=True), F("ok", *estado)]
    s += _fila_segundo_orden(sesion)
    casos, combinaciones = (
        sesion.casos_edificio(),
        filas_combinaciones(sesion.rotulos_combinacion()),
    )
    s.append(F("combinaciones", "Combinaciones", grupo=True, cantidad=len(combinaciones)))
    for nombre, juntas in sesion.envolventes_edificio().items():
        s.append(
            F("combinaciones", "Env.", nombre, interno=nombre, ayuda=rotulos.cantidad(len(juntas)))
        )
    s += combinaciones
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


def _fila_segundo_orden(sesion: Sesion) -> list[arbol.Fila]:
    """Con P-Δ prendido, cuánto amplifica la deriva de piso respecto del primer orden
    (la mayor entre todas las combinaciones, :func:`nervi.amplificacion.maxima`)."""
    if not sesion.segundo_orden:
        return []
    res = sesion.resultados_edificio
    if not sesion.edificio_al_dia or res is None or not res.segundo_orden:
        return [arbol.Fila("ok", "P-Δ", "prendido, falta calcular")]
    mayor = amplificacion.maxima(res)
    if mayor is None:
        return [arbol.Fila("ok", "P-Δ", "sin derivas de piso")]
    nombre = sesion.rotulos_combinacion().get(mayor[1])
    return [
        arbol.Fila(
            "ok",
            "P-Δ",
            f"deriva ×{rotulos.coma(mayor[0], 3)} máx.",
            ayuda=f"La mayor amplificación de deriva de piso respecto del primer orden, "
            f"en {nombre.corto if nombre else mayor[1]}",
        )
    ]


def _n(v: float | None) -> str:
    return "0" if v is None else f"{v:g}"


#: Nombre de cada forma de carga en planta (U19), para el árbol, las tablas y
#: Propiedades.
TIPO_CARGA = {"puntual": "Puntual", "lineal": "Lineal", "zona": "En zona"}
#: Prefijo del código de una carga en planta sin nombre: CP1, CL2, CZ3.
PREFIJO_CARGA = {"puntual": "CP", "lineal": "CL", "zona": "CZ"}
#: Símbolo de cada caso de superficie en la norma de cargas.
SIMBOLO_CASO = {"permanente": "D", "sobrecarga": "L", "techo": "Lr", "nieve": "S"}
#: Unidad del valor de cada forma de carga.
UNIDAD_CARGA = {"puntual": "kN", "lineal": "kN/m", "zona": "kN/m²"}


def forma_carga(carga: dict) -> str:
    """``"puntual"``, ``"lineal"`` o ``"zona"`` (:func:`nervi.formato.fisico.forma_carga`)."""
    from ..formato.fisico import forma_carga as forma

    return forma(carga)


def nombre_carga(carga: dict) -> str:
    """Código de una carga en planta: su nombre o, si no tiene, CP, CL o CZ y su id."""
    return carga.get("nombre") or f"{PREFIJO_CARGA[forma_carga(carga)]}{carga['id']}"


def texto_valor(carga: dict) -> str:
    """Valor de la carga con su unidad: «10,00 kN/m», «4,00 → 8,00 kN/m», «20,0 kN»."""
    forma = forma_carga(carga)
    decimales = 1 if forma == "puntual" else 2
    texto = f"{carga['valor']:.{decimales}f}"
    fin = carga.get("valor_fin")
    if fin is not None and fin != carga["valor"]:
        texto += f" → {fin:.{decimales}f}"
    return f"{texto} {UNIDAD_CARGA[forma]}".replace(".", ",")
