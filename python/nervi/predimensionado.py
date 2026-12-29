# SPDX-License-Identifier: GPL-3.0-or-later
"""Predimensionado del edificio (C8, issue #82).

Propone secciones iniciales para las losas, las vigas y las columnas de hormigón
de un :class:`nervi.fisico.ModeloFisico` antes de calcular, cada una con la regla y
el artículo de la norma de hormigón del proyecto (ACI 318-19 o CIRSOC 201-2005):

- **losas**: altura mínima por luz y apoyos en una dirección o en voladizo
  (ACI 318-19 Tabla 7.3.1.1) y, en paños rectangulares apoyados en sus cuatro
  bordes, en dos direcciones con la rigidez de sus vigas (§8.3.1.2);
- **vigas**: altura mínima por luz y continuidad (Tabla 9.3.1.1);
- **columnas**: las cargas bajan por el mismo camino que en la etapa Cargas. El
  reparto (:func:`nervi.reparto.repartir`) da a cada viga sus zonas tributarias de
  losa (con la sobrecarga de cada losa por su destino, :mod:`nervi.usos`) y las
  cargas en planta; cada viga suma su peso propio y lo lleva a sus apoyos
  (columnas, muros u otras vigas) como simplemente apoyada entre ellos; cada
  columna suma su peso y acumula desde arriba (también entre columnas modeladas
  piso por piso en el mismo punto). La sobrecarga se reduce, si se pide, con el
  área tributaria que llega a la columna (ASCE 7-16 §4.7.2 o CIRSOC 101-2005
  §4.8.1); la carga axial mayorada sale de las combinaciones gravitatorias y el
  área bruta necesaria, de la compresión centrada (§22.4.2).

Las cuentas van en Rust (``nervi_core::predimensionado``); este módulo arma los
datos, redondea las propuestas y las aplica si la persona las acepta
(:func:`aplicar`). Lo que todavía no cubre: losas no rectangulares o sin vigas
(C12), perfiles de acero (C9), viento y sismo (el predimensionado es solo
gravitatorio: la verificación sale del cálculo) y la continuidad de las vigas (se
toman simplemente apoyadas entre columnas, como el área tributaria clásica). El
peso de vigas y columnas es el de su sección actual.
"""

from __future__ import annotations

import math
from collections.abc import Collection
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import numpy as np

from . import _core, normas, usos
from .reparto import A_METROS, PESO_HORMIGON, TOL_RELATIVA, repartir

if TYPE_CHECKING:
    from .fisico import ModeloFisico

#: Artículos de cada norma de hormigón para las reglas del predimensionado. ACI 318-19
#: y CIRSOC 201-2005 usan los mismos coeficientes en estos artículos.
_CITAS: dict[str, dict[str, str]] = {
    "ACI 318-19": {
        "una_direccion": "Tabla 7.3.1.1",
        "voladizo": "Tabla 7.3.1.1",
        "dos_direcciones": "§8.3.1.2",
        "viga": "Tabla 9.3.1.1",
        "columna": "§22.4.2.1 y Tabla 21.2.2",
    },
    "CIRSOC 201-2005": {
        "una_direccion": "Tabla 9.5(a)",
        "voladizo": "Tabla 9.5(a)",
        "dos_direcciones": "§9.5.3.3",
        "viga": "Tabla 9.5(a)",
        "columna": "§10.3.6.2 y §9.3.2.2",
    },
}

#: Por qué una losa no se predimensionó, para mostrarlo.
MOTIVOS_LOSA = {
    "no_rectangular": "el contorno no es un rectángulo",
    "apoyos": "le faltan bordes apoyados en vigas o muros",
    "sin_vigas": "las vigas son tan flexibles que es una losa sin vigas (C12)",
}

#: Combinaciones gravitatorias del axil de las columnas, por norma de cargas.
_CITAS_AXIL = {
    "ASCE 7-16": "ASCE 7-16 §2.3.1 (1) a (3)",
    "CIRSOC 101-2005": "CIRSOC 201-2005 §9.2.1 (9-1) a (9-3)",
}


