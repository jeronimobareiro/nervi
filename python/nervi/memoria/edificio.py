# SPDX-License-Identifier: GPL-3.0-or-later
"""Memoria de cálculo de un edificio (U10, experimental).

:func:`memoria_edificio` arma la :class:`~nervi.memoria.documento.Memoria` de un
edificio con su modelo físico, el modelo de cálculo generado (C4), sus resultados y,
si lo hay, su dimensionamiento (C5): alcance y método, geometría (pisos, una planta
por cada planta distinta, vista axonométrica y tablas de elementos), materiales y
secciones, cargas de las losas con el control de equilibrio, combinaciones, modelo de
cálculo, resultados (derivas, reacciones, un diagrama de momentos por pórtico y los
esfuerzos por elemento) y dimensionamiento. Cada capítulo tiene una clave en
:data:`CAPITULOS_EDIFICIO` para quitarlo con ``excluir``.

Acá no se calcula nada que recorra barras: los esfuerzos por elemento salen de
:meth:`nervi.idealizacion.ModeloCalculo.resumen` y las envolventes de
:meth:`~nervi.idealizacion.ModeloCalculo.envolvente`, ambos en Rust o con ``numpy``
sobre los resultados del motor. Esta capa solo ordena, formatea y dibuja.
"""

from __future__ import annotations

import datetime as _dt
import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np

from .analisis import _version
from .documento import (
    Capitulo,
    Figura,
    Memoria,
    Rotulo,
    Tabla,
    Trazo,
    formatear,
    formatear_factor,
    tabla_verificaciones,
)
from .plantilla import Plantilla

if TYPE_CHECKING:
    from ..design.edificio import DisenoEdificio, SeccionFlexion
    from ..design.proyecto import Verificacion
    from ..fisico import ModeloFisico
    from ..idealizacion import ModeloCalculo
    from ..modelo3d import Resultados3D

#: Clave y título de cada capítulo de la memoria del edificio, en orden. Las claves
#: son las que se guardan en ``proyecto.json`` → ``memoria.excluir``.
CAPITULOS_EDIFICIO = {
    "alcance": "Alcance y método",
    "geometria": "Geometría",
    "materiales": "Materiales y secciones",
    "cargas": "Casos de carga y cargas por piso",
    "combinaciones": "Combinaciones de carga",
    "modelo": "Modelo de cálculo",
    "resultados": "Resultados",
    "dimensionamiento": "Dimensionamiento de hormigón armado",
}

#: Subcapítulos de cada capítulo, para el árbol de la etapa *Memoria*.
SUBCAPITULOS = {
    "geometria": ("Plantas",),
    "modelo": ("Avisos de la generación",),
    "resultados": (
        "Desplazamientos y derivas de piso",
        "Reacciones en la base",
        "Diagramas por pórtico",
        "Esfuerzos por elemento",
    ),
    "dimensionamiento": ("Vigas", "Columnas", "Verificaciones"),
}

#: Largo del mayor momento de un pórtico, como fracción de su tamaño.
FRACCION_DIAGRAMA = 0.09
_ESTADOS = {"cumple": "Cumple", "no cumple": "<b>NO CUMPLE</b>"}


@dataclass(frozen=True)
class Normas:
    """Títulos de las normas activas, para los textos de la memoria."""

    cargas: str
    hormigon: str = ""


def _corto(nombre: str) -> tuple[str, str]:
    """``"2.3.1(2): 1.2·D + 1.6·L"`` → ``("2.3.1(2)", "1.2·D + 1.6·L")``; las
    combinaciones propias sin artículo quedan con el artículo vacío."""
    if ": " in nombre:
        art, texto = nombre.split(": ", 1)
        return art, texto
    return "", nombre


