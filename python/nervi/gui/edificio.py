# SPDX-License-Identifier: GPL-3.0-or-later
"""Modelo físico del edificio en la interfaz (issue #73).

Con *Edificio* elegido en la barra contextual, la ventana muestra el modelo físico
(``nervi.fisico.ModeloFisico``) en vez del analítico:

* :class:`PlantaEdificio`: la planta de un piso con ejes, columnas, vigas, losas,
  muros y cotas; un clic elige un elemento;
* :func:`filas_arbol`: las filas del panel *Estructura* (pisos, ejes, columnas,
  vigas, losas, muros y materiales);
* :class:`PropiedadesEdificio`: los datos del elemento elegido, editables;
* :class:`TablasEdificio`: una tabla editable por lista;
* :class:`GestorPlantas`: agregar, editar, quitar y copiar plantas.

Todo cambio pasa por :meth:`EstadoEdificio.aplicar`, que valida el modelo físico
entero y lo guarda en la sesión con deshacer y rehacer. Las muestras aprobadas
están en ``docs/diseno-interfaz.md`` §Modelo físico.
"""

from __future__ import annotations

import copy
import math
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from functools import partial
from typing import Any, TypeVar

import numpy as np
from PySide6.QtCore import (
    QAbstractItemModel,
    QAbstractTableModel,
    QEvent,
    QItemSelectionModel,
    QModelIndex,
    QObject,
    QPersistentModelIndex,
    QPointF,
    QRectF,
    QSize,
    Qt,
    Signal,
)
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QFontMetricsF,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPaintEvent,
    QPen,
    QPolygonF,
    QRegion,
    QResizeEvent,
    QTransform,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLayout,
    QLineEdit,
    QMenu,
    QMessageBox,
    QPushButton,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTableView,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .. import normas, rotulos
from ..fisico import ModeloFisico
from ..formato import fisico as formato_fisico
from ..formato.errores import FormatoError
from ..planilla import Hoja
from ..predimensionado import Predimensionado, predimensionar
from ..reparto import CASOS, RepartoCargas, resultante_carga
from . import arbol, avisos, cotas, estilo, iconos
from .cruces import CrucesDeEjes
from .destinos import NO, SI, SIN_DESTINO, guardar_en_biblioteca
from .destinos import cita as cita_destino
from .destinos import color as color_destino
from .destinos import efectivo as destino_efectivo
from .diagramas_planta import DiagramaPlanta
from .diagramas_planta import pintar as pintar_diagrama
from .dibujo import RADIO_ROTULA, DibujoEdificio, columna_en, punto_rotula
from .etapas import (
    COLUMNAS_CARGA,
    SIMBOLO_CASO,
    TIPO_CARGA,
    UNIDAD_CARGA,
    forma_carga,
    nombre_carga,
    texto_valor,
)
from .listas import Lista
from .navegacion import (
    METROS,
    MINIMO_VISTA,
    Navegable,
    Transformacion,
    Vista,
    dibujar_coordenadas,
    dibujar_grilla,
)
from .sesion import Sesion

#: Casos de carga que se pueden ver en la planta, con su nombre.
CASOS_VISTA = {
    "total": "Total de servicio",
    "peso_propio": "Peso propio",
    "permanente": "Permanente",
    "sobrecarga": "Sobrecarga",
    "techo": "Techo (Lr)",
    "nieve": "Nieve (S)",
    "Wx": "Viento en X (Wx)",
    "Wy": "Viento en Y (Wy)",
    "H": "Empuje de suelo (H)",
}
#: Casos laterales del edificio (#150): no salen del reparto de las losas. El viento se
#: dibuja en el centro del diafragma de cada piso y el empuje sobre cada muro.
LATERALES = ("Wx", "Wy", "H")
#: Abreviatura de cada caso en los rótulos de la planta.
ABREV = {"peso_propio": "PP", "permanente": "D", "sobrecarga": "L", "techo": "Lr", "nieve": "S"}
#: Casos del reparto que se muestran siempre; los demás (cubierta y nieve, #150) solo
#: si alguna losa los tiene.
CASOS_SIEMPRE = ("peso_propio", "permanente", "sobrecarga")


def casos_vista(mf: ModeloFisico) -> dict[str, str]:
    """Casos del selector de la planta: los del reparto y, si el edificio los usa, el
    viento y el empuje (:func:`nervi.idealizacion.casos_de`)."""
    from ..idealizacion import casos_de

    usados = set(casos_de(mf))
    return {c: n for c, n in CASOS_VISTA.items() if c not in LATERALES or c in usados}


@dataclass(frozen=True)
class FilaCaso:
    """Una fila de la lista *Caso* de la planta. ``dato`` es el valor del piso; ``vacio``,
    que el piso no lo tiene cargado."""

    caso: str
    simbolo: str
    nombre: str
    grupo: str
    dato: str = ""
    vacio: bool = False


def filas_casos(mf: ModeloFisico, piso: int | None) -> list[FilaCaso]:
    """Los casos de :func:`casos_vista` con su grupo y el valor del ``piso``."""
    datos = mf.elemento("pisos", piso) if piso is not None else {}
    filas: list[FilaCaso] = []
    for caso in casos_vista(mf):
        if caso == "total":
            filas.append(FilaCaso(caso, "Σ", "Total de servicio", ""))
            continue
        simbolo = ABREV.get(caso, caso)
        nombre = rotulos.NOMBRES_CASO.get(simbolo, CASOS_VISTA[caso])
        grupo = "Laterales" if caso in LATERALES else "Gravitatorias"
        dato, vacio = "", False
        if caso == "peso_propio":
            dato = "automático"
        elif caso in ("Wx", "Wy"):
            valor = (datos.get("viento") or (0.0, 0.0))[0 if caso == "Wx" else 1]
            dato, vacio = f"{rotulos.coma(valor, 1)} kN", not valor
        elif caso != "H":
            valores = {
                losa.get(caso, datos.get(caso, 0.0)) or 0.0
                for losa in mf.lista("losas")
                if losa["piso"] == piso
            } or {datos.get(caso) or 0.0}
            vacio = valores == {0.0}
            varia = len(valores) > 1  # losas con su propia carga
            dato = "según la losa" if varia else f"{rotulos.coma(valores.pop(), 1)} kN/m²"
        filas.append(FilaCaso(caso, simbolo, nombre, grupo, "sin cargar" if vacio else dato, vacio))
    return filas


def casos_con_carga(reparto: RepartoCargas) -> tuple[str, ...]:
    """Casos del reparto que se muestran: los de :data:`CASOS_SIEMPRE` y los demás si
    alguna losa repartida o alguna carga en planta los tiene."""
    return tuple(
        c
        for c in CASOS
        if c in CASOS_SIEMPRE
        or any(q[c] for q in reparto.cargas_losa.values())
        or any(q[c] for q in reparto.cargas_planta.values())
    )


#: Listas que se dibujan en la planta de un piso.
ELEMENTOS = ("columnas", "vigas", "losas", "muros", "huecos")
#: Listas que son de un piso: los elementos y las cargas en planta (U19), que se ven y
#: se eligen solo en la etapa Cargas.
DE_PISO = (*ELEMENTOS, "cargas")
#: Nombre singular de cada lista, para títulos y mensajes.
SINGULAR = {
    "pisos": "Piso",
    "ejes": "Eje",
    "materiales": "Material",
    "secciones": "Sección",
    "columnas": "Columna",
    "vigas": "Viga",
    "losas": "Losa",
    "muros": "Muro",
    "huecos": "Hueco",
    "cargas": "Carga",
    "destinos": "Destino",
}
TITULOS = {
    "pisos": "Pisos",
    "ejes": "Ejes",
    "columnas": "Columnas",
    "vigas": "Vigas",
    "losas": "Losas",
    "muros": "Muros",
    "huecos": "Huecos",
    "cargas": "Cargas en planta",
    "materiales": "Materiales",
    "secciones": "Secciones",
    "destinos": "Destinos",
}


def _n(v: float, decimales: int = 2) -> str:
    return f"{v:.{decimales}f}"


def _nivel(v: float) -> str:
    return "±0.00" if v == 0 else f"{v:+.2f}"


def _medida(mm: float) -> str:
    """Medida en cm sin ceros de más: 25, 22.5."""
    return f"{mm / 10:.1f}".rstrip("0").rstrip(".")


def _kn(v: float, decimales: int = 1) -> str:
    return f"{v:.{decimales}f}".replace(".", ",")


#: Ancho desde el que una viga es una banda (viga ancha que hace de losa, #149), en
#: mm: en la vista sólida va en un tono más claro y con el rótulo adentro.
ANCHO_BANDA = 1000.0


def _lugar_rotulo(poli: QPolygonF) -> tuple[QPointF, float]:
    """Punto de pantalla para el rótulo de un polígono y el ancho libre a su altura.
    Prueba la altura del centro y, si cae afuera o queda angosta, otras alturas del
    recuadro; en cada una toma el tramo de adentro más ancho (cruces con los lados)."""
    caja = poli.boundingRect()
    puntos = [poli.at(k) for k in range(poli.size())]
    mejor = (caja.center(), 0.0)
    for f in (0.5, 0.35, 0.65, 0.2, 0.8):
        y = caja.top() + caja.height() * f
        cruces = sorted(
            a.x() + (y - a.y()) * (b.x() - a.x()) / (b.y() - a.y())
            for a, b in zip(puntos, puntos[1:] + puntos[:1], strict=True)
            if (a.y() <= y) != (b.y() <= y)
        )
        for x1, x2 in zip(cruces[0::2], cruces[1::2], strict=False):
            if x2 - x1 > mejor[1]:
                mejor = (QPointF((x1 + x2) / 2, y), x2 - x1)
        if f == 0.5 and mejor[1] >= 0.8 * caja.width():
            break
    return mejor


def _tipo_material(mf: ModeloFisico, el: dict) -> str:
    """Tipo del material del elemento (``"hormigon"`` si no tiene), leído del modelo
    que ya tiene en la mano quien dibuja: rehacer el modelo de la sesión por cada
    elemento trababa la planta (27/12/2026)."""
    for m in mf.lista("materiales"):
        if m["id"] == el.get("material"):
            return str(m.get("tipo", "hormigon"))
    return "hormigon"


def mezcla(color: str, peso: float) -> QColor:
    """``color`` sobre el fondo del lienzo (``PANEL``) con ``peso`` entre 0 y 1: el
    relleno de la vista sólida, opaco, que se lee igual en los dos temas."""
    a, b = QColor(color), QColor(estilo.PANEL)
    return QColor.fromRgbF(
        b.redF() + (a.redF() - b.redF()) * peso,
        b.greenF() + (a.greenF() - b.greenF()) * peso,
        b.blueF() + (a.blueF() - b.blueF()) * peso,
    )


def resultante(reparto: RepartoCargas, apoyo: tuple[str, int], caso: str) -> float:
    """Fuerza que recibe el apoyo en ``caso`` (``"total"`` suma los tres)."""
    casos = CASOS if caso == "total" else (caso,)
    return sum(reparto.resultante(apoyo, c) for c in casos)


def diagrama(reparto: RepartoCargas, apoyo: tuple[str, int], caso: str) -> list[tuple]:
    """Puntos ``(abscisa, carga)`` de la carga lineal sobre el apoyo, sumando las losas
    que lo cargan, de un extremo al otro (para dibujarla)."""
    casos = CASOS if caso == "total" else (caso,)
    tramos = reparto.de(apoyo)
    cortes = sorted({t.a for t in tramos} | {t.b for t in tramos})

    def carga(x: float, lado: int) -> float:
        total = 0.0
        for t in tramos:
            dentro = t.a <= x < t.b if lado > 0 else t.a < x <= t.b
            if dentro:
                for c in casos:
                    q1, q2 = t.cargas[c]
                    total += q1 + (q2 - q1) * (x - t.a) / (t.b - t.a)
        return total

    puntos = []
    for x in cortes:
        puntos += [(x, carga(x, -1)), (x, carga(x, 1))]
    return puntos


def texto_tramos(mf: ModeloFisico, id: int) -> str:
    """Secciones de la columna por tramo, de abajo hacia arriba: «40x40 → 30x30 (P2)»."""
    secciones = {s["id"]: s["nombre"] for s in mf.lista("secciones")}
    pisos = {p["id"]: p["nombre"] for p in mf.lista("pisos")}
    partes = []
    for k, t in enumerate(mf.tramos_columna(id)):
        partes.append(secciones[t["seccion"]] + (f" (desde {pisos[t['desde']]})" if k else ""))
    return " → ".join(partes)


def abrir_columna(estado: EstadoEdificio, id: int, parent: QWidget | None = None) -> bool:
    """Abre la ventana *Columna* (Idea 6, :mod:`nervi.gui.columna`)."""
    from .columna import abrir

    return abrir(estado, id, parent)


def area_hueco(hueco: dict) -> float:
    """Área en planta del contorno de un hueco (#148)."""
    return abs(formato_fisico.area_poligono([tuple(q) for q in hueco["contorno"]]))


def apoyo_de_extremo(mf: ModeloFisico, viga: dict, k: int) -> str:
    """Nombre de la columna en el extremo ``k`` (1 o 2) de la viga, o «sin columna»."""
    c = columna_en(mf, viga["piso"], viga[f"p{k}"])
    return nombre_elemento("columnas", c) if c is not None else "sin columna"


def nombre_elemento(lista: str, el: dict) -> str:
    """Código que se muestra de un elemento: su nombre o, si no tiene, letra e id (las
    cargas en planta, CP, CL o CZ e id)."""
    if lista == "cargas":
        return nombre_carga(el)
    return el.get("nombre") or f"{SINGULAR[lista][0]}{el['id']}"


_V = TypeVar("_V")

#: Elementos elegidos en la planta: ``(lista, id)``.
_Elegidos = set[tuple[str, int]]


class EstadoEdificio(QObject):
    """Piso que se ve y elemento elegido, y la puerta de entrada de los cambios."""

    #: Cambió el piso, el elemento elegido o el modelo físico (también al deshacer).
    cambiado = Signal()
    mensaje = Signal(str)  # un cambio no se pudo hacer: el motivo

    def __init__(self, sesion: Sesion) -> None:
        super().__init__()
        self.sesion = sesion
        self.piso: int | None = None
        self.eleccion: tuple[str, int] | None = None
        #: Todos los elementos elegidos (Idea 5, M1: ventana, cruce, Shift y Ctrl), en
        #: orden de llegada; :attr:`eleccion` es el último. Con uno solo, es la
        #: elección de siempre.
        self.elegidos: list[tuple[str, int]] = []
        #: Si la planta muestra las cargas de las losas y su reparto (#78).
        self.cargas_visibles = False
        #: Caso que se muestra: uno de ``nervi.reparto.CASOS`` o ``"total"``.
        self.caso = "total"
        #: Punto de la planta marcado por *Ver* de la revisión de geometría: ``(piso,
        #: (x, y))``. Se borra al cambiar el modelo.
        self.marca: tuple[int | None, tuple[float, float]] | None = None
        self._reparto: RepartoCargas | None = None
        #: Si la planta muestra la capa de predimensionado (C8, U11) y el último
        #: predimensionado, con las normas con que se hizo.
        self.ver_predim = False
        self._predim: tuple[tuple[str, str], Predimensionado | None] | None = None
        #: Capas de calco ocultas, como ``(id del calco, capa)`` (Idea 5, M30). Es un
        #: estado de la vista: no se guarda ni se deshace.
        self.calco_oculto: set[tuple[int, str]] = set()
        #: Segmentos (``m x 4``) y camino para dibujar de cada capa de calco, por
        #: ``(id, capa)``; se arman una vez y se tiran cuando cambian los calcos.
        self._calco: dict[tuple[int, str], tuple[np.ndarray, QPainterPath]] | None = None
        sesion.fisico_cambiado.connect(self._revisar)
        sesion.calco_cambiado.connect(self._calco_cambiado)
        self._revisar()

    # -- datos ------------------------------------------------------------------
    def modelo(self) -> ModeloFisico:
        """Una copia del modelo físico de la sesión (vacío si no tiene)."""
        datos = self.sesion.fisico
        return ModeloFisico.desde_json(datos) if datos is not None else ModeloFisico()

    def aplicar(self, cambio: Callable[[ModeloFisico], object], descripcion: str) -> bool:
        """Aplica ``cambio`` a una copia del modelo y, si queda válido, lo guarda en la
        sesión (se deshace con Ctrl+Z). Si no, emite :attr:`mensaje` y no cambia nada."""
        mf = self.modelo()
        try:
            cambio(mf)
        except (FormatoError, KeyError, ValueError) as e:
            self.mensaje.emit(str(e).strip("'\""))
            return False
        self.sesion.editar_fisico(mf.a_json(), descripcion)
        return True

    def poner_fijo(self, id: int, fijo: str) -> bool:
        """Cambia el punto fijo de la columna ``id`` (#144) en un Ctrl+Z: el punto
        queda donde está (es el nudo adonde llegan las vigas) y la columna se acomoda."""
        mf = self.modelo()
        c = mf.elemento("columnas", id)
        if c.get("fijo", "centro") == fijo:
            return False
        nombre = c.get("nombre") or f"columna {id}"
        return self.aplicar(
            lambda m: m.editar("columnas", id, fijo=None if fijo == "centro" else fijo),
            f"Punto fijo de {nombre}",
        )

    def reparto(self) -> RepartoCargas:
        """El reparto de las losas a vigas y muros del modelo actual (se calcula una vez
        por cambio del modelo)."""
        if self._reparto is None:
            self._reparto = self.modelo().repartir_cargas()
        return self._reparto

    def predimensionado(self) -> Predimensionado | None:
        """Las propuestas del predimensionado del modelo actual con las normas activas
        (se calcula una vez por cambio); ``None`` si la norma de hormigón no lo tiene."""
        activas = normas.activas(self.sesion.diseno)
        clave = (activas["hormigon"].id, activas["cargas"].id)
        if self._predim is None or self._predim[0] != clave:
            try:
                pred = predimensionar(self.modelo(), norma_hormigon=clave[0], norma_cargas=clave[1])
            except (ValueError, KeyError) as e:
                self.mensaje.emit(f"Predimensionado: {e}")
                pred = None
            self._predim = (clave, pred)
        return self._predim[1]

    def mostrar_predim(self, visible: bool) -> None:
        """Prende o apaga la capa de predimensionado de la planta."""
        self.ver_predim = visible
        self.cambiado.emit()

    def norma_cargas(self) -> str:
        """La norma de cargas activa del proyecto (:func:`nervi.normas.activas`)."""
        return normas.activas(self.sesion.diseno)["cargas"].id

    def centro_diafragma(self, piso: int) -> tuple[float, float] | None:
        """Donde se aplica el viento del piso: el nudo maestro de su diafragma en el
        modelo de cálculo generado; ``None`` si no tiene o el modelo no se genera."""
        try:
            return self.sesion.modelo_calculo().centro_diafragma(piso)
        except (ValueError, KeyError):
            return None

    def mostrar_cargas(self, visibles: bool, caso: str | None = None) -> None:
        if caso is not None and caso not in CASOS_VISTA:
            raise ValueError(f"caso {caso!r}; válidos {tuple(CASOS_VISTA)}")
        self.cargas_visibles = visibles
        self.caso = caso or self.caso
        self.cambiado.emit()

    def _revisar(self) -> None:
        """Después de un cambio, el piso y el elemento elegidos tienen que seguir existiendo."""
        self._reparto = None
        self._predim = None
        self.marca = None
        mf = self.modelo()
        pisos = [p["id"] for p in mf.pisos_ordenados()]
        if self.piso not in pisos:
            # El primero con algo para ver, o el más bajo.
            con_algo = [p for p in pisos if mf.elementos_en_piso(p)]
            self.piso = (con_algo or pisos or [None])[0]
        if self.elegidos:
            ids = {lista: {e["id"] for e in mf.lista(lista)} for lista, _ in self.elegidos}
            self.elegidos = [(lista, id) for lista, id in self.elegidos if id in ids[lista]]
            self.eleccion = self.elegidos[-1] if self.elegidos else None
        self.cambiado.emit()

    # -- calco (Idea 5, M30) ------------------------------------------------------
    def _calco_cambiado(self) -> None:
        self._calco = None
        ids = {c["id"] for c in self.sesion.calco["calcos"]}
        self.calco_oculto = {k for k in self.calco_oculto if k[0] in ids}
        self.cambiado.emit()

    def _capas_calco(self) -> dict[tuple[int, str], tuple[np.ndarray, QPainterPath]]:
        if self._calco is None:
            self._calco = {}
            for calco in self.sesion.calco["calcos"]:
                for capa in calco["capas"]:
                    segs = np.asarray(capa["segmentos"], dtype=float).reshape(-1, 4)
                    camino = QPainterPath()
                    for x1, y1, x2, y2 in segs.tolist():
                        camino.moveTo(x1, y1)
                        camino.lineTo(x2, y2)
                    self._calco[(calco["id"], capa["nombre"])] = (segs, camino)
        return self._calco

    def calcos_del_piso(self, piso: int | None = None) -> list[dict]:
        """Calcos que se ven en la planta ``piso`` (la que se ve si es ``None``): los
        de esa planta y los de todas."""
        piso = self.piso if piso is None else piso
        return [c for c in self.sesion.calco["calcos"] if c["piso"] in (None, piso)]

    def calco_visible(self) -> list[tuple[str, np.ndarray, QPainterPath]]:
        """Capas de calco que se ven en la planta: nombre, segmentos y camino."""
        capas = self._capas_calco()
        return [
            (capa["nombre"], *capas[(c["id"], capa["nombre"])])
            for c in self.calcos_del_piso()
            for capa in c["capas"]
            if (c["id"], capa["nombre"]) not in self.calco_oculto
        ]

    def mostrar_capa_calco(self, calco: int, capa: str, visible: bool) -> None:
        """Muestra u oculta una capa de calco (no se guarda ni se deshace)."""
        (self.calco_oculto.discard if visible else self.calco_oculto.add)((calco, capa))
        self.cambiado.emit()

    def quitar_calco(self, calco: int) -> None:
        """Quita el calco ``calco`` del proyecto (un paso de Ctrl+Z)."""
        datos = copy.deepcopy(self.sesion.calco)
        quitado = next(c for c in datos["calcos"] if c["id"] == calco)
        datos["calcos"].remove(quitado)
        self.sesion.editar_calco(datos, f"Quitar el calco {quitado['nombre']}")

    # -- navegación ---------------------------------------------------------------
    def ir_a_piso(self, piso: int | None) -> None:
        if piso != self.piso:
            self.piso = piso
            self.elegidos = [e for e in self.elegidos if e[0] not in DE_PISO]
            self.eleccion = self.elegidos[-1] if self.elegidos else None
            self.cambiado.emit()

    def subir(self, pasos: int = 1) -> None:
        """Sube (o baja, con ``pasos`` negativo) de planta."""
        orden = [p["id"] for p in self.modelo().pisos_ordenados()]
        if not orden:
            return
        k = orden.index(self.piso) if self.piso in orden else 0
        self.ir_a_piso(orden[max(0, min(len(orden) - 1, k + pasos))])

    def puede(self, pasos: int) -> bool:
        orden = [p["id"] for p in self.modelo().pisos_ordenados()]
        if self.piso not in orden:
            return False
        return 0 <= orden.index(self.piso) + pasos < len(orden)

    def marcar(self, punto: tuple[float, float] | None) -> None:
        """Marca ``punto`` en la planta del piso que se ve (``None`` la quita)."""
        self.marca = None if punto is None else (self.piso, (float(punto[0]), float(punto[1])))
        self.cambiado.emit()

    def elegir(self, lista: str | None, id: int | None = None) -> None:
        nueva = (lista, id) if lista is not None and id is not None else None
        if lista == "pisos" and id is not None:
            self.piso = id
            nueva = None
        if nueva != self.eleccion or lista == "pisos" or len(self.elegidos) > 1:
            self.eleccion = nueva
            self.elegidos = [nueva] if nueva else []
            self.cambiado.emit()

    def elegir_varios(self, elementos: list[tuple[str, int]], modo: str = "reemplazar") -> None:
        """Elige ``elementos`` (M1): ``"reemplazar"`` la elección, ``"sumar"`` a ella
        (Shift) o ``"quitar"`` de ella (Ctrl)."""
        from ..seleccion import combinar

        elegidos = combinar(self.elegidos, list(elementos), modo)
        if elegidos != self.elegidos:
            self.elegidos = elegidos
            self.eleccion = elegidos[-1] if elegidos else None
            self.cambiado.emit()

    def del_piso(self) -> list[tuple[str, int]]:
        """Los elementos de la planta que se ve: columnas y muros que llegan a ella y
        sus vigas y losas."""
        from ..seleccion import PISO_DE, filtrar

        if self.piso is None:
            return []
        mf = self.modelo()
        return [e for lista in PISO_DE for e in filtrar(mf, lista, self.piso)]

    def es_elegido(self, lista: str, id: int) -> bool:
        return (lista, id) in self.elegidos


# --- Árbol ------------------------------------------------------------------------------


