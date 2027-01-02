# SPDX-License-Identifier: GPL-3.0-or-later
"""Sistema de diseño de la interfaz: tokens de color y medida, hoja de estilos e íconos.

Un :class:`Tema` reúne los tokens (colores, radio de esquinas, alto de los controles).
:func:`qss` arma con ellos la hoja de estilos completa de Qt, y :func:`aplicar` la
instala en la aplicación entera, para que también los diálogos sueltos y los
desplegables abiertos tengan el mismo aspecto.

Hay que estilar **todas** las partes de los controles compuestos (la flecha del
desplegable, los botones del campo numérico, las casillas): si la hoja de estilos
define solo el borde y el fondo, Qt dibuja esas partes con el relieve biselado de
los estilos viejos. Las flechas y marcas son SVG que se generan con los colores
del tema.

Las constantes de módulo (``PANEL``, ``ACENTO``…) son las del tema claro y las usan
los dibujos propios (vista 2D, visor 3D, tablas).
"""

from __future__ import annotations

import hashlib
import tempfile
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import TypeVar

from PySide6.QtCore import QEvent, QObject
from PySide6.QtGui import QStandardItem, QStandardItemModel
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QApplication,
    QComboBox,
    QStyledItemDelegate,
    QTableWidget,
    QTableWidgetItem,
)

from . import iconos as _iconos


@dataclass(frozen=True)
class Tema:
    """Tokens de diseño. Los nombres describen el uso, no el color."""

    nombre: str
    fondo: str  # fondo de la ventana, detrás de los paneles
    panel: str  # paneles, tablas, menús
    campo: str  # fondo de los campos de texto, numéricos y desplegables
    borde: str
    borde_fuerte: str  # borde al pasar el mouse, casillas, barras de desplazamiento
    hover: str
    presionado: str
    texto: str
    texto_2: str  # texto secundario
    texto_3: str  # etiquetas tenues, encabezados de tabla
    deshabilitado: str
    acento: str  # selección, casillas marcadas, pestaña activa
    sobre_acento: str
    acento_suave: str  # fondo de filas y opciones elegidas
    foco: str  # borde del campo con el foco
    primario: str  # botón de la acción principal
    primario_hover: str
    sobre_primario: str
    ok: str
    negativo: str
    negativo_suave: str
    aviso_fondo: str
    aviso_borde: str
    aviso_texto: str
    #: Punto de estado: hay algo por hacer (resultados sin calcular o desactualizados).
    pendiente: str = "#F59E0B"
    # Dibujos propios (vista 2D, visor 3D)
    estructura: str = "#2B3038"
    positivo: str = "#1D4ED8"
    borde_suave: str = "#EEF0F3"
    # Botón Cerrar de la barra de título propia con el cursor encima: el rojo que usan
    # Windows y los escritorios de Linux para cerrar la ventana, igual en los dos temas.
    cerrar_ventana: str = "#C42B1C"
    cerrar_ventana_presionado: str = "#A72617"
    sobre_cerrar_ventana: str = "#FFFFFF"
    oscuro: bool = False
    radio: int = 6
    alto: int = 28  # alto de campos y botones, en píxeles
    tamano: float = 9.5  # tamaño de letra, en puntos
    fila: int = 24  # alto de las filas de listas y menús, en píxeles


CLARO = Tema(
    nombre="Claro",
    fondo="#F4F5F7",
    panel="#FFFFFF",
    campo="#FFFFFF",
    borde="#DFE3E8",
    borde_fuerte="#C5CBD3",
    hover="#F1F3F6",
    presionado="#E6E9EE",
    texto="#14171C",
    texto_2="#4A5260",
    texto_3="#6B7280",
    deshabilitado="#A9B0BB",
    acento="#2563EB",
    sobre_acento="#FFFFFF",
    acento_suave="#E7EEFD",
    foco="#2563EB",
    primario="#14171C",
    primario_hover="#2B3038",
    sobre_primario="#FFFFFF",
    ok="#15803D",
    negativo="#C2410C",
    negativo_suave="#FFF1EA",
    aviso_fondo="#FFF7ED",
    aviso_borde="#FED7AA",
    aviso_texto="#9A3412",
)

# Modo oscuro con los colores de la marca: azul marino de fondo y cian para el foco.
OSCURO = Tema(
    nombre="Oscuro",
    fondo="#0B132B",
    panel="#0F172A",
    campo="#131E36",
    borde="#1F2C47",
    borde_fuerte="#2A3A5C",
    hover="#16213A",
    presionado="#1B2945",
    texto="#DCE6F5",
    texto_2="#A9B8D0",
    texto_3="#7184A3",
    deshabilitado="#46597A",
    acento="#3B82F6",
    sobre_acento="#FFFFFF",
    acento_suave="#16305E",
    foco="#00E5FF",
    primario="#3B82F6",
    primario_hover="#60A5FA",
    sobre_primario="#FFFFFF",
    ok="#22C55E",
    negativo="#F97316",
    negativo_suave="#3A1E12",
    aviso_fondo="#2B2110",
    aviso_borde="#5C4314",
    aviso_texto="#FBBF24",
    estructura="#C9D6EA",
    positivo="#60A5FA",
    borde_suave="#141F38",
    oscuro=True,
)