@dataclass(frozen=True)
class PropuestaLosa:
    id: int
    #: ``"una_direccion"``, ``"voladizo"`` o ``"dos_direcciones"``; vacío si no se hizo.
    tipo: str
    #: Cómo apoya el tramo (una dirección): ``"simple"``, ``"un_extremo_continuo"``,
    #: ``"ambos_continuos"`` o ``"voladizo"``.
    apoyos: str
    #: Luz con que se calculó, m (la libre larga en dos direcciones).
    luz: float
    #: Altura mínima según la norma, mm.
    h_minima: float
    #: Espesor propuesto (la mínima redondeada hacia arriba), mm.
    espesor: float
    #: Espesor que tiene ahora, mm.
    actual: float
    #: Dos direcciones: luz libre larga sobre corta y ``αfm`` con el espesor mínimo.
    beta: float = 0.0
    alfa_fm: float = 0.0
    cita: str = ""
    #: Si no se hizo, por qué (clave de :data:`MOTIVOS_LOSA`).
    motivo: str = ""

    @property
    def hecha(self) -> bool:
        return not self.motivo


@dataclass(frozen=True)
class PropuestaViga:
    id: int
    apoyos: str
    luz: float
    h_minima: float
    #: Sección propuesta ``(b, h)`` en mm: el ancho actual y la altura redondeada.
    b: float
    h: float
    actual: tuple[float, float]
    cita: str = ""
    #: ``"sin_apoyos"`` si ningún extremo apoya.
    motivo: str = ""

    @property
    def hecha(self) -> bool:
        return not self.motivo


@dataclass(frozen=True)
class TramoPropuesto:
    """Tramo de columna debajo del piso ``piso`` (id)."""

    piso: int
    #: Área tributaria de losa que le llega por las vigas en ese piso y acumulada
    #: con los de arriba, m².
    area_piso: float
    area: float
    #: Cargas acumuladas sin mayorar, kN.
    d: float
    l: float
    lr: float
    s: float
    #: Sobrecarga después de la reducción y factor aplicado a la parte reducible.
    l_reducida: float
    factor: float
    #: Carga axial mayorada, kN, y área bruta necesaria, mm².
    pu: float
    ag: float
    #: Lado (sección cuadrada) o diámetro (circular) propuesto, mm.
    lado: float


@dataclass(frozen=True)
class PropuestaColumna:
    id: int
    #: ``"rectangular"`` (se propone cuadrada) o ``"circular"``, como la actual.
    forma: str
    #: De abajo hacia arriba.
    tramos: tuple[TramoPropuesto, ...]
    cita: str = ""


@dataclass
class Predimensionado:
    """Propuestas del predimensionado de un edificio."""

    norma_hormigon: str
    norma_cargas: str
    losas: list[PropuestaLosa] = field(default_factory=list)
    vigas: list[PropuestaViga] = field(default_factory=list)
    columnas: list[PropuestaColumna] = field(default_factory=list)
    #: Avisos para quien proyecta (destinos sin valor, losas sin predimensionar…).
    avisos: list[str] = field(default_factory=list)
    #: Lo que las vigas llevan a muros y lo que no llega a ningún apoyo, kN por caso
    #: (``"D"``, ``"L"``, ``"Lr"``, ``"S"``): con lo que reciben las columnas, suma
    #: todas las cargas gravitatorias del edificio.
    a_muros: dict[str, float] = field(default_factory=dict)
    sin_apoyo: dict[str, float] = field(default_factory=dict)


def _redondear(x: float, paso: float) -> float:
    """``x`` (mm) redondeado hacia arriba al múltiplo de ``paso``."""
    return math.ceil(x / paso - 1e-9) * paso


def _modulo(material: dict) -> float:
    """Módulo de elasticidad del hormigón, MPa: el dado o ``4700 √f'c`` (ACI 318-19
    §19.2.2.1(b); CIRSOC 201-2005 §8.5.1). Solo importa la razón entre vigas y losas."""
    if "E" in material:
        return float(material["E"])
    return 4700.0 * math.sqrt(float(material.get("fc", 25.0)))