def filas_arbol(mf: ModeloFisico, piso: int | None) -> list[arbol.Fila]:
    """Filas del panel *Estructura* con el modelo físico; los elementos, del ``piso``."""
    F = arbol.Fila
    salida: list[arbol.Fila] = []
    pisos = list(reversed(mf.pisos_ordenados()))
    salida.append(F("pisos", "Pisos", grupo=True, cantidad=len(pisos)))
    for p in pisos:
        salida.append(
            F("pisos", p["nombre"], dato=f"{_nivel(p['nivel'])} {mf.longitud}", ref=p["id"])
        )
    ejes = mf.lista("ejes")
    salida.append(F("ejes", "Ejes", grupo=True, cantidad=len(ejes)))
    for e in ejes:
        salida.append(F("ejes", e["nombre"], ref=e["id"]))
    secciones = {s["id"]: s for s in mf.lista("secciones")}
    materiales = {m["id"]: m for m in mf.lista("materiales")}
    nombres_piso = {p["id"]: p["nombre"] for p in pisos}
    en = mf.en_piso(piso) if piso is not None else {k: [] for k in ELEMENTOS}
    for lista in ELEMENTOS:
        salida.append(F(lista, TITULOS[lista], grupo=True, cantidad=len(en[lista])))
        for el in en[lista]:
            if lista == "columnas":
                s = secciones[mf.seccion_columna(el["id"], piso)]
                detalle = s["nombre"]
            elif lista == "vigas":
                s = secciones[el["seccion"]]
                detalle = s["nombre"]
            elif lista == "huecos":
                detalle = "Abertura"
            else:
                detalle = f"{'Maciza ' if lista == 'losas' else ''}{_medida(el['espesor'])} cm"
            if lista == "losas":
                dato = f"{mf.area_losa(el['id']):.1f} {mf.longitud}²"
            elif lista == "huecos":
                dato = f"{area_hueco(el):.1f} {mf.longitud}²"
            elif lista == "vigas":
                dato = f"{mf.largo_viga(el['id']):.2f} {mf.longitud}"
            else:
                dato = f"{nombres_piso[el['desde']]} → {nombres_piso[el['hasta']]}"
            salida.append(F(lista, nombre_elemento(lista, el), detalle, dato, ref=el["id"]))
    salida.append(
        F(
            "materiales",
            "Materiales y secciones",
            grupo=True,
            cantidad=len(materiales) + len(secciones),
        )
    )
    for m in materiales.values():
        detalle = f"f'c {m['fc']:g} MPa" if m["tipo"] == "hormigon" else f"fy {m['fy']:g} MPa"
        salida.append(
            F(
                "materiales",
                m["nombre"],
                detalle,
                "Hormigón" if m["tipo"] == "hormigon" else "Acero",
                ref=m["id"],
            )
        )
    return salida


# --- Planta -----------------------------------------------------------------------------


_Transformacion = Transformacion


def _metros(mm: float, longitud: str) -> float:
    """Pasa mm a la unidad de longitud de las coordenadas."""
    return mm / {"mm": 1.0, "cm": 10.0, "m": 1000.0}[longitud]


def _dist_segmento(p: Sequence[float], a: Sequence[float], b: Sequence[float]) -> float:
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    t = max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(p[0] - ax - t * dx, p[1] - ay - t * dy)


def _borde(elegida: bool, sin_apoyo: float) -> QColor | None:
    """Borde del rótulo de una carga en planta: ``negativo`` si una parte no llega a
    ningún apoyo, el acento si está elegida y, si no, el de siempre."""
    if sin_apoyo:
        return QColor(estilo.NEGATIVO)
    return QColor(estilo.ACENTO) if elegida else None


def _sobre_eje(
    a: Sequence[float],
    b: Sequence[float],
    ejes: Iterable[tuple[Sequence[float], Sequence[float]]],
    tol: float,
) -> bool:
    """Si el segmento ``a``-``b`` va sobre el eje de alguno de ``ejes`` (vigas o muros):
    sus dos puntas a menos de ``tol`` del mismo eje."""
    return any(
        _dist_segmento(a, p1, p2) <= tol and _dist_segmento(b, p1, p2) <= tol
        for p1, p2 in ejes
        if p1 != p2
    )


def carga_en(cargas: list[dict], q: Sequence[float], tol: float) -> int | None:
    """La carga en planta (U19) bajo el punto ``q`` del modelo, a menos de ``tol``: la
    puntual o la lineal más cercana o, si no, la zona que lo contiene (la más chica)."""
    mejor: tuple[float, int] | None = None
    for c in cargas:
        if c.get("punto") is not None:
            d = math.dist(q, c["punto"])
        elif c.get("p1") is not None:
            d = _dist_segmento(q, c["p1"], c["p2"]) if c["p1"] != c["p2"] else math.dist(q, c["p1"])
        else:
            continue
        if d <= tol and (mejor is None or d < mejor[0]):
            mejor = (d, c["id"])
    if mejor is not None:
        return mejor[1]
    zonas = [
        (abs(formato_fisico.area_poligono([tuple(v) for v in c["contorno"]])), c["id"])
        for c in cargas
        if c.get("contorno") is not None and _dentro(q, c["contorno"])
    ]
    return min(zonas)[1] if zonas else None


def _dentro(p: Sequence[float], poligono: Sequence[Sequence[float]]) -> bool:
    """Punto dentro de un polígono (regla par-impar)."""
    x, y = p
    dentro = False
    n = len(poligono)
    for k in range(n):
        (x1, y1), (x2, y2) = poligono[k], poligono[(k + 1) % n]
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            dentro = not dentro
    return dentro


#: Píxeles que hay que arrastrar con Seleccionar para que sea un rectángulo de elección.
ARRASTRE_MINIMO = 6
#: Medio lado, en píxeles, de la zona sensible de un tirador del punto fijo (#144).
TIRADOR_PX = 7


def modo_eleccion(modificadores: Qt.KeyboardModifier) -> str:
    """``"sumar"`` con Shift, ``"quitar"`` con Ctrl y, si no, ``"reemplazar"``."""
    if modificadores & Qt.KeyboardModifier.ShiftModifier:
        return "sumar"
    if modificadores & Qt.KeyboardModifier.ControlModifier:
        return "quitar"
    return "reemplazar"


#: Radio en píxeles del círculo que marca un problema de la revisión de geometría.
RADIO_MARCA = 22