TEMAS = {"claro": CLARO, "oscuro": OSCURO}

actual: Tema = CLARO

#: Color de cada tipo de material en la vista sólida del edificio (planta y 3D),
#: aprobado el 26/12/2026 con la muestra ``gui/volumenes-material/``. Es una convención
#: técnica (P10): el mismo en los dos temas, como en los planos: hormigón gris, acero
#: azul acero. Un tipo que no esté acá se dibuja como hormigón.
COLORES_MATERIAL = {"hormigon": "#B4B9C0", "acero": "#4F7398"}


#: Escala de color de la ventana de deformada (Idea 13, aprobada el 03/12/2026 con la
#: maqueta ``gui/deformada/``): el arcoíris habitual de los programas de estructuras, de
#: azul (mínimo) a rojo (máximo). Es una convención técnica (P10): la misma en los dos
#: temas. Las magnitudes van de 0 a máx; las variables con signo, de -máx a +máx con el
#: cero en el verde.
ESCALA_DEFORMADA = (
    "#1E40FF",
    "#00B4FF",
    "#00D68F",
    "#7CDB2A",
    "#FFE01A",
    "#FF9A1A",
    "#E8221B",
)


_O = TypeVar("_O", bound=QObject)


def nombrado(objeto: _O, nombre: str) -> _O:
    """``objeto`` con su nombre de objeto, que es el que eligen las reglas de la hoja de estilos."""
    objeto.setObjectName(nombre)
    return objeto


def opcion(combo: QComboBox, indice: int) -> QStandardItem:
    """La opción ``indice`` de una lista desplegable, para deshabilitarla o darle ayuda.
    ``TypeError`` si la lista no usa el modelo de Qt por defecto."""
    modelo = combo.model()
    if not isinstance(modelo, QStandardItemModel):
        raise TypeError("la lista desplegable no usa un QStandardItemModel")
    item = modelo.item(indice)
    if item is None:
        raise IndexError(f"la lista desplegable no tiene la opción {indice}")
    return item


def celda(tabla: QTableWidget, fila: int, columna: int) -> QTableWidgetItem:
    """La celda ``(fila, columna)`` de ``tabla``. ``LookupError`` si está vacía."""
    item = tabla.item(fila, columna)
    if item is None:
        raise LookupError(f"la tabla no tiene la celda ({fila}, {columna})")
    return item


def color_material(tipo: str) -> str:
    """Color de la vista sólida para el tipo de material ``tipo``."""
    return COLORES_MATERIAL.get(tipo, COLORES_MATERIAL["hormigon"])


#: Colores del tema activo que leen los dibujos propios; los asigna
#: :func:`_colores_de_dibujo` al importar el módulo y al cambiar de tema.
FONDO: str
PANEL: str
BORDE: str
BORDE_SUAVE: str
HOVER: str
TEXTO: str
TEXTO_2: str
TEXTO_3: str
ACENTO: str
ACENTO_SUAVE: str
POSITIVO: str
NEGATIVO: str
OK: str
AVISO_FONDO: str
AVISO_BORDE: str
AVISO_TEXTO: str
ESTRUCTURA: str
DESHABILITADO: str


def _colores_de_dibujo(t: Tema) -> None:
    """Pasa el tema a las constantes que leen los dibujos propios (vista 2D, visor 3D, tablas)."""
    global FONDO, PANEL, BORDE, BORDE_SUAVE, HOVER, TEXTO, TEXTO_2, TEXTO_3, ACENTO
    global ACENTO_SUAVE, POSITIVO, NEGATIVO, OK, AVISO_FONDO, AVISO_BORDE, AVISO_TEXTO
    global ESTRUCTURA, DESHABILITADO
    FONDO, PANEL, BORDE, BORDE_SUAVE, HOVER = t.fondo, t.panel, t.borde, t.borde_suave, t.hover
    TEXTO, TEXTO_2, TEXTO_3 = t.texto, t.texto_2, t.texto_3
    ACENTO, ACENTO_SUAVE, POSITIVO, NEGATIVO, OK = (
        t.acento,
        t.acento_suave,
        t.positivo,
        t.negativo,
        t.ok,
    )
    AVISO_FONDO, AVISO_BORDE, AVISO_TEXTO = t.aviso_fondo, t.aviso_borde, t.aviso_texto
    ESTRUCTURA, DESHABILITADO = t.estructura, t.deshabilitado