def predimensionar(
    mf: ModeloFisico,
    *,
    norma_hormigon: str = normas.POR_DEFECTO["hormigon"],
    norma_cargas: str = normas.POR_DEFECTO["cargas"],
    fy: float = 420.0,
    cuantia: float = 0.01,
    reducir_sobrecarga: bool = False,
    kll: float = 4.0,
    paso_losa: float = 10.0,
    paso_viga: float = 50.0,
    paso_columna: float = 50.0,
    lado_minimo: float = 250.0,
    tol: float | None = None,
) -> Predimensionado:
    """Propuestas de espesor de losas, altura de vigas y sección de columnas.

    ``fy`` (MPa) es el acero de armar; ``cuantia`` la de las columnas que se supone
    (``0,01 ≤ ρ ≤ 0,08``, ACI 318-19 §10.6.1.1); ``reducir_sobrecarga`` aplica la
    reducción por área de influencia con ``kll`` (Tabla 4.7-1: 4 en columnas sin
    losas en voladizo). Los ``paso_*`` (mm) redondean hacia arriba cada propuesta, y
    ninguna columna queda con lado menor que ``lado_minimo`` (mm).
    """
    if norma_hormigon not in _CITAS:
        raise ValueError(
            f"el predimensionado todavía no tiene la norma {norma_hormigon}; "
            f"disponibles: {sorted(_CITAS)}"
        )
    if not 0.01 <= cuantia <= 0.08:
        raise ValueError("la cuantía de las columnas va de 0,01 a 0,08 (ACI 318-19 §10.6.1.1)")
    citas = _CITAS[norma_hormigon]
    a_m = A_METROS[mf.longitud]
    datos = mf._datos  # solo lectura: sin copiar (como nervi.reparto)
    pisos = sorted(datos["pisos"], key=lambda p: p["nivel"])
    indice = {p["id"]: k for k, p in enumerate(pisos)}
    materiales = {m["id"]: m for m in datos["materiales"]}
    secciones = {s["id"]: s for s in datos["secciones"]}
    destinos = {d["id"]: d for d in datos.get("destinos", [])}
    if tol is None:
        coords = [abs(c) for v in datos["vigas"] for c in (*v["p1"], *v["p2"])]
        coords += [abs(c) for l in datos["losas"] for q in l["contorno"] for c in q]
        tol = TOL_RELATIVA * max(max(coords, default=0.0) * a_m, 1.0)

    def m(p: list[float]) -> tuple[float, float]:
        return (float(p[0]) * a_m, float(p[1]) * a_m)

    def lados(s: dict) -> tuple[float, float]:
        if s["forma"] == "circular":
            return float(s["d"]), float(s["d"])
        return float(s["b"]), float(s["h"])

    vigas_py = []
    for v in datos["vigas"]:
        b, h = lados(secciones[v["seccion"]])
        vigas_py.append(
            (
                indice[v["piso"]],
                *m(v["p1"]),
                *m(v["p2"]),
                b * 1e-3,
                h * 1e-3,
                _modulo(materiales[v["material"]]),
            )
        )
    muros_py = []
    for w in datos["muros"]:
        for k in range(indice[w["desde"]] + 1, indice[w["hasta"]] + 1):
            muros_py.append((k, *m(w["p1"]), *m(w["p2"])))
    columnas_py = []
    for c in datos["columnas"]:
        # El punto de la columna es el nudo adonde llegan las vigas: con él se
        # reconocen las columnas apiladas (una por piso) y se reparte el área.
        x, y = m(c["punto"])
        columnas_py.append((x, y, indice[c["desde"]], indice[c["hasta"]]))

    res = Predimensionado(norma_hormigon, norma_cargas)
    pref = normas.obtener("hormigon", norma_hormigon).prefijo or norma_hormigon

    # --- Losas ---
    losas_py = [
        (indice[l["piso"]], [m(q) for q in l["contorno"]], _modulo(materiales[l["material"]]))
        for l in datos["losas"]
    ]
    for l, r in zip(
        datos["losas"],
        _core.predimensionar_losas(losas_py, vigas_py, muros_py, fy, tol),
        strict=True,
    ):
        estado, tipo, apoyos, luz, h, beta, alfa = r
        if estado != "hecho":
            res.losas.append(
                PropuestaLosa(l["id"], "", "", 0.0, 0.0, 0.0, float(l["espesor"]), motivo=estado)
            )
            res.avisos.append(f"Losa {l.get('nombre', l['id'])}: {MOTIVOS_LOSA[estado]}.")
            continue
        res.losas.append(
            PropuestaLosa(
                l["id"],
                tipo,
                apoyos,
                luz,
                h * 1e3,
                _redondear(h * 1e3, paso_losa),
                float(l["espesor"]),
                beta,
                alfa,
                f"{pref} {citas[tipo]}",
            )
        )

    # --- Vigas ---
    for v, (apoyos, luz, h) in zip(
        datos["vigas"],
        _core.predimensionar_vigas(vigas_py, columnas_py, muros_py, fy, tol),
        strict=True,
    ):
        b, h_actual = lados(secciones[v["seccion"]])
        if not apoyos:
            res.vigas.append(
                PropuestaViga(
                    v["id"], "", 0.0, 0.0, b, h_actual, (b, h_actual), motivo="sin_apoyos"
                )
            )
            res.avisos.append(f"Viga {v.get('nombre', v['id'])}: ningún extremo apoya.")
            continue
        res.vigas.append(
            PropuestaViga(
                v["id"],
                apoyos,
                luz,
                h * 1e3,
                b,
                _redondear(h * 1e3, paso_viga),
                (b, h_actual),
                f"{pref} {citas['viga']}",
            )
        )

    # --- Columnas ---
    # Las cargas de las vigas salen del reparto de la etapa Cargas: las mismas zonas
    # tributarias y cargas en planta que se ven ahí.
    rep = repartir(mf)
    destino_piso = {p["id"]: p.get("destino") for p in pisos}
    reducibles = {i: usos.reducible(d, norma_cargas) for i, d in destinos.items()}
    red_losa: dict[int, bool] = {}
    for l in datos["losas"]:
        q = rep.cargas_losa[l["id"]]
        # El destino que de verdad usa la losa: el suyo si tiene valor; si no, el del
        # piso (la misma regla que nervi.reparto.cargas_losa). Reducible si su destino
        # lo es y la sobrecarga que lleva no pasa de 4,79 kN/m² (ASCE 7-16 §4.7.3).
        d_efectivo = l.get("destino")
        if "valor" not in destinos.get(d_efectivo, {}):
            d_efectivo = destino_piso[l["piso"]]
        red_losa[l["id"]] = (
            reducibles.get(d_efectivo, False)
            and q["sobrecarga"] <= usos.SOBRECARGA_MAXIMA_REDUCIBLE
        )
        if l["id"] not in rep.repartidas:
            res.avisos.append(
                f"Losa {l.get('nombre', l['id'])}: no se reparte entera a vigas o muros "
                "(ver Cargas); lo que no se reparte no llega a las columnas."
            )

    # Cada tramo del reparto, en componentes [A, A red., D, L red., L no red., Lr, S]
    # por metro en a y en b (arreglos, sin recorrer los tramos en Python).
    arr = rep.arreglos()
    fila_viga = {v["id"]: k for k, v in enumerate(datos["vigas"])}
    viga_de_apoyo = np.array([fila_viga[i] if t == "vigas" else -1 for t, i in arr.apoyos] + [-1])
    red_de_losa = np.array([red_losa[i] for i in arr.ids_losas] + [False])
    piezas = arr.piezas
    losa = piezas[:, 0].astype(np.int64)
    viga = viga_de_apoyo[piezas[:, 1].astype(np.int64)]
    red = red_de_losa[losa]  # -1 (cargas en planta): no reducible

    def componentes(lineal: np.ndarray, ancho: np.ndarray) -> np.ndarray:
        """K×C (casos de CASOS) -> K×7."""
        w = ancho * a_m
        l = lineal[:, 2]
        return np.column_stack(
            [
                w,
                np.where(red, w, 0.0),
                lineal[:, 0] + lineal[:, 1],
                np.where(red, l, 0.0),
                np.where(red, 0.0, l),
                lineal[:, 3],
                lineal[:, 4],
            ]
        )

    q_a = componentes(arr.lineales[:, :, 0], piezas[:, 4])
    q_b = componentes(arr.lineales[:, :, 1], piezas[:, 5])
    tabla_piezas = np.column_stack([piezas[:, 2] * a_m, piezas[:, 3] * a_m, q_a, q_b])
    en_viga = viga >= 0
    # Lo que el reparto da directamente a muros.
    a_muros_directo = (0.5 * (q_a + q_b) * ((piezas[:, 3] - piezas[:, 2]) * a_m)[:, None])[
        ~en_viga
    ].sum(axis=0)
    pts = arr.puntuales
    f = arr.fuerzas_puntuales
    viga_pt = viga_de_apoyo[pts[:, 0].astype(np.int64)]
    cero = np.zeros(len(pts))
    tabla_pts = np.column_stack(
        [pts[:, 1] * a_m, cero, cero, f[:, 0] + f[:, 1], cero, f[:, 2], f[:, 3], f[:, 4]]
    )
    a_muros_directo = a_muros_directo + tabla_pts[viga_pt < 0, 1:].sum(axis=0)

    vigas_cargadas = []
    for v in datos["vigas"]:
        b, h = lados(secciones[v["seccion"]])
        peso = b * h * 1e-6 * float(materiales[v["material"]].get("peso", PESO_HORMIGON))
        vigas_cargadas.append((indice[v["piso"]], *m(v["p1"]), *m(v["p2"]), peso))
    columnas_py2 = []
    for c, cp in zip(datos["columnas"], columnas_py, strict=True):
        b, h = lados(secciones[c["seccion"]])
        area = math.pi * b * b / 4.0 if secciones[c["seccion"]]["forma"] == "circular" else b * h
        mat = materiales[c["material"]]
        columnas_py2.append(
            (
                *cp[:4],
                float(mat.get("fc", 0.0)),
                area * 1e-6 * float(mat.get("peso", PESO_HORMIGON)),
            )
        )
    tramos_col, a_muros, sin_apoyo, vigas_sin = _core.predimensionar_columnas(
        columnas_py2,
        vigas_cargadas,
        viga[en_viga],
        np.ascontiguousarray(tabla_piezas[en_viga]),
        viga_pt[viga_pt >= 0],
        np.ascontiguousarray(tabla_pts[viga_pt >= 0]),
        muros_py,
        [float(p["nivel"]) * a_m for p in pisos],
        fy=fy,
        cuantia=cuantia,
        phi=0.65,
        reducir=reducir_sobrecarga,
        kll=kll,
        tol=tol,
    )
    a_muros = [x + y for x, y in zip(a_muros, a_muros_directo.tolist(), strict=True)]

    def por_caso(q: list[float]) -> dict[str, float]:
        return {"D": q[2], "L": q[3] + q[4], "Lr": q[5], "S": q[6]}

    res.a_muros = por_caso(a_muros)
    res.sin_apoyo = por_caso(sin_apoyo)
    for k in vigas_sin:
        v = datos["vigas"][k]
        res.avisos.append(
            f"Viga {v.get('nombre', v['id'])}: no apoya en columnas, muros ni otras vigas; "
            "su carga no llega a las columnas."
        )
    cita_col = f"{pref} {citas['columna']}; {_CITAS_AXIL.get(norma_cargas, norma_cargas)}"
    for c, ts in zip(datos["columnas"], tramos_col, strict=True):
        forma = secciones[c["seccion"]]["forma"]
        propuestos = []
        for t in ts:
            ag = t[10] * 1e6  # mm²
            lado = math.sqrt(4.0 * ag / math.pi) if forma == "circular" else math.sqrt(ag)
            piso, area_piso, area, d, l, lr, s, l_red, factor, pu, _ = t
            propuestos.append(
                TramoPropuesto(
                    pisos[piso]["id"],
                    area_piso,
                    area,
                    d,
                    l,
                    lr,
                    s,
                    l_red,
                    factor,
                    pu,
                    ag,
                    max(_redondear(lado, paso_columna), lado_minimo),
                )
            )
        res.columnas.append(PropuestaColumna(c["id"], forma, tuple(propuestos), cita_col))

    for d in destinos.values():
        if "valor" not in d:
            res.avisos.append(
                f"El destino {d['nombre']} no tiene su carga: se toma la del piso o ninguna."
            )
    return res