class PlantaEdificio(Navegable, QWidget):
    """Planta del piso elegido. Los colores salen de :mod:`estilo` al dibujar.

    Se navega con la rueda (zoom hacia el cursor), el botón del medio (paneo) y
    ``F`` (encuadrar); ver :mod:`nervi.gui.navegacion`.
    """

    def __init__(self, estado: EstadoEdificio) -> None:
        super().__init__()
        self.estado = estado
        self.setMinimumSize(MINIMO_VISTA)
        self.iniciar_navegacion()
        #: En Cálculo y Dimensionamiento la planta no se edita: Supr no borra.
        self.solo_lectura = False
        #: El calco se ve solo en la etapa Modelo, donde se dibuja encima (Idea 5, M30).
        self.ver_calco = True
        #: Cotas entre ejes y luces de las vigas (Idea 1, U9): *Ver > Cotas* y
        #: *Preferencias > Interfaz > Cotas en la planta*.
        self.ver_cotas = True
        #: Luces de las vigas debajo de cada una; en Cálculo no, porque ahí van los
        #: diagramas sobre las vigas.
        self.luces_vigas = True
        self.boton_cotas = cotas.BotonCotas(self)
        #: Vista sólida (por defecto): cada elemento relleno con el color de su material
        #: y rótulos cortos que no se pisan; ``False``, la vista alámbrica de antes
        #: (*Ver > Vista alámbrica*, 26/12/2026; muestra ``gui/volumenes-material/``).
        self.vista_solida = True
        self.b_alambrica = self.botones_navegacion.agregar_alambrica()
        #: Ventanas emergentes de la etapa (``etapas.EMERGENTES``): con ``"columna"``,
        #: doble clic sobre una columna abre la ventana *Columna* (Idea 6).
        self.emergentes: tuple[str, ...] = ("columna",)
        #: Etapa Dimensionamiento (U7): ``(lista, id, piso) -> (estado, relación)`` del
        #: diseño al día, o ``None``. Pinta vigas y columnas según cumplan.
        self.estados: Callable[[str, int, int | None], tuple[str, float | None]] | None = None
        #: Capa de predimensionado (U11): propuestas por elemento del piso que se pinta.
        self._marcas_predim: dict = {}
        self._cache_predim: tuple | None = None
        #: Etapa Cálculo: el diagrama de un piso (``diagramas_planta.armar``), o ``None``
        #: sin resultados, y lo que se lee abajo a la izquierda (qué se ve y su unidad).
        self.resultados: Callable[[int], tuple[DiagramaPlanta | None, str]] | None = None
        self.mostrar_valores = True
        self.dibujo = DibujoEdificio(self, estado)
        #: Rectángulo de elección que se arrastra con Seleccionar: inicio, fin (píxeles)
        #: y modo (``"reemplazar"``, ``"sumar"`` o ``"quitar"``).
        self._rect_eleccion: tuple[QPointF, QPointF, str] | None = None
        estado.cambiado.connect(self.update)

    def _puntos(self, mf: ModeloFisico) -> list[tuple[float, float]]:
        pts: list[tuple[float, float]] = []
        if self.ver_calco:
            # El encuadre abarca el calco de la planta: con el edificio vacío, se dibuja
            # encima desde el primer momento.
            for _, segs, _camino in self.estado.calco_visible():
                if len(segs):
                    xs, ys = segs[:, 0::2], segs[:, 1::2]
                    pts += [(float(xs.min()), float(ys.min())), (float(xs.max()), float(ys.max()))]
        for e in mf.lista("ejes"):
            pts += [tuple(e["p1"]), tuple(e["p2"])]
        for c in mf.lista("columnas"):
            pts.append(tuple(c["punto"]))
        for lista in ("vigas", "muros"):
            for el in mf.lista(lista):
                pts += [tuple(el["p1"]), tuple(el["p2"])]
        for lista in ("losas", "huecos"):
            for el in mf.lista(lista):
                pts += [tuple(p) for p in el["contorno"]]
        return pts

    def centro_lienzo(self) -> QPointF:
        return QPointF(self.width() / 2, (self.height() - 30) / 2)

    def resizeEvent(self, evento: QResizeEvent) -> None:
        self.boton_cotas.acomodar()
        super().resizeEvent(evento)

    def ajuste(self) -> Vista | None:
        """Encuadre automático de todo el edificio (todas las plantas a la misma escala)."""
        mf = self.estado.modelo()
        pts = self._puntos(mf)
        if not pts:
            if self.estado.piso is None:
                return None
            # Planta vacía: 40 px por metro alrededor de (5, 4) m, para empezar a dibujar.
            m = METROS.get(mf.longitud, 1.0)
            return Vista(40.0 * m, 5.0 / m, 4.0 / m)
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        ancho, alto = max(xs) - min(xs), max(ys) - min(ys)
        margen = 70 + (cotas.MARGEN_COTAS if self.ver_cotas else 0)
        w, h = max(self.width() - 2 * margen, 50), max(self.height() - 2 * margen - 30, 50)
        escala = min(w / ancho if ancho else math.inf, h / alto if alto else math.inf)
        if not math.isfinite(escala):
            escala = 40.0
        return Vista(escala, (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2)

    # -- dibujo ---------------------------------------------------------------------
    def paintEvent(self, _evento: QPaintEvent) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor(estilo.PANEL))
        mf = self.estado.modelo()
        v = self.vista_actual()
        if v is not None:
            dibujar_grilla(p, QRectF(self.rect()), v, self.centro_lienzo())
        t = self.transformacion()
        piso = self.estado.piso
        if t is None or piso is None:
            p.setPen(QColor(estilo.TEXTO_3))
            p.drawText(
                self.rect(),
                Qt.AlignmentFlag.AlignCenter,
                "Agregá un piso en el gestor de plantas o en la tabla Pisos",
            )
            return
        if not self._puntos(mf) and not self.dibujo.activo:
            p.setPen(QColor(estilo.TEXTO_3))
            p.drawText(
                self.rect(),
                Qt.AlignmentFlag.AlignCenter,
                "Dibujá ejes, columnas, vigas, losas o muros con las herramientas de Dibujar",
            )
        p.setFont(QFont(self.font().family(), 8))
        if self.ver_calco:
            self._pintar_calco(p, t)
        self._ejes(p, t, mf)
        en = mf.en_piso(piso)
        elegido = set(self.estado.elegidos)
        self._marcas_predim = self._marcas(mf)
        lateral = self.estado.cargas_visibles and self.estado.caso in LATERALES
        con_reparto = self.estado.cargas_visibles and not lateral
        reparto = self.estado.reparto() if con_reparto else None
        if reparto is not None:
            self._zonas(p, t, en["losas"], elegido, reparto)
        self._losas(p, t, mf, en["losas"], elegido, reparto, en["huecos"])
        self._huecos(p, t, mf, en["huecos"], elegido)
        self._vigas(p, t, mf, en["vigas"], elegido, reparto)
        self._muros(p, t, mf, en["muros"], elegido)
        self._columnas(p, t, mf, en["columnas"], elegido, piso)
        if self._marcas_predim:
            self._predimensionado(p, t, mf, en, elegido)
        if reparto is not None:
            self._cargas_planta(p, t, piso, en["cargas"], elegido, reparto)
        if self.ver_cotas:
            self._cotas(p, t, mf, en["vigas"], elegido)
        if not self.estado.cargas_visibles:
            self._rotulas(p, t, mf, piso, en)
            self._vinculos(p, t, mf, piso, en)
        if lateral:
            self._laterales(p, t, mf, piso, en)
        self._tiradores(p, t, mf, piso)
        self._marca(p, t, piso)
        self._pintar_rectangulo(p)
        rotulo = ""
        if self.resultados is not None:
            diagrama, rotulo = self.resultados(piso)
            if diagrama is not None:
                pintar_diagrama(p, t.a_pantalla, t.escala, diagrama, self.mostrar_valores)
        self._leyenda(p, mf, piso, en, rotulo)
        if self.estados is not None:
            self._leyenda_estados(p)
        self.dibujo.pintar(p, t)
        if v is not None:  # siempre, si hay transformación
            dibujar_coordenadas(p, self, v, self.centro_lienzo(), self.cursor_lienzo, mf.longitud)

    def _marcas(self, mf: ModeloFisico) -> dict:
        """Las propuestas del predimensionado por elemento, si la capa está prendida
        (fuera de la etapa Cargas)."""
        from . import predimensionado as gp

        if not self.estado.ver_predim or self.estado.cargas_visibles:
            return {}
        pred = self.estado.predimensionado()
        if pred is None:
            return {}
        if self._cache_predim is None or self._cache_predim[0] is not pred:
            self._cache_predim = (pred, gp.por_elemento(gp.filas(mf, pred)))
        return self._cache_predim[1]

    def _predimensionado(
        self, p: QPainter, t: _Transformacion, mf: ModeloFisico, en: dict, elegido: _Elegidos
    ) -> None:
        """Capa de predimensionado (C8, U11): las losas debajo de la mínima con un velo
        del color de *no cumple* y un rótulo junto a cada elemento con su mínima."""
        marcas = self._marcas_predim
        f = QFont(self.font().family(), 8)
        p.setFont(f)
        for losa in en["losas"]:
            m = marcas.get(("losas", losa["id"]))
            if m is None:
                continue
            poli = QPolygonF([t.a_pantalla(*q) for q in losa["contorno"]])
            if m.falta:
                velo = QColor(estilo.NEGATIVO)
                velo.setAlphaF(0.10)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(velo)
                p.drawPolygon(poli)
            centro = poli.boundingRect().center()
            p.setPen(QColor(estilo.NEGATIVO if m.falta else estilo.TEXTO_3))
            p.drawText(
                QRectF(centro.x() - 130, centro.y() + 18, 260, 16),
                Qt.AlignmentFlag.AlignCenter,
                m.rotulo,
            )
        for v in en["vigas"]:
            m = marcas.get(("vigas", v["id"]))
            if m is None or not m.falta:
                continue
            a, b = t.a_pantalla(*v["p1"]), t.a_pantalla(*v["p2"])
            medio = (a + b) / 2
            horizontal = abs(b.x() - a.x()) >= abs(b.y() - a.y())
            p.setPen(QColor(estilo.NEGATIVO))
            if horizontal:
                p.drawText(
                    QRectF(medio.x() - 110, medio.y() - 22, 220, 14),
                    Qt.AlignmentFlag.AlignCenter,
                    m.rotulo,
                )
            else:
                p.drawText(QPointF(medio.x() + 8, medio.y() + 4), m.rotulo)
        for c in en["columnas"]:
            m = marcas.get(("columnas", c["id"]))
            if m is None or not m.rotulo:
                continue
            q = t.a_pantalla(*mf.centro_columna(c["id"], self.estado.piso))
            # Abajo a la derecha, pasando la cota de la viga, sobre un fondo del panel.
            caja = QRectF(
                q.x() + 12, q.y() + 26, p.fontMetrics().horizontalAdvance(m.rotulo) + 8, 15
            )
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(estilo.PANEL))
            p.drawRect(caja)
            p.setPen(QColor(estilo.NEGATIVO if m.falta else estilo.TEXTO_3))
            p.drawText(caja, Qt.AlignmentFlag.AlignCenter, m.rotulo)

    def _cotas(
        self,
        p: QPainter,
        t: _Transformacion,
        mf: ModeloFisico,
        vigas: list[dict],
        elegido: _Elegidos,
    ) -> None:
        """Cotas entre ejes y, fuera de Cálculo (donde van los diagramas), las luces de
        las vigas (Idea 1, U9; :mod:`nervi.gui.cotas`)."""
        cotas.pintar_cotas_ejes(p, t.a_pantalla, t.escala, mf.lista("ejes"), mf.longitud)
        if not self.luces_vigas:
            return
        secciones = {s["id"]: s for s in mf.lista("secciones")}
        medios = []
        for v in vigas:
            s = secciones[v["seccion"]]
            medios.append((v, t.escala * _metros(s.get("b", s.get("d", 200.0)), mf.longitud) / 2))
        elegidas = {id for lista, id in elegido if lista == "vigas"}
        cotas.pintar_luces(p, t.a_pantalla, medios, mf.longitud, elegidas)

    def _pintar_rectangulo(self, p: QPainter) -> None:
        """Rectángulo de elección: ventana con borde continuo, cruce a trazos (M1)."""
        arrastre = self.rectangulo_arrastrado()
        if arrastre is None:
            return
        rect, cruce = arrastre
        relleno = QColor(estilo.ACENTO)
        relleno.setAlphaF(0.08)
        p.setBrush(relleno)
        p.setPen(
            QPen(QColor(estilo.ACENTO), 1, Qt.PenStyle.DashLine if cruce else Qt.PenStyle.SolidLine)
        )
        p.drawRect(rect)
        p.setPen(QColor(estilo.ACENTO))
        texto = "Cruce" if cruce else "Ventana"
        p.drawText(rect.topLeft() + QPointF(4, -6), f"{texto} · Shift suma, Ctrl quita")

    def _marca(self, p: QPainter, t: _Transformacion, piso: int | None) -> None:
        """Círculo punteado en el punto que marcó *Ver* de la revisión de geometría."""
        marca = self.estado.marca
        if marca is None or marca[0] not in (None, piso):
            return
        c = t.a_pantalla(*marca[1])
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(estilo.AVISO_TEXTO), 2, Qt.PenStyle.DotLine))
        p.drawEllipse(c, RADIO_MARCA, RADIO_MARCA)

    def _pintar_calco(self, p: QPainter, t: _Transformacion) -> None:
        """Calco detrás de todo, en líneas finas grises: la referencia de un plano de
        fondo se dibuja tenue, como en el dibujo técnico (P10)."""
        capas = self.estado.calco_visible()
        if not capas:
            return
        color = QColor(estilo.TEXTO_3)
        color.setAlphaF(0.6)
        pluma = QPen(color, 1)
        pluma.setCosmetic(True)
        p.save()
        p.setTransform(QTransform(t.escala, 0, 0, -t.escala, t.ox, t.oy), True)
        p.setPen(pluma)
        p.setBrush(Qt.BrushStyle.NoBrush)
        for _, _segs, camino in capas:
            p.drawPath(camino)
        p.restore()

    def _ejes(self, p: QPainter, t: _Transformacion, mf: ModeloFisico) -> None:
        for e in mf.lista("ejes"):
            a, b = t.a_pantalla(*e["p1"]), t.a_pantalla(*e["p2"])
            p.setPen(QPen(QColor(estilo.TEXTO_3), 1, Qt.PenStyle.DashDotLine))
            p.drawLine(a, b)
            # Burbuja en el extremo p2 (el de arriba o el de la derecha según se dibujó).
            largo = math.hypot(b.x() - a.x(), b.y() - a.y()) or 1.0
            c = b + QPointF((b.x() - a.x()) / largo * 13, (b.y() - a.y()) / largo * 13)
            p.setPen(QPen(QColor(estilo.TEXTO_2), 1))
            p.setBrush(QColor(estilo.PANEL))
            p.drawEllipse(c, 11, 11)
            p.drawText(
                QRectF(c.x() - 11, c.y() - 11, 22, 22),
                Qt.AlignmentFlag.AlignCenter,
                e["nombre"][:3],
            )

    def _color(self, lista: str, el: dict, elegido: _Elegidos, mf: ModeloFisico) -> QColor:
        if (lista, el["id"]) in elegido:
            return QColor(estilo.ACENTO)
        marca = self._marcas_predim.get((lista, el["id"]))
        if marca is not None and (marca.falta or marca.sobra):
            # Capa de predimensionado (U11): debajo de la mínima con el color de *no
            # cumple*; lo que sobra, en gris.
            return QColor(estilo.NEGATIVO if marca.falta else estilo.TEXTO_3)
        if self.estados is not None and lista in ("vigas", "columnas", "muros"):
            # Verde cumple, naranja no cumple, gris sin diseño (interfaz.md §3.1).
            estado = self.estados(lista, el["id"], self.estado.piso)[0]
            return QColor(
                {"cumple": estilo.OK, "no cumple": estilo.NEGATIVO}.get(estado, estilo.TEXTO_3)
            )
        if self.vista_solida and _tipo_material(mf, el) == "acero":
            # Vista sólida: el acero cortado con su color de material (P10).
            return QColor(estilo.color_material("acero"))
        return QColor(estilo.ESTRUCTURA)

    def _losas(
        self,
        p: QPainter,
        t: _Transformacion,
        mf: ModeloFisico,
        losas: list[dict],
        elegido: _Elegidos,
        reparto: RepartoCargas | None = None,
        huecos: Sequence[dict] = (),
    ) -> None:
        if huecos:
            # Donde hay un hueco no hay losa: el relleno no entra en el hueco (#148).
            region = QRegion(self.rect())
            for h in huecos:
                poli = QPolygonF([t.a_pantalla(*q) for q in h["contorno"]])
                region = region.subtracted(QRegion(poli.toPolygon()))
            p.save()
            p.setClipRegion(region)
            self._losas(p, t, mf, losas, elegido, reparto)
            p.restore()
            return
        solida = self.vista_solida and reparto is None
        for losa in losas:
            poli = QPolygonF([t.a_pantalla(*q) for q in losa["contorno"]])
            sel = ("losas", losa["id"]) in elegido
            relleno = QColor(estilo.ACENTO if sel else estilo.ESTRUCTURA)
            relleno.setAlphaF(0.12 if sel else 0.05)
            if solida and not sel:
                # Vista sólida: la losa en un tono claro de su material.
                relleno = mezcla(estilo.color_material(_tipo_material(mf, losa)), 0.35)
            p.setPen(QPen(QColor(estilo.ACENTO), 2) if sel else Qt.PenStyle.NoPen)
            p.setBrush(relleno)
            p.drawPolygon(poli)
            destino = destino_efectivo(mf, losa) if reparto is not None else None
            if destino is not None:
                # Etapa Cargas: cada losa rayada con el color de su destino (C8, U11),
                # como las zonas de un plano de cargas.
                c = QColor(color_destino(mf, destino))
                fondo = QColor(c)
                fondo.setAlphaF(0.10)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(fondo)
                p.drawPolygon(poli)
                rayado = QColor(c)
                rayado.setAlphaF(0.45)
                p.setBrush(QBrush(rayado, Qt.BrushStyle.BDiagPattern))
                p.drawPolygon(poli)
            centro = poli.boundingRect().center()
            f = QFont(self.font().family(), 8)
            f.setWeight(QFont.Weight.DemiBold)
            p.setFont(f)
            if solida:
                self._rotulo_losa(p, mf, losa, poli, sel)
                continue
            nombre = nombre_elemento("losas", losa)
            if destino is not None:
                nombre += f" · {mf.elemento('destinos', destino)['nombre']}"
            if reparto is not None:
                caja = QRectF(0, 0, p.fontMetrics().horizontalAdvance(nombre) + 12, 16)
                caja.moveCenter(QPointF(centro.x(), centro.y() - 10))
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(estilo.PANEL))
                p.drawRoundedRect(caja, 3, 3)
            p.setPen(QColor(estilo.ACENTO if sel else estilo.TEXTO_2))
            p.drawText(
                QRectF(centro.x() - 130, centro.y() - 18, 260, 16),
                Qt.AlignmentFlag.AlignCenter,
                nombre,
            )
            p.setFont(QFont(self.font().family(), 8))
            p.setPen(QColor(estilo.TEXTO_3))
            area = mf.area_losa(losa["id"])
            texto = f"Maciza · e = {_medida(losa['espesor'])} cm · {area:.1f} {mf.longitud}²"
            if reparto is not None:
                q = reparto.cargas_losa[losa["id"]]
                texto = (
                    " · ".join(
                        f"{ABREV[c]} {_kn(q[c], 2)}" for c in CASOS if c in CASOS_SIEMPRE or q[c]
                    )
                    + " kN/m²"
                )
                if losa["id"] not in reparto.repartidas:
                    poli_borde = QPen(QColor(estilo.NEGATIVO), 1.5, Qt.PenStyle.DashLine)
                    p.setPen(poli_borde)
                    p.setBrush(Qt.BrushStyle.NoBrush)
                    p.drawPolygon(poli)
                    p.setPen(QColor(estilo.NEGATIVO))
                    p.drawText(
                        QRectF(centro.x() - 110, centro.y() + 16, 220, 16),
                        Qt.AlignmentFlag.AlignCenter,
                        "Sin repartir",
                    )
                    p.setPen(QColor(estilo.TEXTO_3))
            if reparto is not None:
                caja = QRectF(0, 0, p.fontMetrics().horizontalAdvance(texto) + 12, 16)
                caja.moveCenter(QPointF(centro.x(), centro.y() + 8))
                p.save()
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(estilo.PANEL))
                p.drawRoundedRect(caja, 3, 3)
                p.restore()
            p.drawText(
                QRectF(centro.x() - 130, centro.y(), 260, 16), Qt.AlignmentFlag.AlignCenter, texto
            )

    def _rotulo_losa(
        self, p: QPainter, mf: ModeloFisico, losa: dict, poli: QPolygonF, sel: bool
    ) -> None:
        """Rótulo de la losa en la vista sólida: el nombre, acortado al ancho del paño,
        y debajo el espesor y el área, solo si entran; nada que se pise con lo vecino."""
        caja = poli.boundingRect()
        if caja.height() < 18:
            return
        # En una losa no convexa (con un recorte por un hueco) el centro del recuadro
        # puede caer afuera: se busca la fila de puntos de adentro más ancha.
        centro, ancho = _lugar_rotulo(poli)
        ancho -= 12
        if ancho < 30:
            return
        nombre = p.fontMetrics().elidedText(
            nombre_elemento("losas", losa), Qt.TextElideMode.ElideRight, int(ancho)
        )
        dato = f"e = {_medida(losa['espesor'])} cm · {_kn(mf.area_losa(losa['id']))} {mf.longitud}²"
        p.setFont(QFont(self.font().family(), 8))
        dos = caja.height() >= 40 and p.fontMetrics().horizontalAdvance(dato) <= ancho
        f = QFont(self.font().family(), 8)
        f.setWeight(QFont.Weight.DemiBold)
        p.setFont(f)
        p.setPen(QColor(estilo.ACENTO if sel else estilo.TEXTO_2))
        alto = centro.y() - (16 if dos else 8)
        izquierda = centro.x() - ancho / 2
        p.drawText(QRectF(izquierda, alto, ancho, 16), Qt.AlignmentFlag.AlignCenter, nombre)
        if dos:
            p.setFont(QFont(self.font().family(), 8))
            p.setPen(QColor(estilo.TEXTO_3))
            p.drawText(QRectF(izquierda, centro.y(), ancho, 16), Qt.AlignmentFlag.AlignCenter, dato)

    def _huecos(
        self,
        p: QPainter,
        t: _Transformacion,
        mf: ModeloFisico,
        huecos: list[dict],
        elegido: _Elegidos,
    ) -> None:
        """Huecos del piso (#148) con la convención de los planos de estructura: contorno
        continuo y cruz en diagonal, sin relleno, con su nombre y su área (P10)."""
        for h in huecos:
            poli = QPolygonF([t.a_pantalla(*q) for q in h["contorno"]])
            sel = ("huecos", h["id"]) in elegido
            color = QColor(estilo.ACENTO if sel else estilo.ESTRUCTURA)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(color, 2.0 if sel else 1.4))
            p.drawPolygon(poli)
            caja = poli.boundingRect()
            camino = QPainterPath()
            camino.addPolygon(poli)
            camino.closeSubpath()
            p.save()
            p.setClipPath(camino, Qt.ClipOperation.IntersectClip)
            p.setPen(QPen(color, 1.0))
            p.drawLine(caja.topLeft(), caja.bottomRight())
            p.drawLine(caja.topRight(), caja.bottomLeft())
            p.restore()
            f = QFont(self.font().family(), 8)
            f.setWeight(QFont.Weight.DemiBold)
            p.setFont(f)
            texto = f"{nombre_elemento('huecos', h)} · {area_hueco(h):.1f} {mf.longitud}²"
            if self.vista_solida:
                # Vista sólida: el rótulo, acortado al ancho del hueco, no se sale de él.
                ancho = int(caja.width() - 16)
                if ancho < 30:
                    continue
                texto = p.fontMetrics().elidedText(texto, Qt.TextElideMode.ElideRight, ancho)
            r = QRectF(0, 0, p.fontMetrics().horizontalAdvance(texto) + 10, 16)
            r.moveCenter(caja.center())
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(estilo.PANEL))
            p.drawRoundedRect(r, 3, 3)
            p.setPen(QColor(estilo.ACENTO if sel else estilo.TEXTO_2))
            p.drawText(r, Qt.AlignmentFlag.AlignCenter, texto)
            p.setFont(QFont(self.font().family(), 8))

    def _zonas(
        self,
        p: QPainter,
        t: _Transformacion,
        losas: list[dict],
        elegido: _Elegidos,
        reparto: RepartoCargas,
    ) -> None:
        """Zonas tributarias de las losas del piso: líneas de quiebre a trazos y, si hay
        una viga o un muro elegido, su zona resaltada."""
        del_piso = {losa["id"] for losa in losas}
        for z in reparto.zonas:
            if z.losa not in del_piso:
                continue
            poli = QPolygonF([t.a_pantalla(*q) for q in z.contorno])
            if elegido & set(z.apoyos):
                relleno = QColor(estilo.ACENTO)
                relleno.setAlphaF(0.22)
                p.setBrush(relleno)
            else:
                p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(estilo.TEXTO_3), 1, Qt.PenStyle.DashLine))
            p.drawPolygon(poli)

    def _cargas_planta(
        self,
        p: QPainter,
        t: _Transformacion,
        piso: int,
        cargas: list[dict],
        elegido: _Elegidos,
        reparto: RepartoCargas,
    ) -> None:
        """Cargas en planta (U19) con la convención de los planos de cargas (P10): la
        zona rayada con su valor, la carga lineal sobre una losa como línea doble (un
        tabique) y sobre una viga o un muro como banda de flechas del lado de afuera, y
        la puntual como círculo con cruz (fuerza que entra en la planta). La elegida va
        en el acento, con sus vértices. Si una parte no llega a ningún apoyo, el rótulo
        lo dice en ``negativo``, como la losa que no se reparte."""
        if not cargas:
            return
        mf = self.estado.modelo()
        en = mf.en_piso(piso)
        apoyos = [
            (tuple(e["p1"]), tuple(e["p2"])) for lista in ("vigas", "muros") for e in en[lista]
        ]
        pts = [q for losa in en["losas"] for q in losa["contorno"]]
        centro = (
            (sum(q[0] for q in pts) / len(pts), sum(q[1] for q in pts) / len(pts)) if pts else None
        )
        f = QFont(self.font().family(), 8)
        f.setWeight(QFont.Weight.DemiBold)
        tol = 2.0 / t.escala
        for c in cargas:
            sel = ("cargas", c["id"]) in elegido
            color = QColor(estilo.ACENTO if sel else estilo.TEXTO)
            rotulo = f"{nombre_carga(c)} · {SIMBOLO_CASO[c['caso']]} {texto_valor(c)}"
            sin = reparto.sin_repartir.get(c["id"], 0.0)
            if sin:
                rotulo += f" · sin apoyo {_kn(sin)} kN"
            forma = forma_carga(c)
            vertices: list[QPointF] = []
            if forma == "zona":
                vertices = [t.a_pantalla(*q) for q in c["contorno"]]
                camino = QPainterPath()
                camino.addPolygon(QPolygonF(vertices))
                camino.closeSubpath()
                fondo = QColor(color)
                fondo.setAlphaF(0.12 if sel else 0.06)
                p.fillPath(camino, fondo)
                p.save()
                p.setClipPath(camino)
                trama = QColor(color)
                trama.setAlphaF(0.45)
                p.setPen(QPen(trama, 0.8))
                caja = camino.boundingRect()
                paso = 10.0
                for k in range(int((caja.width() + caja.height()) / paso) + 2):
                    o = QPointF(caja.left() + k * paso - caja.height(), caja.bottom())
                    p.drawLine(o, o + QPointF(caja.height() + 1, -caja.height() - 1))
                p.restore()
                p.setPen(QPen(color, 1.6))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawPath(camino)
                medio = QPointF(
                    sum(q.x() for q in vertices) / len(vertices),
                    sum(q.y() for q in vertices) / len(vertices),
                )
                _rotulo(p, medio, rotulo, f, _borde(sel, sin))
            elif forma == "lineal":
                a, b = t.a_pantalla(*c["p1"]), t.a_pantalla(*c["p2"])
                vertices = [a, b]
                largo = math.hypot(b.x() - a.x(), b.y() - a.y())
                if largo == 0:
                    continue
                n = QPointF((b.y() - a.y()) / largo, -(b.x() - a.x()) / largo)
                if _sobre_eje(tuple(c["p1"]), tuple(c["p2"]), apoyos, tol):
                    # Sobre una viga o un muro: banda de flechas del lado de afuera.
                    if centro is not None:
                        m = t.a_pantalla(*centro)
                        medio = (a + b) / 2
                        if (m.x() - medio.x()) * n.x() + (m.y() - medio.y()) * n.y() > 0:
                            n = -n
                    lejos, cerca = 44.0, 30.0
                    p.setPen(QPen(color, 1.1))
                    p.drawLine(a + n * lejos, b + n * lejos)
                    pasos = max(2, int(largo / 22))
                    for k in range(pasos + 1):
                        o = a + (b - a) * (k / pasos)
                        _flecha(p, o + n * lejos, o + n * cerca, color, 1.0, 5)
                    _rotulo(p, (a + b) / 2 + n * (lejos + 14), rotulo, f, _borde(sel, sin))
                else:
                    # Sobre la losa: línea doble, como un tabique en los planos.
                    p.setPen(QPen(color, 1.3))
                    for d in (-3.0, 3.0):
                        p.drawLine(a + n * d, b + n * d)
                    _rotulo(p, (a + b) / 2 + n * 16, rotulo, f, _borde(sel, sin))
            else:
                q = t.a_pantalla(*c["punto"])
                vertices = [q]
                p.setPen(QPen(color, 1.4))
                p.setBrush(QColor(estilo.PANEL))
                p.drawEllipse(q, 7, 7)
                p.drawLine(q + QPointF(-5, -5), q + QPointF(5, 5))
                p.drawLine(q + QPointF(-5, 5), q + QPointF(5, -5))
                ancho = QFontMetricsF(f).horizontalAdvance(rotulo)
                _rotulo(p, q + QPointF(ancho / 2 + 16, 18), rotulo, f, _borde(sel, sin))
            if sel:
                p.setPen(QPen(QColor(estilo.ACENTO), 1.2))
                p.setBrush(QColor(estilo.PANEL))
                for q in vertices if forma != "puntual" else ():
                    p.drawRect(QRectF(q.x() - 4, q.y() - 4, 8, 8))

    def _franja(self, t: _Transformacion, el: dict, ancho_mm: float, longitud: str) -> QPolygonF:
        (x1, y1), (x2, y2) = el["p1"], el["p2"]
        largo = math.hypot(x2 - x1, y2 - y1)
        nx, ny = -(y2 - y1) / largo, (x2 - x1) / largo
        m = _metros(ancho_mm, longitud) / 2
        return QPolygonF(
            [
                t.a_pantalla(x1 + nx * m, y1 + ny * m),
                t.a_pantalla(x2 + nx * m, y2 + ny * m),
                t.a_pantalla(x2 - nx * m, y2 - ny * m),
                t.a_pantalla(x1 - nx * m, y1 - ny * m),
            ]
        )

    def _vigas(
        self,
        p: QPainter,
        t: _Transformacion,
        mf: ModeloFisico,
        vigas: list[dict],
        elegido: _Elegidos,
        reparto: RepartoCargas | None = None,
    ) -> None:
        secciones = {s["id"]: s for s in mf.lista("secciones")}
        for v in vigas:
            s = secciones[v["seccion"]]
            ancho = s.get("b", s.get("d", 200.0))
            color = self._color("vigas", v, elegido, mf)
            elegida = ("vigas", v["id"]) in elegido
            solida = self.vista_solida and self.estados is None and not elegida
            banda = ancho >= ANCHO_BANDA
            if self.estados is not None and not elegida:
                p.setPen(QPen(color, 2))
                fondo = QColor(color)
                fondo.setAlphaF(0.18)
                p.setBrush(fondo)
            elif solida:
                # Vista sólida: la viga con el color de su material; la banda (viga
                # ancha que hace de losa) más clara, entre la losa y la viga.
                material = estilo.color_material(_tipo_material(mf, v))
                p.setPen(QPen(QColor(estilo.TEXTO_3 if banda else estilo.ESTRUCTURA), 0.9))
                p.setBrush(mezcla(material, 0.6 if banda else 0.95))
            else:
                p.setPen(QPen(color, 2 if elegida else 1.2))
                p.setBrush(QColor(estilo.ACENTO_SUAVE) if elegida else QColor(estilo.PANEL))
            franja = self._franja(t, v, ancho, mf.longitud)
            p.drawPolygon(franja)
            a, b = t.a_pantalla(*v["p1"]), t.a_pantalla(*v["p2"])
            angulo = math.degrees(math.atan2(-(b.y() - a.y()), b.x() - a.x()))
            if angulo > 90 or angulo <= -90:
                angulo += 180
            medio = (a + b) / 2
            p.save()
            p.translate(medio)
            p.rotate(-angulo)
            p.setPen(QColor(estilo.ACENTO if ("vigas", v["id"]) in elegido else estilo.TEXTO_3))
            alto = t.escala * _metros(ancho, mf.longitud) / 2
            texto = f"{nombre_elemento('vigas', v)} · {s['nombre']}"
            if self.estados is not None:
                estado, rel = self.estados("vigas", v["id"], self.estado.piso)
                texto += (
                    f" · {rel:.2f}"
                    if estado == "cumple" and rel is not None
                    else " · no cumple"
                    if estado == "no cumple"
                    else " · sin diseño"
                )
                if ("vigas", v["id"]) not in elegido:
                    p.setPen(color)
            if reparto is not None:
                r = resultante(reparto, ("vigas", v["id"]), self.estado.caso)
                texto = f"{nombre_elemento('vigas', v)} · {_kn(r)} kN"
            elif self.vista_solida and self.estados is None:
                # Vista sólida: solo las medidas, y solo si entran a lo largo de la viga
                # (el nombre está en Propiedades y en la ayuda); la banda, adentro.
                texto = f"Banda {medidas_seccion(s)}" if banda else medidas_seccion(s)
                largo = math.hypot(b.x() - a.x(), b.y() - a.y())
                if p.fontMetrics().horizontalAdvance(texto) + 16 > largo:
                    p.restore()
                    continue
                if banda and alto >= 8:
                    p.setPen(QColor(estilo.ACENTO if elegida else estilo.TEXTO_2))
                    p.drawText(
                        QRectF(-largo / 2, -7, largo, 14), Qt.AlignmentFlag.AlignCenter, texto
                    )
                    p.restore()
                    continue
            p.drawText(QRectF(-90, -alto - 16, 180, 14), Qt.AlignmentFlag.AlignCenter, texto)
            p.restore()

    def _muros(
        self,
        p: QPainter,
        t: _Transformacion,
        mf: ModeloFisico,
        muros: list[dict],
        elegido: _Elegidos,
    ) -> None:
        for m in muros:
            color = self._color("muros", m, elegido, mf)
            relleno = QColor(color)
            # Vista sólida: el muro cortado lleno, como las columnas.
            solido = self.vista_solida and self.estados is None
            relleno.setAlphaF(1.0 if solido and (("muros", m["id"]) not in elegido) else 0.5)
            p.setPen(QPen(color, 1.2))
            p.setBrush(relleno)
            p.drawPolygon(self._franja(t, m, m["espesor"], mf.longitud))

    def _laterales(
        self, p: QPainter, t: _Transformacion, mf: ModeloFisico, piso: int, en: dict
    ) -> None:
        """Casos laterales (#150), con la convención de los planos de cargas: el viento
        del piso como una flecha al centro del diafragma (símbolo de centro de masa) y
        flechas cortas en la fachada que lo recibe; el empuje, con el terreno rayado del
        lado del suelo y flechas hacia el muro."""
        caso = self.estado.caso
        f = QFont(self.font().family(), 8)
        f.setWeight(QFont.Weight.DemiBold)
        if caso in ("Wx", "Wy"):
            k = 0 if caso == "Wx" else 1
            fuerza = (mf.elemento("pisos", piso).get("viento") or [0.0, 0.0])[k]
            centro = self.estado.centro_diafragma(piso)
            if not fuerza or centro is None:
                return
            pts = [q for losa in en["losas"] for q in losa["contorno"]]
            signo = 1.0 if fuerza > 0 else -1.0
            # Fachada que recibe el viento: el borde del piso del lado de donde viene.
            # Dirección de la fuerza en pantalla (la y de la planta crece hacia arriba).
            d = QPointF(signo, 0.0) if k == 0 else QPointF(0.0, -signo)
            if pts:
                bajo = [min(q[j] for q in pts) for j in (0, 1)]
                alto = [max(q[j] for q in pts) for j in (0, 1)]
                tenue = QColor(estilo.TEXTO_3)
                for fraccion in (0.125, 0.375, 0.625, 0.875):
                    borde = [0.0, 0.0]
                    borde[k] = bajo[k] if signo > 0 else alto[k]
                    borde[1 - k] = bajo[1 - k] + fraccion * (alto[1 - k] - bajo[1 - k])
                    b = t.a_pantalla(*borde)
                    _flecha(p, b - d * 44, b - d * 14, tenue, 1.1, 6)
            c = t.a_pantalla(*centro)
            r = 7.0
            _flecha(p, c - d * (r + 110), c - d * (r + 2), QColor(estilo.TEXTO), 2.0, 11)
            _centro_de_masa(p, c, r)
            lado = QPointF(0.0, -16.0) if k == 0 else QPointF(42.0, 0.0)
            _rotulo(p, c - d * (r + 60) + lado, f"{caso} = {_kn(fuerza, 1)} kN", f)
            return
        for m in en["muros"]:
            if m.get("empuje") and any(m["empuje"]):
                self._empuje_muro(p, t, mf, m, f)

    def _empuje_muro(
        self, p: QPainter, t: _Transformacion, mf: ModeloFisico, m: dict, f: QFont
    ) -> None:
        """Terreno rayado del lado del suelo y flechas del empuje hacia el muro."""
        empuje = m["empuje"]
        (x1, y1), (x2, y2) = m["p1"], m["p2"]
        largo = math.hypot(x2 - x1, y2 - y1)
        if largo == 0:
            return
        ux, uy = (x2 - x1) / largo, (y2 - y1) / largo
        # Positivo empuja a la izquierda de p1 -> p2: el suelo está a la derecha.
        signo = 1.0 if sum(empuje) >= 0 else -1.0
        sx, sy = signo * uy, -signo * ux  # hacia el suelo, en la planta
        mitad = _metros(m["espesor"], mf.longitud) / 2
        px = 1.0 / t.escala  # un píxel en unidades del modelo

        def punto(a: float, d: float) -> QPointF:
            """A la fracción ``a`` del muro y ``d`` px hacia el suelo desde su cara."""
            return t.a_pantalla(
                x1 + a * (x2 - x1) + sx * (mitad + d * px),
                y1 + a * (y2 - y1) + sy * (mitad + d * px),
            )

        banda = QPolygonF([punto(0, 4), punto(1, 4), punto(1, 26), punto(0, 26)])
        camino = QPainterPath()
        camino.addPolygon(banda)
        camino.closeSubpath()
        p.save()
        p.setClipPath(camino)
        p.setPen(QPen(QColor(estilo.TEXTO_3), 0.9))
        caja = camino.boundingRect()
        paso = 7.0
        for i in range(int((caja.width() + caja.height()) / paso) + 2):
            o = QPointF(caja.left() + i * paso - caja.height(), caja.bottom())
            p.drawLine(o, o + QPointF(caja.height() + 1, -caja.height() - 1))
        p.restore()
        p.setPen(QPen(QColor(estilo.TEXTO_3), 1.0))
        p.drawLine(punto(0, 26), punto(1, 26))
        for i in range(1, 6):
            _flecha(p, punto(i / 6, 48), punto(i / 6, 1), QColor(estilo.TEXTO), 1.3, 7)
        cabeza, base = (abs(x) for x in empuje)
        _rotulo(p, punto(0.5, 66), f"H {_kn(cabeza, 1)} → {_kn(base, 1)} kN/m²", f)

    def _columnas(
        self,
        p: QPainter,
        t: _Transformacion,
        mf: ModeloFisico,
        columnas: list[dict],
        elegido: _Elegidos,
        piso: int,
    ) -> None:
        secciones = {s["id"]: s for s in mf.lista("secciones")}
        for c in columnas:
            # La sección del tramo que llega a esta planta (Idea 6).
            s = secciones[mf.seccion_columna(c["id"], piso)]
            # Sobre su eje, que no es el punto fijo si va por la cara o la esquina (#144).
            centro = t.a_pantalla(*mf.centro_columna(c["id"], piso))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(self._color("columnas", c, elegido, mf))
            if s["forma"] == "circular":
                r = t.escala * _metros(s["d"], mf.longitud) / 2
                p.drawEllipse(centro, r, r)
                continue
            bx = t.escala * _metros(s["b"], mf.longitud)
            hy = t.escala * _metros(s["h"], mf.longitud)
            p.save()
            p.translate(centro)
            p.rotate(-c.get("angulo", 0.0))
            p.drawRect(QRectF(-bx / 2, -hy / 2, bx, hy))
            p.restore()

    def _rotulas(
        self, p: QPainter, t: _Transformacion, mf: ModeloFisico, piso: int, en: dict
    ) -> None:
        """Articulaciones (U5) con el símbolo de los planos: círculo hueco. En las
        vigas, junto a la cara de la columna donde apoya la punta articulada; en las
        columnas, al lado de la sección (cabeza arriba a la derecha en el piso donde
        termina, base abajo a la izquierda en el primero donde aparece)."""
        p.setPen(QPen(QColor(estilo.TEXTO), 1.5))
        p.setBrush(QColor(estilo.PANEL))
        for v in en["vigas"]:
            for k in (1, 2):
                if v.get(f"articulada_p{k}"):
                    q = t.a_pantalla(*punto_rotula(mf, piso, v, k, RADIO_ROTULA / t.escala))
                    p.drawEllipse(q, RADIO_ROTULA, RADIO_ROTULA)
        pisos = [q["id"] for q in mf.pisos_ordenados()]
        for c in en["columnas"]:
            centro = t.a_pantalla(*mf.centro_columna(c["id"], piso))
            primero = (
                pisos.index(c["desde"]) + 1 < len(pisos)
                and pisos[pisos.index(c["desde"]) + 1] == piso
            )
            if c.get("articulada_cabeza") and c["hasta"] == piso:
                p.drawEllipse(centro + QPointF(16, -16), RADIO_ROTULA, RADIO_ROTULA)
            if c.get("articulada_base") and primero:
                p.drawEllipse(centro + QPointF(-16, 16), RADIO_ROTULA, RADIO_ROTULA)

    def _vinculos(
        self, p: QPainter, t: _Transformacion, mf: ModeloFisico, piso: int, en: dict
    ) -> None:
        """Vínculo con la fundación que no es empotramiento (U5), con su símbolo (variante
        A del catálogo), en la primera planta sobre la base."""
        pisos = mf.pisos_ordenados()
        if len(pisos) < 2 or pisos[1]["id"] != piso:
            return
        dpr = self.devicePixelRatioF()
        for lista in ("columnas", "muros"):
            for el in en[lista]:
                tipo = el.get("apoyo", "empotrado")
                if tipo == "empotrado" or not en_base(mf, el):
                    continue
                if lista == "columnas":
                    q = t.a_pantalla(*mf.centro_columna(el["id"], piso)) + QPointF(-38, 8)
                else:
                    medio = [(a + b) / 2 for a, b in zip(el["p1"], el["p2"], strict=True)]
                    q = t.a_pantalla(*medio) + QPointF(-34, -10)
                icono = dict((v, i) for v, _, i in VINCULOS)[tipo]
                p.drawPixmap(q, iconos.pixmap(icono, estilo.TEXTO, 20, dpr))

    def tiradores(self) -> list[tuple[str, QPointF]]:
        """Los nueve tiradores del punto fijo (#144) de la columna elegida, en píxeles:
        centro, centros de las caras y esquinas de la sección del tramo de esta planta.
        Solo con una columna elegida, sin herramienta y donde se edita la geometría."""
        t, piso, el = self.transformacion(), self.estado.piso, self.estado.eleccion
        if (
            t is None
            or piso is None
            or el is None
            or el[0] != "columnas"
            or len(self.estado.elegidos) > 1
            or self.solo_lectura
            or "columna" not in self.emergentes
            or self.dibujo.activo
        ):
            return []
        mf = self.estado.modelo()
        c = mf.elemento("columnas", el[1])
        try:
            sid = mf.seccion_columna(el[1], piso)
        except KeyError:
            return []
        b, h = formato_fisico.dimensiones(mf.elemento("secciones", sid))
        mm = _metros(1.0, mf.longitud)
        cx, cy = mf.centro_columna(el[1], piso)
        a = math.radians(c.get("angulo") or 0.0)
        co, si = math.cos(a), math.sin(a)
        salida = []
        for clave, (u, v) in formato_fisico.FIJOS.items():
            lx, ly = 0.5 * u * b * mm, 0.5 * v * h * mm
            salida.append((clave, t.a_pantalla(cx + co * lx - si * ly, cy + si * lx + co * ly)))
        return salida

    def tirador_en(self, punto: QPointF) -> str | None:
        """El punto fijo del tirador bajo ``punto`` (píxeles), o ``None``."""
        for clave, q in self.tiradores():
            if abs(q.x() - punto.x()) <= TIRADOR_PX and abs(q.y() - punto.y()) <= TIRADOR_PX:
                return clave
        return None

    def _tiradores(self, p: QPainter, t: _Transformacion, mf: ModeloFisico, piso: int) -> None:
        tiradores = self.tiradores()
        if not tiradores:
            return
        el = self.estado.eleccion
        assert el is not None
        fijo = mf.elemento("columnas", el[1]).get("fijo", "centro")
        acento, fondo = QColor(estilo.ACENTO), QColor(estilo.PANEL)
        for clave, q in tiradores:
            lleno = clave == fijo
            r = 5.5 if lleno else 4.5
            p.setPen(QPen(fondo if lleno else acento, 1.5))
            p.setBrush(acento if lleno else fondo)
            p.drawRect(QRectF(q.x() - r, q.y() - r, 2 * r, 2 * r))

    def _leyenda_estados(self, p: QPainter) -> None:
        """Leyenda de colores de la etapa Dimensionamiento, arriba a la izquierda."""
        items = (
            ("Cumple", estilo.OK),
            ("No cumple", estilo.NEGATIVO),
            ("Sin diseño", estilo.TEXTO_3),
        )
        fm = p.fontMetrics()
        ancho = sum(fm.horizontalAdvance(x) + 26 for x, _ in items) + 14
        r = QRectF(14, 14, ancho, 24)
        p.setPen(QPen(QColor(estilo.BORDE), 1))
        p.setBrush(QColor(estilo.PANEL))
        p.drawRoundedRect(r, 4, 4)
        x = r.left() + 10
        for texto, c in items:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(c))
            p.drawRect(QRectF(x, r.center().y() - 4, 9, 9))
            p.setPen(QColor(estilo.TEXTO_2))
            p.drawText(
                QRectF(x + 14, r.top(), 200, r.height()), Qt.AlignmentFlag.AlignVCenter, texto
            )
            x += fm.horizontalAdvance(texto) + 26

    def _leyenda(
        self, p: QPainter, mf: ModeloFisico, piso: int, en: dict, rotulo: str = ""
    ) -> None:
        pisos = {q["id"]: q for q in mf.lista("pisos")}
        n = sum(len(v) for v in en.values())
        q = pisos[piso]
        texto = f"{q['nombre']} · nivel {_nivel(q['nivel'])} {mf.longitud} · {n} elementos"
        if rotulo:
            texto = f"{q['nombre']} · {rotulo}"
        r = QRectF(14, self.height() - 36, p.fontMetrics().horizontalAdvance(texto) + 24, 24)
        p.setPen(QPen(QColor(estilo.BORDE), 1))
        p.setBrush(QColor(estilo.PANEL))
        p.drawRoundedRect(r, 4, 4)
        p.setPen(QColor(estilo.TEXTO_2))
        p.drawText(r, Qt.AlignmentFlag.AlignCenter, texto)

    # -- elección -------------------------------------------------------------------
    def elemento_en(self, punto: QPointF) -> tuple[str, int] | None:
        """El elemento de la planta bajo ``punto`` (en píxeles), o ``None``."""
        t = self.transformacion()
        piso = self.estado.piso
        if t is None or piso is None:
            return None
        mf = self.estado.modelo()
        en = mf.en_piso(piso)
        q = t.a_modelo(punto)
        tol = 6 / t.escala
        if self.estado.cargas_visibles:
            # Las cargas en planta (U19) van encima de lo demás: se eligen primero.
            carga = carga_en(en["cargas"], q, tol)
            if carga is not None:
                return ("cargas", carga)
        secciones = {s["id"]: s for s in mf.lista("secciones")}
        for c in en["columnas"]:
            s = secciones[mf.seccion_columna(c["id"], piso)]
            medio = _metros(max(s.get("b", 0), s.get("h", 0), s.get("d", 0)), mf.longitud) / 2
            cx, cy = mf.centro_columna(c["id"], piso)
            if abs(q[0] - cx) <= medio + tol and abs(q[1] - cy) <= medio + tol:
                return ("columnas", c["id"])
        for lista, ancho in (("muros", "espesor"), ("vigas", None)):
            for el in en[lista]:
                mm = el[ancho] if ancho else secciones[el["seccion"]].get("b", 200.0)
                if _dist_segmento(q, el["p1"], el["p2"]) <= _metros(mm, mf.longitud) / 2 + tol:
                    return (lista, el["id"])
        # Un hueco va antes que la losa que lo rodea: adentro del hueco no hay losa.
        for lista in ("huecos", "losas"):
            for el in en[lista]:
                if _dentro(q, el["contorno"]):
                    return (lista, el["id"])
        return None

    def mousePressEvent(self, evento: QMouseEvent) -> None:
        if self.navegacion_presionar(evento):
            return
        if evento.button() == Qt.MouseButton.RightButton and self.dibujo.activo:
            # Clic derecho: termina el trazo (como Esc).
            self.dibujo.cancelar()
            return
        if evento.button() != Qt.MouseButton.LeftButton:
            return
        self.setFocus()
        if self.dibujo.activo:
            self.dibujo.presionar(evento.position())
            return
        modo = modo_eleccion(evento.modifiers())
        tirador = self.tirador_en(evento.position()) if modo == "reemplazar" else None
        if tirador is not None and self.estado.eleccion is not None:
            # Tirador de la columna elegida (#144): ese punto pasa a ser el punto fijo.
            self.estado.poner_fijo(self.estado.eleccion[1], tirador)
            return
        self._rect_eleccion = (evento.position(), evento.position(), modo)
        elegido = self.elemento_en(evento.position())
        if modo == "reemplazar":
            self.estado.elegir(*(elegido or (None, None)))
        elif elegido is not None:
            # Shift suma; Ctrl quita (o suma, si no estaba).
            quitar = modo == "quitar" and self.estado.es_elegido(*elegido)
            self.estado.elegir_varios([elegido], "quitar" if quitar else "sumar")

    def mouseDoubleClickEvent(self, evento: QMouseEvent) -> None:
        # Doble clic sobre una columna, en Modelo y sin herramienta: ventana Columna.
        if (
            evento.button() == Qt.MouseButton.LeftButton
            and "columna" in self.emergentes
            and not self.dibujo.activo
        ):
            elegido = self.elemento_en(evento.position())
            if elegido is not None and elegido[0] == "columnas":
                self._rect_eleccion = None
                abrir_columna(self.estado, elegido[1], self)
                evento.accept()
                return
        super().mouseDoubleClickEvent(evento)

    def mouseMoveEvent(self, evento: QMouseEvent) -> None:
        if self._rect_eleccion is not None and evento.buttons() & Qt.MouseButton.LeftButton:
            inicio, _fin, modo = self._rect_eleccion
            self._rect_eleccion = (inicio, evento.position(), modo)
        elif not self.navegacion_mover(evento):
            self.dibujo.mover(evento.position())
        self.update()

    def mouseReleaseEvent(self, evento: QMouseEvent) -> None:
        if self._rect_eleccion is not None and evento.button() == Qt.MouseButton.LeftButton:
            inicio, _fin, modo = self._rect_eleccion
            self._rect_eleccion = None
            self.elegir_en_rectangulo(inicio, evento.position(), modo)
            self.update()
            return
        if not self.navegacion_soltar(evento) and evento.button() == Qt.MouseButton.LeftButton:
            self.dibujo.soltar(evento.position())

    def rectangulo_arrastrado(self) -> tuple[QRectF, bool] | None:
        """El rectángulo que se está arrastrando para elegir (en píxeles) y si es de
        cruce (de derecha a izquierda), o ``None``."""
        if self._rect_eleccion is None:
            return None
        inicio, fin, _modo = self._rect_eleccion
        if (fin - inicio).manhattanLength() < ARRASTRE_MINIMO:
            return None
        return QRectF(inicio, fin).normalized(), fin.x() < inicio.x()

    def elegir_en_rectangulo(self, inicio: QPointF, fin: QPointF, modo: str) -> bool:
        """Elige con el rectángulo de ``inicio`` a ``fin`` (píxeles): ventana si se
        arrastró hacia la derecha, cruce si hacia la izquierda (M1). ``False`` si fue un
        clic (no llegó a :data:`ARRASTRE_MINIMO`)."""
        t = self.transformacion()
        piso = self.estado.piso
        if t is None or piso is None or (fin - inicio).manhattanLength() < ARRASTRE_MINIMO:
            return False
        from ..seleccion import en_rectangulo

        cruce = fin.x() < inicio.x()
        dentro = en_rectangulo(
            self.estado.modelo(),
            piso,
            t.a_modelo(inicio),
            t.a_modelo(fin),
            cruce,
            cargas=self.estado.cargas_visibles,
        )
        self.estado.elegir_varios(dentro, modo)
        return True

    def keyPressEvent(self, evento: QKeyEvent) -> None:
        if self.dibujo.tecla(evento):
            evento.accept()
            return
        if (
            evento.key() == Qt.Key.Key_Delete
            and self.estado.eleccion is not None
            and not self.solo_lectura
        ):
            self.borrar_eleccion()
            evento.accept()
            return
        super().keyPressEvent(evento)

    def leaveEvent(self, evento: QEvent) -> None:
        self.dibujo.salir()
        super().leaveEvent(evento)

    def borrar_eleccion(self) -> bool:
        """Borra los elementos elegidos (Supr), en un solo Ctrl+Z. En la etapa Cargas,
        solo las cargas en planta: la geometría se borra en Modelo."""
        validas = ("cargas",) if self.estado.cargas_visibles else (*ELEMENTOS, "ejes")
        borrar = [(lista, id) for lista, id in self.estado.elegidos if lista in validas]
        if not borrar:
            return False
        n = len(borrar)
        if n == 1:
            lista, id = borrar[0]
            return self.estado.aplicar(lambda mf: mf.quitar(lista, id), "Borrar elemento")
        return self.estado.aplicar(lambda mf: mf.quitar_varios(borrar), f"Borrar {n} elementos")