_colores_de_dibujo(CLARO)

_TRAZOS = {
    "abajo": '<path d="M3.5 6l4.5 4.5L12.5 6" fill="none" stroke="{c}" stroke-width="1.6" '
    'stroke-linecap="round" stroke-linejoin="round"/>',
    "arriba": '<path d="M3.5 10l4.5-4.5L12.5 10" fill="none" stroke="{c}" stroke-width="1.6" '
    'stroke-linecap="round" stroke-linejoin="round"/>',
    "check": '<path d="M3.5 8.3l3 3 6-6.6" fill="none" stroke="{c}" stroke-width="2" '
    'stroke-linecap="round" stroke-linejoin="round"/>',
    "guion": '<path d="M4 8h8" stroke="{c}" stroke-width="2" stroke-linecap="round"/>',
    "punto": '<circle cx="8" cy="8" r="3.2" fill="{c}"/>',
}


def svg(forma: str, color: str) -> str:
    """Ícono de 16×16 de las partes de los controles (flechas, marca de casilla, punto)."""
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 16 16">'
        + _TRAZOS[forma].format(c=color)
        + "</svg>"
    )


#: Íconos de la barra lateral de menús (24 por 24 px con línea de 1,7 px). Salen del
#: catálogo :mod:`nervi.gui.iconos`, la fuente única de los íconos de la interfaz.
ICONOS_MENU = {
    clave: _iconos.CATALOGO[clave].cuerpo
    for clave in (
        "archivo",
        "editar",
        "ver",
        "modelo",
        "cargas",
        "calcular",
        "memoria",
        "ayuda",
        "preferencias",
        "ia",
    )
}


def svg_menu(nombre: str, color: str) -> str:
    """Ícono de 24 por 24 px de la barra lateral de menús, en el color pedido."""
    return _iconos.svg(nombre, color, 24)


def con_tamano(tema: Tema, tamano: float, fila: int = 24) -> Tema:
    """El mismo tema con otro tamaño de letra y otro alto de fila (preferencias *Tamaño
    de letra* y *Densidad*)."""
    if tema.tamano == tamano and tema.fila == fila:
        return tema
    return replace(tema, tamano=tamano, fila=fila)


def _carpeta_tema(tema: Tema) -> Path:
    clave = hashlib.sha1(repr(asdict(tema)).encode()).hexdigest()[:12]
    return Path(tempfile.gettempdir()) / f"nervi-tema-{clave}"


def iconos_menu(tema: Tema, carpeta: Path | None = None) -> dict[str, str]:
    """Escribe los íconos de la barra lateral y devuelve sus rutas.

    Cada ícono va en dos colores: ``<nombre>`` (texto secundario) y
    ``<nombre>_activo`` (acento, mientras su menú está abierto)."""
    carpeta = carpeta if carpeta is not None else _carpeta_tema(tema)
    carpeta.mkdir(parents=True, exist_ok=True)
    rutas = {}
    for nombre in ICONOS_MENU:
        for sufijo, color in (("", tema.texto_2), ("_activo", tema.acento)):
            ruta = carpeta / f"menu-{nombre}{sufijo}.svg"
            contenido = svg_menu(nombre, color)
            if not ruta.is_file() or ruta.read_text(encoding="utf-8") != contenido:
                ruta.write_text(contenido, encoding="utf-8")
            rutas[nombre + sufijo] = ruta.as_posix()
    return rutas


def iconos(tema: Tema, carpeta: Path | None = None) -> dict[str, str]:
    """Escribe los íconos del tema y devuelve sus rutas, con ``/`` como pide Qt.

    Van a una carpeta temporal propia de cada tema: la hoja de estilos de Qt solo
    toma imágenes desde archivos o recursos compilados.
    """
    if carpeta is None:
        carpeta = _carpeta_tema(tema)
    carpeta.mkdir(parents=True, exist_ok=True)
    pedidos = {
        "abajo": ("abajo", tema.texto_2),
        "abajo_off": ("abajo", tema.deshabilitado),
        "arriba": ("arriba", tema.texto_2),
        "arriba_off": ("arriba", tema.deshabilitado),
        "check": ("check", tema.sobre_acento),
        "guion": ("guion", tema.sobre_acento),
        "punto": ("punto", tema.sobre_acento),
    }
    rutas = {}
    for nombre, (forma, color) in pedidos.items():
        ruta = carpeta / f"{nombre}.svg"
        contenido = svg(forma, color)
        if not ruta.is_file() or ruta.read_text(encoding="utf-8") != contenido:
            ruta.write_text(contenido, encoding="utf-8")
        rutas[nombre] = ruta.as_posix()
    return rutas


