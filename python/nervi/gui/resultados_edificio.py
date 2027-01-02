# SPDX-License-Identifier: GPL-3.0-or-later
"""Tablas del edificio en las etapas Análisis y Resultados (issue #74).

- :class:`PanelModeloCalculo`: las barras del modelo de cálculo generado desde el
  edificio, de qué elemento sale cada una y sus brazos rígidos. Es de solo lectura:
  se cambia el edificio y el modelo se vuelve a generar.
- :class:`PanelResultadosEdificio`: *Por elemento* (los esfuerzos devueltos a cada
  viga, columna y muro del edificio, aunque el cálculo los haya partido en barras),
  *Reacciones*, *Desplazamientos* y *Derivas* de piso. Con una envolvente, cada fila de
  un elemento dice qué combinación gobierna y los nudos llevan una fila con los máximos y
  otra con los mínimos; la ayuda emergente de cada número dice la combinación que lo da.

Todo sale de :meth:`nervi.proyecto.Proyecto.modelo_calculo`,
:meth:`~nervi.proyecto.Proyecto.resultado_edificio` y
:meth:`~nervi.proyecto.Proyecto.envolvente_edificio`; los extremos los busca el motor en
Rust (:meth:`nervi.idealizacion.ModeloCalculo.resumen` y ``resumen_envolvente``).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from PySide6.QtCore import QAbstractTableModel, QModelIndex, QPersistentModelIndex, Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QLabel,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from .. import amplificacion
from ..envolvente import EnvolventeEdificio
from ..fisico import ModeloFisico
from ..idealizacion import ModeloCalculo
from ..modelo3d import ResultadoCaso3D
from ..planilla import Hoja
from . import estilo
from .sesion import Sesion
from .tablas import vista_tabla

#: Tipo de barra del modelo de cálculo según la lista de la que sale.
TIPO_BARRA = {"columnas": "Columna", "vigas": "Viga", "muros": "Muro"}
#: Listas de *Por elemento*, con el nombre del botón.
LISTAS_RESULTADO = {"vigas": "Vigas", "columnas": "Columnas", "muros": "Muros"}


@dataclass(frozen=True)
class ColumnaEsfuerzo:
    """Un esfuerzo de cada elemento: el valor y, en una envolvente, su combinación."""

    nombre: str
    unidad: str
    valores: np.ndarray
    combinaciones: np.ndarray | None
    #: Un valor absoluto no lleva el color de su signo.
    con_signo: bool = True


def _absoluto(r: dict[str, np.ndarray], e: str) -> tuple[np.ndarray, np.ndarray | None]:
    """``|E|`` máximo sobre el eje y la combinación que lo da."""
    maximo, minimo = np.abs(r[f"{e}_max"]), np.abs(r[f"{e}_min"])
    comb = None
    if f"{e}_max_comb" in r:
        comb = np.where(maximo >= minimo, r[f"{e}_max_comb"], r[f"{e}_min_comb"])
    return np.maximum(maximo, minimo), comb


def columnas_esfuerzo(r: dict[str, np.ndarray], lista: str) -> list[ColumnaEsfuerzo]:
    """Los esfuerzos que se muestran de cada elemento de ``lista``, desde
    ``ModeloCalculo.resumen`` o, con sus combinaciones, ``resumen_envolvente``. En una
    envolvente el valor de un extremo del eje es el menor (el momento negativo del apoyo,
    la mayor compresión de la base): el mayor queda en el máximo sobre el eje."""
    C = ColumnaEsfuerzo
    env = "V_max_comb" in r
    ext = "_min" if env else ""
    if lista == "vigas":
        # M+ y M- valen 0 si el elemento no tiene momento de ese signo.
        return [
            C("M izq.", "kN·m", r[f"Mz_i{ext}"], r.get("Mz_i_min_comb")),
            C("M⁺ máx.", "kN·m", np.maximum(r["Mz_max"], 0.0), r.get("Mz_max_comb")),
            C("M⁻ máx.", "kN·m", np.minimum(r["Mz_min"], 0.0), r.get("Mz_min_comb")),
            C("M der.", "kN·m", r[f"Mz_j{ext}"], r.get("Mz_j_min_comb")),
            C("|V| máx.", "kN", r["V_max"], r.get("V_max_comb"), False),
        ]
    return [
        C("N base", "kN", r[f"N_i{ext}"], r.get("N_i_min_comb")),
        C("N mín.", "kN", r["N_min"], r.get("N_min_comb")),
        C("N máx.", "kN", r["N_max"], r.get("N_max_comb")),
        *(
            C(f"|{e}| máx.", u, *_absoluto(r, e), False)
            for e, u in (("Mz", "kN·m"), ("My", "kN·m"), ("Vy", "kN"), ("Vz", "kN"), ("T", "kN·m"))
        ),
    ]


def gobiernan(columnas: list[ColumnaEsfuerzo], lista: str, k: int) -> list[tuple[str, str]]:
    """``(esfuerzo, combinación)`` de lo que manda en el elemento ``k`` de una envolvente,
    primero lo que más importa: en una viga el mayor momento; en una columna o un muro, la
    mayor compresión."""
    por = {c.nombre: c for c in columnas}
    if lista == "vigas":
        momentos = [por["M⁻ máx."], por["M⁺ máx."]]
        orden = [*sorted(momentos, key=lambda c: -abs(c.valores[k])), por["|V| máx."]]
    else:
        orden = [por[n] for n in ("N mín.", "|Mz| máx.", "|My| máx.")]
    return [
        (c.nombre, str(c.combinaciones[k]))
        for c in orden
        if c.combinaciones is not None and c.valores[k] != 0.0
    ]


def _nombre(mf: ModeloFisico, lista: str, id: int) -> str:
    return mf.elemento(lista, id).get("nombre") or f"{lista[0].upper()}{id}"


def numero(v: float, formato: str = ".2f") -> str:
    """``v`` con coma decimal y el signo menos tipográfico.

    >>> numero(-40.436), numero(0.00012, ".4g")
    ('−40,44', '0,00012')
    """
    return format(v, formato).replace(".", ",").replace("-", "−")


class TablaNumeros(QAbstractTableModel):
    """Tabla de solo lectura: unas columnas de texto, números y, si hace falta, unas
    columnas de texto al final.

    ``formatos`` da el formato de cada columna numérica (``".2f"``, ``".6g"``…). Los
    números negativos llevan el signo menos tipográfico y el color de su signo, como
    las demás tablas de resultados."""

    def __init__(self) -> None:
        super().__init__()
        self.titulos: list[str] = []
        self.textos: list[list[str]] = []
        self.valores = np.zeros((0, 0))
        self.formatos: list[str] = []
        self.colores = True
        #: Columnas numéricas (desde 0) que no llevan el color de su signo.
        self.sin_signo: frozenset[int] = frozenset()
        #: Texto de las columnas del final y ayuda emergente de cada número.
        self.finales: list[list[str]] = []
        self.ayudas: np.ndarray | None = None
        self._n_texto = 0

    def poner(
        self,
        titulos: list[str],
        textos: list[list[str]],
        valores: np.ndarray | None = None,
        formatos: list[str] | None = None,
        colores: bool = True,
        finales: list[list[str]] | None = None,
        ayudas: np.ndarray | None = None,
        sin_signo: frozenset[int] = frozenset(),
    ) -> None:
        self.beginResetModel()
        self.titulos = titulos
        self.textos = textos
        self.finales = finales or []
        self.ayudas = ayudas
        self.sin_signo = sin_signo
        n_final = len(self.finales[0]) if self.finales else 0
        n_texto = len(titulos) - n_final - (0 if valores is None else valores.shape[1])
        self.valores = (
            np.zeros((len(textos), 0)) if valores is None else np.asarray(valores, dtype=float)
        )
        self._n_texto = n_texto
        self.formatos = formatos or [".2f"] * self.valores.shape[1]
        self.colores = colores
        self.endResetModel()

    def rowCount(self, parent: QModelIndex | QPersistentModelIndex = QModelIndex()) -> int:  # noqa: B008
        return 0 if parent.isValid() else len(self.textos)

    def columnCount(self, parent: QModelIndex | QPersistentModelIndex = QModelIndex()) -> int:  # noqa: B008
        return 0 if parent.isValid() else len(self.titulos)

    def headerData(
        self, seccion: int, orientacion: Qt.Orientation, rol: int = Qt.ItemDataRole.DisplayRole
    ) -> object:
        if rol == Qt.ItemDataRole.DisplayRole and orientacion == Qt.Orientation.Horizontal:
            return self.titulos[seccion]
        return None

    def data(
        self, indice: QModelIndex | QPersistentModelIndex, rol: int = Qt.ItemDataRole.DisplayRole
    ) -> object:
        if not indice.isValid():
            return None
        f, c = indice.row(), indice.column()
        if c < self._n_texto:
            return self.textos[f][c] if rol == Qt.ItemDataRole.DisplayRole else None
        c -= self._n_texto
        if c >= self.valores.shape[1]:
            return (
                self.finales[f][c - self.valores.shape[1]]
                if rol == Qt.ItemDataRole.DisplayRole
                else None
            )
        if rol == Qt.ItemDataRole.ToolTipRole and self.ayudas is not None:
            return self.ayudas[f, c] or None
        v = float(self.valores[f, c])
        if rol == Qt.ItemDataRole.DisplayRole:
            if np.isnan(v):
                return "—"
            return numero(v, self.formatos[c])
        if rol == Qt.ItemDataRole.TextAlignmentRole:
            return int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        if rol == Qt.ItemDataRole.ForegroundRole and self.colores:
            if np.isnan(v) or abs(v) < 1e-12:
                return QColor(estilo.TEXTO_3)
            if c in self.sin_signo:
                return None
            return QColor(estilo.POSITIVO if v > 0 else estilo.NEGATIVO)
        return None


def _con_nota(tabla_widget: QWidget) -> tuple[QWidget, QLabel]:
    """Una tabla con una nota tenue arriba a la derecha."""
    w = QWidget()
    capa = QVBoxLayout(w)
    capa.setContentsMargins(0, 4, 0, 0)
    capa.setSpacing(4)
    nota = estilo.nombrado(QLabel(), "tenue")
    nota.setAlignment(Qt.AlignmentFlag.AlignRight)
    capa.addWidget(nota)
    capa.addWidget(tabla_widget)
    return w, nota


class PanelModeloCalculo(QWidget):
    """Las barras del modelo de cálculo generado (Análisis › Modelo de cálculo)."""

    def __init__(self, sesion: Sesion) -> None:
        super().__init__()
        self.sesion = sesion
        self.modelo = TablaNumeros()
        self.tabla = vista_tabla(self.modelo)
        capa = QVBoxLayout(self)
        capa.setContentsMargins(0, 0, 0, 0)
        w, self.nota = _con_nota(self.tabla)
        capa.addWidget(w)
        sesion.fisico_cambiado.connect(self.recargar)
        sesion.archivo_cambiado.connect(self.recargar)
        self.recargar()

    def recargar(self) -> None:
        s = self.sesion
        titulos = ["Barra", "Nudos", "Tipo", "Sale de", "Tramo", "Brazos rígidos"]
        if not s.es_edificio:
            self.modelo.poner(titulos, [])
            self.nota.setText("El proyecto no tiene edificio")
            return
        try:
            mc = s.modelo_calculo()
        except (ValueError, KeyError) as e:
            self.modelo.poner(titulos, [])
            self.nota.setText(f"No se pudo generar el modelo de cálculo: {e}")
            return
        mf = s.modelo_fisico()
        conect = [b["nudos"] for b in mc.modelo._barras]
        u = mc.longitud
        filas = []
        for k, (o, (i, j)) in enumerate(zip(mc.origenes, conect, strict=True)):
            brazos = (
                f"{numero(o.brazo_i)} · {numero(o.brazo_j)} {u}" if o.brazo_i or o.brazo_j else "—"
            )
            filas.append(
                [
                    f"B{k + 1}",
                    f"N{i + 1} → N{j + 1}",
                    TIPO_BARRA[o.lista],
                    _nombre(mf, o.lista, o.id),
                    f"{numero(o.s0)} – {numero(o.s1)} {u}",
                    brazos,
                ]
            )
        self.modelo.poner(titulos, filas)
        self.nota.setText(
            f"Generado del edificio · {len(mc.nudos)} nudos · {mc.n_barras} barras · "
            f"{len(mc.maestros)} diafragmas · solo lectura"
        )


_Datos = tuple[ModeloCalculo, ModeloFisico, "ResultadoCaso3D | EnvolventeEdificio"]

#: Un resumen sin elementos, para los títulos de las tablas sin resultados.
_SIN_DATOS = {
    f"{e}{sufijo}": np.zeros(0)
    for e in ("N", "Vy", "Vz", "T", "My", "Mz", "V")
    for sufijo in ("_i", "_j", "_max", "_min")
}


@dataclass(frozen=True)
class _Filas:
    """Lo que se pone en la tabla de una lista de elementos."""

    titulos: list[str]
    textos: list[list[str]]
    valores: np.ndarray
    finales: list[list[str]]
    ids: list[int]
    ayudas: np.ndarray | None
    sin_signo: frozenset[int]
    formatos: list[str] | None = None


def _resumen(
    mc: ModeloCalculo, res: ResultadoCaso3D | EnvolventeEdificio, lista: str
) -> dict[str, np.ndarray]:
    if isinstance(res, EnvolventeEdificio):
        return res.resumen(lista)
    return mc.resumen(res, lista)


class PanelResultadosEdificio(QTabWidget):
    """Resultados del edificio: Por elemento, Reacciones, Desplazamientos y Derivas."""

    #: Clic en una fila de *Por elemento*: ``(lista, id)`` del elemento.
    elemento_elegido = Signal(str, int)

    def __init__(self, sesion: Sesion) -> None:
        super().__init__()
        self.sesion = sesion
        self.setDocumentMode(True)
        self.lista = "vigas"

        # Vigas, Columnas y Muros, una pestaña cada una (22/12/2026). La tabla es una sola
        # y pasa a la pestaña que se mira.
        self.por_elemento = TablaNumeros()
        self.tabla_elementos = vista_tabla(self.por_elemento)
        self.tabla_elementos.clicked.connect(self._fila_elegida)
        self._contenido, self.nota = _con_nota(self.tabla_elementos)
        self.paginas: dict[str, QWidget] = {}
        for clave, texto in LISTAS_RESULTADO.items():
            pagina = QWidget()
            capa = QVBoxLayout(pagina)
            capa.setContentsMargins(0, 0, 0, 0)
            self.paginas[clave] = pagina
            self.addTab(pagina, texto)
        self._poner_contenido()
        self._ids: list[int] = []

        self.reacciones = TablaNumeros()
        self.desplazamientos = TablaNumeros()
        self.derivas = TablaNumeros()
        for modelo, titulo in (
            (self.reacciones, "Reacciones"),
            (self.desplazamientos, "Desplazamientos"),
            (self.derivas, "Derivas"),
        ):
            self.addTab(vista_tabla(modelo), titulo)
        # Segundo orden P-Δ (#19): derivas de los dos análisis por piso. Solo se ve con
        # P-Δ prendido.
        self.segundo_orden = TablaNumeros()
        self.pagina_segundo_orden, self.nota_segundo_orden = _con_nota(
            vista_tabla(self.segundo_orden)
        )
        self.addTab(self.pagina_segundo_orden, "Segundo orden")

        self.currentChanged.connect(self._pagina_cambiada)
        sesion.resultados_cambiados.connect(self.recargar)
        sesion.fisico_cambiado.connect(self.recargar)
        self.recargar()

    def _poner_contenido(self) -> None:
        capa = self.paginas[self.lista].layout()
        assert capa is not None
        capa.addWidget(self._contenido)
        self._contenido.show()  # cambiar de padre la oculta

    def _pagina_cambiada(self) -> None:
        lista = next((c for c, p in self.paginas.items() if p is self.currentWidget()), None)
        if lista is not None and lista != self.lista:
            self.lista = lista
            self._poner_contenido()
            self._recargar_elementos()

    def elegir_lista(self, lista: str) -> None:
        self.setCurrentWidget(self.paginas[lista])

    def planillas(self) -> list[Hoja]:
        """Los esfuerzos por elemento de lo que se ve, una hoja por lista; ninguna sin
        resultados."""
        datos = self._datos()
        if datos is None:
            return []
        hojas = []
        rotulo = self.sesion.rotulo_resultado()
        for lista, titulo in LISTAS_RESULTADO.items():
            t = self._filas(lista, datos)
            if t.textos:
                filas = [
                    [rotulo, *textos, *map(float, v), *(t.finales[k] if t.finales else ())]
                    for k, (textos, v) in enumerate(zip(t.textos, t.valores, strict=True))
                ]
                hojas.append(
                    Hoja(f"Esfuerzos {titulo.lower()}", ["Combinación", *t.titulos], filas)
                )
        return hojas

    def _fila_elegida(self, indice: QModelIndex) -> None:
        if indice.isValid() and indice.row() < len(self._ids):
            self.elemento_elegido.emit(self.lista, self._ids[indice.row()])

    def recargar(self) -> None:
        self._recargar_elementos()
        self._recargar_nudos()
        self._recargar_segundo_orden()

    def _datos(self) -> _Datos | None:
        """(modelo de cálculo, modelo físico, resultado o envolvente) o ``None`` sin
        resultados."""
        s = self.sesion
        if not s.es_edificio:
            return None
        res = s.envolvente_edificio() or s.resultado_edificio()
        if res is None:
            return None
        return s.modelo_calculo(), s.modelo_fisico(), res

    def _nombres_combinacion(self) -> dict[str, str]:
        """«ELU 2 · 1,2 D + 1,6 L» de cada combinación, por su nombre interno."""
        return {
            interno: f"{r.corto} · {r.nombre}"
            for interno, r in self.sesion.rotulos_combinacion().items()
        }

    def esfuerzos(self, lista: str, id: int) -> list[tuple[str, list[tuple[str, str]]]]:
        """Para Propiedades: secciones ``(título, [(esfuerzo, valor)])`` del elemento
        ``id`` de ``lista`` en lo que se ve, con las columnas de su tabla y, en una
        envolvente, la combinación que gobierna. Vacío sin resultados o si el elemento no
        tiene barras."""
        datos = self._datos() if lista in LISTAS_RESULTADO else None
        if datos is None:
            return []
        mc, _mf, res = datos
        r = _resumen(mc, res, lista)
        k = next((k for k, i in enumerate(r["id"]) if int(i) == id), None)
        if k is None:
            return []
        columnas = columnas_esfuerzo(r, lista)
        filas = [(c.nombre, f"{numero(c.valores[k])} {c.unidad}") for c in columnas]
        secciones = [(f"Esfuerzos · {self.sesion.rotulo_resultado()}", filas)]
        # Los esfuerzos que da la misma combinación van juntos.
        juntos: dict[str, list[str]] = {}
        for esfuerzo, comb in gobiernan(columnas, lista, k):
            juntos.setdefault(comb, []).append(esfuerzo.removesuffix(" máx.").removesuffix(" mín."))
        if juntos:
            nombres = self._nombres_combinacion()
            gobierna = [(", ".join(n), nombres[c]) for c, n in juntos.items()]
            secciones.append(("Gobierna", gobierna))
        comparacion = self._comparacion(lista)
        j = None if comparacion is None else comparacion.de(id)
        if comparacion is not None and j is not None:
            a = comparacion.amplificacion[j]
            filas_2 = [
                (
                    "|M| máx.",
                    f"{numero(comparacion.primer_orden[j])} → "
                    f"{numero(comparacion.segundo_orden[j])} kN·m",
                ),
                ("Ampl.", "—" if np.isnan(a) else f"×{numero(a, '.3f')}"),
            ]
            secciones.append(("Segundo orden · 1.er orden → P-Δ", filas_2))
        return secciones

    def _recargar_elementos(self) -> None:
        datos = self._datos()
        t = self._filas(self.lista, datos)
        self._ids = t.ids
        if datos is None:
            self.por_elemento.poner(t.titulos, [])
            self.nota.setText("Sin resultados: calculá con F5")
            return
        self.por_elemento.poner(
            t.titulos,
            t.textos,
            t.valores,
            finales=t.finales,
            ayudas=t.ayudas,
            sin_signo=t.sin_signo,
            formatos=t.formatos,
        )
        self.nota.setText(self.sesion.rotulo_resultado())

    def _filas(self, lista: str, datos: _Datos | None) -> _Filas:
        """La tabla de ``lista``: una fila por elemento del edificio."""
        encabezado = [TIPO_BARRA[lista], "Piso" if lista == "vigas" else "Pisos"]
        if datos is None:
            vacio = columnas_esfuerzo(_SIN_DATOS, lista)
            titulos = [*encabezado, *(f"{c.nombre} [{c.unidad}]" for c in vacio)]
            return _Filas(titulos, [], np.zeros((0, len(vacio))), [], [], None, frozenset())
        mc, mf, res = datos
        env = isinstance(res, EnvolventeEdificio)
        r = _resumen(mc, res, lista)
        columnas = columnas_esfuerzo(r, lista)
        en_r = {int(i): k for k, i in enumerate(r["id"])}
        pisos = {p["id"]: p["nombre"] for p in mf.lista("pisos")}
        elementos = mf.lista(lista)
        valores = np.full((len(elementos), len(columnas)), np.nan)
        ayudas = np.full(valores.shape, None, dtype=object) if env else None
        textos, finales = [], []
        rotulos_comb, nombres = self.sesion.rotulos_combinacion(), self._nombres_combinacion()
        for f, el in enumerate(elementos):
            lugar = (
                pisos[el["piso"]]
                if lista == "vigas"
                else f"{pisos[el['desde']]} → {pisos[el['hasta']]}"
            )
            textos.append([_nombre(mf, lista, el["id"]), lugar])
            k = en_r.get(el["id"])
            manda = "—" if k is not None else "sobre muro"
            if k is not None:
                valores[f] = [c.valores[k] for c in columnas]
                if ayudas is not None:
                    ayudas[f] = [
                        None if c.combinaciones is None else nombres[c.combinaciones[k]]
                        for c in columnas
                    ]
                    mandan = gobiernan(columnas, lista, k)
                    manda = rotulos_comb[mandan[0][1]].corto if mandan else "—"
            finales.append([manda])
        titulos = [*encabezado, *(f"{c.nombre} [{c.unidad}]" for c in columnas)]
        sin_signo = frozenset(k for k, c in enumerate(columnas) if not c.con_signo)
        formatos = None
        comparacion = self._comparacion(lista)
        if comparacion is not None:
            # Con P-Δ: cuánto amplifica el |M| máx. de cada elemento al primer orden.
            ampl = np.array(
                [
                    np.nan
                    if (k := comparacion.de(el["id"])) is None
                    else comparacion.amplificacion[k]
                    for el in elementos
                ]
            )
            valores = np.column_stack([valores, ampl])
            if ayudas is not None:
                ayudas = np.column_stack([ayudas, np.full(len(elementos), None, dtype=object)])
            titulos.append("Ampl. |M| P-Δ")
            sin_signo |= {len(columnas)}
            formatos = [".2f"] * len(columnas) + [".3f"]
        return _Filas(
            [*titulos, "Gobierna"] if env else titulos,
            textos,
            valores,
            finales if env else [],
            [el["id"] for el in elementos],
            ayudas,
            sin_signo,
            formatos,
        )

    def _comparacion(self, lista: str) -> amplificacion.ComparacionElementos | None:
        """Con P-Δ, la comparación de ``lista`` con el primer orden en lo que se ve."""
        datos = self._datos()
        lineal = self.sesion.primer_orden_edificio()
        if datos is None or lineal is None:
            return None
        mc, _mf, res = datos
        return amplificacion.elementos(_resumen(mc, lineal, lista), _resumen(mc, res, lista), lista)

    def _recargar_nudos(self) -> None:
        datos = self._datos()
        cab_r = ["Nudo", "x", "y", "z", "Rx [kN]", "Ry [kN]", "Rz [kN]"]
        cab_r += ["Mx [kN·m]", "My [kN·m]", "Mz [kN·m]"]
        cab_d = ["Nudo", "x", "y", "z", "ux", "uy", "uz", "rx [rad]", "ry [rad]", "rz [rad]"]
        cab_p = ["Piso", "Nivel", "Altura", "ux", "uy", "Deriva x", "Deriva y"]
        if datos is None:
            for modelo, cab in (
                (self.reacciones, cab_r),
                (self.desplazamientos, cab_d),
                (self.derivas, cab_p),
            ):
                modelo.poner(cab, [])
            return
        mc, mf, res = datos
        u = mc.longitud
        cab_d[4:7] = [f"ux [{u}]", f"uy [{u}]", f"uz [{u}]"]
        cab_p[1:5] = [f"Nivel [{u}]", f"Altura [{u}]", f"ux [{u}]", f"uy [{u}]"]
        apoyos = np.array(mc.apoyos, dtype=np.int64)
        nudos, n = mc.nudos, len(mc.nudos)
        env = isinstance(res, EnvolventeEdificio)
        self._poner_nudos(
            self.reacciones,
            cab_r,
            [f"N{k + 1}" for k in apoyos],
            nudos[apoyos],
            res.reacciones(apoyos)
            if isinstance(res, EnvolventeEdificio)
            else res.reacciones[apoyos],
            [".3f"] * 3 + [".2f"] * 6,
        )
        self._poner_nudos(
            self.desplazamientos,
            cab_d,
            [f"N{k + 1}" for k in range(n)],
            nudos,
            res.desplazamientos(n)
            if isinstance(res, EnvolventeEdificio)
            else res.desplazamientos[:n],
            [".3f"] * 3 + [".4g"] * 6,
        )
        pisos = {nudo: piso for piso, nudo in mc.maestros.items()}
        valores: np.ndarray | dict[str, np.ndarray]
        try:
            if isinstance(res, EnvolventeEdificio):
                dv, valores = res.derivas()
            else:
                resultados = self.sesion.resultados_edificio
                assert resultados is not None
                dv = resultados.derivas(res)
                valores = np.column_stack([dv[c] for c in ("ux", "uy", "deriva_x", "deriva_y")])
        except ValueError:
            self.derivas.poner(["Piso", "Extremo", *cab_p[1:]] if env else cab_p, [])
            return
        self._poner_nudos(
            self.derivas,
            cab_p,
            [
                mf.elemento("pisos", pisos[int(m)])["nombre"] if int(m) in pisos else f"N{m + 1}"
                for m in dv["maestro"]
            ],
            np.column_stack([dv["z"], dv["h"]]),
            valores,
            [".3f", ".3f", ".4g", ".4g", ".3g", ".3g"],
            colores=False,
        )

    def _recargar_segundo_orden(self) -> None:
        """Pestaña *Segundo orden*: por piso, la deriva en primer orden y con P-Δ, su
        amplificación y, para comparar, la que estima el índice de estabilidad."""
        s = self.sesion
        k = self.indexOf(self.pagina_segundo_orden)
        self.setTabVisible(k, bool(s.es_edificio and s.segundo_orden))
        cab = ["Piso", "ΣP [kN]", "Deriva x · 1.er", "Deriva x · P-Δ", "Ampl. x", "1/(1−Qx)"]
        cab += ["Deriva y · 1.er", "Deriva y · P-Δ", "Ampl. y", "1/(1−Qy)"]
        res = s.resultados_edificio if s.es_edificio and s.edificio_al_dia else None
        nombre = s.combinacion
        iteraciones = res.iteraciones_pdelta if res is not None else None
        if res is None or iteraciones is None:
            self.segundo_orden.poner(cab, [])
            self.nota_segundo_orden.setText("Sin resultados P-Δ: calculá con F5")
            return
        if nombre not in res.combinaciones:
            self.segundo_orden.poner(cab, [])
            self.nota_segundo_orden.setText(
                "Elegí una combinación: un caso suelto es lineal y una envolvente no "
                "tiene una deriva sola"
            )
            return
        mc = s.modelo_calculo()
        try:
            p = amplificacion.pisos(res, nombre)
            q = amplificacion.estimacion(mc.modelo, mc.casos, nombre, res.factores(nombre))
        except ValueError:
            self.segundo_orden.poner(cab, [])
            self.nota_segundo_orden.setText("El edificio no tiene pisos con diafragma")
            return
        mf = s.modelo_fisico()
        pisos = {nudo: piso for piso, nudo in mc.maestros.items()}
        nombres = [
            [mf.elemento("pisos", pisos[int(m)])["nombre"] if int(m) in pisos else f"N{m + 1}"]
            for m in p["maestro"]
        ]
        valores = np.column_stack(
            [q["carga_vertical"]]
            + [
                p[c] if c in p else q[c]
                for d in "xy"
                for c in (f"deriva_{d}_1", f"deriva_{d}_2", f"amplificacion_{d}", f"estimada_{d}")
            ]
        )
        self.segundo_orden.poner(
            cab,
            nombres,
            valores,
            [".0f", ".3g", ".3g", ".3f", ".3f", ".3g", ".3g", ".3f", ".3f"],
            colores=False,
        )
        self.nota_segundo_orden.setText(
            f"{s.rotulo_resultado()} · {iteraciones[nombre]} iteraciones · "
            "1/(1−Q): la amplificación que estima el índice de estabilidad "
            "(ACI 318-19 §6.6.4.6.2), para comparar"
        )

    def _poner_nudos(
        self,
        tabla: TablaNumeros,
        titulos: list[str],
        nombres: list[str],
        lugar: np.ndarray,
        valores: np.ndarray | dict[str, np.ndarray],
        formatos: list[str],
        colores: bool = True,
    ) -> None:
        """Una fila por nudo (o piso): su ``lugar`` y sus ``valores``. Los extremos de una
        envolvente van en dos filas, máximo y mínimo: no son simultáneos."""
        if isinstance(valores, np.ndarray):
            filas = [[n] for n in nombres]
            tabla.poner(titulos, filas, np.hstack([lugar, valores]), formatos, colores)
            return
        n, columnas = valores["max"].shape
        # (nudo, extremo, columna): primero el máximo y después el mínimo de cada nudo.
        juntos = np.stack([valores["max"], valores["min"]], axis=1).reshape(2 * n, columnas)
        comb = np.stack([valores["max_comb"], valores["min_comb"]], axis=1).reshape(2 * n, columnas)
        nombre = self._nombres_combinacion()
        ayudas = np.full((2 * n, lugar.shape[1] + columnas), None, dtype=object)
        for f in range(2 * n):
            ayudas[f, lugar.shape[1] :] = [nombre[c] for c in comb[f]]
        tabla.poner(
            [titulos[0], "Extremo", *titulos[1:]],
            [[x, e] for x in nombres for e in ("máx.", "mín.")],
            np.hstack([np.repeat(lugar, 2, axis=0), juntos]),
            formatos,
            colores,
            ayudas=ayudas,
        )