# --- Tablas ------------------------------------------------------------------------------


@dataclass(frozen=True)
class Col:
    """Una columna de las tablas y un dato de Propiedades. En el título, la unidad va
    entre corchetes y ``{u}`` es la unidad de longitud del modelo."""

    titulo: str
    clave: str
    # num, texto, opcion, piso, seccion, material, x, y, punto, contorno, mm, id y, sin
    # editarse, las calculadas: largo, medidas y piso_viga.
    tipo: str = "num"
    indice: int = 0  # para x e y: 0 = x, 1 = y
    opcional: bool = False

    @property
    def nombre(self) -> str:
        """El título sin la unidad: «Espesor»."""
        return self.titulo.split(" [")[0]

    def unidad(self, longitud: str) -> str:
        """La unidad del título, sin corchetes; vacía si no tiene."""
        _, _, u = self.titulo.partition(" [")
        return u.rstrip("]").format(u=longitud)

    def encabezado(self, longitud: str) -> str:
        return self.titulo.format(u=longitud)


COLUMNAS: dict[str, tuple[Col, ...]] = {
    "pisos": (
        Col("Id", "id", "id"),
        Col("Nombre", "nombre", "texto"),
        Col("Nivel [{u}]", "nivel"),
        # Cargas (etapa Cargas): el destino (uso, C8) y el símbolo de cada caso en la
        # norma de cargas.
        Col("Destino", "destino", "destino", opcional=True),
        Col("D [kN/m²]", "permanente", opcional=True),
        Col("L [kN/m²]", "sobrecarga", opcional=True),
        Col("Lr [kN/m²]", "techo", opcional=True),
        Col("S [kN/m²]", "nieve", opcional=True),
        Col("Wx [kN]", "viento", "par", 0, opcional=True),
        Col("Wy [kN]", "viento", "par", 1, opcional=True),
    ),
    "ejes": (
        Col("Id", "id", "id"),
        Col("Nombre", "nombre", "texto"),
        Col("x₁ [{u}]", "p1", "x"),
        Col("y₁ [{u}]", "p1", "y", 1),
        Col("x₂ [{u}]", "p2", "x"),
        Col("y₂ [{u}]", "p2", "y", 1),
    ),
    "materiales": (
        Col("Id", "id", "id"),
        Col("Nombre", "nombre", "texto"),
        Col("Tipo", "tipo", "opcion"),
        Col("f'c [MPa]", "fc", opcional=True),
        Col("fy [MPa]", "fy", opcional=True),
        Col("fu [MPa]", "fu", opcional=True),
        Col("E [MPa]", "E", opcional=True),
        Col("Peso [kN/m³]", "peso", opcional=True),
    ),
    "secciones": (
        Col("Id", "id", "id"),
        Col("Nombre", "nombre", "texto"),
        Col("Forma", "forma", "opcion"),
        Col("b [mm]", "b", opcional=True),
        Col("h [mm]", "h", opcional=True),
        Col("d [mm]", "d", opcional=True),
    ),
    "columnas": (
        Col("Id", "id", "id"),
        Col("Nombre", "nombre", "texto", opcional=True),
        Col("Ubicación [{u}]", "punto", "punto"),
        Col("Desde", "desde", "piso"),
        Col("Hasta", "hasta", "piso"),
        Col("Sección", "seccion", "seccion"),
        Col("b × h [cm]", "medidas", "medidas"),
        Col("Material", "material", "material"),
        Col("Giro [°]", "angulo", opcional=True),
        # Vínculo con la fundación y extremos (U5).
        Col("Vínculo", "apoyo", "vinculo", opcional=True),
        Col("Art. base", "articulada_base", "articulacion", opcional=True),
        Col("Art. cabeza", "articulada_cabeza", "articulacion", opcional=True),
    ),
    "vigas": (
        Col("Id", "id", "id"),
        Col("Nombre", "nombre", "texto", opcional=True),
        Col("Inicio [{u}]", "p1", "punto"),
        Col("Fin [{u}]", "p2", "punto"),
        Col("Largo [{u}]", "largo", "largo"),
        Col("Sección", "seccion", "seccion"),
        Col("b × h [cm]", "medidas", "medidas"),
        Col("Material", "material", "material"),
        # Extremos (U5): continuo o articulado en cada punta.
        Col("Art. 1", "articulada_p1", "articulacion", opcional=True),
        Col("Art. 2", "articulada_p2", "articulacion", opcional=True),
        Col("Piso", "piso", "piso_viga"),
    ),
    "losas": (
        Col("Id", "id", "id"),
        Col("Nombre", "nombre", "texto", opcional=True),
        Col("Contorno (x, y; …)", "contorno", "contorno"),
        Col("Espesor [mm]", "espesor"),
        Col("Material", "material", "material"),
        Col("Destino", "destino", "destino", opcional=True),
        Col("D [kN/m²]", "permanente", opcional=True),
        Col("L [kN/m²]", "sobrecarga", opcional=True),
        Col("Lr [kN/m²]", "techo", opcional=True),
        Col("S [kN/m²]", "nieve", opcional=True),
    ),
    "muros": (
        Col("Id", "id", "id"),
        Col("Nombre", "nombre", "texto", opcional=True),
        Col("Inicio [{u}]", "p1", "punto"),
        Col("Fin [{u}]", "p2", "punto"),
        Col("Largo [{u}]", "largo", "largo"),
        Col("Desde", "desde", "piso"),
        Col("Hasta", "hasta", "piso"),
        Col("Espesor [mm]", "espesor"),
        Col("Material", "material", "material"),
        Col("Vínculo", "apoyo", "vinculo", opcional=True),
        # Empuje de suelo H (etapa Cargas): presión sin signo y el lado del suelo.
        Col("H cabeza [kN/m²]", "empuje", "empuje", 0, opcional=True),
        Col("H base [kN/m²]", "empuje", "empuje", 1, opcional=True),
        Col("Lado del suelo", "empuje", "lado", opcional=True),
    ),
    "huecos": (
        Col("Id", "id", "id"),
        Col("Nombre", "nombre", "texto", opcional=True),
        Col("Contorno (x, y; …)", "contorno", "contorno"),
    ),
    # Cargas en planta (U19): la forma y lo calculado (dónde cae, largo o área y
    # resultante) no se editan; los puntos se escriben como un contorno.
    "cargas": (
        Col("Id", "id", "id"),
        Col("Nombre", "nombre", "texto", opcional=True),
        Col("Tipo", "forma", "forma"),
        Col("Caso", "caso", "caso"),
        Col("Valor", "valor"),
        Col("Valor fin", "valor_fin", "valor_fin", opcional=True),
        Col("Puntos (x, y; …)", "puntos", "puntos"),
        Col("Sobre", "sobre", "calculado"),
        Col("Largo / área", "medida", "calculado"),
        Col("Resultante [kN]", "resultante", "calculado"),
    ),
    # Destinos (uso de los locales, C8): el valor lo da quien proyecta; la norma
    # solo se cita (dónde da la sobrecarga mínima de ese uso).
    "destinos": (
        Col("Id", "id", "id"),
        Col("Nombre", "nombre", "texto"),
        Col("Caso", "caso", "caso_destino"),
        Col("Valor [kN/m²]", "valor", opcional=True),
        Col("Reducible", "reducible", "sino", opcional=True),
        Col("Losas", "losas", "calculado"),
        Col("Norma", "norma", "calculado"),
    ),
}

#: Lo que se muestra cuando los elementos elegidos tienen distintos valores (M3).
VARIOS = "(varios)"
#: Tipos de columna que se calculan de los demás datos: se leen, no se editan.
CALCULADAS = ("largo", "medidas", "piso_viga")
#: Tipos de columna que son números: van alineados a la derecha.
TIPOS_NUMERO = ("num", "x", "y", "punto", "par", "empuje", "valor_fin", "largo", "medidas")
#: Tipos de columna que no se editan: el id y lo que se calcula.
SOLO_LECTURA = ("id", "forma", "calculado", *CALCULADAS)
#: Tipos de columna que no se editan juntos: son de cada elemento (su lugar y su id).
COMPARTIDAS_NO = (
    *("x", "y", "punto", "contorno", "par", "empuje", "lado", "puntos"),
    *SOLO_LECTURA,
)

OPCIONES = {"tipo": formato_fisico.TIPOS_MATERIAL, "forma": formato_fisico.FORMAS_SECCION}
#: Vínculo con la fundación (U5): valor de ``apoyo`` en el ``.nrv``, nombre e ícono del
#: catálogo (variante A, aprobada el 22/12/2026). Sin la clave vale ``empotrado``.
VINCULOS = (
    ("empotrado", "Empotrado", "vinculo_empotrado"),
    ("articulado", "Articulado", "vinculo_articulado"),
    ("elastico", "Elástico", "vinculo_elastico"),
)
NOMBRE_VINCULO = {v: n for v, n, _ in VINCULOS}
#: Íconos del catálogo de vínculos y extremos que usa Propiedades (U5).
ICONOS_VINCULOS = (
    *(i for _, _, i in VINCULOS),
    "extremo_continuo",
    "extremo_articulado",
    "base_continua",
    "base_articulada",
    "cabeza_continua",
    "cabeza_articulada",
)
#: Estado de un extremo de viga o columna (U5): continuo o articulado.
EXTREMO_CONTINUO, EXTREMO_ARTICULADO = "Continuo", "Articulado"
#: Resortes del vínculo elástico, en el orden de ``fisico.json``, con su unidad.
RESORTES = (
    ("kx", "kN/m"),
    ("ky", "kN/m"),
    ("kz", "kN/m"),
    ("krx", "kN·m/rad"),
    ("kry", "kN·m/rad"),
    ("krz", "kN·m/rad"),
)


def en_base(mf: ModeloFisico, el: dict) -> bool:
    """Si la columna o el muro arranca en el piso más bajo (tiene vínculo con la
    fundación)."""
    pisos = mf.pisos_ordenados()
    return bool(pisos) and el.get("desde") == pisos[0]["id"]


def cambios_de(col: Col, nuevo: Any) -> dict:
    """Las claves que cambian al poner ``nuevo`` en la columna ``col``. El vínculo que
    no es elástico se queda sin resortes (van solo con ``elastico``)."""
    if col.tipo == "puntos":
        return dict(nuevo)  # los puntos de una carga en planta: varias claves (U19)
    cambios = {col.clave: nuevo}
    if col.tipo == "vinculo" and nuevo != "elastico":
        cambios["resortes"] = None
    return cambios


_REF = {"piso": "pisos", "seccion": "secciones", "material": "materiales"}


def cambia(col: Col, el: dict, nuevo: object) -> bool:
    """Si poner ``nuevo`` en la columna ``col`` cambia el elemento ``el``."""
    return any(el.get(k) != v for k, v in cambios_de(col, nuevo).items())


def texto_exacto(v: float) -> str:
    """Número con coma decimal que al leerse con :func:`_numero` vuelve a dar
    exactamente ``v`` (sin redondear: un campo que no se tocó no cambia el modelo)."""
    t = repr(float(v))
    if t.endswith(".0"):
        t = t[:-2]
    return t.replace(".", ",")


def _coordenada(v: float) -> str:
    """Con dos decimales («6,00») o, si así perdería algo, exacta."""
    return rotulos.coma(v, 2).replace("−", "-") if round(v, 2) == v else texto_exacto(v)


def texto_punto(p: list[float]) -> str:
    """«6,00 ; 0,00»: vuelve a dar exactamente ``p`` con :func:`leer_punto`."""
    return f"{_coordenada(p[0])} ; {_coordenada(p[1])}"


def leer_punto(texto: str) -> list[float]:
    partes = texto.split(";")
    if len(partes) != 2:
        raise ValueError("Escribí el punto como x ; y (6,00 ; 0,00) o como un cruce de ejes (A-1)")
    return [_numero(partes[0]), _numero(partes[1])]


def medidas_seccion(s: dict) -> str:
    """Medidas de una sección en cm: «25 × 50» o «ø 40»."""
    if s["forma"] == "rectangular":
        return f"{_medida(s['b'])} × {_medida(s['h'])}".replace(".", ",")
    return f"ø {_medida(s['d'])}".replace(".", ",")


class Segmentado(QWidget):
    """Botones segmentados con ícono y nombre. Si no entran a lo ancho del panel quedan
    solo con su ícono (el nombre sigue en la ayuda y en el nombre accesible)."""

    def __init__(self, botones: list[QPushButton]) -> None:
        super().__init__()
        self.setObjectName("grupo")
        g = QHBoxLayout(self)
        g.setContentsMargins(2, 2, 2, 2)
        g.setSpacing(2)
        self.botones = botones
        self.textos = [b.text() for b in botones]
        for b in botones:
            b.ensurePolished()
            g.addWidget(b)
        extra = 4 + 2 * len(botones)
        self.ancho_completo = sum(b.sizeHint().width() for b in botones) + extra
        for b in botones:
            b.setText("")
        # El mínimo es el de los íconos solos, para que el panel pueda ser angosto.
        self.setMinimumWidth(sum(b.sizeHint().width() for b in botones) + extra)
        for b, texto in zip(botones, self.textos, strict=True):
            b.setText(texto)

    def resizeEvent(self, evento: QResizeEvent) -> None:
        compacto = self.width() < self.ancho_completo
        for b, texto in zip(self.botones, self.textos, strict=True):
            b.setText("" if compacto else texto)
        super().resizeEvent(evento)


def _numero(texto: object) -> float:
    return float(str(texto).strip().replace(",", ".").replace("−", "-").replace("±", ""))


#: Campos de carga de la etapa Cargas (#150): ``(símbolo, nombre, tipo de carga de la
#: norma, unidad)`` por clave, o por ``(clave, índice)`` en los pares.
CAMPOS_CARGA: dict[str | tuple[str, int], tuple[str, str, str, str]] = {
    "permanente": ("D", "Permanente", "D", "kN/m²"),
    "sobrecarga": ("L", "Sobrecarga", "L", "kN/m²"),
    "techo": ("Lr", "Techo", "Lr", "kN/m²"),
    "nieve": ("S", "Nieve", "S", "kN/m²"),
    ("viento", 0): ("Wx", "Fuerza en X", "W", "kN"),
    ("viento", 1): ("Wy", "Fuerza en Y", "W", "kN"),
    ("empuje", 0): ("H", "En la cabeza", "H", "kN/m²"),
    ("empuje", 1): ("H", "En la base", "H", "kN/m²"),
}
#: Nombre largo de cada tipo de carga, para la ayuda emergente.
NOMBRE_TIPO = {
    "D": "Carga permanente",
    "L": "Sobrecarga de uso",
    "Lr": "Sobrecarga de techo",
    "S": "Nieve",
    "W": "Viento",
    "H": "Empuje de suelo",
}


def campo_carga(col: Col) -> tuple[str, str, str, str]:
    """Símbolo, nombre, tipo de carga y unidad de una columna de carga."""
    if col.tipo in ("par", "empuje"):
        return CAMPOS_CARGA[(col.clave, col.indice)]
    return CAMPOS_CARGA[col.clave]


#: Lado del suelo de un muro con empuje, mirando de ``p1`` a ``p2``. Con ``empuje``
#: positivo la presión empuja hacia la izquierda: el suelo está a la derecha
#: (:data:`nervi.formato.fisico.N_EMPUJE`).
LADOS_SUELO = ("Derecha", "Izquierda")
#: Empuje con una presión de cada signo: no tiene un solo lado.
LADO_MIXTO = "Mixto"


def lado_suelo(empuje: list[float]) -> str:
    """Lado del suelo según el signo del empuje ``[p_cabeza, p_base]``."""
    if any(p > 0 for p in empuje) and any(p < 0 for p in empuje):
        return LADO_MIXTO
    return LADOS_SUELO[0] if sum(empuje) >= 0 else LADOS_SUELO[1]