def qss(tema: Tema = CLARO, rutas: dict[str, str] | None = None) -> str:
    """Hoja de estilos completa para el tema."""
    t = tema
    i = rutas if rutas is not None else iconos(t)
    r = t.radio
    vidrio = "rgba(19, 30, 54, 0.55)" if t.oscuro else "rgba(255, 255, 255, 0.55)"
    rc = max(r - 2, 2)  # radio de lo que va dentro de otro control
    pv = max((t.alto - 18) // 2 - 1, 2)  # relleno vertical de campos y botones
    alto_int = t.alto - 2 * pv - 2  # alto del contenido
    return f"""
* {{ font-size: {t.tamano}pt; }}
QMainWindow, QWidget#raiz, QDialog, QMessageBox {{ background: {t.fondo}; }}
QWidget {{ color: {t.texto}; }}
QWidget#barra, QWidget#contexto, QWidget#panel, QStatusBar {{ background: {t.panel}; }}
QWidget#barra, QWidget#contexto {{ border-bottom: 1px solid {t.borde}; }}
QLabel {{ background: transparent; }}
QLabel#titulo {{ font-weight: 600; }}
QLabel#tenue {{ color: {t.texto_3}; }}
QLabel#seccion {{ color: {t.texto_3}; font-size: {t.tamano - 1.5}pt; font-weight: 600; letter-spacing: 0.5px; }}

/* Botones */
QPushButton {{
    background: {t.panel}; border: 1px solid {t.borde}; border-radius: {r}px;
    padding: {pv}px 12px; min-height: {alto_int}px; color: {t.texto_2};
}}
QPushButton:hover {{ background: {t.hover}; border-color: {t.borde_fuerte}; color: {t.texto}; }}
QPushButton:pressed {{ background: {t.presionado}; }}
QPushButton:checked {{ background: {t.acento_suave}; border-color: {t.acento_suave}; color: {t.texto}; }}
QPushButton:focus {{ border-color: {t.foco}; }}
QPushButton:disabled {{ color: {t.deshabilitado}; background: {t.panel}; border-color: {t.borde}; }}
QPushButton#primario {{
    background: {t.primario}; color: {t.sobre_primario}; border: 1px solid {t.primario};
    font-weight: 600; padding-left: 16px; padding-right: 16px;
}}
QPushButton#primario:hover {{ background: {t.primario_hover}; border-color: {t.primario_hover}; }}
QPushButton#primario:disabled {{ background: {t.presionado}; border-color: {t.presionado}; color: {t.deshabilitado}; }}
QPushButton#fantasma {{ background: transparent; border-color: transparent; }}
QPushButton#fantasma:hover {{ background: {t.hover}; }}
QPushButton#peligro {{ color: {t.negativo}; }}
QPushButton#peligro:hover {{ background: {t.negativo_suave}; border-color: {t.negativo}; }}
QToolButton {{ background: transparent; border: 1px solid transparent; border-radius: {r}px; padding: 4px; }}
QToolButton:hover {{ background: {t.hover}; }}
QToolButton:pressed, QToolButton:checked {{ background: {t.presionado}; }}
QToolButton::menu-indicator {{ image: none; }}

/* Control segmentado, etapas y buscador */
QWidget#dibujo {{ background: {t.panel}; border-bottom: 1px solid {t.borde}; }}
QFrame#linea_barra {{ background: {t.borde}; border: 0; }}
QToolButton#plegable, QToolButton#enganches {{ border: 1px solid {t.borde}; border-radius: {r}px; padding: 4px 18px 4px 6px; color: {t.texto_2}; }}
QToolButton#plegable:hover, QToolButton#enganches:hover {{ border-color: {t.borde_fuerte}; }}
QToolButton#plegable::menu-indicator, QToolButton#enganches::menu-indicator {{ image: url({i["abajo"]}); width: 10px; height: 10px; subcontrol-origin: padding; subcontrol-position: right center; right: 5px; }}
QWidget#piso {{ border: 1px solid {t.borde_fuerte}; border-radius: {r}px; background: {t.panel}; }}
QWidget#piso QComboBox {{ border: 0; border-radius: 0; border-left: 1px solid {t.borde}; border-right: 1px solid {t.borde}; min-height: {t.alto - 4}px; }}
QToolButton#paso {{ border: 0; border-radius: 0; padding: 3px 5px; }}
QWidget#grupo {{ background: {t.hover}; border-radius: {r}px; }}
QPushButton#segmento {{
    background: transparent; border: 1px solid transparent; border-radius: {rc}px;
    padding: {max(pv - 2, 1)}px 10px; min-height: {alto_int - 2}px;
}}
QPushButton#segmento:hover {{ color: {t.texto}; }}
QPushButton#segmento:checked {{ background: {t.panel}; color: {t.texto}; border-color: {t.borde}; font-weight: 600; }}
QPushButton#etapa {{ border: 0; border-radius: {r}px; padding: 5px 10px; background: transparent; }}
QPushButton#etapa:hover {{ background: {t.hover}; color: {t.texto}; }}
QPushButton#etapa:checked {{
    background: {t.hover}; color: {t.texto}; font-weight: 600; border-bottom: 2px solid {t.acento};
    border-bottom-left-radius: 0; border-bottom-right-radius: 0;
}}
/* min-width: el ancho que ya tiene; con 0 se aplastaba con la ventana angosta (E1). */
QPushButton#buscar {{ color: {t.texto_3}; background: {t.fondo}; min-width: 24px; padding: 0px; }}

/* Campos de texto, numéricos y desplegables */
QLineEdit, QComboBox, QAbstractSpinBox {{
    background: {t.campo}; border: 1px solid {t.borde}; border-radius: {r}px;
    padding: {pv}px 8px; min-height: {alto_int}px; color: {t.texto};
    selection-background-color: {t.acento}; selection-color: {t.sobre_acento};
}}
QLineEdit:hover, QComboBox:hover, QAbstractSpinBox:hover {{ border-color: {t.borde_fuerte}; }}
QLineEdit:focus, QComboBox:focus, QComboBox:on, QAbstractSpinBox:focus {{ border-color: {t.foco}; }}
QLineEdit:disabled, QComboBox:disabled, QAbstractSpinBox:disabled {{ color: {t.deshabilitado}; background: {t.fondo}; }}
QLineEdit[error="true"], QAbstractSpinBox[error="true"] {{ border-color: {t.negativo}; }}

QComboBox::drop-down {{
    subcontrol-origin: padding; subcontrol-position: center right;
    width: 24px; border: 0; background: transparent;
}}
QComboBox::down-arrow {{ image: url({i["abajo"]}); width: 12px; height: 12px; }}
QComboBox::down-arrow:disabled {{ image: url({i["abajo_off"]}); }}
/* La lista abierta es una ventana aparte y siempre rectangular: con esquinas
   redondeadas asomarían sus esquinas. Va recta, con borde en los cuatro lados. */
QComboBoxPrivateContainer {{ background: {t.panel}; border: 1px solid {t.borde_fuerte}; border-radius: 0; padding: 0; }}
QComboBox QAbstractItemView {{
    background: {t.panel}; border: 0; padding: 4px; outline: 0;
    selection-background-color: {t.acento_suave}; selection-color: {t.texto};
}}
QComboBox QAbstractItemView::item {{ min-height: {t.fila}px; padding: 0 8px; border-radius: {rc}px; color: {t.texto}; }}
QComboBox QAbstractItemView::item:hover, QComboBox QAbstractItemView::item:selected {{
    background: {t.acento_suave}; color: {t.texto};
}}

QAbstractSpinBox::up-button, QAbstractSpinBox::down-button {{
    subcontrol-origin: border; width: 20px; border: 0; background: transparent; margin-right: 2px;
}}
QAbstractSpinBox::up-button {{ subcontrol-position: top right; margin-top: 2px; border-top-right-radius: {rc}px; }}
QAbstractSpinBox::down-button {{ subcontrol-position: bottom right; margin-bottom: 2px; border-bottom-right-radius: {rc}px; }}
QAbstractSpinBox::up-button:hover, QAbstractSpinBox::down-button:hover {{ background: {t.hover}; }}
QAbstractSpinBox::up-arrow {{ image: url({i["arriba"]}); width: 10px; height: 10px; }}
QAbstractSpinBox::down-arrow {{ image: url({i["abajo"]}); width: 10px; height: 10px; }}
QAbstractSpinBox::up-arrow:disabled, QAbstractSpinBox::up-arrow:off {{ image: url({i["arriba_off"]}); }}
QAbstractSpinBox::down-arrow:disabled, QAbstractSpinBox::down-arrow:off {{ image: url({i["abajo_off"]}); }}

/* Casillas, opciones y deslizador */
QCheckBox, QRadioButton {{ spacing: 8px; background: transparent; }}
QCheckBox::indicator, QRadioButton::indicator {{
    width: 14px; height: 14px; border: 1px solid {t.borde_fuerte}; background: {t.campo};
}}
QCheckBox::indicator {{ border-radius: {min(rc, 4)}px; }}
QRadioButton::indicator {{ border-radius: 8px; }}
QCheckBox::indicator:hover, QRadioButton::indicator:hover {{ border-color: {t.acento}; }}
QCheckBox::indicator:checked {{ background: {t.acento}; border-color: {t.acento}; image: url({i["check"]}); }}
QCheckBox::indicator:indeterminate {{ background: {t.acento}; border-color: {t.acento}; image: url({i["guion"]}); }}
QRadioButton::indicator:checked {{ background: {t.acento}; border-color: {t.acento}; image: url({i["punto"]}); }}
QCheckBox::indicator:disabled, QRadioButton::indicator:disabled {{ background: {t.fondo}; border-color: {t.borde}; }}
QRadioButton#tarjeta {{
    border: 1px solid {t.borde}; border-radius: {r}px; padding: 10px 12px 60px 12px; font-weight: 600;
}}
QRadioButton#tarjeta:hover {{ border-color: {t.borde_fuerte}; }}
QRadioButton#tarjeta:checked {{ border-color: {t.acento}; }}
QCheckBox:disabled, QRadioButton:disabled {{ color: {t.deshabilitado}; }}

/* Pantalla de inicio: controles translúcidos sobre el vidrio de la tarjeta */
QScrollArea#tarjeta_inicio, QScrollArea#tarjeta_inicio > QWidget, QWidget#contenido_inicio {{ background: transparent; border: 0; }}
QLabel#nombre_inicio {{ font-size: {t.tamano + 10}pt; font-weight: 700; }}
QWidget#contenido_inicio QLabel#titulo {{ font-size: {t.tamano + 0.5}pt; }}
QWidget#contenido_inicio QLabel#tenue {{ color: {t.texto_2}; }}
QWidget#contenido_inicio QRadioButton#tarjeta, QWidget#contenido_inicio QComboBox, QWidget#contenido_inicio QPushButton {{ background: {vidrio}; }}
QWidget#contenido_inicio QPushButton:hover, QWidget#contenido_inicio QRadioButton#tarjeta:hover {{ background: {t.hover}; }}
QWidget#contenido_inicio QPushButton#primario {{ background: {t.primario}; }}
QWidget#contenido_inicio QPushButton#primario:hover {{ background: {t.primario_hover}; }}
QWidget#contenido_inicio QPushButton#primario:focus {{ border-color: {t.acento}; }}
QPushButton#fila_inicio {{ text-align: left; border-radius: 0; padding: 0 12px; min-height: 32px; }}
QPushButton#fila_inicio[ultima="false"] {{ border-bottom-width: 0; }}
QWidget#contenido_inicio QPushButton#fila_inicio:focus {{ border-color: {t.foco}; }}
QSlider:horizontal {{ min-height: 20px; background: transparent; }}
QSlider::groove:horizontal {{ height: 4px; background: {t.borde}; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {t.acento}; border-radius: 2px; }}
QSlider::handle:horizontal {{
    width: 8px; margin: -7px 0; border-radius: 2px;
    background: {t.acento}; border: 1px solid {t.acento};
}}
QSlider::handle:horizontal:hover {{ background: {t.primario_hover if t.oscuro else t.acento}; border-color: {t.foco}; }}
QSlider::handle:horizontal:disabled {{ background: {t.deshabilitado}; border-color: {t.deshabilitado}; }}

/* Pestañas */
QTabWidget::pane {{ border: 0; border-top: 1px solid {t.borde}; background: {t.panel}; }}
QScrollArea#desplazable_panel {{ background: {t.panel}; border: 0; }}
QTabBar {{ qproperty-drawBase: 0; }}
QTabBar::tab {{
    background: transparent; color: {t.texto_2}; padding: 7px 4px; margin-right: 16px;
    border: 0; border-bottom: 2px solid transparent;
}}
QTabBar::tab:hover {{ color: {t.texto}; }}
QTabBar::tab:selected {{ color: {t.texto}; border-bottom-color: {t.acento}; font-weight: 600; }}

/* Tablas, listas y árboles */
QTreeView, QListView, QTableView, QPlainTextEdit {{
    background: {t.panel}; border: 0; outline: 0; alternate-background-color: {t.fondo};
    selection-background-color: {t.acento_suave}; selection-color: {t.texto};
}}
QTableView {{ gridline-color: {t.borde}; }}
QTableView::item:selected {{ background: {t.acento_suave}; color: {t.texto}; }}
QTreeView::item, QListView::item {{ padding: 3px 2px; }}
QTreeView::item:hover, QListView::item:hover {{ background: {t.hover}; }}
QTreeView::item:selected, QListView::item:selected {{ background: {t.acento_suave}; color: {t.acento}; }}
QHeaderView {{ background: {t.panel}; }}
QHeaderView::section {{
    background: {t.panel}; color: {t.texto_3}; border: 0; border-bottom: 1px solid {t.borde};
    padding: 4px 8px; font-weight: 600;
}}
QTableCornerButton::section {{ background: {t.panel}; border: 0; border-bottom: 1px solid {t.borde}; }}

/* Barras de desplazamiento */
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 1px; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 1px; }}
QScrollBar::handle {{ background: {t.borde_fuerte}; border-radius: 4px; }}
QScrollBar::handle:vertical {{ min-height: 24px; }}
QScrollBar::handle:horizontal {{ min-width: 24px; }}
QScrollBar::handle:hover {{ background: {t.texto_3}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}

/* Menús, ayudas, avisos y separadores */
QMenu {{ background: {t.panel}; border: 1px solid {t.borde}; border-radius: {r}px; padding: 4px; }}
QMenu::item {{ min-height: {t.fila}px; padding: 0 24px 0 12px; border-radius: {rc}px; color: {t.texto}; }}
QMenu::icon {{ padding-left: 8px; }}
QMenu::item:selected {{ background: {t.acento_suave}; }}
QMenu::item:disabled {{ color: {t.deshabilitado}; }}
QLabel#titulo_menu {{ color: {t.texto_3}; font-size: {t.tamano - 1.5}pt; font-weight: 600; letter-spacing: 0.5px; padding: 5px 12px 3px 12px; }}
QMenu::separator {{ height: 1px; background: {t.borde}; margin: 4px 6px; }}
QToolTip {{ background: {t.texto}; color: {t.panel}; border: 0; border-radius: {rc}px; padding: 4px 8px; }}
QLabel#aviso {{
    background: {t.aviso_fondo}; color: {t.aviso_texto}; border: 1px solid {t.aviso_borde};
    border-radius: {r}px; padding: 4px 8px;
}}
QLabel#etiqueta {{ border: 1px solid {t.borde}; border-radius: {rc}px; padding: 0 6px; }}
/* Tipo de proyecto en la barra de título (Idea 10): rótulo, no botón */
QWidget#tipo_proyecto {{ border: 1px solid {t.borde}; border-radius: {rc}px; }}
QLabel#tipo {{ color: {t.texto_2}; font-size: {t.tamano - 1}pt; }}
/* Etiqueta del diagrama sobre el visor 3D: la misma que dibuja la vista de frente (Idea 9) */
QLabel#etiqueta_lienzo {{ background: {t.panel}; color: {t.texto}; border: 1px solid {t.borde}; border-radius: 5px; padding: 0 10px; min-height: 22px; max-height: 22px; font-size: 8pt; }}
QSplitter::handle {{ background: {t.borde}; }}
QToolBar {{ background: {t.panel}; border: 0; padding: 0; spacing: 0; }}
QMainWindow::separator {{ background: {t.borde}; width: 1px; height: 1px; }}
QMainWindow::separator:hover {{ background: {t.acento}; }}
QWidget#titulo_panel {{ background: {t.panel}; }}
QToolButton#boton_tabla {{ border: 1px solid {t.borde}; padding: 4px; }}
QToolButton#boton_tabla:hover {{ border-color: {t.borde_fuerte}; }}
QFrame#emergente {{ background: {t.panel}; border: 1px solid {t.borde_fuerte}; }}
QToolButton#boton_panel {{ border: 0; border-radius: {rc}px; padding: 3px; }}
QToolButton#boton_panel:hover {{ background: {t.hover}; }}

/* Barra de título propia (nervi.gui.marco): botones planos, sin esquinas redondeadas */
QToolButton#boton_ventana, QToolButton#boton_cerrar_ventana {{ border: 0; border-radius: 0; padding: 0; }}
QToolButton#boton_ventana:hover, QToolButton#boton_ventana[encima="true"] {{ background: {t.hover}; }}
QToolButton#boton_ventana:pressed {{ background: {t.presionado}; }}
QToolButton#boton_cerrar_ventana:hover {{ background: {t.cerrar_ventana}; }}
QToolButton#boton_cerrar_ventana:pressed {{ background: {t.cerrar_ventana_presionado}; }}
QFrame#separador_ventana {{ background: {t.borde}; border: 0; }}
QDockWidget {{ color: {t.texto}; }}
QStatusBar {{ border-top: 1px solid {t.borde}; color: {t.texto_2}; }}
QStatusBar QLabel {{ color: {t.texto_2}; padding: 0 6px; }}
QStatusBar::item {{ border: 0; }}
QPushButton#pie {{
    background: transparent; color: {t.texto_2}; border: 1px solid {t.borde}; border-radius: {rc}px;
    padding: 1px 7px; min-height: 16px;
}}
QPushButton#pie:hover {{ background: {t.hover}; border-color: {t.borde_fuerte}; color: {t.texto}; }}
QPushButton#pie:focus {{ border-color: {t.foco}; }}
QProgressBar {{ background: {t.hover}; border: 0; border-radius: 3px; color: transparent; max-height: 6px; }}
QProgressBar::chunk {{ background: {t.acento}; border-radius: 3px; }}
QDialog#paleta {{ background: {t.panel}; border: 1px solid {t.borde}; border-radius: 8px; }}

/* Barra lateral de menús */
QWidget#riel {{ background: {t.panel}; border-right: 1px solid {t.borde}; }}
QToolButton#menu_riel {{ border-radius: {r}px; padding: 0; color: {t.texto_2}; font-size: {t.tamano - 2}pt; }}
QToolButton#menu_riel:hover {{ background: {t.hover}; }}
QToolButton#menu_riel:checked {{ background: {t.acento_suave}; color: {t.acento}; }}
QLabel#insignia {{
    background: {t.acento}; color: {t.sobre_acento}; border-radius: 7px;
    font-size: {t.tamano - 2.5}pt; font-weight: 600;
}}

/* Panel del asistente de IA */
QFrame#tarjeta {{ background: {t.panel}; border: 1px solid {t.borde}; border-radius: {r}px; }}
QFrame#tarjeta[pendiente="true"] {{ background: {t.acento_suave}; border-color: {t.acento}; }}
QFrame#tarjeta QLabel {{ background: transparent; }}
QLabel#conexion {{ border: 1px solid {t.borde_fuerte}; color: {t.texto_3}; border-radius: {rc}px; padding: 1px 6px; }}
QLabel#conexion[conectado="true"] {{ border-color: {t.ok}; color: {t.ok}; }}
QLabel#codigo {{ font-family: "JetBrains Mono", "Cascadia Mono", Consolas, monospace; color: {t.texto_2}; }}
QLabel#bien {{ color: {t.ok}; }}
QLabel#mal {{ color: {t.negativo}; }}

/* Ventanas de ajustes (Preferencias, Configuración del proyecto) */
QListWidget#apartados {{ background: {t.panel}; border: 0; border-right: 1px solid {t.borde}; padding: 8px; }}
QListWidget#apartados::item {{ padding: 6px 10px; border-radius: {rc}px; }}
QWidget#pagina_ajustes {{ background: {t.fondo}; }}
QScrollArea#paginas, QWidget#paginas {{ background: {t.fondo}; border: none; }}
QWidget#caja_ajustes {{ background: {t.panel}; border: 1px solid {t.borde}; border-radius: {r}px; }}
QWidget#pie_ajustes {{ background: {t.panel}; border-top: 1px solid {t.borde}; }}

/* Árbol del modelo (panel Estructura): el delegado de arbol.py dibuja las filas */
QLabel#titulo_arbol {{ font-weight: 600; font-size: {t.tamano + 1}pt; color: {t.texto}; }}
QTreeView#arbol_modelo {{ border-top: 1px solid {t.borde}; }}
QTreeView#arbol_modelo::item, QTreeView#arbol_modelo::item:hover,
QTreeView#arbol_modelo::item:selected {{ background: transparent; padding: 0; border: 0; }}
"""


MARGEN_TEXTO_NUMERICO = 5  # px entre el borde y el número


class _Pulidor(QObject):
    """Ajustes que la hoja de estilos sola no alcanza.

    - A cada desplegable le da un delegado que respeta la hoja de estilos: el de
      Fusion dibuja las opciones como un menú y no toma el alto, el relleno ni el
      color de selección de ``QAbstractItemView::item``.
    - A los campos numéricos les da margen izquierdo al texto: Qt no aplica a su
      campo interno el ``padding`` de ``QAbstractSpinBox``.
    """

    def eventFilter(self, objeto: QObject, evento: QEvent) -> bool:
        if evento.type() == QEvent.Type.Polish and isinstance(objeto, QComboBox):
            if not isinstance(objeto.itemDelegate(), QStyledItemDelegate):
                objeto.setItemDelegate(QStyledItemDelegate(objeto))
        elif evento.type() == QEvent.Type.Polish and isinstance(objeto, QAbstractSpinBox):
            objeto.lineEdit().setTextMargins(MARGEN_TEXTO_NUMERICO, 0, 0, 0)
        return False


_pulidor: _Pulidor | None = None


def aplicar(app: QApplication | None = None, tema: Tema = CLARO) -> None:
    """Instala el estilo Fusion, la hoja de estilos del tema y el ajuste de desplegables.

    Se puede llamar más de una vez: si la hoja ya está, no la vuelve a cargar.
    """
    global _pulidor, actual  # noqa: PLW0603 deuda: ver docs/ESTADO.md §Deuda de seguridad
    actual = tema
    _colores_de_dibujo(tema)
    if app is None:
        instancia = QApplication.instance()
        if instancia is None:
            return
        if not isinstance(instancia, QApplication):
            raise TypeError("el estilo necesita una QApplication, no una aplicación sin ventanas")
        app = instancia
    if _pulidor is None or _pulidor.parent() is not app:
        app.setStyle("Fusion")
        _pulidor = _Pulidor(app)
        app.installEventFilter(_pulidor)
    hoja = qss(tema)
    if app.styleSheet() != hoja:
        app.setStyleSheet(hoja)