def _ejes_locales(xl: np.ndarray, ref: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Versores ``y`` y ``z`` locales de una barra con eje ``xl`` (unitario) y vector
    de referencia ``ref`` (nulo: la regla por defecto), según
    ``docs/convenciones.md`` §Ejes locales de barra (pórtico espacial)."""
    if not np.any(ref):
        if math.hypot(xl[0], xl[1]) < 1e-6:
            z = np.array([0.0, -1.0, 0.0])
            return np.cross(z, xl), z
        ref = np.array([0.0, 0.0, 1.0])
    z = np.cross(xl, ref)
    z /= np.linalg.norm(z)
    return np.cross(z, xl), z


class _Edificio:
    """Arma los capítulos del edificio."""

    def __init__(
        self,
        mf: ModeloFisico,
        mc: ModeloCalculo,
        res: Resultados3D,
        combinaciones: Mapping[str, Mapping[str, float]],
        diseno: DisenoEdificio | None,
        normas: Normas,
        pl: Plantilla,
        aviso_diseno: str,
    ) -> None:
        self.mf, self.mc, self.res, self.pl = mf, mc, res, pl
        self.combs = {k: dict(v) for k, v in combinaciones.items()}
        self.diseno, self.normas, self.aviso_diseno = diseno, normas, aviso_diseno
        self.L = mf.longitud
        self.pisos = mf.pisos_ordenados()
        self.npiso = {p["id"]: p["nombre"] for p in self.pisos}
        self.secc = {s["id"]: s for s in mf.lista("secciones")}
        self.mats = {m["id"]: m for m in mf.lista("materiales")}
        self.casos = list(mc.casos)
        self.arr = mc.modelo.arreglos()

    # --- Formato -------------------------------------------------------------------
    def num(self, v: float) -> str:
        return formatear(v, self.pl.cifras, self.pl.decimal)

    def dato(self, v: float) -> str:
        return formatear(v, 6, self.pl.decimal)

    def punto(self, p: Iterable[float]) -> str:
        return "; ".join(self.dato(float(c)) for c in p)

    def nombre(self, lista: str, id: int) -> str:
        el = self.mf.elemento(lista, id)
        return str(el.get("nombre") or f"{lista[0].upper()}{id}")

    def texto_seccion(self, sid: int) -> str:
        s = self.secc[sid]
        return str(s.get("nombre") or sid)

    @staticmethod
    def medidas(s: dict) -> str:
        if s.get("forma") == "circular":
            return f"Ø{s['d'] / 10:g} cm"
        return f"{s['b'] / 10:g}×{s['h'] / 10:g} cm"

    # --- 1. Alcance y método ------------------------------------------------------------
    def alcance(self) -> Capitulo:
        s = Capitulo(CAPITULOS_EDIFICIO["alcance"])
        for clave in ("alcance", "metodo", "convenciones", "unidades"):
            texto = self.pl.texto(f"edificio.{clave}")
            if texto:
                s.parrafo(texto)
        return s

    # --- 2. Geometría --------------------------------------------------------------------
    def geometria(self) -> Capitulo:
        s = Capitulo(CAPITULOS_EDIFICIO["geometria"], pagina_nueva=True)
        s.parrafo(self.pl.texto("edificio.geometria"))
        filas = []
        anterior: float | None = None
        for p in self.pisos:
            altura = "—" if anterior is None else self.dato(p["nivel"] - anterior)
            anterior = p["nivel"]
            filas.append([p["nombre"], self.dato(p["nivel"]), altura])
        s.tabla(
            Tabla(
                ["Piso", f"Nivel ({self.L})", f"Altura de entrepiso ({self.L})"],
                filas,
                titulo="Pisos",
                alineacion=["izq", "der", "der"],
            )
        )
        plantas = s.subcapitulo("Plantas")
        plantas.parrafo(self.pl.texto("edificio.plantas"))
        for pisos in self._plantas_distintas():
            plantas.figura(self._figura_planta(pisos))
        s.figura(self._axonometria())
        self._tablas_elementos(s)
        return s

    def _firma_planta(self, piso: int) -> tuple:
        """Lo que se dibuja de una planta, sin nombres ni ids: dos plantas con la misma
        firma se dibujan una sola vez."""
        en = self.mf.en_piso(piso)

        def r(v: float) -> float:
            return round(float(v), 6)

        cols = sorted(
            (
                *map(r, self.mf.centro_columna(c["id"], piso)),
                self.mf.seccion_columna(c["id"], piso),
                r(c.get("angulo") or 0.0),
            )
            for c in en["columnas"]
        )
        # El estado del diseño cuenta: la planta marca en rojo lo que no cumple.
        vigas = sorted(
            (*map(r, v["p1"]), *map(r, v["p2"]), v["seccion"], self._mal("vigas", v["id"]))
            for v in en["vigas"]
        )
        losas = sorted(
            (tuple(r(x) for p in lo["contorno"] for x in p), r(lo["espesor"])) for lo in en["losas"]
        )
        muros = sorted((*map(r, m["p1"]), *map(r, m["p2"]), r(m["espesor"])) for m in en["muros"])
        huecos = sorted(tuple(r(x) for p in h["contorno"] for x in p) for h in en["huecos"])
        return (tuple(cols), tuple(vigas), tuple(losas), tuple(muros), tuple(huecos))

    def _mal(self, lista: str, id: int) -> bool:
        return self.diseno is not None and self.diseno.estado(lista, id) == "no cumple"

    def _plantas_distintas(self) -> list[list[dict]]:
        grupos: dict[tuple, list[dict]] = {}
        for p in self.pisos:
            firma = self._firma_planta(p["id"])
            if not any(firma):
                continue
            grupos.setdefault(firma, []).append(p)
        return list(grupos.values())

    def _figura_planta(self, pisos: list[dict]) -> Figura:
        piso = pisos[0]
        nombres = " · ".join(p["nombre"] for p in pisos)
        niveles = ", ".join(self.dato(p["nivel"]) for p in pisos)
        fig = Figura(f"Planta {nombres} (nivel {niveles} {self.L})")
        en = self.mf.en_piso(piso["id"])
        # Tamaño de la planta, para separar los rótulos de los ejes.
        pts = [p for lo in en["losas"] for p in lo["contorno"]]
        pts += [v["p1"] for v in en["vigas"]] + [v["p2"] for v in en["vigas"]]
        pts += [self.mf.centro_columna(c["id"], piso["id"]) for c in en["columnas"]]
        tam = 1.0
        if pts:
            a = np.asarray(pts, dtype=float)
            tam = float(max(np.ptp(a[:, 0]), np.ptp(a[:, 1]), 1e-9))
        for e in self.mf.lista("ejes"):
            p1, p2 = np.asarray(e["p1"], float), np.asarray(e["p2"], float)
            largo = float(np.linalg.norm(p2 - p1))
            if largo <= 0.0:
                continue
            fig.trazos.append(Trazo(np.array([p1, p2]), "eje"))
            q = p1 - 0.04 * tam * (p2 - p1) / largo
            fig.rotulos.append(Rotulo(float(q[0]), float(q[1]), str(e["nombre"]), "eje"))
        for lo in en["losas"]:
            c = np.asarray(lo["contorno"], float)
            fig.trazos.append(Trazo(c, "losa", cerrado=True, relleno=True))
            m = c.mean(axis=0)
            texto = f"{lo.get('nombre') or 'L' + str(lo['id'])} · e = {lo['espesor'] / 10:g} cm"
            fig.rotulos.append(Rotulo(float(m[0]), float(m[1]), texto, "barra"))
        for h in en["huecos"]:
            fig.trazos.append(Trazo(np.asarray(h["contorno"], float), "hueco", cerrado=True))
        for mu in en["muros"]:
            p1, p2 = np.asarray(mu["p1"], float), np.asarray(mu["p2"], float)
            d = (p2 - p1) / max(float(np.linalg.norm(p2 - p1)), 1e-12)
            t = np.array([-d[1], d[0]]) * mu["espesor"] / 2000.0 * _a_unidad(self.L)
            fig.trazos.append(
                Trazo(
                    np.array([p1 + t, p2 + t, p2 - t, p1 - t]), "muro", cerrado=True, relleno=True
                )
            )
        for v in en["vigas"]:
            pts_v = np.asarray([v["p1"], v["p2"]], float)
            fig.trazos.append(Trazo(pts_v, "no_cumple" if self._mal("vigas", v["id"]) else "viga"))
            m = pts_v.mean(axis=0)
            fig.rotulos.append(
                Rotulo(float(m[0]), float(m[1]), self.nombre("vigas", v["id"]), "elemento")
            )
        for col in en["columnas"]:
            fig.trazos.append(self._contorno_columna(col, piso["id"]))
            x, y = self.mf.centro_columna(col["id"], piso["id"])
            fig.rotulos.append(
                Rotulo(
                    x + 0.025 * tam, y - 0.03 * tam, self.nombre("columnas", col["id"]), "elemento"
                )
            )
        return fig

    def _contorno_columna(self, c: dict, piso: int) -> Trazo:
        s = self.secc[self.mf.seccion_columna(c["id"], piso)]
        x, y = self.mf.centro_columna(c["id"], piso)
        f = _a_unidad(self.L) / 1000.0
        if s.get("forma") == "circular":
            t = np.linspace(0.0, 2.0 * math.pi, 25)
            r = s["d"] / 2.0 * f
            pts = np.column_stack([x + r * np.cos(t), y + r * np.sin(t)])
        else:
            # b sobre x y h sobre y, giradas con el ángulo de la columna.
            b, h = s["b"] / 2.0 * f, s["h"] / 2.0 * f
            a = math.radians(c.get("angulo") or 0.0)
            rot = np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]])
            esquinas = np.array([[-b, -h], [b, -h], [b, h], [-b, h]]) @ rot.T
            pts = esquinas + np.array([x, y])
        return Trazo(pts, "columna", cerrado=True, relleno=True)

    def _axonometria(self) -> Figura:
        fig = Figura("Vista axonométrica del modelo físico")
        c30, s30 = math.cos(math.pi / 6), math.sin(math.pi / 6)

        def pr(x: float, y: float, z: float) -> np.ndarray:
            return np.array([(x - y) * c30, (x + y) * s30 + z])

        nivel = self.mf.nivel
        for lo in self.mf.lista("losas"):
            z = nivel(lo["piso"])
            pts = np.array([pr(x, y, z) for x, y in lo["contorno"]])
            fig.trazos.append(Trazo(pts, "losa", cerrado=True, relleno=True))
        for mu in self.mf.lista("muros"):
            z1, z2 = nivel(mu["desde"]), nivel(mu["hasta"])
            (x1, y1), (x2, y2) = mu["p1"], mu["p2"]
            q = [pr(x1, y1, z1), pr(x2, y2, z1), pr(x2, y2, z2), pr(x1, y1, z2)]
            fig.trazos.append(Trazo(np.array(q), "muro", cerrado=True, relleno=True))
        for v in self.mf.lista("vigas"):
            z = nivel(v["piso"])
            (x1, y1), (x2, y2) = v["p1"], v["p2"]
            fig.trazos.append(Trazo(np.array([pr(x1, y1, z), pr(x2, y2, z)]), "viga"))
        for c in self.mf.lista("columnas"):
            x, y = self.mf.centro_columna(c["id"])
            z1, z2 = nivel(c["desde"]), nivel(c["hasta"])
            fig.trazos.append(Trazo(np.array([pr(x, y, z1), pr(x, y, z2)]), "viga"))
        return fig

    def _tablas_elementos(self, s: Capitulo) -> None:
        mf = self.mf
        filas = []
        for c in mf.lista("columnas"):
            tramos = mf.tramos_columna(c["id"])
            secciones = list(dict.fromkeys(t["seccion"] for t in tramos))
            filas.append(
                [
                    self.nombre("columnas", c["id"]),
                    self.punto(mf.centro_columna(c["id"])),
                    f"{self.npiso[c['desde']]} – {self.npiso[c['hasta']]}",
                    ", ".join(self.texto_seccion(k) for k in secciones),
                    self.mats[c["material"]]["nombre"],
                    c.get("apoyo", "empotrado")
                    if mf.nivel(c["desde"]) == self.pisos[0]["nivel"]
                    else "—",
                ]
            )
        if filas:
            s.tabla(
                Tabla(
                    [
                        "Columna",
                        f"Centro x; y ({self.L})",
                        "Desde – hasta",
                        "Sección",
                        "Material",
                        "Base",
                    ],
                    filas,
                    titulo="Columnas",
                    alineacion=["izq", "der", "izq", "izq", "izq", "izq"],
                )
            )
        filas = [
            [
                self.nombre("vigas", v["id"]),
                self.npiso[v["piso"]],
                f"({self.punto(v['p1'])}) – ({self.punto(v['p2'])})",
                self.dato(mf.largo_viga(v["id"])),
                self.texto_seccion(v["seccion"]),
                self.mats[v["material"]]["nombre"],
            ]
            for v in mf.lista("vigas")
        ]
        if filas:
            s.tabla(
                Tabla(
                    [
                        "Viga",
                        "Piso",
                        f"Extremos ({self.L})",
                        f"Largo ({self.L})",
                        "Sección",
                        "Material",
                    ],
                    filas,
                    titulo="Vigas",
                    anchos=[0.7, 0.9, 2.2, 0.8, 0.9, 0.7],
                    alineacion=["izq", "izq", "izq", "der", "izq", "izq"],
                )
            )
        filas = [
            [
                self.nombre("losas", lo["id"]),
                self.npiso[lo["piso"]],
                self.dato(mf.area_losa(lo["id"])),
                self.dato(lo["espesor"]),
                self.mats[lo["material"]]["nombre"],
            ]
            for lo in mf.lista("losas")
        ]
        if filas:
            s.tabla(
                Tabla(
                    ["Losa", "Piso", f"Área ({self.L}²)", "Espesor (mm)", "Material"],
                    filas,
                    titulo="Losas",
                    alineacion=["izq", "izq", "der", "der", "izq"],
                )
            )
        filas = [
            [
                self.nombre("muros", m["id"]),
                f"({self.punto(m['p1'])}) – ({self.punto(m['p2'])})",
                f"{self.npiso[m['desde']]} – {self.npiso[m['hasta']]}",
                self.dato(m["espesor"]),
                self.mats[m["material"]]["nombre"],
            ]
            for m in mf.lista("muros")
        ]
        if filas:
            s.tabla(
                Tabla(
                    ["Muro", f"Extremos ({self.L})", "Desde – hasta", "Espesor (mm)", "Material"],
                    filas,
                    titulo="Muros",
                    anchos=[0.7, 2.2, 1.4, 0.9, 0.8],
                    alineacion=["izq", "izq", "izq", "der", "izq"],
                )
            )

    # --- 3. Materiales y secciones ------------------------------------------------------
    def materiales(self) -> Capitulo:
        from ..idealizacion import modulo_elasticidad, peso_especifico

        s = Capitulo(CAPITULOS_EDIFICIO["materiales"], pagina_nueva=True)
        s.parrafo(self.pl.texto("edificio.materiales"))
        tipos = {"hormigon": "Hormigón", "acero": "Acero"}
        filas = []
        for m in self.mats.values():
            fc = m.get("fc")
            filas.append(
                [
                    m["nombre"],
                    tipos.get(m.get("tipo", ""), str(m.get("tipo", ""))),
                    self.dato(fc) if fc is not None else "—",
                    self.num(modulo_elasticidad(m)),
                    self.num(peso_especifico(m)),
                ]
            )
        s.tabla(
            Tabla(
                ["Material", "Tipo", "f'c (MPa)", "E (kN/m²)", "γ (kN/m³)"],
                filas,
                titulo="Materiales",
                alineacion=["izq", "izq", "der", "der", "der"],
            )
        )
        usos: dict[int, list[str]] = {}
        for lista in ("vigas", "columnas"):
            for e in self.mf.lista(lista):
                ids = (
                    {t["seccion"] for t in self.mf.tramos_columna(e["id"])}
                    if lista == "columnas"
                    else {e["seccion"]}
                )
                for k in ids:
                    usos.setdefault(k, []).append(self.nombre(lista, e["id"]))
        formas = {"rectangular": "Rectangular", "circular": "Circular"}
        s.tabla(
            Tabla(
                ["Sección", "Forma", "Medidas", "Elementos"],
                [
                    [
                        self.texto_seccion(k),
                        formas.get(sec.get("forma", ""), str(sec.get("forma", ""))),
                        self.medidas(sec),
                        ", ".join(usos.get(k, [])) or "—",
                    ]
                    for k, sec in self.secc.items()
                ],
                titulo="Secciones",
                anchos=[0.9, 0.9, 0.9, 3.3],
                alineacion=["izq", "izq", "der", "izq"],
            )
        )
        return s

    # --- 4. Cargas ------------------------------------------------------------------------
    def cargas(self) -> Capitulo:
        s = Capitulo(CAPITULOS_EDIFICIO["cargas"])
        s.parrafo(self.pl.texto("edificio.cargas"))
        claves = (
            ("peso_propio", "Peso propio"),
            ("permanente", "Permanente"),
            ("sobrecarga", "L"),
            ("techo", "L<sub>r</sub>"),
            ("nieve", "S"),
        )
        datos = [(lo, self.mf.cargas_losa(lo["id"])) for lo in self.mf.lista("losas")]
        usadas = [c for c in claves if c[0] in ("peso_propio", "permanente", "sobrecarga")]
        usadas += [c for c in claves[3:] if any(cg.get(c[0], 0.0) for _, cg in datos)]
        filas = []
        for lo, cg in datos:
            area = self.mf.area_losa(lo["id"])
            d = cg.get("peso_propio", 0.0) + cg.get("permanente", 0.0)
            filas.append(
                [
                    self.nombre("losas", lo["id"]),
                    self.npiso[lo["piso"]],
                    self.num(area),
                    *[self.num(cg.get(k, 0.0)) for k, _ in usadas],
                    self.num(d * area),
                ]
            )
        if filas:
            s.tabla(
                Tabla(
                    [
                        "Losa",
                        "Piso",
                        f"Área ({self.L}²)",
                        *[f"{t} (kN/{self.L}²)" for _, t in usadas],
                        "D total (kN)",
                    ],
                    filas,
                    titulo="Cargas de las losas",
                    alineacion=["izq", "izq"] + ["der"] * (len(usadas) + 2),
                    nota=self.pl.texto("edificio.nota_losas"),
                )
            )
        filas = []
        for caso in self.casos:
            r = self.res[caso].reacciones
            filas.append(
                [
                    caso,
                    self.num(float(r[:, 0].sum())),
                    self.num(float(r[:, 1].sum())),
                    self.num(float(r[:, 2].sum())),
                ]
            )
        s.tabla(
            Tabla(
                ["Caso", "ΣR<sub>x</sub> (kN)", "ΣR<sub>y</sub> (kN)", "ΣR<sub>z</sub> (kN)"],
                filas,
                titulo="Control de equilibrio: suma de las reacciones de cada caso",
                alineacion=["izq", "der", "der", "der"],
                nota=self.pl.texto("edificio.nota_equilibrio"),
            )
        )
        return s

    # --- 5. Combinaciones -----------------------------------------------------------------
    def combinaciones(self) -> Capitulo:
        s = Capitulo(CAPITULOS_EDIFICIO["combinaciones"])
        s.parrafo(self.pl.texto("edificio.combinaciones").replace("{norma}", self.normas.cargas))
        filas = []
        for nombre, f in self.combs.items():
            art, texto = _corto(nombre)
            filas.append(
                [texto, art or "—"]
                + [formatear_factor(f[c], self.pl.decimal) if f.get(c) else "—" for c in self.casos]
            )
        s.tabla(
            Tabla(
                ["Combinación", "Artículo", *self.casos],
                filas,
                titulo="Factores de cada caso",
                alineacion=["izq", "izq"] + ["der"] * len(self.casos),
            )
        )
        return s

    # --- 6. Modelo de cálculo ---------------------------------------------------------------
    def modelo(self) -> Capitulo:
        s = Capitulo(CAPITULOS_EDIFICIO["modelo"], pagina_nueva=True)
        s.parrafo(self.pl.texto("edificio.modelo"))
        n_art = int(np.any(self.arr["liberaciones"], axis=1).sum())
        s.tabla(
            Tabla(
                ["Dato", "Valor"],
                [
                    ["Nudos", str(len(self.mc.nudos))],
                    ["Barras", str(self.mc.n_barras)],
                    ["Barras con extremos articulados", str(n_art)],
                    ["Diafragmas rígidos", str(len(self.mc.maestros))],
                    ["Apoyos", str(len(self.mc.apoyos))],
                    ["Casos de carga", ", ".join(self.casos)],
                    ["Combinaciones", str(len(self.combs))],
                ],
                titulo="Resumen del modelo generado",
                anchos=[2.0, 3.0],
            )
        )
        if self.mc.avisos:
            s.subcapitulo("Avisos de la generación")
            for a in self.mc.avisos:
                s.parrafo(f"• {a.texto(self.mf)}")
        return s

    # --- 7. Resultados ------------------------------------------------------------------------
    def resultados(self) -> Capitulo:
        s = Capitulo(CAPITULOS_EDIFICIO["resultados"])
        nombres = list(self.combs) or list(self.casos)
        self._derivas(s.subcapitulo("Desplazamientos y derivas de piso"), nombres)
        self._reacciones(s.subcapitulo("Reacciones en la base"), nombres)
        porticos = s.subcapitulo("Diagramas por pórtico", pagina_nueva=True)
        porticos.parrafo(self.pl.texto("edificio.porticos"))
        figuras = 0
        if self.res.tiene_envolvente:
            for e in self.mf.lista("ejes"):
                fig = self._portico(e)
                if fig is not None:
                    porticos.figura(fig)
                    figuras += 1
        if not figuras:
            porticos.parrafo(self.pl.texto("edificio.sin_porticos"))
        self._esfuerzos(s.subcapitulo("Esfuerzos por elemento", pagina_nueva=True))
        return s

    def _derivas(self, s: Capitulo, nombres: list[str]) -> None:
        if not self.mc.maestros:
            s.parrafo(self.pl.texto("edificio.sin_diafragmas"))
            return
        f = 1000.0 / _a_unidad(self.L)
        filas = []
        for nombre in nombres:
            d = self.res.derivas(nombre)
            texto = _corto(nombre)[1]
            for k, z in enumerate(d["z"]):
                filas.append(
                    [
                        texto if k == 0 else "",
                        self.nivel_a_piso(float(z)),
                        self.num(float(d["ux"][k]) * f),
                        self.num(float(d["uy"][k]) * f),
                        self.num(float(d["deriva_x"][k])),
                        self.num(float(d["deriva_y"][k])),
                    ]
                )
        s.tabla(
            Tabla(
                [
                    "Combinación",
                    "Piso",
                    "u<sub>x</sub> (mm)",
                    "u<sub>y</sub> (mm)",
                    "Deriva x",
                    "Deriva y",
                ],
                filas,
                titulo="Desplazamientos del centro de cada diafragma",
                anchos=[1.8, 0.9, 0.8, 0.8, 0.8, 0.8],
                alineacion=["izq", "izq", "der", "der", "der", "der"],
                nota=self.pl.texto("edificio.nota_derivas"),
            )
        )

    def nivel_a_piso(self, z: float) -> str:
        return next((p["nombre"] for p in self.pisos if abs(p["nivel"] - z) < 1e-9), self.dato(z))

    def _nombres_apoyos(self) -> dict[int, str]:
        """Nudo de apoyo → nombre del elemento que arranca en él."""
        conect = self.arr["conectividad"]
        salida: dict[int, str] = {}
        apoyos = set(self.mc.apoyos)
        for k, o in enumerate(self.mc.origenes):
            if o.lista in ("columnas", "muros") and o.s0 == 0.0:
                i = int(conect[k, 0])
                if i in apoyos:
                    salida.setdefault(i, self.nombre(o.lista, o.id))
        return salida

    def _reacciones(self, s: Capitulo, nombres: list[str]) -> None:
        apoyos = self._nombres_apoyos()
        comp = (
            "R<sub>x</sub>",
            "R<sub>y</sub>",
            "R<sub>z</sub>",
            "M<sub>x</sub>",
            "M<sub>y</sub>",
            "M<sub>z</sub>",
        )
        for nombre in nombres:
            r = self.res[nombre].reacciones
            filas = [
                [apoyos.get(k, f"N{k + 1}"), *[self.num(float(v)) for v in r[k]]]
                for k in self.mc.apoyos
            ]
            filas.append(
                ["Total", *[self.num(float(r[:, g].sum())) if g < 3 else "" for g in range(6)]]
            )
            s.tabla(
                Tabla(
                    [
                        "Apoyo",
                        *[f"{c} ({'kN' if g < 3 else 'kN·' + self.L})" for g, c in enumerate(comp)],
                    ],
                    filas,
                    titulo=_corto(nombre)[1],
                    alineacion=["izq"] + ["der"] * 6,
                )
            )

    def _portico(self, eje: dict) -> Figura | None:
        """Envolvente del momento en el plano del pórtico de ``eje``: las vigas y las
        columnas que están sobre él, dibujadas del lado traccionado. Una columna de un eje
        oblicuo a sus ejes locales flexiona con My y Mz a la vez y su envolvente en el
        plano no sale de las envolventes de cada componente: se dibuja sin diagrama."""
        mf, mc = self.mf, self.mc
        p0 = np.asarray(eje["p1"], float)
        d = np.asarray(eje["p2"], float) - p0
        largo = float(np.linalg.norm(d))
        if largo <= 0.0:
            return None
        d /= largo
        normal = np.array([-d[1], d[0]])
        tol = 1e-6 * max(largo, 1.0)

        def sobre(p: Sequence[float]) -> bool:
            return abs(float(np.dot(np.asarray(p, float) - p0, normal))) <= tol

        def s_de(p: Sequence[float]) -> float:
            return float(np.dot(np.asarray(p, float) - p0, d))

        elementos: list[tuple[str, int, np.ndarray, np.ndarray]] = []
        for v in mf.lista("vigas"):
            if sobre(v["p1"]) and sobre(v["p2"]):
                z = mf.nivel(v["piso"])
                elementos.append(
                    ("vigas", v["id"], np.array([s_de(v["p1"]), z]), np.array([s_de(v["p2"]), z]))
                )
        for c in mf.lista("columnas"):
            xy = mf.centro_columna(c["id"])
            if sobre(xy):
                sx = s_de(xy)
                elementos.append(
                    (
                        "columnas",
                        c["id"],
                        np.array([sx, mf.nivel(c["desde"])]),
                        np.array([sx, mf.nivel(c["hasta"])]),
                    )
                )
        if not any(e[0] == "vigas" for e in elementos):
            return None
        fig = Figura(f"Pórtico eje {eje['nombre']} · envolvente de M (kN·{self.L})")
        # Los muros en el plano del pórtico, como fondo y sin diagrama.
        for m in mf.lista("muros"):
            if sobre(m["p1"]) and sobre(m["p2"]):
                s1, s2 = s_de(m["p1"]), s_de(m["p2"])
                z1, z2 = mf.nivel(m["desde"]), mf.nivel(m["hasta"])
                fig.trazos.append(
                    Trazo(
                        np.array([[s1, z1], [s2, z1], [s2, z2], [s1, z2]]),
                        "losa",
                        cerrado=True,
                        relleno=True,
                    )
                )
        d3 = np.array([d[0], d[1], 0.0])
        coords = np.asarray(self.arr["coords"], float)
        conect = self.arr["conectividad"]
        refs = np.asarray(self.arr["referencias"], float)
        partes = []
        for lista, id_, a, b in elementos:
            fig.trazos.append(Trazo(np.array([a, b]), "estructura"))
            barras = mc.barras_de(lista, id_)
            if not barras:
                continue
            # Dirección en el papel perpendicular a la barra (vigas: Z; columnas: d) y
            # cuánto aporta cada momento local al lado traccionado en esa dirección:
            # tensión normal = -Mz·y/Iz + My·z/Iy, así que el lado traccionado es -Mz·ŷ + My·ẑ.
            k0 = barras[0]
            xl = coords[conect[k0, 1]] - coords[conect[k0, 0]]
            xl /= np.linalg.norm(xl)
            yl, zl = _ejes_locales(xl, refs[k0])
            perp3 = np.array([0.0, 0.0, 1.0]) if lista == "vigas" else d3
            perp2 = np.array([0.0, 1.0]) if lista == "vigas" else np.array([1.0, 0.0])
            a_my, a_mz = float(np.dot(zl, perp3)), -float(np.dot(yl, perp3))
            if abs(a_my) > 1e-9 and abs(a_mz) > 1e-9:
                continue
            env = mc.envolvente(self.res, lista, id_)
            clave, a_m = ("My", a_my) if abs(a_my) > 1e-9 else ("Mz", a_mz)
            if abs(a_m) <= 1e-9 or not env:
                continue
            # Valor en el papel: positivo hacia perp2.
            vmax = a_m * env[f"{clave}_max"] if a_m > 0 else a_m * env[f"{clave}_min"]
            vmin = a_m * env[f"{clave}_min"] if a_m > 0 else a_m * env[f"{clave}_max"]
            eje_el = (b - a) / np.linalg.norm(b - a)
            # Lo que el motor da en el eje del elemento, medido desde p1 o la base.
            partes.append(
                (lista, a, eje_el, perp2, env["s"], env["barra"], vmax, vmin, a_m, clave, env)
            )
        maximo = max(
            (float(max(np.abs(p[6]).max(), np.abs(p[7]).max())) for p in partes if p[4].size),
            default=0.0,
        )
        if maximo <= 0.0:
            return fig
        xs = [e[2][0] for e in elementos] + [e[3][0] for e in elementos]
        zs = [e[2][1] for e in elementos] + [e[3][1] for e in elementos]
        tam = max(max(xs) - min(xs), max(zs) - min(zs), 1e-9)
        escala = FRACCION_DIAGRAMA * tam / maximo
        for _lista, a, ex, perp, s_est, barra, vmax, vmin, a_m, clave, env in partes:
            for b in np.unique(barra):
                sel = barra == b
                base = a + np.outer(s_est[sel], ex)
                for valores in (vmax[sel], vmin[sel]):
                    for signo, estilo in ((1.0, "positivo"), (-1.0, "negativo")):
                        parte = np.where(signo * valores > 1e-12 * maximo, valores, 0.0)
                        if not np.any(parte):
                            continue
                        pts = base + np.outer(parte * escala, perp)
                        fig.trazos.append(
                            Trazo(
                                np.vstack([base[0], pts, base[-1]]),
                                estilo,
                                cerrado=True,
                                relleno=True,
                            )
                        )
            # Rótulos: el mayor momento local positivo de la envolvente y el más negativo.
            for valores, mayor in ((env[f"{clave}_max"], True), (env[f"{clave}_min"], False)):
                idx = int(np.argmax(valores) if mayor else np.argmin(valores))
                m_local = float(valores[idx])
                if (m_local > 0.0) != mayor or abs(m_local * a_m) < 0.15 * maximo:
                    continue
                papel = m_local * a_m
                q = a + ex * s_est[idx] + perp * (papel * escala + math.copysign(0.03 * tam, papel))
                fig.rotulos.append(Rotulo(float(q[0]), float(q[1]), self.num(m_local), "valor"))
        piso_base = self.pisos[0]["nivel"]
        for lista, _id, a, _b in elementos:
            if lista == "columnas" and abs(a[1] - piso_base) < 1e-9:
                t = 0.025 * tam
                fig.trazos.append(Trazo(np.array([[a[0] - t, a[1]], [a[0] + t, a[1]]]), "apoyo"))
                for u in np.linspace(-t, t, 5):
                    fig.trazos.append(
                        Trazo(
                            np.array([[a[0] + u, a[1]], [a[0] + u - 0.5 * t, a[1] - 0.5 * t]]),
                            "apoyo",
                        )
                    )
        return fig

    def _esfuerzos(self, s: Capitulo) -> None:
        s.parrafo(self.pl.texto("edificio.esfuerzos"))
        M = f"kN·{self.L}"
        for nombre in list(self.combs) or list(self.casos):
            r = self.res[nombre]
            texto = _corto(nombre)[1]
            rv = self.mc.resumen(r, "vigas")
            filas = []
            for k, i in enumerate(rv["id"].tolist()):
                v = self.mf.elemento("vigas", int(i))
                filas.append(
                    [
                        self.nombre("vigas", int(i)),
                        self.npiso[v["piso"]],
                        self.num(float(rv["Mz_min"][k])),
                        self.num(float(rv["Mz_max"][k])),
                        self.num(float(rv["V_max"][k])),
                        self.num(_mayor(rv["T_max"][k], rv["T_min"][k])),
                    ]
                )
            if filas:
                s.tabla(
                    Tabla(
                        [
                            "Viga",
                            "Piso",
                            f"M<sub>z</sub> mín ({M})",
                            f"M<sub>z</sub> máx ({M})",
                            "V máx (kN)",
                            f"T ({M})",
                        ],
                        filas,
                        titulo=f"Vigas · {texto}",
                        alineacion=["izq", "izq", "der", "der", "der", "der"],
                    )
                )
            for lista, titulo in (("columnas", "Columnas"), ("muros", "Muros")):
                rc = self.mc.resumen(r, lista)
                filas = [
                    [
                        self.nombre(lista, int(i)),
                        self.num(float(rc["N_min"][k])),
                        self.num(float(rc["N_max"][k])),
                        self.num(_mayor(rc["My_max"][k], rc["My_min"][k])),
                        self.num(_mayor(rc["Mz_max"][k], rc["Mz_min"][k])),
                        self.num(float(rc["V_max"][k])),
                    ]
                    for k, i in enumerate(rc["id"].tolist())
                ]
                if filas:
                    s.tabla(
                        Tabla(
                            [
                                titulo[:-1],
                                "N mín (kN)",
                                "N máx (kN)",
                                f"M<sub>y</sub> ({M})",
                                f"M<sub>z</sub> ({M})",
                                "V máx (kN)",
                            ],
                            filas,
                            titulo=f"{titulo} · {texto}",
                            alineacion=["izq"] + ["der"] * 5,
                        )
                    )
        nota = self.pl.texto("edificio.nota_esfuerzos")
        if nota:
            s.parrafo(nota, "nota")

    # --- 8. Dimensionamiento -------------------------------------------------------------------
    def dimensionamiento(self) -> Capitulo:
        titulo = CAPITULOS_EDIFICIO["dimensionamiento"]
        if self.normas.hormigon:
            titulo += f" ({self.normas.hormigon.split(' · ')[0]})"
        s = Capitulo(titulo, pagina_nueva=True)
        if self.aviso_diseno:
            s.parrafo(f"<b>Experimental.</b> {self.aviso_diseno}")
        d = self.diseno
        if d is None:
            s.parrafo(self.pl.texto("edificio.sin_diseno"))
            return s
        mal = d.no_cumplen
        texto = f"Se dimensionaron {len(d.vigas)} vigas y {len(d.columnas)} columnas. " + (
            f"<b>{len(mal)} no cumplen</b>: "
            + ", ".join(self.nombre(lista, i) for lista, i in mal)
            + "."
            if mal
            else "Todas cumplen."
        )
        if d.pendientes:
            texto += (
                " Sin diseño: "
                + ", ".join(self.nombre(lista, i) for lista, i in d.pendientes)
                + "."
            )
        s.parrafo(texto)
        s.parrafo(self.pl.texto("edificio.dimensionamiento"))
        self._vigas(s.subcapitulo("Vigas"))
        self._columnas(s.subcapitulo("Columnas"))
        self._verificaciones(s.subcapitulo("Verificaciones", pagina_nueva=True))
        return s

    @staticmethod
    def _barras(sf: SeccionFlexion) -> str:
        if sf.disposicion is None:
            return "no alcanza" if sf.requerida else "mínima"
        cuenta: dict[int, int] = {}
        for capa in sf.disposicion.capas:
            for diam in capa:
                cuenta[diam] = cuenta.get(diam, 0) + 1
        return " + ".join(f"{n}Ø{diam}" for diam, n in sorted(cuenta.items(), reverse=True))

    @staticmethod
    def _relacion(r: float | None) -> str:
        return "—" if r is None or math.isinf(r) else f"{r:.2f}"

    def _vigas(self, s: Capitulo) -> None:
        assert self.diseno is not None
        filas = []
        for v in self.diseno.vigas:
            if v.estado == "pendiente":
                motivo = v.mensajes[0] if v.mensajes else "sin diseño"
                filas.append([v.nombre, "—", motivo, "", "", "—", "Sin diseño"])
                continue
            estribos = " / ".join(
                f"eØ{c.estribos.diametro} c/{c.estribos.s / 10:g}"
                if c.estribos
                else ("no alcanza" if c.falla else "—")
                for c in v.cortante
            )
            filas.append(
                [
                    v.nombre,
                    f"{v.b / 10:g}×{v.h / 10:g}",
                    " / ".join(self._barras(a) for a in v.apoyos),
                    " / ".join(self._barras(t) for t in v.tramos),
                    estribos,
                    self._relacion(v.relacion).replace(".", self.pl.decimal),
                    _ESTADOS.get(v.estado, "Sin diseño"),
                ]
            )
        if filas:
            s.tabla(
                Tabla(
                    [
                        "Viga",
                        "Sección (cm)",
                        "Superior (apoyos)",
                        "Inferior (tramos)",
                        "Estribos (tramos)",
                        "Relación",
                        "Estado",
                    ],
                    filas,
                    titulo="Armadura de las vigas",
                    anchos=[0.6, 0.7, 1.9, 1.4, 1.3, 0.7, 0.9],
                    alineacion=["izq", "centro", "izq", "izq", "izq", "der", "centro"],
                    nota=self.pl.texto("edificio.nota_vigas"),
                )
            )

    def _columnas(self, s: Capitulo) -> None:
        assert self.diseno is not None
        M = f"kN·{self.L}"
        filas = []
        for c in self.diseno.columnas:
            if not c.tramos:
                motivo = c.mensajes[0] if c.mensajes else "sin diseño"
                filas.append([c.nombre, "—", "—", motivo, "", "", "", "—", "Sin diseño"])
            for t in c.tramos:
                dd = t.diseno
                dem = max(dd.demandas, key=lambda q: q.razon) if dd and dd.demandas else None
                seccion = (
                    f"Ø{t.dimensiones['d'] / 10:g}"
                    if "d" in t.dimensiones
                    else f"{t.dimensiones['b'] / 10:g}×{t.dimensiones['h'] / 10:g}"
                )
                filas.append(
                    [
                        c.nombre,
                        f"{self.npiso.get(t.desde, t.desde)} – {self.npiso.get(t.hasta, t.hasta)}",
                        seccion,
                        dd.seccion.descripcion if dd else "no alcanza",
                        _corto(dem.combinacion)[1] if dem else "—",
                        self.num(dem.Pu) if dem else "—",
                        self.num(math.hypot(dem.My, dem.Mz)) if dem else "—",
                        self._relacion(t.relacion).replace(".", self.pl.decimal),
                        _ESTADOS.get(t.estado, "Sin diseño"),
                    ]
                )
        if filas:
            s.tabla(
                Tabla(
                    [
                        "Columna",
                        "Tramo",
                        "Sección (cm)",
                        "Armadura",
                        "Combinación",
                        "P<sub>u</sub> (kN)",
                        f"M<sub>u</sub> ({M})",
                        "Relación",
                        "Estado",
                    ],
                    filas,
                    titulo="Armadura de las columnas por tramo",
                    anchos=[0.7, 1.3, 0.7, 1.4, 1.3, 0.6, 0.6, 0.6, 0.8],
                    alineacion=[
                        "izq",
                        "izq",
                        "centro",
                        "izq",
                        "izq",
                        "der",
                        "der",
                        "der",
                        "centro",
                    ],
                    nota=self.pl.texto("edificio.nota_columnas"),
                )
            )

    def _verificaciones(self, s: Capitulo) -> None:
        """Las verificaciones de lo que no cumple y de un ejemplo de cada tipo (la
        primera viga y el primer tramo de columna que cumplen)."""
        assert self.diseno is not None
        s.parrafo(self.pl.texto("edificio.verificaciones"))
        elegidas: list[tuple[str, list[Verificacion]]] = []
        for v in self.diseno.vigas:
            if v.estado == "no cumple":
                elegidas.append((v.nombre, v.verificaciones))
        for c in self.diseno.columnas:
            for t in c.tramos:
                if t.estado == "no cumple":
                    elegidas.append(
                        (f"{c.nombre} ({self.npiso.get(t.hasta, t.hasta)})", t.verificaciones)
                    )
        viga = next((v for v in self.diseno.vigas if v.estado == "cumple"), None)
        if viga is not None:
            elegidas.append((viga.nombre, viga.verificaciones))
        tramo = next(
            ((c, t) for c in self.diseno.columnas for t in c.tramos if t.estado == "cumple"), None
        )
        if tramo is not None:
            c, t = tramo
            elegidas.append((f"{c.nombre} ({self.npiso.get(t.hasta, t.hasta)})", t.verificaciones))
        for nombre, verificaciones in elegidas:
            if not verificaciones:
                continue
            s.tabla(
                tabla_verificaciones(
                    [
                        (
                            nombre,
                            f"{x.nombre} ({x.unidad})",
                            x.solicitacion,
                            x.resistencia,
                            x.articulo,
                        )
                        for x in verificaciones
                    ],
                    titulo=nombre,
                    decimal=self.pl.decimal,
                )
            )


def _mayor(a: float, b: float) -> float:
    """El de mayor valor absoluto, con su signo."""
    return float(a) if abs(float(a)) >= abs(float(b)) else float(b)


def _a_unidad(longitud: str) -> float:
    """Metros a la unidad de longitud del modelo (``mm`` en ``m`` → 1)."""
    from ..idealizacion import A_METROS

    return 1.0 / A_METROS[longitud]


def memoria_edificio(
    mf: ModeloFisico,
    mc: ModeloCalculo,
    resultados: Resultados3D,
    combinaciones: Mapping[str, Mapping[str, float]],
    normas: Normas,
    *,
    diseno: DisenoEdificio | None = None,
    aviso_diseno: str = "",
    datos_proyecto: Mapping[str, str] | None = None,
    plantilla: str | Path | dict | None = None,
    excluir: Iterable[str] = (),
) -> Memoria:
    """Arma la memoria de cálculo de un edificio.

    * ``mf``, ``mc``: el modelo físico y el de cálculo generado desde él.
    * ``resultados``: los de ``mc.resolver(combinaciones, envolvente=True)``. Sin la
      envolvente, el capítulo de resultados no lleva los diagramas por pórtico.
    * ``combinaciones``: ``{nombre: {caso: factor}}``, las mismas que se resolvieron.
    * ``normas``: títulos de la norma de cargas y de hormigón activas
      (:mod:`nervi.normas`).
    * ``diseno``: el dimensionamiento (:func:`nervi.design.edificio.disenar`); sin él,
      el capítulo de dimensionamiento lo dice. ``aviso_diseno`` va en su primer párrafo.
    * ``excluir``: claves de :data:`CAPITULOS_EDIFICIO` que no van en el PDF.

    Lanza ``KeyError`` si una clave de ``excluir`` no es un capítulo.
    """
    quitar = set(excluir)
    desconocidas = quitar - set(CAPITULOS_EDIFICIO)
    if desconocidas:
        raise KeyError(f"capítulos desconocidos: {sorted(desconocidas)}")
    datos = dict(datos_proyecto or {})
    datos.setdefault("Fecha", _dt.date.today().strftime("%d/%m/%Y"))
    version = _version()
    variables = {
        "proyecto": datos.get("Proyecto", ""),
        "autor": datos.get("Autor", ""),
        "fecha": datos["Fecha"],
        "version": version,
        "fuerza": "kN",
        "longitud": mf.longitud,
    }
    pl = Plantilla.cargar(plantilla, variables)
    orden = {c: datos[c] for c in pl.campos_portada if datos.get(c)}
    orden.update({k: v for k, v in datos.items() if k not in orden and v})
    avisos = [pl.texto("portada.aviso")]
    if aviso_diseno and "dimensionamiento" not in quitar:
        avisos.append(aviso_diseno)
    memoria = Memoria(
        titulo=pl.texto("titulo"),
        datos=orden,
        pie=pl.texto("pie").strip(" ·"),
        avisos=avisos,
        normas=[normas.cargas]
        + ([normas.hormigon] if normas.hormigon and "dimensionamiento" not in quitar else []),
        version=version,
    )
    e = _Edificio(mf, mc, resultados, combinaciones, diseno, normas, pl, aviso_diseno)
    for clave in CAPITULOS_EDIFICIO:
        if clave not in quitar:
            memoria.agregar(getattr(e, clave)())
    return memoria