def empuje_con_presion(
    empuje: list[float] | None, indice: int, presion: float | None
) -> list[float] | None:
    """``empuje`` con la presión ``indice`` (0 cabeza, 1 base) cambiada a ``presion``
    (sin signo; ``None`` es cero), del lado del suelo que ya tenía (o a la derecha si
    no tenía). ``None`` si queda sin empuje."""
    if presion is not None and presion < 0:
        raise ValueError("Empuje: escribí la presión sin signo; el lado se elige en Lado del suelo")
    actual = list(empuje) if empuje else [0.0, 0.0]
    propio = actual[indice]
    signo = -1.0 if (propio < 0 or (propio == 0 and sum(actual) < 0)) else 1.0
    actual[indice] = signo * (presion or 0.0)
    return actual if any(actual) else None


def empuje_del_lado(empuje: list[float] | None, lado: str) -> list[float]:
    """``empuje`` con el suelo del ``lado`` dado (:data:`LADOS_SUELO`)."""
    if lado not in LADOS_SUELO:
        raise ValueError(f"Lado del suelo: {lado!r}; válidos {LADOS_SUELO}")
    if not empuje or not any(empuje):
        raise ValueError("Lado del suelo: escribí primero la presión del empuje")
    signo = 1.0 if lado == LADOS_SUELO[0] else -1.0
    return [signo * abs(p) for p in empuje]


def _corto(v: float) -> str:
    """Número para leer: seis cifras y coma decimal."""
    return f"{v:g}".replace(".", ",")


def cruces_de(mf: ModeloFisico) -> CrucesDeEjes:
    """Los cruces de ejes de ``mf``; un punto a más de 1 mm de un eje no está en él."""
    metros = {"m": 1.0, "cm": 0.01, "mm": 0.001}.get(mf.longitud, 1.0)
    return CrucesDeEjes(mf.lista("ejes"), 0.001 / metros)


def texto_contorno(contorno: list) -> str:
    """«x, y; x, y; …» con punto decimal (la coma separa), sin redondear: un contorno que
    no se tocó no cambia el modelo."""
    return "; ".join(", ".join(texto_exacto(c).replace(",", ".") for c in q) for q in contorno)


def leer_contorno(texto: str) -> list[list[float]]:
    puntos = []
    for parte in str(texto).split(";"):
        if not parte.strip():
            continue
        x, y = parte.split(",")
        puntos.append([_numero(x), _numero(y)])
    return puntos


def puntos_carga(carga: dict) -> list:
    """Los puntos que definen una carga en planta: el punto, los dos extremos o el
    contorno."""
    forma = forma_carga(carga)
    if forma == "puntual":
        return [carga["punto"]]
    if forma == "lineal":
        return [carga["p1"], carga["p2"]]
    return list(carga["contorno"])


def cambios_puntos(carga: dict, puntos: list[list[float]]) -> dict:
    """Las claves de la carga en planta que cambian al escribir ``puntos``; la forma
    no cambia (uno para la puntual, dos para la lineal, tres o más para la zona)."""
    forma = forma_carga(carga)
    if forma == "puntual":
        if len(puntos) != 1:
            raise ValueError("Puntos: la carga puntual tiene un punto (x, y)")
        return {"punto": puntos[0]}
    if forma == "lineal":
        if len(puntos) != 2:
            raise ValueError("Puntos: la carga lineal tiene dos puntos (x₁, y₁; x₂, y₂)")
        return {"p1": puntos[0], "p2": puntos[1]}
    if len(puntos) < 3:
        raise ValueError("Puntos: la carga en zona necesita tres vértices o más")
    return {"contorno": puntos}


def medida_carga(mf: ModeloFisico, carga: dict) -> str:
    """Largo de la carga lineal o área de la zona, con su unidad; «—» en la puntual."""
    forma = forma_carga(carga)
    if forma == "lineal":
        return f"{math.dist(carga['p1'], carga['p2']):.2f} {mf.longitud}".replace(".", ",")
    if forma == "zona":
        area = abs(formato_fisico.area_poligono([tuple(q) for q in carga["contorno"]]))
        return f"{area:.2f} {mf.longitud}²".replace(".", ",")
    return "—"


def destino_carga(mf: ModeloFisico, reparto: RepartoCargas, carga: dict) -> str:
    """Dónde cae una carga en planta: la viga o el muro que la recibe entera, la losa
    que la reparte o «fuera de las losas»."""
    recibe = reparto.de_carga(carga["id"])
    total = resultante_carga(carga, METROS[mf.longitud])
    if len(recibe) == 1 and carga["id"] not in reparto.sin_repartir:
        (lista, id), fuerza = next(iter(recibe.items()))
        if math.isclose(fuerza, total, rel_tol=1e-9, abs_tol=1e-12):
            punto = puntos_carga(carga)
            el = mf.elemento(lista, id)
            ejes = [(tuple(el["p1"]), tuple(el["p2"]))]
            tol = 1e-6 / METROS[mf.longitud]
            if all(_sobre_eje(tuple(q), tuple(q), ejes, tol) for q in punto):
                return nombre_elemento(lista, el)
    medio = _centro_puntos(puntos_carga(carga))
    for losa in mf.en_piso(carga["piso"])["losas"]:
        if _dentro(medio, losa["contorno"]):
            return nombre_elemento("losas", losa)
    return "fuera de las losas" if not recibe else "—"


def _centro_puntos(puntos: list) -> tuple[float, float]:
    """Promedio de los puntos: el lugar de la carga con que se busca su losa."""
    return (sum(q[0] for q in puntos) / len(puntos), sum(q[1] for q in puntos) / len(puntos))


class TablaFisico(QAbstractTableModel):
    """Una lista del modelo físico como tabla editable. Los elementos de planta
    (columnas, vigas, losas y muros) muestran solo los del piso elegido."""

    def __init__(self, estado: EstadoEdificio, lista: str) -> None:
        super().__init__()
        self.estado = estado
        self.lista = lista
        self.columnas = COLUMNAS[lista]
        self._filas: list[dict] = []
        self._poner_modelo(ModeloFisico())
        estado.cambiado.connect(self.recargar)
        self.recargar()

    def recargar(self) -> None:
        self.beginResetModel()
        self._poner_modelo(self.estado.modelo())
        if self.lista in DE_PISO:
            piso = self.estado.piso
            self._filas = self._mf.en_piso(piso)[self.lista] if piso is not None else []
        else:
            self._filas = self._mf.lista(self.lista)
            if self.lista == "pisos":
                self._filas.sort(key=lambda p: -p["nivel"])
        self.endResetModel()

    def _poner_modelo(self, mf: ModeloFisico) -> None:
        self._mf = mf
        self._cruces = cruces_de(mf)

    def id_de_fila(self, fila: int) -> int:
        return self._filas[fila]["id"]

    def fila_de_id(self, id: int) -> int | None:
        return next((k for k, el in enumerate(self._filas) if el["id"] == id), None)

    def rowCount(self, parent: QModelIndex | QPersistentModelIndex = QModelIndex()) -> int:  # noqa: B008
        return 0 if parent.isValid() else len(self._filas)

    def columnCount(self, parent: QModelIndex | QPersistentModelIndex = QModelIndex()) -> int:  # noqa: B008
        return 0 if parent.isValid() else len(self.columnas)

    def headerData(
        self, seccion: int, orientacion: Qt.Orientation, rol: int = Qt.ItemDataRole.DisplayRole
    ) -> object:
        if rol == Qt.ItemDataRole.DisplayRole and orientacion == Qt.Orientation.Horizontal:
            return self.columnas[seccion].encabezado(self._mf.longitud)
        return None

    def opciones(self, col: Col) -> list[str]:
        if col.tipo == "opcion":
            return list(OPCIONES[col.clave])
        if col.tipo == "caso":
            return list(SIMBOLO_CASO.values())
        if col.tipo == "lado":
            return list(LADOS_SUELO)
        if col.tipo == "articulacion":
            return [EXTREMO_CONTINUO, EXTREMO_ARTICULADO]
        if col.tipo == "vinculo":
            return [n for _, n, _ in VINCULOS]
        if col.tipo == "destino":
            return [SIN_DESTINO, *(d["nombre"] for d in self._mf.lista("destinos"))]
        if col.tipo == "caso_destino":
            return [SIMBOLO_CASO[c] for c in formato_fisico.CASOS_DESTINO]
        if col.tipo == "sino":
            return [SI, NO]
        if col.tipo in _REF:
            return [e["nombre"] for e in self._mf.lista(_REF[col.tipo])]
        return []

    def _calculada(self, el: dict, col: Col) -> str:
        if col.tipo == "largo":
            return rotulos.coma(math.dist(el["p1"], el["p2"]), 2)
        if col.tipo == "piso_viga":
            return self._mf.elemento("pisos", el["piso"])["nombre"]
        if el.get("tramos"):  # cada tramo tiene su sección
            return "por tramo"
        return medidas_seccion(self._mf.elemento("secciones", el["seccion"]))

    def _texto(self, el: dict, col: Col) -> str:
        """El dato como se escribe y se edita: sin redondear."""
        if self.lista == "cargas":
            return self._texto_carga(el, col)
        if self.lista == "destinos":
            return self._texto_destino(el, col)
        if col.tipo == "destino":
            d = el.get("destino")
            destinos = self._mf.lista("destinos")
            return next((x["nombre"] for x in destinos if x["id"] == d), SIN_DESTINO)
        if col.tipo in CALCULADAS:
            return self._calculada(el, col)
        if col.tipo == "articulacion":
            return EXTREMO_ARTICULADO if el.get(col.clave) else EXTREMO_CONTINUO
        if col.tipo == "vinculo":
            # Solo lo que arranca en la base tiene vínculo con la fundación.
            if not en_base(self._mf, el):
                return ""
            return NOMBRE_VINCULO[el.get(col.clave, "empotrado")]
        if col.clave not in el:
            return ""
        v = el[col.clave]
        if col.tipo in ("x", "y"):
            return texto_exacto(v[col.indice])
        if col.tipo == "punto":
            return texto_punto(v)
        if col.tipo == "par":
            return texto_exacto(v[col.indice]) if any(v) else ""
        if col.tipo == "empuje":
            # Sin signo: el lado va en su columna; si es mixto, con su signo.
            mixto = lado_suelo(v) == LADO_MIXTO
            return texto_exacto(v[col.indice] if mixto else abs(v[col.indice])) if any(v) else ""
        if col.tipo == "lado":
            return lado_suelo(v) if any(v) else ""
        if col.tipo in _REF:
            return next((e["nombre"] for e in self._mf.lista(_REF[col.tipo]) if e["id"] == v), "")
        if col.tipo == "contorno":
            return texto_contorno(v)
        if col.tipo == "num":
            return texto_exacto(v)
        return str(v)

    def data(
        self, indice: QModelIndex | QPersistentModelIndex, rol: int = Qt.ItemDataRole.DisplayRole
    ) -> object:
        if not indice.isValid():
            return None
        el, col = self._filas[indice.row()], self.columnas[indice.column()]
        if rol == Qt.ItemDataRole.EditRole:
            return self._texto(el, col)
        if rol == Qt.ItemDataRole.TextAlignmentRole and col.tipo in (*TIPOS_NUMERO, "id"):
            return int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        if rol == Qt.ItemDataRole.ForegroundRole and col.tipo == "id":
            return QColor(estilo.TEXTO_3)
        if col.clave == "nombre" and not el.get("nombre"):
            # Sin nombre propio se la reconoce por su código (V105), en gris.
            if rol == Qt.ItemDataRole.DisplayRole:
                return nombre_elemento(self.lista, el)
            return QColor(estilo.TEXTO_3) if rol == Qt.ItemDataRole.ForegroundRole else None
        if col.tipo == "punto":
            cruce = self._cruces.nombre(el[col.clave])
            if rol == Qt.ItemDataRole.DisplayRole:
                return cruce or texto_punto(el[col.clave])
            if rol == Qt.ItemDataRole.ToolTipRole:
                donde = f"{texto_punto(el[col.clave])} {self._mf.longitud}"
                return f"{cruce} · {donde}" if cruce else donde
            return None
        heredada = self._heredada(el, col)
        if heredada is not None:
            if rol == Qt.ItemDataRole.DisplayRole:
                return _corto(heredada)
            if rol == Qt.ItemDataRole.ForegroundRole:
                return QColor(estilo.TEXTO_3)
            if rol == Qt.ItemDataRole.ToolTipRole:
                return (
                    "Toma la de su destino o la del piso. Escribí un valor para que la losa "
                    "tenga la suya."
                )
        elif rol == Qt.ItemDataRole.DisplayRole:
            v = el.get(col.clave)
            if col.tipo in ("num", "valor_fin") and v is not None:
                return _corto(v)
            return self._texto(el, col)
        return None

    def planilla(self, elementos: list[dict]) -> tuple[list[str], list[list]]:
        """Títulos y filas de ``elementos`` para una planilla: los números sin redondear y
        cada punto con su cruce de ejes y sus dos coordenadas."""
        u = self._mf.longitud
        titulos: list[str] = []
        filas: list[list] = [[] for _ in elementos]
        for col in self.columnas:
            if col.tipo == "id":
                continue
            if col.tipo == "punto":
                titulos += [col.nombre, f"{col.nombre} x [{u}]", f"{col.nombre} y [{u}]"]
            else:
                titulos.append(col.encabezado(u))
            for fila, el in zip(filas, elementos, strict=True):
                if col.tipo == "punto":
                    fila += [self._cruces.nombre(el[col.clave]), *map(float, el[col.clave])]
                elif col.clave == "nombre":
                    fila.append(nombre_elemento(self.lista, el))
                elif col.tipo == "largo":
                    fila.append(math.dist(el["p1"], el["p2"]))
                elif col.clave == "resultante":
                    fila.append(resultante_carga(el, METROS[u]))
                else:
                    heredada = self._heredada(el, col)
                    texto = self._texto(el, col)
                    numero = col.tipo in ("num", "x", "y", "par", "empuje", "valor_fin")
                    if heredada is not None:
                        fila.append(heredada)
                    else:
                        fila.append(_numero(texto) if numero and texto else texto)
        return titulos, filas

    def _texto_destino(self, el: dict, col: Col) -> str:
        """Texto de una celda de un destino (C8)."""
        from .. import usos

        if col.tipo == "caso_destino":
            return SIMBOLO_CASO[el["caso"]]
        if col.tipo == "sino":
            return SI if usos.reducible(el) else NO
        if col.clave == "losas":
            return str(
                sum(1 for l in self._mf.lista("losas") if destino_efectivo(self._mf, l) == el["id"])
            )
        if col.clave == "norma":
            return cita_destino(el, self.estado.norma_cargas())
        if col.clave == "valor":
            return texto_exacto(el["valor"]) if "valor" in el else ""
        return str(el.get(col.clave) or "")

    def _texto_carga(self, el: dict, col: Col) -> str:
        """Texto de una celda de una carga en planta (U19)."""
        forma = forma_carga(el)
        if col.tipo == "forma":
            return TIPO_CARGA[forma]
        if col.tipo == "caso":
            return SIMBOLO_CASO[el["caso"]]
        if col.tipo == "puntos":
            return texto_contorno(puntos_carga(el))
        if col.tipo == "valor_fin":
            fin = el.get("valor_fin")
            return "" if fin is None else texto_exacto(fin)
        if col.clave == "sobre":
            return destino_carga(self._mf, self.estado.reparto(), el)
        if col.clave == "medida":
            return medida_carga(self._mf, el)
        if col.clave == "resultante":
            return _kn(resultante_carga(el, METROS[self._mf.longitud]))
        if col.clave == "valor":
            return texto_exacto(el["valor"])
        return str(el.get(col.clave) or "")

    def _heredada(self, el: dict, col: Col) -> float | None:
        """En las losas sin carga propia, la carga del piso que toman (para mostrarla)."""
        if self.lista != "losas" or col.clave not in formato_fisico.CARGAS_SUPERFICIE:
            return None
        if col.clave in el:
            return None
        # La que de verdad toma: la del destino de la losa o la del piso (y su destino),
        # con la misma regla que el reparto (:func:`nervi.reparto.cargas_losa`).
        return self._mf.cargas_losa(el["id"])[col.clave]

    def flags(self, indice: QModelIndex | QPersistentModelIndex) -> Qt.ItemFlag:
        base = Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
        col = self.columnas[indice.column()]
        if col.tipo in SOLO_LECTURA:
            return base
        if col.tipo == "valor_fin" and forma_carga(self._filas[indice.row()]) != "lineal":
            return base  # solo la carga lineal cambia a lo largo
        return base | Qt.ItemFlag.ItemIsEditable

    def valor(self, col: Col, el: dict, texto: object) -> Any:
        """Convierte lo escrito en el valor de ``fisico.json`` (``None`` = quitar)."""
        texto = str(texto if texto is not None else "").strip()
        if col.tipo == "par":
            # Viento [Fx, Fy]: vaciar una es cero; sin ninguna, el piso no tiene viento.
            par = list(el.get(col.clave) or [0.0, 0.0])
            par[col.indice] = _numero(texto) if texto else 0.0
            return par if any(par) else None
        if col.tipo == "empuje":
            presion = _numero(texto) if texto else None
            return empuje_con_presion(el.get(col.clave), col.indice, presion)
        if col.tipo == "lado":
            return empuje_del_lado(el.get(col.clave), texto)
        if col.tipo == "destino":
            if texto in ("", SIN_DESTINO):
                return None
            for d in self._mf.lista("destinos"):
                if d["nombre"] == texto:
                    return d["id"]
            raise ValueError(f"no hay destino {texto!r}")
        if col.tipo == "caso_destino":
            caso = next((c for c in formato_fisico.CASOS_DESTINO if SIMBOLO_CASO[c] == texto), None)
            if caso is None:
                raise ValueError("Caso: L (sobrecarga) o Lr (techo)")
            return caso
        if col.tipo == "sino":
            if texto not in (SI, NO):
                raise ValueError(f"{col.nombre}: {SI} o {NO}")
            return texto == SI
        if col.tipo == "caso":
            caso = next((c for c, simbolo in SIMBOLO_CASO.items() if simbolo == texto), None)
            if caso is None:
                raise ValueError(f"Caso: {', '.join(SIMBOLO_CASO.values())}")
            return caso
        if col.tipo == "articulacion":
            if texto not in (EXTREMO_CONTINUO, EXTREMO_ARTICULADO):
                raise ValueError(f"{col.nombre}: {EXTREMO_CONTINUO} o {EXTREMO_ARTICULADO}")
            return True if texto == EXTREMO_ARTICULADO else None
        if col.tipo == "vinculo":
            valor = next((v for v, n, _ in VINCULOS if n == texto), None)
            if valor is None:
                raise ValueError(f"Vínculo: {', '.join(NOMBRE_VINCULO.values())}")
            if valor == "elastico" and not el.get("resortes"):
                raise ValueError(
                    "Vínculo elástico: elegí el elemento y escribí sus resortes en Propiedades"
                )
            return None if valor == "empotrado" else valor
        if not texto:
            if col.opcional:
                return None
            raise ValueError(f"{col.nombre}: no puede quedar vacío")
        if col.tipo in ("x", "y"):
            punto = list(el[col.clave])
            punto[col.indice] = _numero(texto)
            return punto
        if col.tipo == "punto":
            cruce = self._cruces.punto(texto) if ";" not in texto else None
            return list(cruce) if cruce is not None else leer_punto(texto)
        if col.tipo in _REF:
            for e in self._mf.lista(_REF[col.tipo]):
                if e["nombre"] == texto or str(e["id"]) == texto:
                    return e["id"]
            raise ValueError(f"no hay {SINGULAR[_REF[col.tipo]].lower()} {texto!r}")
        if col.tipo == "contorno":
            return leer_contorno(texto)
        if col.tipo == "puntos":
            return cambios_puntos(el, leer_contorno(texto))
        if col.tipo in ("num", "valor_fin"):
            return _numero(texto)
        return texto

    def setData(
        self,
        indice: QModelIndex | QPersistentModelIndex,
        valor: object,
        rol: int = Qt.ItemDataRole.EditRole,
    ) -> bool:
        if not indice.isValid() or rol != Qt.ItemDataRole.EditRole:
            return False
        el, col = self._filas[indice.row()], self.columnas[indice.column()]
        try:
            nuevo = self.valor(col, el, valor)
        except ValueError as e:
            self.estado.mensaje.emit(str(e))
            return False
        if not cambia(col, el, nuevo):
            return False
        if (
            self.lista == "destinos"
            and col.clave == "valor"
            and el.get("clave")
            and nuevo is not None
        ):
            # La biblioteca recuerda el valor para los próximos proyectos (C8).
            guardar_en_biblioteca(el["clave"], float(nuevo))
        return self.estado.aplicar(
            lambda mf: mf.editar(self.lista, el["id"], **cambios_de(col, nuevo)),
            f"Cambiar {col.nombre.lower()} de {nombre_elemento(self.lista, el)}",
        )


class _DelegadoOpciones(QStyledItemDelegate):
    """Desplegable para las columnas de opciones y referencias (piso, sección, material)."""

    def createEditor(
        self,
        padre: QWidget,
        opcion: QStyleOptionViewItem,
        indice: QModelIndex | QPersistentModelIndex,
    ) -> QWidget:
        modelo = indice.model()
        if not isinstance(modelo, TablaFisico):
            raise TypeError("El delegado de opciones va sobre una TablaFisico")
        col = modelo.columnas[indice.column()]
        opciones = modelo.opciones(col)
        if not opciones:
            return super().createEditor(padre, opcion, indice)
        combo = QComboBox(padre)
        combo.addItems(opciones)
        return combo

    def setEditorData(self, editor: QWidget, indice: QModelIndex | QPersistentModelIndex) -> None:
        if isinstance(editor, QComboBox):
            editor.setCurrentText(indice.data(Qt.ItemDataRole.EditRole))
        else:
            super().setEditorData(editor, indice)

    def setModelData(
        self,
        editor: QWidget,
        modelo: QAbstractItemModel,
        indice: QModelIndex | QPersistentModelIndex,
    ) -> None:
        if isinstance(editor, QComboBox):
            modelo.setData(indice, editor.currentText(), Qt.ItemDataRole.EditRole)
        else:
            super().setModelData(editor, modelo, indice)


class EditorFisico(QWidget):
    """Tabla de una lista con *Agregar*, *Eliminar* y *Exportar a planilla*."""

    exportar = Signal()

    def __init__(self, estado: EstadoEdificio, lista: str) -> None:
        super().__init__()
        self.estado = estado
        self.lista = lista
        self.modelo = TablaFisico(estado, lista)
        self.tabla = QTableView()
        self.tabla.setModel(self.modelo)
        self.tabla.setItemDelegate(_DelegadoOpciones(self.tabla))
        self.tabla.verticalHeader().hide()
        self.tabla.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.tabla.setColumnHidden(0, True)  # el Id es interno: se reconoce por el nombre
        self.tabla.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
        # Varias filas con Shift o Ctrl (Idea 5, M1): son la misma elección que la planta.
        self.tabla.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.tabla.clicked.connect(self._fila_elegida)
        self._sincronizando = False
        self.tabla.selectionModel().selectionChanged.connect(self._filas_elegidas)
        self.lbl_info = estilo.nombrado(QLabel(), "tenue")
        botones = QHBoxLayout()
        botones.setContentsMargins(0, 0, 0, 0)
        botones.setSpacing(4)
        botones.addStretch()
        botones.addWidget(self.lbl_info)
        botones.addSpacing(6)
        uno = SINGULAR[lista].lower()
        for icono, ayuda, hacer in (
            ("agregar", f"Agregar {uno}", self.agregar),
            ("quitar", "Eliminar las filas elegidas", self.eliminar),
            ("exportar", "Exportar las tablas a planilla", lambda: self.exportar.emit()),
        ):
            b = estilo.nombrado(QToolButton(), "boton_tabla")
            b.setProperty("icono", icono)
            b.setIcon(iconos.qicon(icono, estilo.actual, 16, self.devicePixelRatioF()))
            b.setIconSize(QSize(16, 16))
            b.setToolTip(ayuda)
            b.setAccessibleName(ayuda)
            b.clicked.connect(hacer)
            botones.addWidget(b)
        capa = QVBoxLayout(self)
        capa.setContentsMargins(10, 6, 10, 6)
        capa.setSpacing(6)
        capa.addLayout(botones)
        capa.addWidget(self.tabla)
        estado.cambiado.connect(self._actualizar)
        self._actualizar()

    def _actualizar(self) -> None:
        n = self.modelo.rowCount()
        if self.lista in DE_PISO:
            mf = self.estado.modelo()
            piso = self.estado.piso
            nombre = next((p["nombre"] for p in mf.lista("pisos") if p["id"] == piso), "Sin pisos")
            self.lbl_info.setText(f"{nombre} · {n} {TITULOS[self.lista].lower()}")
        else:
            self.lbl_info.setText(f"{n} {TITULOS[self.lista].lower()}")
        de_id = [
            self.modelo.fila_de_id(id) for lista, id in self.estado.elegidos if lista == self.lista
        ]
        filas = [f for f in de_id if f is not None]
        sel = self.tabla.selectionModel()
        if sorted(filas) != sorted(i.row() for i in sel.selectedRows()):
            self._sincronizando = True
            try:
                self.tabla.clearSelection()
                for f in filas:
                    sel.select(
                        self.modelo.index(f, 1),
                        QItemSelectionModel.SelectionFlag.Select
                        | QItemSelectionModel.SelectionFlag.Rows,
                    )
                if filas:
                    self.tabla.scrollTo(self.modelo.index(filas[-1], 1))
            finally:
                self._sincronizando = False

    def _fila_elegida(self, indice: QModelIndex) -> None:
        if len(self.tabla.selectionModel().selectedRows()) <= 1:
            self.estado.elegir(self.lista, self.modelo.id_de_fila(indice.row()))

    def _filas_elegidas(self) -> None:
        """Varias filas elegidas con Shift o Ctrl: pasan a ser la elección (M1)."""
        if self._sincronizando:
            return
        filas = sorted(i.row() for i in self.tabla.selectionModel().selectedRows())
        if len(filas) > 1:
            ids = [self.modelo.id_de_fila(f) for f in filas]
            self.estado.elegir_varios([(self.lista, id) for id in ids])

    def agregar(self) -> None:
        estado = self.estado

        def cambio(mf: ModeloFisico) -> None:
            nuevo_elemento(mf, self.lista, estado.piso)

        if estado.aplicar(cambio, f"Agregar {SINGULAR[self.lista].lower()}"):
            self.tabla.scrollToBottom()

    def eliminar(self) -> None:
        filas = {i.row() for i in self.tabla.selectionModel().selectedRows()}
        if not filas:
            return
        ids = [self.modelo.id_de_fila(f) for f in filas]

        def cambio(mf: ModeloFisico) -> None:
            for id in ids:
                if self.lista == "pisos":
                    mf.quitar_piso(id)
                else:
                    mf.quitar(self.lista, id)

        self.estado.aplicar(cambio, f"Eliminar {SINGULAR[self.lista].lower()}")