def _seccion(mf: ModeloFisico, forma: str, b: float, h: float) -> int:
    """Id de una sección con esa forma y medidas (mm); la crea si no está."""
    for s in mf.lista("secciones"):
        if forma == "circular" and s["forma"] == "circular" and s.get("d") == b:
            return s["id"]
        if (
            forma == "rectangular"
            and s["forma"] == "rectangular"
            and (s.get("b"), s.get("h")) == (b, h)
        ):
            return s["id"]
    nombres = {s["nombre"] for s in mf.lista("secciones")}
    nombre = f"Ø{b:g}" if forma == "circular" else f"{b / 10:g}x{h / 10:g}"
    base, k = nombre, 2
    while nombre in nombres:
        nombre, k = f"{base} ({k})", k + 1
    if forma == "circular":
        return mf.agregar_seccion(nombre, "circular", d=b)
    return mf.agregar_seccion(nombre, "rectangular", b=b, h=h)


def aplicar(
    mf: ModeloFisico,
    pred: Predimensionado,
    *,
    losas: bool = True,
    vigas: bool = True,
    columnas: bool = True,
    solo: Collection[tuple[str, int]] | None = None,
) -> int:
    """Aplica al modelo físico ``mf`` las propuestas hechas que la persona acepta:
    el espesor de las losas, la sección de las vigas (ancho actual, altura propuesta)
    y la de cada tramo de columna (con ``tramos`` donde cambia de un piso al de
    arriba). Con ``solo``, únicamente los elementos ``(lista, id)`` nombrados (las
    filas marcadas de la pestaña *Predimensionado*). Crea las secciones que falten.
    Devuelve cuántos elementos cambió. Todo o nada: si algo no es válido, ``mf``
    queda como estaba."""
    from .fisico import ModeloFisico

    # Se trabaja sobre una copia y se toma entera al final: todo o nada.
    copia = ModeloFisico.desde_json(mf.a_json())
    cambiados = 0
    elegidos = None if solo is None else set(solo)

    def va(lista: str, id: int) -> bool:
        return elegidos is None or (lista, id) in elegidos

    if losas:
        for pl in pred.losas:
            if (
                pl.hecha
                and va("losas", pl.id)
                and pl.espesor != copia.elemento("losas", pl.id)["espesor"]
            ):
                copia.editar("losas", pl.id, espesor=pl.espesor)
                cambiados += 1
    if vigas:
        for pv in pred.vigas:
            if not pv.hecha or not va("vigas", pv.id):
                continue
            s = _seccion(copia, "rectangular", pv.b, pv.h)
            if s != copia.elemento("vigas", pv.id)["seccion"]:
                copia.editar("vigas", pv.id, seccion=s)
                cambiados += 1
    if columnas:
        orden = copia.pisos_ordenados()
        # El tramo debajo del piso k arranca en el piso de abajo de k.
        abajo = {orden[k]["id"]: orden[k - 1]["id"] for k in range(1, len(orden))}
        for pc in pred.columnas:
            if not pc.tramos or not va("columnas", pc.id):
                continue
            ids = [_seccion(copia, pc.forma, t.lado, t.lado) for t in pc.tramos]
            col = copia.elemento("columnas", pc.id)
            cambios = [
                {"piso": abajo[t.piso], "seccion": s}
                for k, (t, s) in enumerate(zip(pc.tramos, ids, strict=True))
                if k > 0 and s != ids[k - 1]
            ]
            if col["seccion"] != ids[0] or col.get("tramos") != (cambios or None):
                copia.editar("columnas", pc.id, seccion=ids[0], tramos=cambios or None)
                cambiados += 1
    mf._probar(copia.a_json())
    return cambiados


__all__ = [
    "MOTIVOS_LOSA",
    "PESO_HORMIGON",
    "Predimensionado",
    "PropuestaColumna",
    "PropuestaLosa",
    "PropuestaViga",
    "TramoPropuesto",
    "aplicar",
    "predimensionar",
]
