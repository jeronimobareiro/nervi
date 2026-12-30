# SPDX-License-Identifier: GPL-3.0-or-later
"""Catálogo de íconos de la interfaz de Nervi.

Es la fuente única de los íconos de la aplicación: los que ya se usan (barra lateral,
árbol del modelo, modo Edificio) y los reservados para las fases de la hoja de ruta, para
que cada aporte tome su ícono de acá en vez de dibujar uno propio. La guía de uso y la
lámina con todos los íconos están en ``docs/iconos.md``.

Reglas de la familia (las mismas de la barra lateral, aprobadas el 19/11/2026):

- Dibujos propios sobre una grilla de 24 por 24 (``viewBox="0 0 24 24"``), con margen de
  2 unidades, solo trazo, sin relleno, puntas y uniones redondeadas. Los íconos del árbol
  del modelo conservan su grilla original de 16 (campo ``rejilla``).
- Trazo de 1,7 unidades de la grilla; a 16 px o menos se engrosa a 2,1 unidades para que
  la línea siga midiendo 1,4 px, como los íconos del árbol del modelo.
- El color lo pone quien lo usa, siempre desde el tema de :mod:`nervi.gui.estilo`: en
  reposo ``texto_2``, activo o elegido ``acento``, deshabilitado ``deshabilitado``.
- No se copian íconos de otros programas (``AGENTS.md`` §4).

Uso::

    from nervi.gui import estilo, iconos

    boton.setIcon(iconos.qicon("vista_3d", estilo.actual, 20, boton.devicePixelRatioF()))
    etiqueta.setPixmap(iconos.pixmap("aviso", estilo.AVISO_TEXTO, 16, 2.0))
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from PySide6.QtGui import QIcon, QPixmap

    from .estilo import Tema


@dataclass(frozen=True)
class Icono:
    """Un ícono del catálogo."""

    clave: str
    nombre: str  # para la ayuda emergente y el nombre accesible
    grupo: str
    cuerpo: str  # trazos SVG sobre la grilla de 24
    uso: str  # dónde se usa o qué fase o issue lo necesita
    en_uso: bool = False  # True si la aplicación ya lo muestra
    #: Grilla del dibujo. Los íconos nuevos van en 24; los del árbol del modelo conservan
    #: su grilla original de 16 para que se vean exactamente igual que antes del catálogo.
    rejilla: int = 24


#: Grupos del catálogo, en el orden de la lámina.
GRUPOS = (
    "Menús",
    "Archivo y edición",
    "Vista y navegación",
    "Modelo de cálculo",
    "Modelo físico",
    "Cargas",
    "Análisis y resultados",
    "Diseño de hormigón",
    "Diseño de acero y mixtas",
    "Documentos e intercambio",
    "Estados",
)

_HOJA = (
    '<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5"/>'
)
_BANDEJA = '<path d="M4 15v4a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-4"/>'
_LUPA = '<circle cx="10.5" cy="10.5" r="6.5"/><path d="M15.2 15.2L20.5 20.5"/>'
_OJO = '<path d="M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>'

_I = Icono
_LISTA = (
    # --- Menús de la barra lateral (en uso desde el 19/11/2026) ---
    _I("archivo", "Archivo", "Menús", _HOJA, "Barra lateral", True),
    _I(
        "editar",
        "Editar",
        "Menús",
        '<path d="M9 14L4 9l5-5"/><path d="M4 9h10.5a5.5 5.5 0 0 1 0 11H11"/>',
        "Barra lateral (flecha de deshacer)",
        True,
    ),
    _I(
        "modelo",
        "Modelo",
        "Menús",
        '<path d="M5 20V6h14v14"/><path d="M3 20h4M17 20h4"/><path d="M5 13h14"/>',
        "Barra lateral; etapa Modelo",
        True,
    ),
    _I("calcular", "Calcular", "Menús", '<path d="M7 4l13 8-13 8z"/>', "Barra lateral", True),
    _I("ver", "Ver", "Menús", _OJO, "Barra lateral", True),
    _I(
        "herramientas",
        "Herramientas",
        "Menús",
        '<path d="M14.7 6.3a4 4 0 0 0-5.4 5.4L3 18l3 3 6.3-6.3a4 4 0 0 0 '
        '5.4-5.4l-2.5 2.5-2.4-.6-.6-2.4z"/>',
        "Menú Herramientas (se quitó el 22/12/2026)",
    ),
    _I(
        "ia",
        "Asistente de IA",
        "Menús",
        '<path d="M12 3l1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9z"/>'
        '<path d="M18.5 15l.7 1.8 1.8.7-1.8.7-.7 1.8-.7-1.8-1.8-.7 1.8-.7z"/>',
        "Barra lateral",
        True,
    ),
    _I(
        "ayuda",
        "Ayuda",
        "Menús",
        '<circle cx="12" cy="12" r="9"/>'
        '<path d="M9.5 9.2a2.6 2.6 0 1 1 3.6 2.4c-.7.3-1.1.9-1.1 1.6"/>'
        '<path d="M12 17h.01"/>',
        "Barra lateral",
        True,
    ),
    _I(
        "preferencias",
        "Preferencias",
        "Menús",
        '<path d="M4 6h9M17 6h3M4 12h3M11 12h9M4 18h11M19 18h1"/>'
        '<circle cx="15" cy="6" r="2"/><circle cx="9" cy="12" r="2"/>'
        '<circle cx="17" cy="18" r="2"/>',
        "Barra lateral",
        True,
    ),
    # --- Archivo y edición ---
    _I(
        "nuevo",
        "Nuevo",
        "Archivo y edición",
        _HOJA + '<path d="M12 11v6M9 14h6"/>',
        "Menú Archivo; pantalla de inicio (Crear proyecto)",
        en_uso=True,
    ),
    _I(
        "abrir",
        "Abrir",
        "Archivo y edición",
        '<path d="M3 19V6a1 1 0 0 1 1-1h5l2 2h7a1 1 0 0 1 1 1v3"/><path d="M3 19l3-8h15.5l-3 8z"/>',
        "Menú Archivo; barra de título (botones rápidos)",
        en_uso=True,
    ),
    _I(
        "guardar",
        "Guardar",
        "Archivo y edición",
        '<path d="M5 3h11l4 4v12a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V4a1 1 0 0 1 1-1z"/>'
        '<path d="M8 3v5h7V3"/><path d="M7.5 21v-6.5h9V21"/>',
        "Menú Archivo; barra de título (botones rápidos)",
        en_uso=True,
    ),
    _I(
        "importar",
        "Importar",
        "Archivo y edición",
        '<path d="M12 3v11"/><path d="M8 10l4 4 4-4"/>' + _BANDEJA,
        "Menú Archivo: DXF, IFC (#25, #75)",
        True,
    ),
    _I(
        "exportar",
        "Exportar",
        "Archivo y edición",
        '<path d="M12 14V3"/><path d="M8 7l4-4 4 4"/>' + _BANDEJA,
        "Etapa Memoria: exportar el PDF (U10); más adelante IFC y DXF (#29, #95, #98)",
        en_uso=True,
    ),
    _I(
        "imprimir",
        "Imprimir",
        "Archivo y edición",
        '<path d="M7 9V3h10v6"/><path d="M7 17H4.5A1.5 1.5 0 0 1 3 15.5v-5A1.5 1.5 0 0 1 4.5 9h15'
        'a1.5 1.5 0 0 1 1.5 1.5v5a1.5 1.5 0 0 1-1.5 1.5H17"/><path d="M7 14h10v7H7z"/>',
        "Etapa Memoria: abrir el PDF para imprimirlo (U10); láminas (#95)",
        en_uso=True,
    ),
    _I(
        "deshacer",
        "Deshacer",
        "Archivo y edición",
        '<path d="M9 14L4 9l5-5"/><path d="M4 9h10.5a5.5 5.5 0 0 1 0 11H11"/>',
        "Edición gráfica (#31); barra de título (botones rápidos)",
        en_uso=True,
    ),
    _I(
        "rehacer",
        "Rehacer",
        "Archivo y edición",
        '<path d="M15 14l5-5-5-5"/><path d="M20 9H9.5a5.5 5.5 0 0 0 0 11H13"/>',
        "Edición gráfica (#31); barra de título (botones rápidos)",
        en_uso=True,
    ),
    _I(
        "copiar",
        "Copiar",
        "Archivo y edición",
        '<rect x="8.5" y="8.5" width="12" height="12" rx="1.5"/>'
        '<path d="M15.5 8.5V5A1.5 1.5 0 0 0 14 3.5H5A1.5 1.5 0 0 0 3.5 5v9'
        'A1.5 1.5 0 0 0 5 15.5h3.5"/>',
        "Edición gráfica, copiar plantas (#31, #73); Copiar de e Igual en todos de la "
        "ventana Columna (Idea 6)",
        en_uso=True,
    ),
    _I(
        "borrar",
        "Borrar",
        "Archivo y edición",
        '<path d="M4 6.5h16"/><path d="M9.5 6.5V4h5v2.5"/><path d="M6 6.5L7 20h10l1-13.5"/>'
        '<path d="M10 10.5v6M14 10.5v6"/>',
        "Tablas y edición gráfica (#31); ventana Combinaciones (U5)",
        True,
    ),
    _I(
        "agregar",
        "Agregar",
        "Archivo y edición",
        '<path d="M12 5v14M5 12h14"/>',
        "Tablas y listas; ventana Combinaciones (U5)",
        True,
    ),
    _I("quitar", "Quitar", "Archivo y edición", '<path d="M5 12h14"/>', "Tablas y listas", True),
    _I(
        "cerrar",
        "Cerrar",
        "Archivo y edición",
        '<path d="M6 6l12 12M18 6L6 18"/>',
        "Título de los paneles acoplables; barra de título de la ventana; diálogos",
        True,
    ),
    _I(
        "minimizar",
        "Minimizar",
        "Archivo y edición",
        '<path d="M6 12h12"/>',
        "Barra de título propia de la ventana",
        True,
    ),
    _I(
        "maximizar",
        "Maximizar",
        "Archivo y edición",
        '<rect x="6" y="6" width="12" height="12" rx="1.5"/>',
        "Barra de título propia de la ventana",
        True,
    ),
    _I(
        "restaurar",
        "Restaurar",
        "Archivo y edición",
        '<rect x="6" y="9" width="9" height="9" rx="1.5"/>'
        '<path d="M9 6h7.5A1.5 1.5 0 0 1 18 7.5V15"/>',
        "Barra de título propia de la ventana (maximizada)",
        True,
    ),
    _I(
        "desacoplar",
        "Desacoplar",
        "Archivo y edición",
        '<path d="M14 4h6v6"/><path d="M20 4l-8 8"/>'
        '<path d="M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5"/>',
        "Título de los paneles acoplables: desacoplar o volver a acoplar",
        True,
    ),
    _I("buscar", "Buscar", "Archivo y edición", _LUPA, "Paleta de comandos (fila superior)", True),
    _I(
        "subir",
        "Subir",
        "Archivo y edición",
        '<path d="M6 15l6-6 6 6"/>',
        "Modo Edificio: subir una planta",
        True,
    ),
    _I(
        "bajar",
        "Bajar",
        "Archivo y edición",
        '<path d="M6 9l6 6 6-6"/>',
        "Modo Edificio: bajar una planta",
        True,
    ),
    # --- Vista y navegación ---
    _I(
        "seleccionar",
        "Seleccionar",
        "Vista y navegación",
        '<path d="M5.5 3.5l13 7-5.8 1.6-2.2 5.9z"/><path d="M12.8 12.2l5.2 6.3"/>',
        "Barras Dibujar de la planta y de la vista 2D",
        True,
    ),
    _I(
        "desplazar",
        "Desplazar",
        "Vista y navegación",
        '<path d="M12 3v18M3 12h18"/><path d="M9.5 5.5L12 3l2.5 2.5M9.5 18.5L12 21l2.5-2.5'
        'M5.5 9.5L3 12l2.5 2.5M18.5 9.5L21 12l-2.5 2.5"/>',
        "Visor 3D y planta (#30)",
    ),
    _I(
        "orbitar",
        "Orbitar",
        "Vista y navegación",
        '<path d="M12 8a9 4 0 1 1-9 4"/><path d="M1.3 13.8L3 12l1.7 1.8"/>'
        '<circle cx="12" cy="12" r="1.6"/>',
        "Visor 3D (#30)",
    ),
    _I(
        "vista_inicial",
        "Vista inicial",
        "Vista y navegación",
        '<path d="M4 11.5L12 4.5l8 7"/><path d="M6.5 9.5V19.5h11V9.5"/>'
        '<path d="M10.2 19.5v-5h3.6v5"/>',
        "Brújula de vistas: volver a la vista inicial (Idea 8)",
        en_uso=True,
    ),
    _I(
        "girar_antihorario",
        "Girar 90° a la izquierda",
        "Vista y navegación",
        '<path d="M6.3 8.2A7.5 7.5 0 1 1 4.5 13"/><path d="M5.6 3.6v4.9h4.9"/>',
        "Brújula de vistas: girar en planta (Idea 8)",
        en_uso=True,
    ),
    _I(
        "girar_horario",
        "Girar 90° a la derecha",
        "Vista y navegación",
        '<path d="M17.7 8.2A7.5 7.5 0 1 0 19.5 13"/><path d="M18.4 3.6v4.9h-4.9"/>',
        "Brújula de vistas: girar en planta (Idea 8)",
        en_uso=True,
    ),
    _I(
        "mas_opciones",
        "Más opciones",
        "Vista y navegación",
        '<circle cx="5.5" cy="12" r="1.2"/><circle cx="12" cy="12" r="1.2"/>'
        '<circle cx="18.5" cy="12" r="1.2"/>',
        "Brújula de vistas: menú ⋯ (Idea 8)",
        en_uso=True,
    ),
    _I(
        "acercar",
        "Acercar",
        "Vista y navegación",
        _LUPA + '<path d="M10.5 8v5M8 10.5h5"/>',
        "Planta del edificio y vista 2D (zoom); visor 3D (#30)",
        en_uso=True,
    ),
    _I(
        "alejar",
        "Alejar",
        "Vista y navegación",
        _LUPA + '<path d="M8 10.5h5"/>',
        "Planta del edificio y vista 2D (zoom); visor 3D (#30)",
        en_uso=True,
    ),
    _I(
        "encuadrar",
        "Encuadrar todo",
        "Vista y navegación",
        '<path d="M4 9V4h5M15 4h5v5M20 15v5h-5M9 20H4v-5"/>'
        '<rect x="8.5" y="8.5" width="7" height="7" rx="0.6"/>',
        "Planta del edificio y vista 2D (zoom); visor 3D (#30)",
        en_uso=True,
    ),
    _I(
        "vista_3d",
        "Vista 3D",
        "Vista y navegación",
        '<path d="M4 8.5h11v11.5H4z"/><path d="M4 8.5L8.5 4H20v11.5L15 20M15 8.5L20 4"/>',
        "Selector Vista del visor: vista 3D (#30)",
        en_uso=True,
    ),
    _I(
        "vista_alambrica",
        "Vista alámbrica",
        "Vista y navegación",
        '<path d="M4 8.5h11v11.5H4z"/><path d="M4 8.5L8.5 4H20v11.5L15 20M15 8.5L20 4"/>'
        '<path d="M8.5 4v11.5H20M8.5 15.5L4 20" stroke-dasharray="0.5 2.5"/>',
        "Vista alámbrica del edificio en la planta y el 3D (Ver › Vista alámbrica, 26/12/2026)",
        en_uso=True,
    ),
    _I(
        "vista_planta",
        "Vista en planta",
        "Vista y navegación",
        '<rect x="3.5" y="3.5" width="17" height="17" rx="1"/>'
        '<path d="M6.5 6.5h2.5v2.5H6.5zM15 6.5h2.5v2.5H15z'
        'M6.5 15h2.5v2.5H6.5zM15 15h2.5v2.5H15z"/>',
        "Selector Vista: planta del edificio (#30, #73)",
        en_uso=True,
    ),
    _I(
        "vista_alzado",
        "Vista en alzado",
        "Vista y navegación",
        '<path d="M4 20V5h16v15M12 5v15M4 12.5h16"/><path d="M2.5 20h19"/>',
        "Selector Vista del visor: vista de frente (#30); alzados del edificio (#73)",
        en_uso=True,
    ),
    _I(
        "rejilla",
        "Rejilla",
        "Vista y navegación",
        '<rect x="3.5" y="3.5" width="17" height="17" rx="1"/>'
        '<path d="M3.5 9.2h17M3.5 14.8h17M9.2 3.5v17M14.8 3.5v17"/>',
        "Edición gráfica (#31)",
    ),
    _I(
        "capas",
        "Capas",
        "Vista y navegación",
        '<path d="M12 4l9 4.5-9 4.5-9-4.5z"/><path d="M3 12.5l9 4.5 9-4.5"/>'
        '<path d="M3 16.5l9 4.5 9-4.5"/>',
        "Capas del plano DXF (#75)",
    ),
    _I(
        "medir",
        "Medir",
        "Vista y navegación",
        '<path d="M3.5 16.5l13-13 4 4-13 13z"/><path d="M7.5 12.5l2 2M10.5 9.5l2 2M13.5 6.5l2 2"/>',
        "Edición gráfica (#31)",
    ),
    _I(
        "cotas",
        "Cotas",
        "Vista y navegación",
        '<path d="M4 6v12M20 6v12M4 12h16"/>'
        '<path d="M7 9.5L4.5 12 7 14.5M17 9.5l2.5 2.5-2.5 2.5"/>',
        "Menú Ver > Cotas de la planta (U9); planta y láminas (#95)",
        en_uso=True,
    ),
    _I(
        "ocultar",
        "Ocultar",
        "Vista y navegación",
        _OJO + '<path d="M4 20L20 4"/>',
        "Árbol del modelo y capas",
    ),
    # Enganches y proyección (barras de dibujo y visor, en uso desde el 01/12/2026).
    _I(
        "enganche_grilla",
        "Enganche a la grilla",
        "Vista y navegación",
        '<path d="M4 4h.01M12 4h.01M20 4h.01M4 12h.01M20 12h.01M4 20h.01M12 20h.01M20 20h.01"/>'
        '<path d="M12 8.5l3.5 3.5-3.5 3.5-3.5-3.5z"/>',
        "Barras Enganche: grilla",
        en_uso=True,
    ),
    _I(
        "enganche_ejes",
        "Enganche a los ejes",
        "Vista y navegación",
        '<circle cx="12" cy="4.5" r="2.3"/><path d="M12 6.8v14.2" stroke-dasharray="2 2.2"/>'
        '<path d="M12 10.5l3 3-3 3-3-3z"/>',
        "Barra Enganche de la planta: ejes",
        en_uso=True,
    ),
    _I(
        "enganche_extremos",
        "Enganche a los extremos",
        "Vista y navegación",
        '<path d="M4 20L15.5 8.5"/><rect x="14.5" y="3.5" width="6" height="6" rx="0.5"/>',
        "Barras Enganche: extremos y nudos",
        en_uso=True,
    ),
    _I(
        "enganche_medio",
        "Enganche al medio",
        "Vista y navegación",
        '<path d="M3 18h18"/><path d="M12 9l4 7H8z"/>',
        "Barras Enganche: punto medio",
        en_uso=True,
    ),
    _I(
        "enganche_cruces",
        "Enganche a los cruces",
        "Vista y navegación",
        '<path d="M4 19L20 5M4 5l16 14"/><circle cx="12" cy="12" r="3"/>',
        "Barras Enganche: cruces",
        en_uso=True,
    ),
    # Más enganches con su lista desplegable (Idea 2, U3, en uso desde el 02/12/2026).
    _I(
        "enganches",
        "Enganches",
        "Vista y navegación",
        '<path d="M5 4h4v8a3 3 0 0 0 6 0V4h4v8a7 7 0 0 1-14 0z"/><path d="M5 8h4M15 8h4"/>',
        "Barras de dibujo: lista desplegable de enganches",
        en_uso=True,
    ),
    _I(
        "enganche_perpendicular",
        "Enganche perpendicular",
        "Vista y navegación",
        '<path d="M3 19h18"/><path d="M12 19V7"/><circle cx="12" cy="4.6" r="1.6"/>'
        '<path d="M12 15h4v4"/>',
        "Barras Enganche: pie de la perpendicular",
        en_uso=True,
    ),
    _I(
        "enganche_sobre",
        "Enganche sobre el elemento",
        "Vista y navegación",
        '<path d="M4 20L20 4"/><path d="M12 8.5l3.5 3.5-3.5 3.5-3.5-3.5z"/>',
        "Barras Enganche: el punto más cercano sobre un elemento",
        en_uso=True,
    ),
    _I(
        "enganche_polar",
        "Enganche polar",
        "Vista y navegación",
        '<circle cx="5" cy="19" r="1.6"/><path d="M6.6 19H21"/>'
        '<path d="M6.3 17.7L19 7" stroke-dasharray="2 2.2"/><path d="M13 19a8 8 0 0 0-1.9-5.2"/>',
        "Barras Enganche: líneas polares desde el punto anterior",
        en_uso=True,
    ),
    _I(
        "enganche_guias",
        "Enganche a las guías",
        "Vista y navegación",
        '<path d="M3 9h6M15 21v-6"/><path d="M9 9h12M15 15V3" stroke-dasharray="1.8 2.2"/>'
        '<path d="M12.6 6.6l4.8 4.8M17.4 6.6l-4.8 4.8"/>',
        "Barras Enganche: prolongaciones y cruce de guías",
        en_uso=True,
    ),
    _I(
        "orto",
        "Ortogonal (F8)",
        "Vista y navegación",
        '<path d="M5 3.5V19h15.5"/><path d="M5 13h6v6"/>',
        "Barras Enganche: Orto (F8)",
        en_uso=True,
    ),
    _I(
        "proyeccion_paralela",
        "Proyección paralela",
        "Vista y navegación",
        '<path d="M3 7h18M3 17h18"/><path d="M7 4v16M17 4v16"/>',
        "Visor 3D: proyección paralela",
        en_uso=True,
    ),
    _I(
        "proyeccion_perspectiva",
        "Perspectiva",
        "Vista y navegación",
        '<path d="M3 4l18 4v8L3 20z"/><path d="M12 6v12"/>',
        "Visor 3D: perspectiva",
        en_uso=True,
    ),
    # --- Modelo de cálculo (árbol del modelo, en uso) ---
    _I(
        "nudos",
        "Nudos",
        "Modelo de cálculo",
        '<circle cx="8" cy="8" r="2.6"/><path d="M8 1.8v2.4M8 11.8v2.4M1.8 8h2.4M11.8 8h2.4"/>',
        "Árbol del modelo",
        True,
        16,
    ),
    _I(
        "barras",
        "Barras",
        "Modelo de cálculo",
        '<path d="M4.6 11.4l6.8-6.8"/><circle cx="3.4" cy="12.6" r="1.7"/>'
        '<circle cx="12.6" cy="3.4" r="1.7"/>',
        "Árbol del modelo",
        True,
        16,
    ),
    _I(
        "apoyos",
        "Apoyos",
        "Modelo de cálculo",
        '<path d="M8 3.2l4.2 6.3H3.8z"/><path d="M2.5 12.3h11"/>'
        '<path d="M4 14.6l1.5-2.3M7.2 14.6l1.5-2.3M10.4 14.6l1.5-2.3"/>',
        "Árbol del modelo",
        True,
        16,
    ),
    _I(
        "secciones",
        "Secciones",
        "Modelo de cálculo",
        '<path d="M3.5 2.8h9M3.5 13.2h9M8 2.8v10.4"/>'
        '<path d="M5.8 2.8v1.6M10.2 2.8v1.6M5.8 13.2v-1.6M10.2 13.2v-1.6"/>',
        "Árbol del modelo",
        True,
        16,
    ),
    _I(
        "empotramiento",
        "Empotramiento",
        "Modelo de cálculo",
        '<path d="M7 4v16"/><path d="M7 12h13"/><path d="M7 6.5l-3 3M7 11l-3 3M7 15.5l-3 3"/>',
        "Edición de apoyos del pórtico (#31); en el edificio lo reemplaza vinculo_empotrado (U5)",
    ),
    _I(
        "apoyo_articulado",
        "Apoyo articulado",
        "Modelo de cálculo",
        '<path d="M12 4v8"/><circle cx="12" cy="13.5" r="1.5"/><path d="M12 15l-5 5h10z"/>'
        '<path d="M5 21h14"/>',
        "Edición de apoyos del pórtico (#31); en el edificio lo reemplaza vinculo_articulado (U5)",
    ),
    _I(
        "apoyo_movil",
        "Apoyo móvil",
        "Modelo de cálculo",
        '<path d="M12 4l5 7H7z"/><circle cx="9" cy="14.2" r="1.6"/>'
        '<circle cx="15" cy="14.2" r="1.6"/>'
        '<path d="M4 17.8h16"/>',
        "Edición de apoyos (#31)",
    ),
    _I(
        "resorte",
        "Apoyo elástico",
        "Modelo de cálculo",
        '<path d="M12 3v3l4 1.5-8 3 8 3-8 3 4 1.5v2"/><path d="M6 20h12"/>',
        "Apoyos elásticos y suelo (#88); en el edificio lo reemplaza vinculo_elastico (U5)",
    ),
    _I(
        "articulacion",
        "Articulación",
        "Modelo de cálculo",
        '<path d="M3 12h6.2M14.8 12H21"/><circle cx="12" cy="12" r="2.8"/>',
        "Herramienta Articulación de la planta del edificio (U5); variante B del extremo "
        "articulado, a 16 px",
        True,
    ),
    # --- Estados de vínculos y extremos del edificio (U5, aprobados el 22/12/2026) ---
    # Variante A (rayado, convención de planos): botones, Propiedades y la planta.
    # Variante B (maciza, legible a 16 px): reservada para el árbol. Los rellenos se
    # hacen con trazos (la familia es solo trazo).
    _I(
        "vinculo_empotrado",
        "Empotrado",
        "Modelo de cálculo",
        '<path d="M12 3v13"/><path d="M5 16h14"/>'
        '<path d="M7.5 16l-2.2 2.6M11 16l-2.2 2.6M14.5 16l-2.2 2.6M18 16l-2.2 2.6"/>',
        "Vínculo con la fundación de columnas y muros (U5) y ventana Columna",
        True,
    ),
    _I(
        "vinculo_articulado",
        "Articulado",
        "Modelo de cálculo",
        '<path d="M12 3v8.2"/><circle cx="12" cy="12.9" r="1.7"/>'
        '<path d="M12 14.6L7.8 19h8.4z"/><path d="M5.5 19h13"/>',
        "Vínculo con la fundación de columnas y muros (U5) y ventana Columna",
        True,
    ),
    _I(
        "vinculo_elastico",
        "Elástico",
        "Modelo de cálculo",
        '<path d="M12 3v3.6l3.6 1.3-7.2 2.5 7.2 2.5-7.2 2.5L12 16.6"/>'
        '<path d="M6 16.6h12"/>'
        '<path d="M8.5 16.6l-2.2 2.6M12 16.6l-2.2 2.6M15.5 16.6l-2.2 2.6"/>',
        "Vínculo con la fundación de columnas y muros (U5) y ventana Columna",
        True,
    ),
    _I(
        "vinculo_empotrado_macizo",
        "Empotrado (macizo)",
        "Modelo de cálculo",
        '<path d="M12 3v12"/><rect x="5.85" y="15.85" width="12.3" height="2.8"/>'
        '<path d="M6.7 17.25h10.6"/>',
        "Árbol del edificio a 16 px (U5, variante B)",
    ),
    _I(
        "vinculo_articulado_macizo",
        "Articulado (macizo)",
        "Modelo de cálculo",
        '<path d="M12 3v8.2"/><circle cx="12" cy="12.9" r="1.7"/>'
        '<path d="M12 14.6L7.8 19.5h8.4z"/><path d="M12 16.6l-2 2.2h4z"/>',
        "Árbol del edificio a 16 px (U5, variante B)",
    ),
    _I(
        "vinculo_elastico_macizo",
        "Elástico (macizo)",
        "Modelo de cálculo",
        '<path d="M12 3v3.6l3.6 1.3-7.2 2.5 7.2 2.5-7.2 2.5L12 16.6"/>'
        '<rect x="6.85" y="17.45" width="10.3" height="1.7"/>',
        "Árbol del edificio a 16 px (U5, variante B)",
    ),
    _I(
        "extremo_continuo",
        "Continuo",
        "Modelo de cálculo",
        '<path d="M3 12h18"/><path d="M15 4v16"/>'
        '<rect x="13.65" y="10.65" width="2.7" height="2.7"/>',
        "Extremos de las vigas del edificio (U5)",
        True,
    ),
    _I(
        "extremo_articulado",
        "Articulado",
        "Modelo de cálculo",
        '<path d="M3 12h9.4"/><circle cx="14.6" cy="12" r="2.2"/><path d="M18.6 4v16"/>',
        "Extremos de las vigas del edificio (U5)",
        True,
    ),
    _I(
        "extremo_continuo_macizo",
        "Continuo (macizo)",
        "Modelo de cálculo",
        '<path d="M3 12h13"/><path d="M16 4v16"/>'
        '<path d="M12.2 12L16 8.2V15.8z"/><path d="M14.4 12l1-1v2z"/>',
        "Árbol del edificio a 16 px (U5, variante B)",
    ),
    _I(
        "base_continua",
        "Base continua",
        "Modelo de cálculo",
        '<path d="M12 3v14"/><path d="M4 17h16"/>'
        '<rect x="10.65" y="15.65" width="2.7" height="2.7"/>',
        "Extremos de las columnas del edificio (U5)",
        True,
    ),
    _I(
        "base_articulada",
        "Base articulada",
        "Modelo de cálculo",
        '<path d="M12 3v10"/><circle cx="12" cy="15" r="2"/><path d="M4 17h16"/>',
        "Extremos de las columnas del edificio (U5)",
        True,
    ),
    _I(
        "cabeza_continua",
        "Cabeza continua",
        "Modelo de cálculo",
        '<path d="M4 7h16"/><path d="M12 7v14"/>'
        '<rect x="10.65" y="5.65" width="2.7" height="2.7"/>',
        "Extremos de las columnas del edificio (U5)",
        True,
    ),
    _I(
        "cabeza_articulada",
        "Cabeza articulada",
        "Modelo de cálculo",
        '<path d="M4 7h16"/><circle cx="12" cy="9" r="2"/><path d="M12 11v10"/>',
        "Extremos de las columnas del edificio (U5)",
        True,
    ),
    _I(
        "brazo_rigido",
        "Brazo rígido",
        "Modelo de cálculo",
        '<circle cx="4.8" cy="12" r="2"/><path d="M6.8 10.4h5.7v3.2H6.8"/><path d="M12.5 12H21"/>',
        "Brazos rígidos (#13)",
    ),
    _I(
        "diafragma",
        "Diafragma rígido",
        "Modelo de cálculo",
        '<path d="M3 16l4-4h14l-4 4z"/><path d="M7 7h9.5M14 4.5L16.5 7 14 9.5"/>',
        "Diafragma por piso (#14)",
    ),
    _I(
        "masa",
        "Masa",
        "Modelo de cálculo",
        '<path d="M7 9h10l3 11H4z"/><path d="M9.5 9a2.5 2.5 0 1 1 5 0"/>',
        "Masas para dinámica (#16)",
    ),
    _I(
        "combinaciones",
        "Combinaciones",
        "Modelo de cálculo",
        '<path d="M12.2 3H4l4.4 5L4 13h8.2"/>',
        "Árbol del modelo",
        True,
        16,
    ),
    _I(
        "materiales",
        "Materiales",
        "Modelo de cálculo",
        '<path d="M8 2.2l5.2 3v5.6L8 13.8l-5.2-3V5.2z"/>'
        '<path d="M8 8v5.8M8 8l5.2-2.8M8 8L2.8 5.2"/>',
        "Árbol del modelo físico",
        True,
        16,
    ),
    # --- Modelo físico del edificio (#73) ---
    _I(
        "plantas",
        "Plantas",
        "Modelo físico",
        '<path d="M5 20V4h14v16"/><path d="M3 20h18"/><path d="M5 9.3h14M5 14.6h14"/>',
        "Modo Edificio: gestor de plantas",
        True,
    ),
    _I(
        "pisos",
        "Pisos",
        "Modelo físico",
        '<path d="M2 5.5h12M2 10.5h12"/><path d="M3.5 5.5v5M12.5 5.5v5"/>',
        "Árbol del modelo físico",
        True,
        16,
    ),
    _I(
        "ejes",
        "Ejes",
        "Modelo físico",
        '<circle cx="8" cy="3.6" r="2"/><path d="M8 5.6v8.8" stroke-dasharray="2 1.6"/>',
        "Árbol del modelo físico",
        True,
        16,
    ),
    _I(
        "columnas",
        "Columnas",
        "Modelo físico",
        '<path d="M8 8h8v8H8zM9.4 9.4h5.2v5.2H9.4zM10.8 10.8h2.4v2.4h-2.4zM12 11.5v1"/>'
        '<path d="M12 1.8v2.6M12 19.6v2.6M1.8 12h2.6M19.6 12h2.6"/>',
        "Árbol del modelo físico; barra de dibujo",
        True,
    ),
    _I(
        "seccion_rectangular",
        "Sección rectangular",
        "Modelo físico",
        '<rect x="7" y="3" width="10" height="18"/>',
        "Sección por tramo de la ventana Columna (Idea 6)",
        True,
    ),
    _I(
        "seccion_circular",
        "Sección circular",
        "Modelo físico",
        '<circle cx="12" cy="12" r="8"/>',
        "Sección por tramo de la ventana Columna (Idea 6)",
        True,
    ),
    _I(
        "vigas",
        "Vigas",
        "Modelo físico",
        '<path d="M2 7.5h20M2 16.5h20"/><path d="M8.2 7.5l-4 9M14 7.5l-4 9M19.8 7.5l-4 9"/>',
        "Árbol del modelo físico; barra de dibujo",
        True,
    ),
    _I(
        "losas",
        "Losas",
        "Modelo físico",
        '<rect x="2.8" y="4" width="18.4" height="16" rx="1"/>'
        '<path d="M6.8 12h10.4M9.2 9.4L6.6 12l2.6 2.6M14.8 9.4l2.6 2.6-2.6 2.6"/>',
        "Árbol del modelo físico; barra de dibujo",
        True,
    ),
    _I(
        "muros",
        "Muros",
        "Modelo físico",
        '<rect x="2" y="3" width="12" height="10" rx="0.6"/><path d="M2 8h12M6 3v5M10 8v5"/>',
        "Árbol del modelo físico",
        True,
        16,
    ),
    _I(
        "cota_nivel",
        "Nivel",
        "Modelo físico",
        '<path d="M10 6h10M10 12h10M10 18h10"/><path d="M3 9.5h4L5 12z"/>',
        "Cotas de piso en alzado (#73)",
    ),
    _I(
        "abertura",
        "Abertura en losa",
        "Modelo físico",
        '<rect x="3" y="4.5" width="18" height="15" rx="1"/>'
        '<path d="M9 9h6v6H9z" stroke-dasharray="2.2 1.6"/>',
        "Herramienta Hueco y sección Huecos del árbol (#148); huecos de muros (#86)",
        en_uso=True,
    ),
    _I(
        "fijo_centro",
        "Punto fijo: centro",
        "Modelo físico",
        '<rect x="5.5" y="5.5" width="13" height="13"/><circle cx="12" cy="12" r="1.5"/>',
        "Punto fijo de la columna: herramienta Columna, Propiedades y ventana Columna (#144)",
        en_uso=True,
    ),
    _I(
        "fijo_xm",
        "Punto fijo: Cara X−",
        "Modelo físico",
        '<rect x="5.5" y="5.5" width="13" height="13"/><circle cx="5.5" cy="12" r="1.5"/>',
        "Punto fijo de la columna: herramienta Columna, Propiedades y ventana Columna (#144)",
        en_uso=True,
    ),
    _I(
        "fijo_xp",
        "Punto fijo: Cara X+",
        "Modelo físico",
        '<rect x="5.5" y="5.5" width="13" height="13"/><circle cx="18.5" cy="12" r="1.5"/>',
        "Punto fijo de la columna: herramienta Columna, Propiedades y ventana Columna (#144)",
        en_uso=True,
    ),
    _I(
        "fijo_ym",
        "Punto fijo: Cara Y−",
        "Modelo físico",
        '<rect x="5.5" y="5.5" width="13" height="13"/><circle cx="12" cy="18.5" r="1.5"/>',
        "Punto fijo de la columna: herramienta Columna, Propiedades y ventana Columna (#144)",
        en_uso=True,
    ),
    _I(
        "fijo_yp",
        "Punto fijo: Cara Y+",
        "Modelo físico",
        '<rect x="5.5" y="5.5" width="13" height="13"/><circle cx="12" cy="5.5" r="1.5"/>',
        "Punto fijo de la columna: herramienta Columna, Propiedades y ventana Columna (#144)",
        en_uso=True,
    ),
    _I(
        "fijo_xm_ym",
        "Punto fijo: Esquina X− Y−",
        "Modelo físico",
        '<rect x="5.5" y="5.5" width="13" height="13"/><circle cx="5.5" cy="18.5" r="1.5"/>',
        "Punto fijo de la columna: herramienta Columna, Propiedades y ventana Columna (#144)",
        en_uso=True,
    ),
    _I(
        "fijo_xp_ym",
        "Punto fijo: Esquina X+ Y−",
        "Modelo físico",
        '<rect x="5.5" y="5.5" width="13" height="13"/><circle cx="18.5" cy="18.5" r="1.5"/>',
        "Punto fijo de la columna: herramienta Columna, Propiedades y ventana Columna (#144)",
        en_uso=True,
    ),
    _I(
        "fijo_xm_yp",
        "Punto fijo: Esquina X− Y+",
        "Modelo físico",
        '<rect x="5.5" y="5.5" width="13" height="13"/><circle cx="5.5" cy="5.5" r="1.5"/>',
        "Punto fijo de la columna: herramienta Columna, Propiedades y ventana Columna (#144)",
        en_uso=True,
    ),
    _I(
        "fijo_xp_yp",
        "Punto fijo: Esquina X+ Y+",
        "Modelo físico",
        '<rect x="5.5" y="5.5" width="13" height="13"/><circle cx="18.5" cy="5.5" r="1.5"/>',
        "Punto fijo de la columna: herramienta Columna, Propiedades y ventana Columna (#144)",
        en_uso=True,
    ),
    _I(
        "fijo_auto",
        "Punto fijo automático",
        "Modelo físico",
        '<rect x="5.5" y="5.5" width="13" height="13" stroke-dasharray="2.5 2.5"/>'
        '<path d="M9 15l3-7 3 7M10.2 12.6h3.6"/>',
        "Herramienta Columna: centro, cara o esquina según los ejes extremos (#144)",
        en_uso=True,
    ),
    _I(
        "escalera",
        "Escalera",
        "Modelo físico",
        '<path d="M3 20h4v-4h4v-4h4V8h4V4h2"/>',
        "Escaleras (#89)",
    ),
    _I(
        "fundacion",
        "Fundación",
        "Modelo físico",
        '<path d="M10 3v9M14 3v9"/><path d="M4 12h16v4.5H4z"/>'
        '<path d="M2.5 20h19" stroke-dasharray="2 2"/>',
        "Fundaciones (#88)",
    ),
    _I(
        "pilote",
        "Pilotes",
        "Modelo físico",
        '<rect x="4" y="4" width="16" height="5" rx="0.6"/><path d="M8 9v11M16 9v11"/>'
        '<path d="M2.5 12.5h19" stroke-dasharray="2 2"/>',
        "Fundaciones profundas (#88)",
    ),
    _I(
        "tanque",
        "Tanque",
        "Modelo físico",
        '<ellipse cx="12" cy="6" rx="7" ry="2.5"/>'
        '<path d="M5 6v12c0 1.4 3.1 2.5 7 2.5s7-1.1 7-2.5V6"/>',
        "Tanques (#89)",
    ),
    _I(
        "contencion",
        "Muro de contención",
        "Modelo físico",
        '<path d="M8 3h3v14h7v3H4v-3h4z"/><path d="M14 9l4-4M14 13.5l6.5-6.5M17.5 14l3-3"/>',
        "Muros de contención (#89)",
    ),
    _I(
        "grilla_ejes",
        "Grilla de ejes",
        "Modelo físico",
        '<circle cx="8" cy="4.5" r="2"/><circle cx="16" cy="4.5" r="2"/>'
        '<path d="M8 6.5v14M16 6.5v14M3.5 11h17M3.5 17h17" stroke-dasharray="2.6 1.9"/>',
        "Barra de dibujo del edificio: grilla de ejes en un paso (Idea 5, M14)",
        en_uso=True,
    ),
    _I(
        "vigas_auto",
        "Vigas automáticas",
        "Modelo físico",
        '<rect x="2.5" y="13" width="4" height="7" rx=".6"/>'
        '<rect x="17.5" y="13" width="4" height="7" rx=".6"/><path d="M6.5 14.5h11M6.5 17.5h11"/>'
        '<path d="M12 2.5l1.1 2.9 2.9 1.1-2.9 1.1L12 10.5l-1.1-2.9L8 6.5l2.9-1.1z"/>',
        "Barra de dibujo del edificio: vigas sobre los ejes entre columnas (Idea 5, M15)",
        en_uso=True,
    ),
    _I(
        "losas_auto",
        "Losas automáticas",
        "Modelo físico",
        '<path d="M2.5 20.5l3-7h16l-3 7z"/><path d="M8 20.5l2-4.5M13.5 20.5l2-4.5"/>'
        '<path d="M12 2.5l1.1 2.9 2.9 1.1-2.9 1.1L12 10.5l-1.1-2.9L8 6.5l2.9-1.1z"/>',
        "Barra de dibujo del edificio: losas en los paños cerrados (Idea 5, M16)",
        en_uso=True,
    ),
    _I(
        "mover",
        "Mover",
        "Modelo físico",
        '<path d="M12 3v18M3 12h18"/>'
        '<path d="M9 6l3-3 3 3M9 18l3 3 3-3M6 9l-3 3 3 3M18 9l3 3-3 3"/>',
        "Mover con punto base y destino (Idea 5, M4)",
        en_uso=True,
    ),
    _I(
        "filtro",
        "Elegir por filtro",
        "Modelo físico",
        '<path d="M3.5 4.5h17l-6.5 8v6l-4 2v-8z"/>',
        "Título del árbol: elegir por tipo, sección, material o piso (Idea 5, M2)",
        en_uso=True,
    ),
    _I(
        "revision_geometria",
        "Revisión de geometría",
        "Modelo físico",
        '<circle cx="10.5" cy="10.5" r="6.5"/><path d="M15.2 15.2L20.5 20.5"/>'
        '<path d="M7.6 10.6l2 2 3.4-4"/>',
        "Menús Modelo y Calcular: revisión del modelo (Idea 5, M32)",
        True,
    ),
    _I(
        "fusionar",
        "Fusionar nudos",
        "Modelo físico",
        '<circle cx="5" cy="5.5" r="2"/><circle cx="5" cy="18.5" r="2"/>'
        '<path d="M6.8 6.8l6.4 4M6.8 17.2l6.4-4"/><circle cx="17.5" cy="12" r="3.2"/>',
        "Fusionar nudos cercanos con tolerancia (Idea 5, M33)",
        en_uso=True,
    ),
    _I(
        "planta_tipo",
        "Planta tipo",
        "Modelo físico",
        '<path d="M3.5 5.5h12M3.5 12h12M3.5 18.5h12"/><path d="M18.5 5.5h2v13h-2"/>',
        "Plantas tipo vinculadas (Idea 5, M36)",
    ),
    _I(
        "reemplazar",
        "Reemplazar en todo el modelo",
        "Modelo físico",
        '<rect x="3" y="3.5" width="7" height="7" rx="1"/>'
        '<rect x="14" y="13.5" width="7" height="7" rx="1"/>'
        '<path d="M13 6.5h4a1.5 1.5 0 0 1 1.5 1.5v3M16.5 9.5l2 2 2-2"/>'
        '<path d="M11 17.5H7a1.5 1.5 0 0 1-1.5-1.5v-3M7.5 14.5l-2-2-2 2"/>',
        "Reemplazar una sección o material en todo el modelo (Idea 5, M37)",
    ),
    # --- Cargas ---
    _I(
        "cargas",
        "Cargas",
        "Cargas",
        '<path d="M8 1.8v7.6"/><path d="M5 6.6l3 3 3-3"/><path d="M2.5 13h11"/>',
        "Árbol del modelo; carga puntual",
        True,
        16,
    ),
    _I(
        "carga_puntual",
        "Carga puntual",
        "Cargas",
        '<path d="M3 20h18"/><path d="M12 3v13"/><path d="M8 12l4 4 4-4"/>',
        "Barra Dibujar de la vista 2D: carga puntual en nudos y barras; etapa Cargas del "
        "edificio: carga puntual en la planta (U19)",
        True,
    ),
    _I(
        "carga_repartida",
        "Carga repartida",
        "Cargas",
        '<path d="M3 20h18"/><path d="M4 5h16"/><path d="M7 5v10M12 5v10M17 5v10"/>'
        '<path d="M5 13l2 2 2-2M10 13l2 2 2-2M15 13l2 2 2-2"/>',
        "Barra Dibujar de la vista 2D: carga repartida en barras",
        True,
    ),
    _I(
        "carga_trapezoidal",
        "Carga trapezoidal",
        "Cargas",
        '<path d="M3 11l18-7"/><path d="M5 10.2v4.3M12 7.5v7M19 4.8v9.7"/>'
        '<path d="M3 12.5l2 2 2-2M10 12.5l2 2 2-2M17 12.5l2 2 2-2"/><path d="M3 19.5h18"/>',
        "Cargas trapezoidales en barras (#2, #31)",
    ),
    _I(
        "cargas_planta",
        "Cargas de la planta",
        "Cargas",
        '<path d="M3 5h18v14H3z"/><path d="M3 5l6 7-6 7M21 5l-6 7 6 7M9 12h6"/>',
        "Etapa Cargas",
        True,
    ),
    _I(
        "carga_lineal_losa",
        "Carga lineal en losa",
        "Cargas",
        '<path d="M3 5h18v14H3z"/><path d="M6 11h12M6 13h12"/>',
        "Etapa Cargas del edificio: carga lineal en la planta, tabiques (U19, #78)",
        True,
    ),
    _I(
        "carga_zona",
        "Carga en zona",
        "Cargas",
        '<rect x="3" y="4" width="18" height="16" rx="1"/>'
        '<path d="M8 8.5h9v7H8z"/><path d="M8 12.5l4-4M8 15.5l7-7M11 15.5l6-6M14 15.5l3-3"/>',
        "Etapa Cargas del edificio: carga de superficie en una zona de la losa (U19, #78)",
        True,
    ),
    _I(
        "momento",
        "Momento concentrado",
        "Cargas",
        '<path d="M3 18h18"/><path d="M6 14a6 6 0 0 1 12 0"/>'
        '<path d="M14.5 12.5l3.5 1.5 1.5-3.5"/>',
        "Momentos puntuales (#3, #31)",
    ),
    _I(
        "temperatura",
        "Temperatura",
        "Cargas",
        '<path d="M10 14.5V5a2 2 0 0 1 4 0v9.5a4 4 0 1 1-4 0z"/><path d="M12 9v7.5"/>',
        "Cargas térmicas (#4)",
    ),
    _I(
        "uso",
        "Cargas por uso",
        "Cargas",
        '<circle cx="9" cy="7" r="2.8"/><path d="M4 20v-2.5a5 5 0 0 1 10 0V20"/>'
        '<circle cx="16.8" cy="8.2" r="2.2"/><path d="M16 12.8a4 4 0 0 1 4.5 4V20"/>',
        "Cargas por uso del local (#79)",
        en_uso=True,
    ),
    _I(
        "viento",
        "Viento",
        "Cargas",
        '<path d="M3 8h10.5a2.8 2.8 0 1 0-2.8-2.8"/><path d="M3 12h15a3 3 0 1 1-3 3"/>'
        '<path d="M3 16h7"/>',
        "Menú Cargas: viento por piso; viento según norma (#80)",
        True,
    ),
    _I(
        "sismo",
        "Sismo",
        "Cargas",
        '<path d="M2 12h3.5l2-5 3 11 3-14 3 12 2-4H22"/>',
        "Sismo estático y espectro normativo (#81)",
    ),
    _I(
        "nieve",
        "Nieve",
        "Cargas",
        '<path d="M12 3v18M4.2 7.5l15.6 9M4.2 16.5l15.6-9"/>'
        '<path d="M9.5 4.5L12 6.5l2.5-2M9.5 19.5L12 17.5l2.5 2"/>',
        "Caso de carga S (#79)",
    ),
    _I(
        "empuje_suelo",
        "Empuje de suelo",
        "Cargas",
        '<path d="M5 3v18"/><path d="M5 3l13 18H5"/><path d="M13.5 16H7"/>'
        '<path d="M9 14l-2 2 2 2"/>',
        "Caso H, muros de contención (#89)",
    ),
    _I(
        "envolvente",
        "Envolvente",
        "Cargas",
        '<path d="M3 12c4-8.5 14-8.5 18 0"/><path d="M3 12c4 8.5 14 8.5 18 0"/>'
        '<path d="M3 12h18" stroke-dasharray="2 2"/>',
        "Combinaciones y envolventes (#21)",
    ),
    # --- Análisis y resultados ---
    _I(
        "deformada",
        "Deformada",
        "Análisis y resultados",
        '<path d="M5 20V6h12v14" stroke-dasharray="2 2"/>'
        '<path d="M5 20c0-6 1-10 3.5-14h12c-2 4-3 8-3.5 14"/><path d="M3 20h18"/>',
        "Diagrama Deformada",
        en_uso=True,
    ),
    _I(
        "ventana_deformada",
        "Ventana de deformada",
        "Análisis y resultados",
        '<rect x="3" y="3.5" width="18" height="17" rx="1.5"/><path d="M3 7.5h18"/>'
        '<path d="M7.5 17.5c0-2.6.6-4.6 2-6.5h6.5c-1.1 2-1.7 4-1.8 6.5"/>',
        "Abre la ventana de deformada con caso, variable, emulación y vistas (Idea 13)",
        en_uso=True,
    ),
    _I(
        "reproducir",
        "Emular",
        "Análisis y resultados",
        '<path d="M8 5.5v13l10.5-6.5z"/>',
        "Ventana de deformada: emular (animar) la deformada (Idea 13)",
        en_uso=True,
    ),
    _I(
        "pausa",
        "Pausa",
        "Análisis y resultados",
        '<path d="M9 5.5v13"/><path d="M15 5.5v13"/>',
        "Ventana de deformada: detener la emulación (Idea 13)",
        en_uso=True,
    ),
    _I(
        "al_extremo",
        "Ir al extremo",
        "Análisis y resultados",
        '<path d="M4.5 12h11"/><path d="M11.5 7.5l4.5 4.5-4.5 4.5"/><path d="M19.5 5.5v13"/>',
        "Ventana de deformada: llevar la fase al 100 % (Idea 13)",
        en_uso=True,
    ),
    _I(
        "momento_flector",
        "Momento flector",
        "Análisis y resultados",
        '<path d="M3 7h18"/><path d="M3 7c3 11 15 11 18 0"/><path d="M8 7v6.5M12 7v8M16 7v6.5"/>',
        "Diagramas de esfuerzos; etapa Cálculo",
        en_uso=True,
    ),
    _I(
        "cortante",
        "Cortante",
        "Análisis y resultados",
        '<path d="M3 12h18"/><path d="M3 12V5l18 14v-7"/><path d="M7.5 8.5V12M16.5 12v3.5"/>',
        "Diagramas de esfuerzos",
        en_uso=True,
    ),
    _I(
        "axil",
        "Esfuerzo axil",
        "Análisis y resultados",
        '<path d="M3 15.5h18"/><path d="M3 15.5V8.5h18v7"/><path d="M8 8.5v7M13 8.5v7M18 8.5v7"/>',
        "Diagramas de esfuerzos",
        en_uso=True,
    ),
    _I(
        "plano_xy",
        "Plano x-y local (Mz, Vy)",
        "Análisis y resultados",
        '<path d="M3.5 4.5h17v15h-17z" stroke-dasharray="2 2"/>'
        '<path d="M3.5 8.5h17"/><path d="M3.5 8.5c3 9 14 9 17 0"/>',
        "Diagramas del edificio en el plano x-y local (Mz, Vy); etapa Cálculo (U6)",
        en_uso=True,
    ),
    _I(
        "plano_xz",
        "Plano x-z local (My, Vz)",
        "Análisis y resultados",
        '<path d="M2 18.5h14l6-9H8z" stroke-dasharray="2 2"/>'
        '<path d="M5 14h14"/><path d="M5 14c1 5 11 5 14 0"/>',
        "Diagramas del edificio en el plano x-z local (My, Vz); etapa Cálculo (U6)",
        en_uso=True,
    ),
    _I(
        "reacciones",
        "Reacciones",
        "Análisis y resultados",
        '<path d="M12 3.5l4.5 6h-9z"/><path d="M5 9.5h14"/><path d="M12 21v-8"/>'
        '<path d="M9 16l3-3 3 3"/>',
        "Resultados de apoyos",
    ),
    _I(
        "modal",
        "Modos de vibración",
        "Análisis y resultados",
        '<path d="M3 21h18"/><path d="M12 21V3" stroke-dasharray="2 2"/>'
        '<path d="M12 21c-6-3-6-7 0-9s6-6 0-9"/><circle cx="8" cy="15.5" r="1.3"/>'
        '<circle cx="16" cy="7" r="1.3"/>',
        "Menú Calcular: análisis modal y espectral (#17)",
        True,
    ),
    _I(
        "espectro",
        "Espectro de respuesta",
        "Análisis y resultados",
        '<path d="M4 3.5V20h16.5"/><path d="M4 16l3-9h4.5c2 0 3.5 6 9 9"/>',
        "Espectro de respuesta (#18, #81)",
    ),
    _I(
        "p_delta",
        "P-Δ",
        "Análisis y resultados",
        '<path d="M4 21h10"/><path d="M8 21V7" stroke-dasharray="2 2"/>'
        '<path d="M8 21c0-6 2-10.5 6-14"/><path d="M14 2v4.5M12.2 4.8L14 6.6l1.8-1.8"/>',
        "Etapa Cálculo del edificio: prender el segundo orden P-Δ (#19)",
        True,
    ),
    _I(
        "tabla",
        "Tabla",
        "Análisis y resultados",
        '<rect x="3" y="4" width="18" height="16" rx="1.5"/><path d="M3 9h18M3 14.5h18M9 4v16"/>',
        "Tablas del modelo y resultados; origen *Propias* de la ventana Combinaciones (U5)",
        True,
    ),
    _I(
        "grafico",
        "Gráfico",
        "Análisis y resultados",
        '<path d="M4 3.5V20h16.5"/><path d="M7 15l4-5 3 3 5.5-6.5"/>',
        "Curvas y gráficos de resultados",
    ),
    _I(
        "valores",
        "Valores en el diagrama",
        "Análisis y resultados",
        '<path d="M3 20h18M3 20c2-7 6-10 9-10"/>'
        '<rect x="13" y="3.5" width="8" height="5.5" rx="1"/>'
        '<path d="M15.3 6.25h3.4"/>',
        "Etapa Cálculo: números sobre los diagramas",
        en_uso=True,
    ),
    # --- Diseño de hormigón (Fase 3 y 10) ---
    _I(
        "norma",
        "Norma",
        "Diseño de hormigón",
        '<path d="M5 4.5A1.5 1.5 0 0 1 6.5 3H19v15H6.5A1.5 1.5 0 0 0 5 19.5z"/>'
        '<path d="M5 19.5A1.5 1.5 0 0 0 6.5 21H19"/>'
        '<path d="M13.6 7.2c-.4-.6-1.1-.9-1.8-.9-1 0-1.8.6-1.8 1.4 0 1.9 3.8 1.2 3.8 3.3 '
        '0 .9-.8 1.5-1.8 1.5"/>'
        '<path d="M10.4 13.8c.4.6 1.1.9 1.8.9 1 0 1.8-.6 1.8-1.4 0-1.9-3.8-1.2-3.8-3.3"/>',
        "Barra de Dimensionamiento: norma de hormigón (capa de normas, docs/normas.md)",
        True,
    ),
    _I(
        "hormigon",
        "Hormigón armado",
        "Diseño de hormigón",
        '<rect x="5" y="3" width="14" height="18" rx="0.8"/><circle cx="8.6" cy="6.6" r="1.1"/>'
        '<circle cx="15.4" cy="6.6" r="1.1"/><circle cx="8.6" cy="17.4" r="1.1"/>'
        '<circle cx="15.4" cy="17.4" r="1.1"/>',
        "Etapa Diseño: hormigón (#22, #24); Configuración › Normas",
        True,
    ),
    _I(
        "armadura",
        "Armadura",
        "Diseño de hormigón",
        '<path d="M3 15h13a3.5 3.5 0 0 0 0-7h-3"/><path d="M6 13.5v3M9.5 13.5v3M13 13.5v3"/>',
        "Etapa Dimensionamiento; modelo de armado (#93)",
        en_uso=True,
    ),
    _I(
        "estribos",
        "Estribos",
        "Diseño de hormigón",
        '<path d="M10.5 3h6A1.5 1.5 0 0 1 18 4.5v15a1.5 1.5 0 0 1-1.5 1.5h-9'
        'A1.5 1.5 0 0 1 6 19.5v-15A1.5 1.5 0 0 1 7.5 3"/><path d="M7.5 3l3.6 3.6M6 4.5l3.6 3.6"/>',
        "Cortante y detalle de vigas (#23, #93); ventana Armado de viga (Idea 12)",
        en_uso=True,
    ),
    _I(
        "editar_armado",
        "Editar armado",
        "Diseño de hormigón",
        '<path d="M3 15h9a3.5 3.5 0 0 0 0-7h-1"/><path d="M5.5 13.5v3M9 13.5v3"/>'
        '<path d="M14.5 20.5l6-6-2-2-6 6-.6 2.6z"/>',
        "Etapa Dimensionamiento: abre la ventana Armado de viga (Idea 12)",
        en_uso=True,
    ),
    _I(
        "positiva",
        "Armadura positiva",
        "Diseño de hormigón",
        '<path d="M3 17h18"/><path d="M5 17v-3M19 17v-3"/><circle cx="8" cy="17" r="1.2"/>'
        '<circle cx="16" cy="17" r="1.2"/>',
        "Ventana Armado de viga: barras inferiores (Idea 12)",
        en_uso=True,
    ),
    _I(
        "negativa",
        "Armadura negativa",
        "Diseño de hormigón",
        '<path d="M3 7h18"/><path d="M5 7v3M19 7v3"/><circle cx="8" cy="7" r="1.2"/>'
        '<circle cx="16" cy="7" r="1.2"/>',
        "Ventana Armado de viga: barras superiores (Idea 12)",
        en_uso=True,
    ),
    _I(
        "montaje",
        "Armadura de montaje",
        "Diseño de hormigón",
        '<path d="M3 7h3M9 7h3M15 7h3"/><path d="M3 17h18" opacity=".35"/>',
        "Ventana Armado de viga: barras de montaje (Idea 12)",
        en_uso=True,
    ),
    _I(
        "refuerzo",
        "Refuerzo",
        "Diseño de hormigón",
        '<path d="M3 17h18M7 13h10"/><path d="M7 13v2M17 13v2"/>',
        "Ventana Armado de viga: barras de refuerzo (Idea 12)",
        en_uso=True,
    ),
    _I(
        "cortar",
        "Corte",
        "Diseño de hormigón",
        '<path d="M12 3v2M12 8v2M12 13v2M12 18v3"/><path d="M8 5H4M8 19H4M20 5h-4M20 19h-4"/>',
        "Ventana Armado de viga: sección de control (Idea 12)",
        en_uso=True,
    ),
    _I(
        "optimizar",
        "Optimizar",
        "Diseño de hormigón",
        '<path d="M4 18l5-6 4 3 7-9"/><path d="M15 6h5v5"/>',
        "Ventana Armado de viga: optimizar acero (Idea 12)",
        en_uso=True,
    ),
    _I(
        "interaccion",
        "Diagrama de interacción",
        "Diseño de hormigón",
        '<path d="M4 3v18M4 12h2"/><path d="M4 4.5C11 5 17 8.5 17 12.5S12 19 4 19.5"/>'
        '<circle cx="10.5" cy="12" r="1.3"/>',
        "Columnas: interacción biaxial (#24)",
    ),
    _I(
        "flecha",
        "Flecha",
        "Diseño de hormigón",
        '<path d="M3 7h18" stroke-dasharray="2 2"/><path d="M3 7q9 9 18 0"/>'
        '<path d="M12 7v4M10.3 9.6l1.7 1.7 1.7-1.7"/>',
        "Servicio: flechas (#90)",
    ),
    _I(
        "fisuracion",
        "Fisuración",
        "Diseño de hormigón",
        '<rect x="3" y="6" width="18" height="12" rx="0.8"/>'
        '<path d="M8.5 18l-.8-3 1.2-1.6-.6-2.4M15.5 18l.8-3-1.2-1.6.6-2.4"/>',
        "Servicio: fisuración (#90)",
    ),
    _I(
        "losa_nervada",
        "Losa nervada",
        "Diseño de hormigón",
        '<path d="M3 7h18v3.5H3z"/><path d="M5.5 10.5v6h3v-6M10.5 10.5v6h3v-6M15.5 10.5v6h3v-6"/>',
        "Losas nervadas (#101)",
    ),
    _I(
        "pretensado",
        "Pretensado",
        "Diseño de hormigón",
        '<rect x="3" y="7" width="18" height="10" rx="0.8"/><path d="M3 10q9 9 18 0"/>'
        '<path d="M1.5 10h1.5M21 10h1.5"/>',
        "Losas pretensadas (#102)",
    ),
    _I(
        "predimensionar",
        "Predimensionar",
        "Diseño de hormigón",
        '<rect x="9" y="4" width="8" height="14" rx="0.6"/>'
        '<path d="M5 4v14M3.8 6.2L5 4l1.2 2.2M3.8 15.8L5 18l1.2-2.2"/><path d="M9 21h8"/>',
        "Predimensionado (#82)",
        en_uso=True,
    ),
    _I(
        "deriva",
        "Deriva de piso",
        "Diseño de hormigón",
        '<path d="M3 21h18M6 21v-8h10v8"/><path d="M6 13l2.5-8h10L16 13"/>'
        '<path d="M6 13V5" stroke-dasharray="2 2"/><path d="M6 3h2.5"/>',
        "Servicio: derivas (#90)",
    ),
    _I(
        "vibracion",
        "Vibración de entrepiso",
        "Diseño de hormigón",
        '<path d="M3 16h18"/>'
        '<path d="M3 10c1.5-2.5 3-2.5 4.5 0s3 2.5 4.5 0 3-2.5 4.5 0 3 2.5 4.5 0"/>',
        "Servicio: vibraciones (#90)",
    ),
    _I(
        "dimensionar",
        "Dimensionar todo",
        "Diseño de hormigón",
        '<rect x="3" y="4" width="14" height="9" rx="1"/>'
        '<path d="M6.5 10h.01M10 10h.01M13.5 10h.01"/>'
        '<path d="M12 18l2.5 2.5 6-6"/>',
        "Etapa Dimensionamiento del edificio (Fase 3 y 10); ventana Armado de viga: "
        "proponer armado (Idea 12)",
        True,
    ),
    # --- Diseño de acero y mixtas (Fases 9 y 11) ---
    _I(
        "acero",
        "Perfil de acero",
        "Diseño de acero y mixtas",
        '<path d="M5 3.5h14v3.5h-5v10h5v3.5H5V17h5V7H5z"/>',
        "Catálogo de perfiles y barras de acero (#83, #84); Configuración › Normas",
        True,
    ),
    _I(
        "perfil_frio",
        "Perfil conformado en frío",
        "Diseño de acero y mixtas",
        '<path d="M18 7.5V4H7v16h11v-3.5"/>',
        "Perfiles conformados en frío (#100)",
    ),
    _I(
        "union_apernada",
        "Unión apernada",
        "Diseño de acero y mixtas",
        '<rect x="3" y="6" width="18" height="12" rx="1"/><path d="M12 6v12"/>'
        '<circle cx="7.5" cy="12" r="1.8"/><circle cx="16.5" cy="12" r="1.8"/>',
        "Uniones de acero (#85)",
    ),
    _I(
        "union_soldada",
        "Unión soldada",
        "Diseño de acero y mixtas",
        '<path d="M3 20h18M8 20V4"/><path d="M8 14l6 6"/><path d="M8 16.5l3.5 3.5M8 19l1 1"/>',
        "Uniones de acero, planos de taller (#85, #94)",
    ),
    _I(
        "placa_base",
        "Placa base",
        "Diseño de acero y mixtas",
        '<path d="M8 3h8M8 15h8M12 3v12"/><path d="M3 15h18v3H3z"/><path d="M6 18v3M18 18v3"/>',
        "Placas base (#85)",
    ),
    _I(
        "mixta",
        "Sección mixta",
        "Diseño de acero y mixtas",
        '<rect x="3.5" y="3.5" width="17" height="17" rx="0.8"/>'
        '<path d="M8 7.5h8M8 16.5h8M12 7.5v9"/>',
        "Vigas y columnas mixtas (#91)",
    ),
    _I(
        "losa_colaborante",
        "Losa colaborante",
        "Diseño de acero y mixtas",
        '<path d="M3 7h18"/><path d="M3 16.5h2.5l2-5h4l2 5h2.5l2-5H21"/>'
        '<path d="M3 7v9.5M21 7v4.5"/>',
        "Losa colaborante con chapa (#92)",
    ),
    # --- Documentos e intercambio (Fases 4, 7 y 12) ---
    _I(
        "memoria",
        "Memoria de cálculo",
        "Documentos e intercambio",
        _HOJA + '<path d="M8.5 12.5h7M8.5 16h7M8.5 9h2.5"/>',
        "Etapa Memoria (U10, 22/12/2026); memoria PDF (#28)",
        en_uso=True,
    ),
    _I(
        "plano_dxf",
        "Plano de arquitectura",
        "Documentos e intercambio",
        '<rect x="3" y="3" width="18" height="18" rx="1"/>'
        '<path d="M3 10h7v3M14 3v7h7M14 14.5V21"/>',
        "Importar DXF y reconocer el plano (#75)",
    ),
    _I(
        "reconocer",
        "Reconocer plano",
        "Documentos e intercambio",
        '<path d="M3 8V4.5A1.5 1.5 0 0 1 4.5 3H8M16 3h3.5A1.5 1.5 0 0 1 21 4.5V8'
        'M21 16v3.5a1.5 1.5 0 0 1-1.5 1.5H16M8 21H4.5A1.5 1.5 0 0 1 3 19.5V16"/>'
        '<path d="M7.5 7.5h3v3h-3zM13.5 7.5h3v3h-3z'
        'M7.5 13.5h3v3h-3zM13.5 13.5h3v3h-3z"/>',
        "Reconocer ejes, columnas, muros y losas (#75)",
    ),
    _I(
        "comparar",
        "Comparar revisiones",
        "Documentos e intercambio",
        '<rect x="3" y="4" width="7.5" height="16" rx="1"/>'
        '<rect x="13.5" y="4" width="7.5" height="16" rx="1"/>'
        '<path d="M5.5 9h2.5M5.5 13h2.5M16 9h2.5M16 13h2.5M16 16.5h2.5"/>',
        "Revisiones del plano (#76)",
    ),
    _I(
        "ifc",
        "Intercambio IFC",
        "Documentos e intercambio",
        '<path d="M4 8h13"/><path d="M14 5l3 3-3 3"/><path d="M20 16H7"/>'
        '<path d="M10 13l-3 3 3 3"/>',
        "Importar y exportar IFC (#25, #27, #98)",
    ),
    _I(
        "lamina",
        "Lámina",
        "Documentos e intercambio",
        '<rect x="2.5" y="4" width="19" height="16" rx="1"/><path d="M14 20v-5h7.5"/>'
        '<path d="M6 7.5h5v5H6z"/>',
        "Láminas con rótulo (#95)",
    ),
    _I(
        "planilla",
        "Planilla de armaduras",
        "Documentos e intercambio",
        '<rect x="3" y="3.5" width="18" height="17" rx="1.5"/><path d="M3 8.5h18M8.5 8.5v12"/>'
        '<path d="M11.5 16.5h5a2 2 0 0 0 0-4h-1"/>',
        "Planillas de armaduras y doblado (#29)",
    ),
    _I(
        "computo",
        "Cómputo y presupuesto",
        "Documentos e intercambio",
        '<rect x="5" y="3" width="14" height="18" rx="1.5"/><path d="M8 7h8"/>'
        '<path d="M8.5 11.5h.01M12 11.5h.01M15.5 11.5h.01M8.5 14.8h.01M12 14.8h.01M15.5 14.8h.01'
        'M8.5 18h.01M12 18h.01M15.5 18h.01"/>',
        "Cómputos métricos y presupuesto (#96)",
    ),
    _I(
        "versiones",
        "Versiones",
        "Documentos e intercambio",
        '<path d="M3.5 12a8.5 8.5 0 1 0 2.5-6"/><path d="M3.5 3.5V8H8"/><path d="M12 7.5V12l3 2"/>',
        "Control de versiones de la entrega (#97)",
    ),
    # --- Estados ---
    _I(
        "ok",
        "Cumple",
        "Estados",
        '<circle cx="12" cy="12" r="9"/><path d="M8 12.3l2.8 2.8 5.2-5.6"/>',
        "Verificaciones que cumplen",
    ),
    _I(
        "no_cumple",
        "No cumple",
        "Estados",
        '<circle cx="12" cy="12" r="9"/><path d="M9 9l6 6M15 9l-6 6"/>',
        "Verificaciones que no cumplen",
    ),
    _I(
        "aviso",
        "Aviso",
        "Estados",
        '<path d="M12 3.5L21.5 20h-19z"/><path d="M12 10v4.5M12 17.3h.01"/>',
        "Nudo inestable, avisos del cálculo; ventanas de aviso (gui.avisos)",
        en_uso=True,
    ),
    _I(
        "info",
        "Información",
        "Estados",
        '<circle cx="12" cy="12" r="9"/><path d="M12 11v5.5M12 7.8h.01"/>',
        "Notas y ayudas; ventanas informativas (gui.avisos)",
        en_uso=True,
    ),
    _I(
        "preliminar",
        "Preliminar",
        "Estados",
        '<path d="M9 3h6M10 3v6.5L4.6 18.6A1.6 1.6 0 0 0 6 21h12a1.6 1.6 0 0 0 1.4-2.4L14 9.5V3"/>'
        '<path d="M7 15.5h10"/>',
        "Módulos experimentales sin revisión",
    ),
    _I(
        "bloqueado",
        "Bloqueado",
        "Estados",
        '<rect x="5" y="11" width="14" height="10" rx="1.5"/>'
        '<path d="M8 11V7.5a4 4 0 0 1 8 0V11"/>',
        "Elementos fijados, versiones cerradas (#97)",
    ),
)

#: Todos los íconos, por clave.
CATALOGO: dict[str, Icono] = {i.clave: i for i in _LISTA}

#: Trazo en unidades de la grilla de 24, según el lado en píxeles.
TRAZO = 1.7
TRAZO_CHICO = 2.1  # 1,4 px a 16 px


def trazo(lado: int) -> float:
    """Ancho de trazo, en unidades de la grilla, para un ícono de ``lado`` px."""
    return TRAZO_CHICO if lado <= 16 else TRAZO


def svg(clave: str, color: str, lado: int = 24) -> str:
    """El ícono ``clave`` como SVG de ``lado`` px, en ``color``.

    El trazo se da en unidades de la grilla del ícono, así mide lo mismo en píxeles
    sea cual sea su grilla (24 o 16)."""
    ic = CATALOGO[clave]
    r = ic.rejilla
    ancho = round(trazo(lado) * r / 24, 4)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{lado}" height="{lado}" '
        f'viewBox="0 0 {r} {r}" fill="none" stroke="{color}" stroke-width="{ancho:g}" '
        f'stroke-linecap="round" stroke-linejoin="round">{ic.cuerpo}</svg>'
    )


_cache: dict[tuple[str, str, int, float], QPixmap] = {}


def pixmap(clave: str, color: str, lado: int = 24, escala: float = 1.0) -> QPixmap:
    """El ícono como imagen de ``lado`` px lógicos para una pantalla de ``escala``."""
    from PySide6.QtCore import QByteArray, Qt
    from PySide6.QtGui import QPainter, QPixmap
    from PySide6.QtSvg import QSvgRenderer

    llave = (clave, color, lado, escala)
    if llave not in _cache:
        fisico = round(lado * escala)
        pix = QPixmap(fisico, fisico)
        pix.fill(Qt.GlobalColor.transparent)
        p = QPainter(pix)
        QSvgRenderer(QByteArray(svg(clave, color, lado).encode())).render(p)
        p.end()
        pix.setDevicePixelRatio(escala)
        _cache[llave] = pix
    return _cache[llave]


def qicon(clave: str, tema: Tema, lado: int = 20, escala: float = 1.0) -> QIcon:
    """``QIcon`` con los colores del tema: reposo, activo (botón marcado) y deshabilitado."""
    from PySide6.QtGui import QIcon

    icono = QIcon()
    icono.addPixmap(pixmap(clave, tema.texto_2, lado, escala), QIcon.Mode.Normal, QIcon.State.Off)
    icono.addPixmap(pixmap(clave, tema.acento, lado, escala), QIcon.Mode.Normal, QIcon.State.On)
    icono.addPixmap(
        pixmap(clave, tema.deshabilitado, lado, escala), QIcon.Mode.Disabled, QIcon.State.Off
    )
    icono.addPixmap(
        pixmap(clave, tema.deshabilitado, lado, escala), QIcon.Mode.Disabled, QIcon.State.On
    )
    return icono


def por_grupo() -> dict[str, list[Icono]]:
    """Los íconos agrupados en el orden de :data:`GRUPOS`."""
    grupos: dict[str, list[Icono]] = {g: [] for g in GRUPOS}
    for i in _LISTA:
        grupos[i.grupo].append(i)
    return grupos