def _nombre_libre(mf: ModeloFisico, lista: str, base: str) -> str:
    """El primer nombre ``base k`` libre: con Piso 1 a Piso 3, Piso 4."""
    usados = {e["nombre"] for e in mf.lista(lista)}
    k = 1
    while f"{base} {k}" in usados:
        k += 1
    return f"{base} {k}"


def _hormigon(mf: ModeloFisico) -> int:
    for m in mf.lista("materiales"):
        if m["tipo"] == "hormigon":
            return m["id"]
    return mf.agregar_material(_nombre_libre(mf, "materiales", "H-25"), "hormigon", fc=25.0)


def _seccion(mf: ModeloFisico, b: float, h: float) -> int:
    for s in mf.lista("secciones"):
        if s["forma"] == "rectangular" and (s["b"], s["h"]) == (b, h):
            return s["id"]
    nombre = f"{_medida(b)}x{_medida(h)}"
    usados = {s["nombre"] for s in mf.lista("secciones")}
    return mf.agregar_seccion(
        nombre if nombre not in usados else _nombre_libre(mf, "secciones", nombre),
        "rectangular",
        b=b,
        h=h,
    )


def nuevo_elemento(mf: ModeloFisico, lista: str, piso: int | None) -> int:
    """Agrega un elemento con valores por omisión para empezar a editarlo en la tabla.

    Si faltan el material o la sección, se crean (hormigón H-25 y una sección
    rectangular habitual); los elementos de planta necesitan un piso elegido y, las
    columnas y los muros, un piso debajo."""
    if lista == "pisos":
        pisos = mf.pisos_ordenados()
        nivel = pisos[-1]["nivel"] + 3.0 if pisos else 0.0
        nombre = "Planta baja" if not pisos else _nombre_libre(mf, "pisos", "Piso")
        return mf.agregar_piso(nombre, nivel)
    if lista == "ejes":
        k = len(mf.lista("ejes"))
        return mf.agregar_eje(_nombre_libre(mf, "ejes", "Eje"), (float(k), 0.0), (float(k), 5.0))
    if lista == "materiales":
        return mf.agregar_material(_nombre_libre(mf, "materiales", "H-25"), "hormigon", fc=25.0)
    if lista == "secciones":
        return mf.agregar_seccion(
            _nombre_libre(mf, "secciones", "Sección"), "rectangular", b=300.0, h=300.0
        )
    if lista == "destinos":
        # Un destino propio, sin valor: se escribe en la tabla.
        return mf.agregar_destino(_nombre_libre(mf, "destinos", "Destino"))
    if piso is None:
        raise ValueError("Primero agregá un piso")
    if lista == "cargas":
        # Una carga permanente de 10 kN en el origen, para escribir sus datos.
        return mf.agregar_carga(piso, "permanente", 10.0, punto=(0.0, 0.0))
    abajo = mf.piso_de_abajo(piso)
    sin_abajo = (
        "Las columnas y los muros llegan a un piso desde el de abajo: elegí un piso más alto"
    )
    if lista in ("columnas", "muros") and abajo is None:
        raise ValueError(sin_abajo)
    h25 = _hormigon(mf)
    if lista == "vigas":
        return mf.agregar_viga(piso, (0.0, 0.0), (5.0, 0.0), _seccion(mf, 200.0, 400.0), h25)
    if lista == "losas":
        return mf.agregar_losa(piso, [(0.0, 0.0), (5.0, 0.0), (5.0, 4.0), (0.0, 4.0)], 120.0, h25)
    if lista == "huecos":
        return mf.agregar_hueco(piso, [(1.0, 1.0), (2.0, 1.0), (2.0, 2.0), (1.0, 2.0)])
    if abajo is None:  # solo con una lista desconocida: el muro tampoco tiene de dónde salir
        raise ValueError(sin_abajo)
    if lista == "columnas":
        return mf.agregar_columna((0.0, 0.0), abajo, piso, _seccion(mf, 300.0, 300.0), h25)
    return mf.agregar_muro((0.0, 0.0), (5.0, 0.0), abajo, piso, 200.0, h25)


class TablasEdificio(QTabWidget):
    """Una pestaña por lista del modelo físico. Las que se usan menos van en *Más ▾* y se
    ven como pestaña mientras se las mira. La pestaña sigue a lo que se elige en el árbol
    o en la planta."""

    ORDEN = (
        "pisos",
        "columnas",
        "vigas",
        "losas",
        "muros",
        "ejes",
        "huecos",
        "materiales",
        "secciones",
        "cargas",
        "destinos",
    )
    #: Las de *Más ▾*.
    MENOS_USADAS = ("ejes", "huecos", "materiales", "secciones")

    #: Se pidió exportar las tablas.
    exportar = Signal()

    def __init__(self, estado: EstadoEdificio) -> None:
        from .etapas import MODELO, TABLAS_EDIFICIO
        from .predimensionado import PanelPredimensionado
        from .predimensionado import titulo as titulo_predim
        from .revision import PanelRevision, titulo

        super().__init__()
        self.estado = estado
        self._visibles: tuple[str, ...] = TABLAS_EDIFICIO[MODELO]
        self._eleccion = estado.eleccion
        self.editores = {lista: EditorFisico(estado, lista) for lista in self.ORDEN}
        for lista, editor in self.editores.items():
            self.addTab(editor, TITULOS[lista])
            editor.exportar.connect(self.exportar)
        #: La pestaña *Más ▾* no tiene página: al tocarla abre la lista.
        self.mas = QWidget()
        self.addTab(self.mas, "Más ▾")
        self.menu_mas = QMenu(self)
        self.menu_mas.aboutToShow.connect(self._llenar_mas)
        self.tabBar().installEventFilter(self)
        #: Revisión de geometría (M32 y M33): la última pestaña, solo en Modelo.
        self.revision = PanelRevision(estado)
        self.addTab(self.revision, titulo(None))
        self.revision.contado.connect(
            lambda n: self.setTabText(self.indexOf(self.revision), titulo(n))
        )
        self.setCornerWidget(self.revision.esquina, Qt.Corner.TopRightCorner)
        self.revision.esquina.hide()
        #: Predimensionado (C8, U11): propuestas con casilla, solo en Modelo.
        self.predim = PanelPredimensionado(estado)
        self.addTab(self.predim, titulo_predim(None))
        self.predim.contado.connect(
            lambda n: self.setTabText(self.indexOf(self.predim), titulo_predim(n))
        )
        self.currentChanged.connect(self._pagina_cambiada)
        estado.cambiado.connect(self._seguir_eleccion)
        self._ver_pestanas()

    def eventFilter(self, objeto: QObject, evento: QEvent) -> bool:
        if (
            evento.type() == QEvent.Type.MouseButtonPress
            and isinstance(evento, QMouseEvent)
            and objeto is self.tabBar()
        ):
            i = self.tabBar().tabAt(evento.position().toPoint())
            if i >= 0 and i == self.indexOf(self.mas):
                r = self.tabBar().tabRect(i)
                self.menu_mas.popup(self.tabBar().mapToGlobal(r.bottomLeft()))
                return True
        return super().eventFilter(objeto, evento)

    def _llenar_mas(self) -> None:
        self.menu_mas.clear()
        for lista in self.MENOS_USADAS:
            if lista in self._visibles:
                n = self.editores[lista].modelo.rowCount()
                a = self.menu_mas.addAction(f"{TITULOS[lista]}\t{n}")
                a.triggered.connect(lambda _=False, x=lista: self.mostrar(x))

    def _ver_pestanas(self) -> None:
        for lista, editor in self.editores.items():
            menos = lista in self.MENOS_USADAS and self.currentWidget() is not editor
            self.setTabVisible(self.indexOf(editor), lista in self._visibles and not menos)
        hay = any(lista in self._visibles for lista in self.MENOS_USADAS)
        self.setTabVisible(self.indexOf(self.mas), hay)
        self.setTabVisible(self.indexOf(self.revision), "revision" in self._visibles)
        # La pestaña del predimensionado se ve mientras su capa está prendida (U11).
        predim = "predimensionado" in self._visibles and self.estado.ver_predim
        self.setTabVisible(self.indexOf(self.predim), predim)

    def ver_pestanas(self) -> None:
        """Vuelve a decidir qué pestañas se ven (al prender o apagar una capa)."""
        self._ver_pestanas()

    def _pagina_cambiada(self) -> None:
        if self.currentWidget() is self.mas:
            # Con el teclado o la rueda se pasa por encima de *Más ▾*: no tiene página.
            self.setCurrentWidget(self.editores[self._visibles[0]])
            return
        self.revision.esquina.setVisible(self.currentWidget() is self.revision)
        self._ver_pestanas()

    def _seguir_eleccion(self) -> None:
        """Al elegir un elemento se ve su tabla; en la revisión se sigue en la revisión."""
        eleccion = self.estado.eleccion
        if eleccion == self._eleccion:
            return
        self._eleccion = eleccion
        if eleccion is not None and self.currentWidget() not in (self.revision, self.predim):
            if eleccion[0] in self._visibles:
                self.mostrar(eleccion[0])

    def mostrar(self, lista: str) -> None:
        paginas = {"revision": self.revision, "predimensionado": self.predim}
        pagina = paginas.get(lista) or self.editores[lista]
        self.setTabVisible(self.indexOf(pagina), True)
        self.setCurrentWidget(pagina)

    def planillas(self) -> list[Hoja]:
        """Todas las tablas del edificio, con los elementos de todos los pisos."""
        mf = self.estado.modelo()
        hojas = []
        for lista in self.ORDEN:
            if elementos := mf.lista(lista):
                titulos, filas = _TablaSuelta(self.estado, lista, mf).planilla(elementos)
                hojas.append(Hoja(TITULOS[lista], titulos, filas))
        return hojas

    def ver_columna(self, lista: str, clave: str) -> None:
        """Lleva la tabla ``lista`` hasta su primera columna del campo ``clave``."""
        tabla = self.editores[lista].tabla
        c = next(k for k, col in enumerate(COLUMNAS[lista]) if col.clave == clave)
        tabla.scrollTo(tabla.model().index(0, c))
        tabla.setCurrentIndex(tabla.model().index(0, c))

    def poner_etapa(self, cargas: bool) -> None:
        """Modelo (``cargas`` falso): todas las tablas, sin las columnas de cargas.
        Cargas: solo Pisos y Losas, con sus cargas y lo justo para reconocer la fila."""
        from .etapas import CARGAS, COLUMNAS_EN_CARGAS, MODELO, TABLAS_EDIFICIO
        from .predimensionado import PanelPredimensionado
        from .revision import PanelRevision

        visibles = self._visibles = TABLAS_EDIFICIO[CARGAS if cargas else MODELO]
        for lista in self.ORDEN:
            vista = self.editores[lista].tabla
            for c, col in enumerate(COLUMNAS[lista]):
                if lista in ("cargas", "destinos"):
                    oculta = False  # toda la tabla es de cargas (U19, C8)
                elif cargas:
                    oculta = col.clave not in COLUMNAS_EN_CARGAS
                else:
                    oculta = col.clave in COLUMNAS_CARGA
                oculta = oculta or col.tipo == "id"
                vista.setColumnHidden(c, oculta)
        actual = self.currentWidget()
        paginas = (EditorFisico, PanelRevision, PanelPredimensionado)
        if not isinstance(actual, paginas) or actual.lista not in visibles:
            self.mostrar(visibles[-1] if cargas else visibles[0])
        self._ver_pestanas()


# --- Propiedades -------------------------------------------------------------------------


class FiltroElementos(QFrame):
    """*Elegir por filtro* (Idea 5, M2): tipo, sección, material y pisos, y un botón que
    elige los que cumplen (*Elegir N vigas*). Se abre desde el ícono del título del árbol
    (22/12/2026; antes ocupaba el pie de Propiedades)."""

    def __init__(self, estado: EstadoEdificio, parent: QWidget | None = None) -> None:
        super().__init__(parent, Qt.WindowType.Popup)
        self.setObjectName("emergente")
        self.estado = estado
        #: Lo elegido: se conserva al cerrarlo.
        self.filtro: dict = {"lista": "vigas", "seccion": None, "material": None, "todos": False}
        self.boton_filtro: QPushButton | None = None
        self.combo_filtro: QComboBox | None = None
        capa = QVBoxLayout(self)
        capa.setContentsMargins(14, 12, 14, 12)
        capa.addWidget(estilo.nombrado(QLabel("ELEGIR POR FILTRO"), "seccion"))
        self.form = QFormLayout()
        self.form.setHorizontalSpacing(12)
        self.form.setVerticalSpacing(6)
        capa.addLayout(self.form)
        self.setFixedWidth(270)
        self.actualizar()

    def abrir(self, junto_a: QWidget) -> None:
        """Lo muestra debajo de ``junto_a``, con el teclado en el primer campo."""
        self.actualizar()
        self.adjustSize()
        self.move(junto_a.mapToGlobal(junto_a.rect().bottomLeft()))
        self.show()
        if self.combo_filtro is not None:
            self.combo_filtro.setFocus()

    def _elegir(self, hallados: list[tuple[str, int]]) -> None:
        self.hide()
        self.estado.elegir_varios(hallados)

    def actualizar(self) -> None:
        from ..seleccion import PISO_DE, filtrar

        # takeRow y deleteLater: el desplegable que se está usando es el que avisa.
        while self.form.rowCount():
            vieja = self.form.takeRow(0)
            for item in (vieja.labelItem, vieja.fieldItem):
                w = item.widget() if item is not None else None
                if w is not None:
                    w.hide()
                    w.deleteLater()
        mf, f = self.estado.modelo(), self.filtro

        def combo(opciones: Sequence[tuple[str, object]], actual: object, clave: str) -> QComboBox:
            c = QComboBox()
            for texto, dato in opciones:
                c.addItem(texto, dato)
            c.setCurrentIndex(max(c.findData(actual), 0))

            def cambiar(i: int) -> None:
                f[clave] = c.itemData(i)
                if clave == "lista" and f["lista"] not in ("columnas", "vigas"):
                    f["seccion"] = None
                self.actualizar()

            c.activated.connect(cambiar)
            return c

        tipos = [(TITULOS[lista], lista) for lista in PISO_DE]
        self.combo_filtro = combo(tipos, f["lista"], "lista")
        self.form.addRow("Tipo", self.combo_filtro)
        if f["lista"] in ("columnas", "vigas"):
            secciones = [("Todas", None)] + [(x["nombre"], x["id"]) for x in mf.lista("secciones")]
            self.form.addRow("Sección", combo(secciones, f["seccion"], "seccion"))
        materiales = [("Todos", None)] + [(x["nombre"], x["id"]) for x in mf.lista("materiales")]
        self.form.addRow("Material", combo(materiales, f["material"], "material"))
        pisos = [("Este piso", False), ("Todos", True)]
        self.form.addRow("Pisos", combo(pisos, f["todos"], "todos"))
        try:
            hallados = filtrar(
                mf,
                f["lista"],
                None if f["todos"] else self.estado.piso,
                f["seccion"],
                f["material"],
            )
        except (KeyError, ValueError):
            hallados = []
        n = len(hallados)
        nombre = TITULOS[f["lista"]].lower()
        boton = QPushButton(f"Elegir {n} {nombre if n != 1 else SINGULAR[f['lista']].lower()}")
        boton.setEnabled(n > 0)
        boton.setObjectName("primario")
        boton.clicked.connect(lambda: self._elegir(hallados))
        self.form.addRow(boton)
        self.boton_filtro = boton


class PropiedadesEdificio(QWidget):
    """Datos del elemento elegido, editables; sin elección, los del piso que se ve."""

    def __init__(self, estado: EstadoEdificio) -> None:
        super().__init__()
        self.setObjectName("panel")
        self.estado = estado
        #: ``"modelo"`` (geometría editable), ``"cargas"`` (solo cargas editables) o
        #: ``"lectura"`` (Cálculo y Dimensionamiento: nada se edita).
        self.etapa = "modelo"
        #: En ``"lectura"``: función ``(lista, id) -> (título, [(nombre, valor)])`` con
        #: las secciones con los esfuerzos del elemento; vacío si no hay resultados.
        self.esfuerzos: Callable[[str, int], list[tuple[str, list]]] | None = None
        #: Elemento al que se le eligió *Elástico* y todavía no tiene resortes (U5).
        self._elastico_pendiente: tuple[str, int] | None = None
        capa = QVBoxLayout(self)
        capa.setContentsMargins(14, 12, 14, 12)
        capa.setSpacing(8)
        self.lbl_tipo = estilo.nombrado(QLabel(), "seccion")
        self.lbl_nombre = estilo.nombrado(QLabel(), "titulo")
        self.lbl_nombre.setStyleSheet("font-size: 12pt;")
        self.form = QFormLayout()
        self.form.setHorizontalSpacing(12)
        self.form.setVerticalSpacing(6)
        self.lbl_nota = estilo.nombrado(QLabel(), "tenue")
        self.lbl_nota.setWordWrap(True)
        self.lbl_error = estilo.nombrado(QLabel(), "aviso")
        self.lbl_error.setWordWrap(True)
        self.lbl_error.hide()
        for w in (self.lbl_tipo, self.lbl_nombre):
            capa.addWidget(w)
        capa.addLayout(self.form)
        capa.addWidget(self.lbl_nota)
        capa.addWidget(self.lbl_error)
        capa.addStretch()
        self.setMinimumWidth(240)
        estado.cambiado.connect(self.actualizar)
        estado.mensaje.connect(self.mostrar_error)
        self.actualizar()

    def mostrar_error(self, texto: str) -> None:
        self.lbl_error.setText(texto)
        self.lbl_error.setVisible(bool(texto))

    def _limpiar(self) -> None:
        # takeRow y deleteLater: el campo que se está editando puede ser el que avisó
        # del cambio, y no se borra mientras emite su señal.
        while self.form.rowCount():
            fila = self.form.takeRow(0)
            for item in (fila.labelItem, fila.fieldItem):
                w = item.widget() if item is not None else None
                if w is not None:
                    w.hide()
                    w.deleteLater()
        self.lbl_nota.setText("")

    def poner_etapa(self, etapa: str) -> None:
        if etapa != self.etapa:
            self.etapa = etapa
            self.actualizar()

    def actualizar(self) -> None:
        self._limpiar()
        self.lbl_error.hide()
        mf = self.estado.modelo()
        el = self.estado.eleccion
        if el is None or len(self.estado.elegidos) > 1:
            if el is None:
                self._piso(mf)
            else:
                self._varios(mf, self.estado.elegidos)
            return
        lista, id = el
        datos = mf.elemento(lista, id)
        self.lbl_tipo.setText(SINGULAR[lista].upper())
        self.lbl_nombre.setText(nombre_elemento(lista, datos))
        if lista == "cargas":
            self._carga_planta(mf, datos)
            return
        etapa = self.etapa
        self._campos_carga: dict[str, QLineEdit] = {}
        cruces = cruces_de(mf)
        if etapa == "cargas" and lista == "losas":
            self._titulo_seccion(f"Cargas de la losa · {self.estado.norma_cargas()}")
        for col in COLUMNAS[lista]:
            if col.tipo == "id":
                continue
            carga = col.clave in COLUMNAS_CARGA
            if (etapa == "modelo" and carga) or (etapa == "cargas" and not carga):
                continue
            if etapa == "cargas":
                if col.tipo == "destino":
                    # El destino (uso, C8): de él sale la sobrecarga si tiene valor.
                    self.form.addRow(col.nombre, self._control(mf, lista, datos, col))
                    continue
                # El empuje del muro va en su propio bloque, con su diagrama.
                if lista != "muros":
                    self._fila_carga(mf, lista, datos, col)
                continue
            if col.tipo in ("articulacion", "vinculo") and etapa == "modelo":
                continue  # van en sus secciones, con íconos (U5)
            if col.tipo == "vinculo" and not en_base(mf, datos):
                continue
            if lista == "columnas" and col.clave == "seccion" and datos.get("tramos"):
                # Varios tramos (Idea 6): la sección se cambia en la ventana Columna.
                self.form.addRow(col.nombre, QLabel(texto_tramos(mf, id)))
                continue
            unidad = col.unidad(mf.longitud)
            if etapa == "lectura" or col.tipo in CALCULADAS:
                if carga:
                    continue
                texto = _TablaSuelta(self.estado, lista, mf)._texto(datos, col)
                if col.tipo == "punto" and (cruce := cruces.nombre(datos[col.clave])):
                    texto = f"{cruce} · {texto}"
                if col.tipo != "medidas" or not datos.get("tramos"):
                    self.form.addRow(col.nombre, QLabel(f"{texto} {unidad}" if texto else "—"))
            else:
                control = self._control(mf, lista, datos, col)
                if col.tipo == "punto" and isinstance(control, QLineEdit):
                    self._con_cruce(control, cruces.nombre(datos[col.clave]))
                self.form.addRow(col.nombre, con_unidad(control, unidad))
        if lista == "losas":
            self.form.addRow("Área", QLabel(f"{rotulos.coma(mf.area_losa(id), 2)} {mf.longitud}²"))
            if etapa == "cargas":
                self._cargas_losa(mf, datos)
        elif lista == "huecos":
            self.form.addRow("Área", QLabel(f"{rotulos.coma(area_hueco(datos), 2)} {mf.longitud}²"))
        elif lista == "columnas":
            self.form.addRow(
                "Altura", QLabel(f"{rotulos.coma(mf.altura_columna(id), 2)} {mf.longitud}")
            )
            if "pandeo" in datos:
                kx, ky = datos["pandeo"]
                self.form.addRow("Pandeo k (X · Y)", QLabel(f"{_corto(kx)} · {_corto(ky)}"))
            if "recubrimiento" in datos:
                self.form.addRow("Recubrimiento", QLabel(f"{_corto(datos['recubrimiento'])} mm"))
            self._punto_fijo(datos, editable=etapa == "modelo")
            if etapa == "modelo":
                # Idea 6: la definición completa va en su ventana emergente (zona 10).
                boton = QPushButton("Columna completa…")
                boton.setIcon(iconos.qicon("columnas", estilo.actual, 16, self.devicePixelRatioF()))
                boton.setToolTip(
                    "Tramos con su sección, vínculo en la base y datos para el diseño "
                    "(también con doble clic en la planta)"
                )
                boton.clicked.connect(lambda _=False, i=id: abrir_columna(self.estado, i, self))
                self.form.addRow(boton)
        if etapa == "modelo" and lista in ("columnas", "muros") and en_base(mf, datos):
            self._vinculo(mf, lista, datos)
        if etapa == "modelo" and lista in ("vigas", "columnas"):
            self._extremos(mf, lista, datos)
        if etapa == "cargas" and lista == "muros":
            self._empuje(mf, datos)
        if etapa == "cargas" and lista in ("vigas", "muros"):
            self._cargas_apoyo(mf, (lista, id))
        if etapa == "lectura":
            for titulo, filas in self.esfuerzos(lista, id) if self.esfuerzos else ():
                self._titulo_seccion(titulo)
                for nombre, valor in filas:
                    self.form.addRow(nombre, QLabel(valor))
            self.lbl_nota.setText(
                "Solo lectura. Para cambiar el elemento, volvé a Modelo; los resultados "
                "quedan desactualizados hasta que calcules de nuevo."
            )
        elif etapa == "cargas" and lista not in ("vigas", "muros", "losas"):
            self.lbl_nota.setText(
                "Sin cargas propias: las columnas reciben las cargas de las losas a través "
                "de las vigas y los muros."
            )
        else:
            self.lbl_nota.setText("Los cambios se deshacen con Ctrl+Z.")

    # -- vínculos y extremos (U5) ---------------------------------------------------
    def _segmentado(
        self,
        opciones: Iterable[tuple[_V, str, str]],
        actual: _V,
        al_elegir: Callable[[_V], object],
    ) -> QWidget:
        """Botones segmentados con ícono y nombre (como el vínculo de la ventana
        Columna): ``opciones`` es ``[(valor, nombre, ícono)]``."""
        botones = []
        for valor, nombre, icono in opciones:
            b = estilo.nombrado(QPushButton(nombre), "segmento")
            b.setCheckable(True)
            b.setIcon(iconos.qicon(icono, estilo.actual, 16, self.devicePixelRatioF()))
            b.setToolTip(nombre)
            b.setAccessibleName(nombre)
            b.setChecked(valor == actual)
            b.clicked.connect(lambda _=False, v=valor: al_elegir(v))
            botones.append(b)
        return Segmentado(botones)

    def _vinculo(self, mf: ModeloFisico, lista: str, datos: dict) -> None:
        """*Vínculo con la fundación* de una columna o un muro que arranca en la base:
        empotrado, articulado o elástico con sus seis resortes."""
        clave = (lista, datos["id"])
        pendiente = self._elastico_pendiente == clave and datos.get("apoyo") != "elastico"
        actual = "elastico" if pendiente else datos.get("apoyo", "empotrado")
        nombre = nombre_elemento(lista, datos)

        def elegir(valor: str) -> None:
            self._elastico_pendiente = None
            if valor == "elastico":
                if datos.get("apoyo") != "elastico":
                    # Los resortes se escriben antes de que el vínculo cambie.
                    self._elastico_pendiente = clave
                    self.actualizar()
                return
            nuevo = None if valor == "empotrado" else valor
            if nuevo == datos.get("apoyo"):
                return
            self.estado.aplicar(
                lambda m: m.editar(lista, datos["id"], apoyo=nuevo, resortes=None),
                f"Cambiar el vínculo de {nombre}",
            )

        self._titulo_seccion("Vínculo con la fundación")
        self.form.addRow(self._segmentado(VINCULOS, actual, elegir))
        if actual != "elastico":
            return
        resortes = list(datos.get("resortes") or [])
        caja = QWidget()
        g = QGridLayout(caja)
        g.setContentsMargins(0, 0, 0, 0)
        g.setHorizontalSpacing(6)
        g.setVerticalSpacing(4)
        campos: list[QLineEdit] = []

        def aplicar() -> None:
            try:
                valores = [_numero(c.text()) if c.text().strip() else 0.0 for c in campos]
            except ValueError:
                self.mostrar_error("Resortes: escribí números")
                return
            if any(v < 0 for v in valores):
                self.mostrar_error("Resortes: no pueden ser negativos")
                return
            if not any(valores):
                self.mostrar_error("Resortes: al menos uno tiene que ser mayor que cero")
                return
            if datos.get("apoyo") == "elastico" and valores == resortes:
                return
            self._elastico_pendiente = None
            self.estado.aplicar(
                lambda m: m.editar(lista, datos["id"], apoyo="elastico", resortes=valores),
                f"Cambiar los resortes de {nombre}",
            )

        for k, (simbolo, unidad) in enumerate(RESORTES):
            campo = QLineEdit(texto_exacto(resortes[k]) if resortes else "")
            campo.setPlaceholderText("0")
            campo.setAlignment(Qt.AlignmentFlag.AlignRight)
            campo.setAccessibleName(f"Resorte {simbolo} [{unidad}]")
            campo.setToolTip(f"Rigidez {simbolo} en ejes globales, en {unidad}")
            campo.editingFinished.connect(aplicar)
            campos.append(campo)
            g.addWidget(QLabel(simbolo), k, 0)
            g.addWidget(campo, k, 1)
            g.addWidget(estilo.nombrado(QLabel(unidad), "tenue"), k, 2)
        g.setColumnStretch(1, 1)
        self.form.addRow(caja)
        self._nota(
            "Resortes en ejes globales: traslaciones en kN/m y giros en kN·m/rad."
            + (" Escribí al menos uno para que el vínculo sea elástico." if pendiente else "")
        )

    def _extremos(self, mf: ModeloFisico, lista: str, datos: dict) -> None:
        """*Extremos* de una viga (con la columna donde apoya cada punta) o de una
        columna (base y cabeza): continuo o articulado."""
        nombre = nombre_elemento(lista, datos)
        self._titulo_seccion("Extremos")

        def poner(clave: str, articulado: bool, texto: str) -> None:
            nuevo = True if articulado else None
            if nuevo == datos.get(clave):
                return
            self.estado.aplicar(
                lambda m: m.editar(lista, datos["id"], **{clave: nuevo}),
                f"{'Articular' if articulado else 'Hacer continuo'} {texto} de {nombre}",
            )

        if lista == "vigas":
            cruces = cruces_de(mf)
            puntas = {k: cruces.nombre(datos[f"p{k}"]) for k in (1, 2)}
            filas = [
                (
                    f"articulada_p{k}",
                    f"Extremo {puntas[k] or k} · {apoyo_de_extremo(mf, datos, k)}",
                    f"el extremo {k}",
                    ("extremo_continuo", "extremo_articulado"),
                )
                for k in (1, 2)
            ]
        else:
            filas = [
                ("articulada_base", "Base", "la base", ("base_continua", "base_articulada")),
                (
                    "articulada_cabeza",
                    "Cabeza",
                    "la cabeza",
                    ("cabeza_continua", "cabeza_articulada"),
                ),
            ]
        for clave, etiqueta, texto, (ic_continuo, ic_articulado) in filas:
            opciones = (
                (False, EXTREMO_CONTINUO, ic_continuo),
                (True, EXTREMO_ARTICULADO, ic_articulado),
            )
            control = self._segmentado(
                opciones,
                bool(datos.get(clave)),
                partial(poner, clave, texto=texto),
            )
            self.form.addRow(QLabel(etiqueta))
            self.form.addRow(control)
        self._nota("Articulado libera la flexión en la cara del apoyo; el torsor se transmite.")
        if lista == "vigas":
            self._nota("También con la herramienta Articulación de la barra de dibujo.")

    def _punto_fijo(self, datos: dict, editable: bool) -> None:
        """*Punto fijo* de la columna (#144) y, si tiene varios tramos, *Alinear
        tramos*. Cambiar el punto fijo deja el punto donde está y acomoda la columna."""
        from .dibujo import NOMBRES_FIJO, llenar_fijos

        fijo = datos.get("fijo", "centro")
        alinear = datos.get("alinear", "fijo")
        textos_alinear = {"fijo": "Al punto fijo", "eje": "Al eje"}
        if not editable:
            self.form.addRow("Punto fijo", QLabel(NOMBRES_FIJO[fijo][1]))
            if datos.get("tramos"):
                self.form.addRow("Alinear tramos", QLabel(textos_alinear[alinear]))
            return
        id, nombre = datos["id"], nombre_elemento("columnas", datos)
        combo = QComboBox()
        llenar_fijos(combo)
        combo.setCurrentIndex(combo.findData(fijo))
        combo.setToolTip(
            "Punto de la sección que queda fijo al cambiar la sección o el ángulo; ahí "
            "llegan las vigas. También con los tiradores de la columna en la planta"
        )
        combo.activated.connect(lambda i: self.estado.poner_fijo(id, combo.itemData(i)))
        self.form.addRow("Punto fijo", combo)
        if datos.get("tramos"):
            alin = QComboBox()
            for clave, texto in textos_alinear.items():
                alin.addItem(texto, clave)
            alin.setCurrentIndex(alin.findData(alinear))
            alin.setToolTip(
                "Al punto fijo: la cara o la esquina fija sigue a plomo en todos los "
                "tramos. Al eje: los tramos de arriba se centran en el eje del de abajo"
            )

            def poner_alinear(i: int) -> None:
                v = alin.itemData(i)
                if v != alinear:
                    self.estado.aplicar(
                        lambda m: m.editar("columnas", id, alinear=None if v == "fijo" else v),
                        f"Alinear tramos de {nombre}",
                    )

            alin.activated.connect(poner_alinear)
            self.form.addRow("Alinear tramos", alin)

    def _varios(self, mf: ModeloFisico, elegidos: list[tuple[str, int]]) -> None:
        """Varios elementos elegidos (Idea 5, M3). Si son de un solo tipo, los datos que
        comparten se editan juntos en un Ctrl+Z; donde difieren dice «(varios)». La
        geometría y el nombre siguen siendo de cada uno."""
        listas = sorted({lista for lista, _ in elegidos}, key=list(TITULOS).index)
        n = len(elegidos)
        if len(listas) > 1:
            self.lbl_tipo.setText(f"{n} ELEMENTOS ELEGIDOS")
            cuenta = {lista: sum(1 for x, _ in elegidos if x == lista) for lista in listas}
            self.lbl_nombre.setText(
                ", ".join(f"{k} {TITULOS[lista].lower()}" for lista, k in cuenta.items())
            )
            self.lbl_nota.setText(
                "Para editarlos juntos, elegí elementos de un solo tipo. Supr los borra."
            )
            return
        lista = listas[0]
        ids = [id for _, id in elegidos]
        todos = [mf.elemento(lista, id) for id in ids]
        elegidas = "ELEGIDOS" if lista == "muros" else "ELEGIDAS"
        self.lbl_tipo.setText(f"{n} {TITULOS[lista].upper()} {elegidas}")
        nombres = [nombre_elemento(lista, d) for d in todos]
        self.lbl_nombre.setText(", ".join(nombres[:4]) + (" …" if n > 4 else ""))
        etapa = self.etapa
        for col in COLUMNAS[lista]:
            if col.tipo in COMPARTIDAS_NO or col.clave == "nombre":
                continue
            carga = col.clave in COLUMNAS_CARGA
            if (etapa == "modelo" and carga) or (etapa == "cargas" and not carga):
                continue
            if etapa == "lectura":
                continue
            control = self._control_varios(mf, lista, todos, col)
            self.form.addRow(col.nombre, con_unidad(control, col.unidad(mf.longitud)))
        if etapa == "lectura":
            self.lbl_nota.setText("Solo lectura. Elegí uno para ver sus esfuerzos.")
        else:
            self.lbl_nota.setText("Cambia todos a la vez; se deshace con un Ctrl+Z.")

    def _control_varios(self, mf: ModeloFisico, lista: str, todos: list[dict], col: Col) -> QWidget:
        modelo = _TablaSuelta(self.estado, lista, mf)
        textos = {modelo._texto(d, col) for d in todos}
        comun = textos.pop() if len(textos) == 1 else None
        ids = [d["id"] for d in todos]

        def aplicar(valor: object) -> None:
            try:
                nuevo = modelo.valor(col, todos[0], valor)
            except ValueError as e:
                self.mostrar_error(str(e))
                return
            if all(d.get(col.clave) == nuevo for d in todos):
                return
            self.estado.aplicar(
                lambda m: m.editar_varios(lista, ids, **cambios_de(col, nuevo)),
                f"Cambiar {col.nombre.lower()} de {len(ids)} {TITULOS[lista].lower()}",
            )

        opciones = modelo.opciones(col)
        if opciones:
            combo = QComboBox()
            if comun is None:
                combo.addItem(VARIOS)
            combo.addItems(opciones)
            combo.setCurrentText(comun if comun is not None else VARIOS)

            def elegido(_k: int) -> None:
                if combo.currentText() != VARIOS:
                    aplicar(combo.currentText())

            combo.activated.connect(elegido)
            return combo
        campo = QLineEdit(comun or "")
        if comun is None:
            campo.setPlaceholderText(VARIOS)
        campo.setProperty("clave", col.clave)
        if col.tipo in TIPOS_NUMERO:
            campo.setAlignment(Qt.AlignmentFlag.AlignRight)

        def terminado() -> None:
            if comun is None and not campo.text().strip():
                return  # sin escribir nada, cada uno queda con lo suyo
            aplicar(campo.text())

        campo.editingFinished.connect(terminado)
        return campo

    def _titulo_seccion(self, texto: str) -> None:
        etiqueta = estilo.nombrado(QLabel(texto.upper()), "seccion")
        etiqueta.setContentsMargins(0, 8, 0, 0)
        self.form.addRow(etiqueta)

    def _cargas_losa(self, mf: ModeloFisico, losa: dict) -> None:
        """Peso propio que resulta y, en los campos vacíos, las cargas que toma del piso."""
        q = mf.cargas_losa(losa["id"])
        piso = mf.elemento("pisos", losa["piso"])
        for clave, campo in self._campos_carga.items():
            campo.setPlaceholderText(f"piso: {_kn(piso.get(clave, 0.0), 2)}")
        self._nota("Vacía, toma la carga del piso. Además del peso propio.")
        self.form.addRow("Peso propio", QLabel(f"{_kn(q['peso_propio'], 2)} kN/m²"))
        r = self.estado.reparto()
        if losa["id"] not in r.repartidas:
            aviso = next((a for a in r.avisos if a.losa == losa["id"]), None)
            texto = estilo.nombrado(QLabel(aviso.texto if aviso else "Sin repartir"), "aviso")
            texto.setWordWrap(True)
            self.form.addRow(texto)

    def _carga_planta(self, mf: ModeloFisico, carga: dict) -> None:
        """Carga en planta (U19): caso, valor y puntos (editables en la etapa Cargas),
        largo o área, resultante, dónde cae y lo que recibe cada viga o muro."""
        forma = forma_carga(carga)
        self.lbl_tipo.setText(f"CARGA {TIPO_CARGA[forma].upper()}")
        editable = self.etapa == "cargas"
        unidad = UNIDAD_CARGA[forma]
        for col in COLUMNAS["cargas"]:
            if col.tipo in ("id", "forma", "calculado"):
                continue
            if col.tipo == "valor_fin" and forma != "lineal":
                continue
            titulo = {
                "valor": "q inicio" if forma == "lineal" else "P" if forma == "puntual" else "q",
                "valor_fin": "q fin",
            }.get(col.clave, col.titulo)
            if not editable:
                texto = _TablaSuelta(self.estado, "cargas", mf)._texto(carga, col)
                self.form.addRow(titulo, QLabel(texto or "—"))
                continue
            control = self._control(mf, "cargas", carga, col)
            if col.clave in ("valor", "valor_fin") and isinstance(control, QLineEdit):
                control.setFixedWidth(70)
                if col.clave == "valor_fin":
                    control.setPlaceholderText("= inicio")
                caja = QWidget()
                h = QHBoxLayout(caja)
                h.setContentsMargins(0, 0, 0, 0)
                h.setSpacing(6)
                h.addWidget(control)
                h.addWidget(estilo.nombrado(QLabel(unidad), "tenue"))
                h.addStretch()
                control = caja
            self.form.addRow(titulo, control)
        if forma != "puntual":
            self.form.addRow(
                "Largo" if forma == "lineal" else "Área", QLabel(medida_carga(mf, carga))
            )
        r = self.estado.reparto()
        total = resultante_carga(carga, METROS[mf.longitud])
        self.form.addRow("Resultante", QLabel(f"{_kn(total)} kN"))
        self.form.addRow("Sobre", QLabel(destino_carga(mf, r, carga)))
        self._titulo_seccion("Se reparte a")
        recibe = r.de_carga(carga["id"])
        for (lista, id), fuerza in sorted(recibe.items(), key=lambda x: -x[1]):
            self.form.addRow(
                nombre_elemento(lista, mf.elemento(lista, id)), _a_la_derecha(f"{_kn(fuerza)} kN")
            )
        sin = r.sin_repartir.get(carga["id"], 0.0)
        if sin:
            # Lo que no llega a ningún apoyo es un renglón más de la lista, en negativo,
            # como el rótulo de la planta.
            aviso = next((a for a in r.avisos_cargas if a.carga == carga["id"]), None)
            donde = (
                "Cae en una losa que no se reparte"
                if aviso is not None and aviso.motivo == "losa_sin_repartir"
                else "Cae fuera de las losas o en un hueco"
            )
            etiqueta = QLabel("Sin apoyo")
            etiqueta.setToolTip(donde)
            valor = _a_la_derecha(f"{_kn(sin)} kN")
            for e in (etiqueta, *valor.findChildren(QLabel)):
                e.setStyleSheet(f"color: {estilo.NEGATIVO};")
            self.form.addRow(etiqueta, valor)
        etiqueta = QLabel("<b>Total</b>")
        self.form.addRow(etiqueta, _a_la_derecha(f"<b>{_kn(math.fsum(recibe.values()))} kN</b>"))
        if editable:
            self.lbl_nota.setText(
                "Equilibrio exacto: lo que reciben las vigas y los muros, más lo que no "
                "llega a ningún apoyo, es la resultante. Los cambios se deshacen con Ctrl+Z."
            )
        else:
            self.lbl_nota.setText("Las cargas en planta se cambian en la etapa Cargas.")

    def _cargas_apoyo(self, mf: ModeloFisico, apoyo: tuple[str, int]) -> None:
        """Lo que recibe de las losas y de las cargas en planta: diagrama del caso que
        se ve y, por caso, la resultante y la carga máxima."""
        r = self.estado.reparto()
        self._titulo_seccion("Cargas que recibe")
        puntuales = r.puntuales_de(apoyo)
        if not r.de(apoyo) and not puntuales:
            self.form.addRow(estilo.nombrado(QLabel("No recibe cargas de losas."), "tenue"))
            return
        el = mf.elemento(*apoyo)
        largo = math.dist(el["p1"], el["p2"])
        caso = self.estado.caso if self.estado.caso not in LATERALES else "total"
        casos = CASOS if caso == "total" else (caso,)
        fuerzas = [(f.s, math.fsum(f.cargas[c] for c in casos)) for f in puntuales]
        self.form.addRow(
            DiagramaCarga(
                diagrama(r, apoyo, caso) if r.de(apoyo) else [],
                largo,
                mf.longitud,
                [x for x in fuerzas if x[1]],
            )
        )
        tabla = QWidget()
        g = QGridLayout(tabla)
        g.setContentsMargins(0, 0, 0, 0)
        g.setHorizontalSpacing(10)
        g.setVerticalSpacing(3)
        for k, titulo in enumerate(("", "kN", "máx kN/m")):
            g.addWidget(estilo.nombrado(QLabel(titulo), "tenue"), 0, k, Qt.AlignmentFlag.AlignRight)
        for fila, c in enumerate((*casos_con_carga(r), "total"), start=1):
            qmax = max((q for _, q in diagrama(r, apoyo, c)), default=0.0)
            celdas = (
                CASOS_VISTA[c] if c != "total" else "Total",
                _kn(resultante(r, apoyo, c)),
                _kn(qmax, 2),
            )
            for k, texto in enumerate(celdas):
                etiqueta = QLabel(texto)
                if c == caso:
                    etiqueta.setStyleSheet(f"color: {estilo.ACENTO}; font-weight: 600;")
                g.addWidget(
                    etiqueta,
                    fila,
                    k,
                    Qt.AlignmentFlag.AlignLeft if k == 0 else Qt.AlignmentFlag.AlignRight,
                )
        self.form.addRow(tabla)
        area = r.area_tributaria(apoyo)
        self.form.addRow("Área tributaria", QLabel(f"{rotulos.coma(area, 2)} {mf.longitud}²"))

    def _piso(self, mf: ModeloFisico) -> None:
        piso = self.estado.piso
        self.lbl_tipo.setText("PLANTA")
        if piso is None:
            self.lbl_nombre.setText("Sin pisos")
            self.lbl_nota.setText(
                "Agregá el primer piso en el gestor de plantas o en la tabla Pisos."
            )
            return
        p = mf.elemento("pisos", piso)
        self.lbl_nombre.setText(p["nombre"])
        self.form.addRow("Nivel", QLabel(f"{rotulos.nivel(p['nivel'])} {mf.longitud}"))
        abajo = mf.piso_de_abajo(piso)
        if abajo is not None:
            h = p["nivel"] - mf.nivel(abajo)
            self.form.addRow("Entrepiso", QLabel(f"{rotulos.coma(h, 2)} {mf.longitud}"))
        for lista, v in mf.en_piso(piso).items():
            if lista != "cargas" or self.etapa == "cargas":
                self.form.addRow(TITULOS[lista], QLabel(str(len(v))))
        if self.etapa != "cargas":
            self.lbl_nota.setText(
                "Hacé clic en un elemento de la planta para ver sus datos."
                if self.etapa == "lectura"
                else "Hacé clic en un elemento de la planta para ver y cambiar sus datos."
            )
            return
        norma = self.estado.norma_cargas()
        self._campos_carga = {}
        self._titulo_seccion(f"Cargas de las losas · {norma}")
        for col in COLUMNAS["pisos"]:
            if col.clave in formato_fisico.CARGAS_SUPERFICIE:
                self._fila_carga(mf, "pisos", p, col)
        self._nota("Además del peso propio. Una losa puede tener las suyas.")
        self._titulo_seccion(f"Viento · {norma} {normas.cita_caso(norma, 'W')}".strip())
        for col in COLUMNAS["pisos"]:
            if col.clave == "viento":
                self._fila_carga(mf, "pisos", p, col)
        self._nota(
            "Fuerza del piso en el centro de su diafragma; se combina en los dos sentidos. "
            "Las presiones de la norma y la torsión accidental llegan más adelante (#80)."
        )
        from ..idealizacion import casos_de
        from ..idealizacion import combinaciones as generar

        casos = casos_de(mf)
        cita = normas.cita_caso(norma, "combinaciones")
        self._titulo_seccion("Combinaciones")
        self._nota(
            f"{len(generar(norma, casos))} de resistencia con {', '.join(casos)} ({norma} {cita})."
        )
        self.lbl_nota.setText("Hacé clic en una losa, una viga o un muro para ver sus cargas.")

    def _nota(self, texto: str) -> None:
        nota = estilo.nombrado(QLabel(texto), "tenue")
        nota.setWordWrap(True)
        self.form.addRow(nota)

    def _fila_carga(self, mf: ModeloFisico, lista: str, datos: dict, col: Col) -> QLineEdit:
        """Una fila de carga de la etapa Cargas: símbolo y nombre del caso, campo, unidad
        y el artículo de la norma de cargas que lo define (#150)."""
        simbolo, nombre, tipo, unidad = campo_carga(col)
        norma = self.estado.norma_cargas()
        cita = normas.cita_caso(norma, tipo)
        ayuda = f"{NOMBRE_TIPO[tipo]} ({simbolo}) · {norma} {cita}".strip()
        caja = QWidget()
        h = QHBoxLayout(caja)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(4)
        campo = self._control(mf, lista, datos, col)
        if not isinstance(campo, QLineEdit):
            raise TypeError(f"la carga {col.clave!r} se edita con un campo de texto")
        campo.setPlaceholderText("0")
        campo.setFixedWidth(56)
        campo.setAccessibleName(f"{nombre} ({simbolo})")
        h.addWidget(campo)
        medida = estilo.nombrado(QLabel(unidad), "tenue")
        medida.setContentsMargins(3, 0, 0, 0)
        h.addWidget(medida)
        h.addStretch()
        if cita and tipo not in ("W", "H"):  # el viento y el empuje la llevan en su título
            articulo = estilo.nombrado(QLabel(cita), "tenue")
            articulo.setStyleSheet("font-size: 8pt;")
            h.addWidget(articulo)
        caja.setToolTip(ayuda)
        etiqueta = QLabel(f"<b>{simbolo}</b>&nbsp;&nbsp;{nombre}")
        etiqueta.setToolTip(ayuda)
        self.form.addRow(etiqueta, caja)
        self._campos_carga[col.clave] = campo
        return campo

    def _empuje(self, mf: ModeloFisico, muro: dict) -> None:
        """Empuje de suelo del muro (caso ``H``): presión en la cabeza y en la base, lado
        del suelo y su diagrama en corte."""
        norma = self.estado.norma_cargas()
        self._titulo_seccion(f"Empuje de suelo (H) · {norma} {normas.cita_caso(norma, 'H')}")
        for col in COLUMNAS["muros"]:
            if col.tipo == "empuje":
                self._fila_carga(mf, "muros", muro, col)
        lado = next(c for c in COLUMNAS["muros"] if c.tipo == "lado")
        combo = self._control(mf, "muros", muro, lado)
        combo.setToolTip("Lado del suelo, mirando el muro de su punto 1 a su punto 2")
        combo.setEnabled(bool(muro.get("empuje")))
        self.form.addRow(lado.nombre, combo)
        empuje = muro.get("empuje")
        if empuje and any(empuje):
            self.form.addRow(
                DiagramaEmpuje(empuje, mf.nivel(muro["hasta"]), mf.nivel(muro["desde"]))
            )
        cita = normas.cita_caso(norma, "combinaciones")
        self._nota(
            "Presión lineal entre la cabeza y la base. Se combina con 1,6 H cuando suma y "
            f"con 0,9 H cuando se opone ({norma} {cita})."
        )

    @staticmethod
    def _con_cruce(campo: QLineEdit, cruce: str) -> None:
        """El cruce de ejes («A-1») en gris a la izquierda del campo, como en los planos."""
        campo.setToolTip("Escribí x ; y o el cruce de dos ejes, por ejemplo A-1")
        if not cruce:
            return
        etiqueta = estilo.nombrado(QLabel(cruce, campo), "tenue")
        etiqueta.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        ancho = etiqueta.sizeHint().width()
        etiqueta.setGeometry(8, 0, ancho, campo.sizeHint().height())
        campo.setTextMargins(ancho + 6, 0, 0, 0)

    @staticmethod
    def _lista(mf: ModeloFisico, col: Col, opciones: list[str]) -> Lista:
        """Desplegable con el dato que distingue a cada opción: las medidas de la sección,
        la resistencia del material o el nivel del piso."""
        combo = Lista()
        datos: dict[str, str] = {}
        if col.tipo == "seccion":
            datos = {s["nombre"]: f"{medidas_seccion(s)} cm" for s in mf.lista("secciones")}
        elif col.tipo == "material":
            for m in mf.lista("materiales"):
                simbolo, clave = ("f'c", "fc") if m["tipo"] == "hormigon" else ("fy", "fy")
                if m.get(clave):
                    datos[m["nombre"]] = f"{simbolo} {_corto(m[clave])} MPa"
        elif col.tipo == "piso":
            datos = {
                p["nombre"]: f"{rotulos.nivel(p['nivel'])} {mf.longitud}" for p in mf.lista("pisos")
            }
        for texto in opciones:
            combo.agregar(texto, dato=datos.get(texto, ""))
        return combo

    def _control(self, mf: ModeloFisico, lista: str, datos: dict, col: Col) -> QWidget:
        modelo = _TablaSuelta(self.estado, lista, mf)
        texto = modelo._texto(datos, col)

        def aplicar(valor: object) -> None:
            try:
                nuevo = modelo.valor(col, datos, valor)
            except ValueError as e:
                self.mostrar_error(str(e))
                return
            if cambia(col, datos, nuevo):
                self.estado.aplicar(
                    lambda m: m.editar(lista, datos["id"], **cambios_de(col, nuevo)),
                    f"Cambiar {col.nombre.lower()} de {nombre_elemento(lista, datos)}",
                )

        opciones = modelo.opciones(col)
        if opciones:
            combo = self._lista(mf, col, opciones)
            combo.setCurrentText(texto)
            combo.activated.connect(lambda _k: aplicar(combo.currentText()))
            return combo
        campo = QLineEdit(texto)
        campo.setProperty("clave", col.clave)
        if col.tipo in TIPOS_NUMERO:
            campo.setAlignment(Qt.AlignmentFlag.AlignRight)
        campo.editingFinished.connect(lambda: aplicar(campo.text()))
        return campo


def con_unidad(control: QWidget, unidad: str) -> QWidget:
    """``control`` con su unidad en gris a la derecha."""
    if not unidad:
        return control
    caja = QWidget()
    h = QHBoxLayout(caja)
    h.setContentsMargins(0, 0, 0, 0)
    h.setSpacing(6)
    h.addWidget(control, 1)
    h.addWidget(estilo.nombrado(QLabel(unidad), "tenue"))
    return caja


def _flecha(p: QPainter, a: QPointF, b: QPointF, color: QColor, ancho: float, punta: float) -> None:
    """Flecha de ``a`` a ``b`` con la punta llena en ``b``."""
    p.setPen(QPen(color, ancho))
    p.drawLine(a, b)
    largo = math.hypot(b.x() - a.x(), b.y() - a.y())
    if largo == 0:
        return
    ux, uy = (b.x() - a.x()) / largo, (b.y() - a.y()) / largo
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(color)
    base = QPointF(b.x() - punta * ux, b.y() - punta * uy)
    lado = QPointF(0.4 * punta * uy, -0.4 * punta * ux)
    p.drawPolygon(QPolygonF([b, base + lado, base - lado]))


def _centro_de_masa(p: QPainter, c: QPointF, r: float) -> None:
    """Símbolo de centro de masa: círculo con dos cuartos llenos."""
    caja = QRectF(c.x() - r, c.y() - r, 2 * r, 2 * r)
    p.setPen(QPen(QColor(estilo.TEXTO), 1.2))
    p.setBrush(QColor(estilo.PANEL))
    p.drawEllipse(caja)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(estilo.TEXTO))
    p.drawPie(caja, 0, 90 * 16)
    p.drawPie(caja, 180 * 16, 90 * 16)


def _rotulo(
    p: QPainter, centro: QPointF, texto: str, fuente: QFont, borde: QColor | None = None
) -> None:
    """Texto con fondo y borde; deja la letra de ``p`` como estaba."""
    anterior = p.font()
    p.setFont(fuente)
    r = QRectF(0, 0, p.fontMetrics().horizontalAdvance(texto) + 10, 17)
    r.moveCenter(centro)
    p.setPen(QPen(borde if borde is not None else QColor(estilo.BORDE), 1))
    p.setBrush(QColor(estilo.PANEL))
    p.drawRoundedRect(r, 3, 3)
    p.setPen(QColor(estilo.TEXTO))
    p.drawText(r, Qt.AlignmentFlag.AlignCenter, texto)
    p.setFont(anterior)


class DiagramaEmpuje(QWidget):
    """Empuje de suelo en el alto del muro, en corte: el suelo a la izquierda, la
    presión trapecial de la cabeza a la base y flechas hacia el muro."""

    def __init__(self, empuje: list[float], z_cabeza: float, z_base: float) -> None:
        super().__init__()
        self.cabeza, self.base = (abs(x) for x in empuje)
        self.z_cabeza, self.z_base = z_cabeza, z_base
        self.setMinimumHeight(170)

    def paintEvent(self, _evento: QPaintEvent) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        texto = QColor(estilo.TEXTO)
        w, h = self.width(), self.height()
        x0, y0, y1 = w * 0.62, 14.0, h - 26.0
        p.setPen(QPen(QColor(estilo.ESTRUCTURA), 1.2))
        p.setBrush(QColor(estilo.BORDE))
        p.drawRect(QRectF(x0, y0, 10, y1 - y0))
        p.setFont(QFont(self.font().family(), 8))
        escala = (w * 0.42) / max(self.cabeza, self.base)
        a = QPointF(x0 - escala * self.cabeza, y0)
        b = QPointF(x0 - escala * self.base, y1)
        relleno = QColor(texto)
        relleno.setAlphaF(0.08)
        p.setPen(QPen(texto, 1.1))
        p.setBrush(relleno)
        p.drawPolygon(QPolygonF([QPointF(x0, y0), a, b, QPointF(x0, y1)]))
        for k in range(7):
            s_ = k / 6
            y = y0 + s_ * (y1 - y0)
            xa = x0 - escala * (self.cabeza + s_ * (self.base - self.cabeza))
            if x0 - xa >= 8:
                _flecha(p, QPointF(xa, y), QPointF(x0 - 1, y), texto, 1.1, 6)
        p.setPen(QColor(estilo.TEXTO_2))
        cabeza = _kn(self.cabeza, 1)
        ancho = p.fontMetrics().horizontalAdvance(cabeza)
        p.drawText(QPointF(min(a.x(), x0) - ancho - 4, y0 + 4), cabeza)
        p.drawText(QPointF(b.x() - 4, y1 + 14), f"{_kn(self.base, 1)} kN/m²")
        p.drawText(QPointF(x0 + 16, y0 + 10), _nivel(self.z_cabeza))
        p.drawText(QPointF(x0 + 16, y1), _nivel(self.z_base))
        p.end()


class DiagramaCarga(QWidget):
    """Carga lineal sobre una viga o un muro, a lo largo de su eje (p1 a la izquierda),
    y las fuerzas concentradas de las cargas en planta (U19) como flechas."""

    def __init__(
        self,
        puntos: list[tuple],
        largo: float,
        longitud: str,
        fuerzas: Sequence[tuple[float, float]] = (),
    ) -> None:
        super().__init__()
        self.puntos, self.largo, self.longitud = puntos, largo, longitud
        #: ``(abscisa, fuerza en kN)`` de cada fuerza concentrada.
        self.fuerzas = list(fuerzas)
        self.setMinimumHeight(124 if self.fuerzas else 96)

    def paintEvent(self, _evento: QPaintEvent) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        f = QFont(self.font().family(), 8)
        p.setFont(f)
        # Con fuerzas concentradas, sus valores van en una franja debajo del máximo.
        franja = 28 if self.fuerzas else 0
        izq, der, arriba, abajo = 4, self.width() - 4, 18 + franja, self.height() - 18
        qmax = max((q for _, q in self.puntos), default=0.0) or 1.0

        def a_px(s: float, q: float) -> QPointF:
            return QPointF(izq + (der - izq) * s / self.largo, abajo - (abajo - arriba) * q / qmax)

        relleno = QColor(estilo.ACENTO)
        relleno.setAlphaF(0.16)
        if self.puntos:
            poli = [a_px(self.puntos[0][0], 0.0), *(a_px(s, q) for s, q in self.puntos)]
            poli.append(a_px(self.puntos[-1][0], 0.0))
            p.setPen(QPen(QColor(estilo.ACENTO), 1.5))
            p.setBrush(relleno)
            p.drawPolygon(QPolygonF(poli))
        ultimo, fila = -math.inf, 0
        for s, fuerza in sorted(self.fuerzas):
            # Fuerza concentrada: flecha hasta la viga, con su valor a la derecha de la
            # cola; si dos valores no entran uno al lado del otro, el segundo baja.
            x = a_px(s, 0.0).x()
            fila = 1 - fila if x - ultimo < 64 else 0
            ultimo = x
            y = arriba - franja + 4 + 13 * fila
            _flecha(p, QPointF(x, y + 2), QPointF(x, abajo - 1), QColor(estilo.TEXTO), 1.4, 7)
            p.setPen(QColor(estilo.TEXTO))
            texto = f"{_kn(fuerza)} kN"
            if x + 70 > der:
                p.drawText(QRectF(x - 74, y - 6, 70, 14), Qt.AlignmentFlag.AlignRight, texto)
            else:
                p.drawText(QRectF(x + 4, y - 6, 70, 14), Qt.AlignmentFlag.AlignLeft, texto)
        # La viga y sus extremos.
        p.setPen(QPen(QColor(estilo.ESTRUCTURA), 2))
        p.drawLine(QPointF(izq, abajo), QPointF(der, abajo))
        p.setPen(QColor(estilo.TEXTO_3))
        p.drawText(QRectF(izq, abajo + 2, 60, 14), Qt.AlignmentFlag.AlignLeft, "0")
        p.drawText(
            QRectF(der - 80, abajo + 2, 80, 14),
            Qt.AlignmentFlag.AlignRight,
            f"{_n(self.largo)} {self.longitud}",
        )
        if not self.puntos:
            return
        s_max, q_max = max(self.puntos, key=lambda x: x[1])
        cima = a_px(s_max, q_max)
        p.setPen(QColor(estilo.ACENTO))
        p.drawText(
            QRectF(cima.x() - 60, arriba - franja - 17, 120, 14),
            Qt.AlignmentFlag.AlignCenter,
            f"{_kn(q_max, 2)} kN/m",
        )


def _a_la_derecha(texto: str) -> QWidget:
    """Un valor alineado a la derecha de su fila de Propiedades (P7)."""
    caja = QWidget()
    h = QHBoxLayout(caja)
    h.setContentsMargins(0, 0, 0, 0)
    h.addStretch()
    h.addWidget(QLabel(texto))
    return caja


class _TablaSuelta(TablaFisico):
    """Las conversiones de :class:`TablaFisico` sin conectarse a la sesión."""

    def __init__(self, estado: EstadoEdificio, lista: str, mf: ModeloFisico) -> None:
        QAbstractTableModel.__init__(self)
        self.estado = estado
        self.lista = lista
        self.columnas = COLUMNAS[lista]
        self._filas = []
        self._poner_modelo(mf)


# --- Gestor de plantas ------------------------------------------------------------------


def _caja(titulo: str, contenido: QLayout) -> QWidget:
    w = QWidget()
    c = QVBoxLayout(w)
    c.setContentsMargins(0, 0, 0, 0)
    c.setSpacing(6)
    c.addWidget(estilo.nombrado(QLabel(titulo.upper()), "seccion"))
    caja = estilo.nombrado(QWidget(), "caja_ajustes")
    caja.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
    kc = QVBoxLayout(caja)
    kc.setContentsMargins(14, 12, 14, 12)
    kc.addLayout(contenido)
    c.addWidget(caja)
    return w


class GestorPlantas(QDialog):
    """Agregar, editar, quitar y copiar plantas sobre una copia del modelo físico.

    *Aceptar* aplica todo junto (un solo Ctrl+Z lo deshace); *Cancelar* lo descarta."""

    def __init__(self, estado: EstadoEdificio, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.estado = estado
        self.mf = estado.modelo()
        self.cambios = 0
        self.setWindowTitle("Plantas")
        self.resize(980, 600)
        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(0, 0, 0, 0)
        raiz.setSpacing(0)

        cabecera = estilo.nombrado(QWidget(), "barra")
        cabecera.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        c = QHBoxLayout(cabecera)
        c.setContentsMargins(16, 10, 16, 10)
        c.addWidget(estilo.nombrado(QLabel("Plantas"), "titulo"))
        c.addWidget(estilo.nombrado(QLabel(estado.sesion.titulo), "tenue"))
        c.addStretch()
        raiz.addWidget(cabecera)

        medio = QHBoxLayout()
        medio.setContentsMargins(16, 14, 16, 14)
        medio.setSpacing(18)
        izq = QVBoxLayout()
        izq.setSpacing(8)
        izq.addWidget(
            estilo.nombrado(
                QLabel("De arriba hacia abajo. El nivel es la cara superior de la losa."), "tenue"
            )
        )
        self.tabla = QTableWidget(0, 4)
        self.tabla.setHorizontalHeaderLabels(
            [
                "Planta",
                f"Nivel [{self.mf.longitud}]",
                f"Entrepiso [{self.mf.longitud}]",
                "Elementos",
            ]
        )
        self.tabla.verticalHeader().hide()
        self.tabla.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.tabla.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.tabla.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        cab = self.tabla.horizontalHeader()
        cab.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for j in (1, 2, 3):
            cab.setSectionResizeMode(j, QHeaderView.ResizeMode.ResizeToContents)
        self.tabla.itemSelectionChanged.connect(self._elegida)
        izq.addWidget(self.tabla, 1)
        botones = QHBoxLayout()
        self.b_arriba = QPushButton("Agregar arriba")
        self.b_abajo = QPushButton("Agregar abajo")
        self.b_quitar = estilo.nombrado(QPushButton("Quitar planta"), "peligro")
        self.b_arriba.clicked.connect(lambda: self.agregar(arriba=True))
        self.b_abajo.clicked.connect(lambda: self.agregar(arriba=False))
        self.b_quitar.clicked.connect(self.quitar)
        botones.addWidget(self.b_arriba)
        botones.addWidget(self.b_abajo)
        botones.addStretch()
        botones.addWidget(self.b_quitar)
        izq.addLayout(botones)
        medio.addLayout(izq, 3)

        der = QVBoxLayout()
        der.setSpacing(14)
        f = QFormLayout()
        f.setHorizontalSpacing(14)
        f.setVerticalSpacing(8)
        self.e_nombre = QLineEdit()
        self.e_nombre.editingFinished.connect(self._nombre)
        self.e_nivel = self._numero()
        self.e_nivel.editingFinished.connect(self._nivel)
        self.e_entrepiso = self._numero()
        self.e_entrepiso.setMinimum(0.01)
        self.e_entrepiso.editingFinished.connect(self._entrepiso)
        self.c_mover = QCheckBox("Mover las plantas de arriba con el nuevo entrepiso")
        self.c_mover.setChecked(True)
        f.addRow("Nombre", self.e_nombre)
        f.addRow("Nivel", self.e_nivel)
        f.addRow("Altura de entrepiso", self.e_entrepiso)
        f.addRow("", self.c_mover)
        der.addWidget(_caja("Planta elegida", f))

        g = QGridLayout()
        g.setHorizontalSpacing(14)
        g.setVerticalSpacing(8)
        g.addWidget(QLabel("Copiar de"), 0, 0)
        self.c_origen = QComboBox()
        self.c_origen.currentIndexChanged.connect(self._destinos)
        g.addWidget(self.c_origen, 0, 1, 1, 3)
        g.addWidget(QLabel("Qué"), 1, 0)
        self.c_que: dict[str, QCheckBox] = {}
        for k, lista in enumerate(ELEMENTOS):
            b = QCheckBox(TITULOS[lista])
            b.setChecked(lista != "muros")
            b.toggled.connect(self._boton_copiar)
            self.c_que[lista] = b
            g.addWidget(b, 1 + k // 3, 1 + k % 3)
        g.addWidget(QLabel("A las plantas"), 3, 0)
        self.caja_destinos = QGridLayout()
        self.caja_destinos.setHorizontalSpacing(14)
        g.addLayout(self.caja_destinos, 3, 1, 1, 3)
        self.c_destinos: dict[int, QCheckBox] = {}
        nota = estilo.nombrado(
            QLabel(
                "Las columnas y los muros copiados van del piso de abajo al de destino. Lo que "
                "ya hay en el destino se conserva."
            ),
            "tenue",
        )
        nota.setWordWrap(True)
        g.addWidget(nota, 4, 0, 1, 4)
        fila = QHBoxLayout()
        self.lbl_copia = estilo.nombrado(QLabel(), "tenue")
        fila.addWidget(self.lbl_copia)
        fila.addStretch()
        self.b_copiar = QPushButton("Copiar")
        self.b_copiar.clicked.connect(self.copiar)
        fila.addWidget(self.b_copiar)
        g.addLayout(fila, 5, 0, 1, 4)
        der.addWidget(_caja("Copiar elementos", g))
        self.lbl_error = estilo.nombrado(QLabel(), "aviso")
        self.lbl_error.setWordWrap(True)
        self.lbl_error.hide()
        der.addWidget(self.lbl_error)
        der.addStretch()
        medio.addLayout(der, 2)
        raiz.addLayout(medio, 1)

        pie = estilo.nombrado(QWidget(), "pie_ajustes")
        pie.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        p = QHBoxLayout(pie)
        p.setContentsMargins(16, 10, 16, 10)
        p.addWidget(
            estilo.nombrado(
                QLabel("Los cambios se aplican al aceptar y se deshacen con Ctrl+Z."), "tenue"
            )
        )
        p.addStretch()
        cancelar = estilo.nombrado(QPushButton("Cancelar"), "fantasma")
        aceptar = estilo.nombrado(QPushButton("Aceptar"), "primario")
        cancelar.clicked.connect(self.reject)
        aceptar.clicked.connect(self.accept)
        p.addWidget(cancelar)
        p.addWidget(aceptar)
        raiz.addWidget(pie)
        self.elegida: int | None = estado.piso if estado.piso in self._ids() else None
        self._llenar()

    @staticmethod
    def _numero() -> QDoubleSpinBox:
        s = QDoubleSpinBox()
        s.setDecimals(2)
        s.setRange(-1000.0, 10000.0)
        return s

    def _ids(self) -> list[int]:
        return [p["id"] for p in reversed(self.mf.pisos_ordenados())]

    # -- contenido --------------------------------------------------------------------
    def _llenar(self) -> None:
        pisos = list(reversed(self.mf.pisos_ordenados()))
        if self.elegida not in [p["id"] for p in pisos]:
            self.elegida = pisos[0]["id"] if pisos else None
        self.tabla.blockSignals(True)
        self.tabla.setRowCount(len(pisos))
        for k, piso in enumerate(pisos):
            abajo = self.mf.piso_de_abajo(piso["id"])
            entrepiso = "—" if abajo is None else _n(piso["nivel"] - self.mf.nivel(abajo))
            valores = (
                piso["nombre"],
                _nivel(piso["nivel"]),
                entrepiso,
                str(self.mf.elementos_en_piso(piso["id"])),
            )
            for j, v in enumerate(valores):
                item = QTableWidgetItem(v)
                if j:
                    item.setTextAlignment(
                        Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
                    )
                self.tabla.setItem(k, j, item)
            if piso["id"] == self.elegida:
                self.tabla.selectRow(k)
        self.tabla.blockSignals(False)
        self.c_origen.blockSignals(True)
        origen = self.c_origen.currentData()
        self.c_origen.clear()
        for piso in pisos:
            self.c_origen.addItem(
                f"{piso['nombre']} · {_nivel(piso['nivel'])} {self.mf.longitud}", piso["id"]
            )
        k = self.c_origen.findData(origen if origen is not None else self.elegida)
        self.c_origen.setCurrentIndex(max(k, 0))
        self.c_origen.blockSignals(False)
        self._destinos()
        self._planta_elegida()

    def _planta_elegida(self) -> None:
        elegida = self.elegida
        hay = elegida is not None
        for w in (self.e_nombre, self.e_nivel, self.e_entrepiso, self.c_mover, self.b_quitar):
            w.setEnabled(hay)
        if elegida is None:
            self.e_nombre.clear()
            return
        piso = self.mf.elemento("pisos", elegida)
        self.e_nombre.setText(piso["nombre"])
        self.e_nivel.setValue(piso["nivel"])
        abajo = self.mf.piso_de_abajo(elegida)
        self.e_entrepiso.setEnabled(abajo is not None)
        self.e_entrepiso.setValue(
            piso["nivel"] - self.mf.nivel(abajo) if abajo is not None else 0.01
        )

    def _destinos(self) -> None:
        while self.caja_destinos.count():
            item = self.caja_destinos.takeAt(0)
            w = item.widget() if item is not None else None
            if w is not None:
                w.deleteLater()
        self.c_destinos.clear()
        origen = self.c_origen.currentData()
        otros = [p for p in reversed(self.mf.pisos_ordenados()) if p["id"] != origen]
        for k, piso in enumerate(reversed(otros)):
            b = QCheckBox(piso["nombre"])
            b.toggled.connect(self._boton_copiar)
            self.c_destinos[piso["id"]] = b
            self.caja_destinos.addWidget(b, k // 2, k % 2)
        self._boton_copiar()

    def _boton_copiar(self) -> None:
        n = sum(b.isChecked() for b in self.c_destinos.values())
        hay_que = any(b.isChecked() for b in self.c_que.values())
        self.b_copiar.setText(f"Copiar a {n} planta{'s' if n != 1 else ''}" if n else "Copiar")
        self.b_copiar.setEnabled(bool(n and hay_que))

    def _elegida(self) -> None:
        filas = self.tabla.selectionModel().selectedRows()
        if filas:
            self.elegida = self._ids()[filas[0].row()]
            self._planta_elegida()

    # -- cambios ----------------------------------------------------------------------
    def _probar(self, cambio: Callable[[ModeloFisico], _V]) -> _V | None:
        copia = ModeloFisico.desde_json(self.mf.a_json())
        try:
            resultado = cambio(copia)
        except (FormatoError, KeyError, ValueError) as e:
            self.lbl_error.setText(str(e).strip("'\""))
            self.lbl_error.show()
            self._planta_elegida()
            return None
        self.lbl_error.hide()
        self.mf = copia
        self.cambios += 1
        self._llenar()
        return resultado

    def agregar(self, arriba: bool) -> None:
        pisos = self.mf.pisos_ordenados()
        if not pisos:
            self.elegida = self._probar(lambda m: m.agregar_piso("Planta baja", 0.0)) or None
            self._llenar()
            return
        ref = self.elegida if self.elegida is not None else pisos[-1]["id"]
        nivel_ref = self.mf.nivel(ref)
        abajo = self.mf.piso_de_abajo(ref)
        altura = nivel_ref - self.mf.nivel(abajo) if abajo is not None else 3.0
        orden = [p["id"] for p in pisos]
        k = orden.index(ref)

        def cambio(m: ModeloFisico) -> int:
            nombre = _nombre_libre(m, "pisos", "Piso")
            if arriba:
                # Las plantas de arriba suben una altura de entrepiso para hacer lugar.
                for otro in reversed(orden[k + 1 :]):
                    m.editar("pisos", otro, nivel=m.nivel(otro) + altura)
                return m.agregar_piso(nombre, nivel_ref + altura)
            if k == 0:
                return m.agregar_piso(nombre, nivel_ref - altura)
            # Entre dos plantas: la elegida y las de arriba suben para hacer lugar.
            for otro in reversed(orden[k:]):
                m.editar("pisos", otro, nivel=m.nivel(otro) + altura)
            return m.agregar_piso(nombre, nivel_ref)

        nuevo = self._probar(cambio)
        if nuevo is not None:
            self.elegida = nuevo
            self._llenar()

    def quitar(self) -> None:
        elegida = self.elegida
        if elegida is None:
            return
        n = self.mf.elementos_en_piso(elegida) + sum(
            1
            for lista in ("columnas", "muros")
            for el in self.mf.lista(lista)
            if el["desde"] == elegida
        )
        if n and not self.confirmar(n):
            return
        self._probar(lambda m: m.quitar_piso(elegida))

    def confirmar(self, n: int) -> bool:
        if self.elegida is None:
            raise LookupError("No hay planta elegida para quitar")
        nombre = self.mf.elemento("pisos", self.elegida)["nombre"]
        r = avisos.pregunta(
            self,
            "Quitar planta",
            f"{nombre} tiene {n} elementos que la usan. Se quitan junto con la planta. ¿Seguir?",
        )
        return r == QMessageBox.StandardButton.Yes

    def _nombre(self) -> None:
        texto = self.e_nombre.text().strip()
        elegida = self.elegida
        if elegida is not None and texto and texto != self.mf.elemento("pisos", elegida)["nombre"]:
            self._probar(lambda m: m.editar("pisos", elegida, nombre=texto))

    def _nivel(self) -> None:
        elegida = self.elegida
        if elegida is None or self.e_nivel.value() == self.mf.nivel(elegida):
            return
        valor, mover = self.e_nivel.value(), self.c_mover.isChecked()
        self._probar(lambda m: m.cambiar_nivel(elegida, valor, mover_arriba=mover))

    def _entrepiso(self) -> None:
        elegida = self.elegida
        if elegida is None:
            return
        abajo = self.mf.piso_de_abajo(elegida)
        if abajo is None:
            return
        nivel = self.mf.nivel(abajo) + self.e_entrepiso.value()
        if nivel == self.mf.nivel(elegida):
            return
        mover = self.c_mover.isChecked()
        self._probar(lambda m: m.cambiar_nivel(elegida, nivel, mover_arriba=mover))

    def copiar(self) -> None:
        origen = self.c_origen.currentData()
        destinos = [id for id, b in self.c_destinos.items() if b.isChecked()]
        listas = [lista for lista, b in self.c_que.items() if b.isChecked()]
        n = self._probar(lambda m: m.copiar_piso(origen, destinos, listas))
        if n is not None:
            self.lbl_copia.setText(f"Se copiaron {n} elementos")

    def accept(self) -> None:
        if self.cambios:
            datos = self.mf.a_json()
            self.estado.aplicar(lambda m: m._probar(copy.deepcopy(datos)), "Editar plantas")
        super().accept()
