# SPDX-License-Identifier: GPL-3.0-or-later
"""Ventana principal: todo el trabajo en una sola ventana.

Arriba, el flujo de trabajo (Geometría › Cargas › Análisis › Resultados › Diseño) y la
barra contextual; a la izquierda, la barra lateral de menús (íconos) y el
explorador del proyecto; al centro, la vista del pórtico; a la derecha, las
propiedades de la selección; abajo, tablas, revisión del modelo y consola.
"""

from __future__ import annotations

import copy
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import (
    QByteArray,
    QElapsedTimer,
    QPoint,
    QPointF,
    QRect,
    QSize,
    Qt,
    QTimer,
    QUrl,
)
from PySide6.QtGui import (
    QAction,
    QActionGroup,
    QColor,
    QDesktopServices,
    QIcon,
    QKeySequence,
    QPainter,
    QPen,
    QPixmap,
)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QBoxLayout,
    QButtonGroup,
    QComboBox,
    QDockWidget,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QSpacerItem,
    QStackedWidget,
    QTabWidget,
    QToolBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .. import (
    CondicionamientoError,
    InestabilidadError,
    MecanismoError,
    ejemplos,
    formato,
    normas,
    planilla,
    rotulos,
)
from ..design import proyecto
from ..idealizacion import CASOS as CASOS_EDIFICIO
from . import (
    ajustes,
    avisos,
    camara3d,
    diagramas_planta,
    escena3d,
    estilo,
    iconos,
    marco,
    paneles,
    vista3d,
)
from . import diseno_edificio as de_gui
from . import etapas as et
from .ajustes import ConfiguracionProyecto, Preferencias, combo_normas
from .arbol import ArbolModelo
from .arbol import filas as arbol_filas
from .asistente import PanelAsistente
from .ayuda import AtajosTeclado, PrimerosPasos
from .barra import NIVELES, BarraDibujo, GrupoPlegable
from .canal import CanalVentana
from .combinaciones import DialogoCombinaciones
from .consola import Consola
from .controles import (
    TEXTOS_ESTADO,
    BotonCalcular,
    BotonPie,
    EstadoCalculo,
    FlechaEtapa,
    PuntoEstado,
    TituloMenu,
)
from .deformada import VentanaDeformada
from .deformada import abrir as abrir_deformada
from .diagramas_planta import DiagramaPlanta
from .dibujo import ENGANCHES, HERRAMIENTAS, PASO_GRILLA_M, PanelHerramienta
from .dibujo_calculo import ENGANCHES_CALCULO, HERRAMIENTAS_CALCULO, PanelCalculo
from .dinamica import PanelDinamica, fase
from .diseno import PanelDiseno, color_estado
from .diseno_edificio import PanelDisenoEdificio
from .edificio import (
    CASOS_VISTA,
    EstadoEdificio,
    FilaCaso,
    FiltroElementos,
    GestorPlantas,
    PlantaEdificio,
    PropiedadesEdificio,
    TablasEdificio,
    filas_arbol,
    filas_casos,
    nombre_elemento,
)
from .etapas import CALCULO, CARGAS, DIMENSIONAMIENTO, ETAPAS, MEMORIA, MODELO
from .inicio import PantallaInicio, ocultar_flotantes
from .listas import Lista
from .memoria import EtapaMemoria
from .paleta import Entrada, Paleta
from .paneles import EtiquetaRecortable, crear_panel
from .resolver import DialogoResolver
from .resultados_edificio import PanelModeloCalculo, PanelResultadosEdificio
from .riel import Riel
from .sesion import Seleccion, Sesion, documento_ejemplo
from .tablas import LISTAS, EditorLista, TablaResultados, vista_tabla
from .vista2d import DIAGRAMAS, Vista2D
from .vista3d import Vista3D

RECURSOS = Path(__file__).resolve().parent / "recursos"
#: Ícono del gestor de plantas del modo Edificio: el edificio con sus losas y el terreno
#: (elegido el 26/11/2026), y chevrones para subir y bajar de planta. Salen del catálogo
#: :mod:`nervi.gui.iconos`.
ICONO_PLANTAS = iconos.CATALOGO["plantas"].cuerpo
ICONO_SUBIR = iconos.CATALOGO["subir"].cuerpo
ICONO_BAJAR = iconos.CATALOGO["bajar"].cuerpo
#: Ícono de cada diagrama del selector *Diagrama* (los botones van sin texto).
ICONOS_DIAGRAMA = {"M": "momento_flector", "V": "cortante", "N": "axil", "D": "deformada"}
LETRAS_DIAGRAMA = {"M": "M", "V": "V", "N": "N", "D": "δ"}
#: Ícono de cada plano local de los diagramas del edificio (U6).
ICONOS_PLANO = {"xy": "plano_xy", "xz": "plano_xz"}
#: Primer valor del desplegable *Pórtico* del edificio (U6): sin pórtico elegido.
TODO_EL_EDIFICIO = "Todo el edificio"
AYUDA_ENVOLVENTE = (
    "El máximo y el mínimo de cada esfuerzo entre sus combinaciones; no son simultáneos"
)
#: Ícono de cada enganche de las barras de dibujo.
ICONOS_ENGANCHE = {
    "grilla": "enganche_grilla",
    "ejes": "enganche_ejes",
    "extremos": "enganche_extremos",
    "medio": "enganche_medio",
    "cruces": "enganche_cruces",
    "perpendicular": "enganche_perpendicular",
    "sobre": "enganche_sobre",
    "polar": "enganche_polar",
    "guias": "enganche_guias",
    "orto": "orto",
}


#: Enganches por grupo, en el orden de la lista.
GRUPOS_ENGANCHE = (
    ("Puntos", ("extremos", "medio", "cruces", "ejes")),
    ("Sobre elementos", ("perpendicular", "sobre")),
    ("Guías", ("polar", "guias", "grilla")),
)
#: Encabezado de cada estado límite en la lista *Combinación*.
TITULOS_ESTADO_LIMITE = {
    "resistencia": "Resistencia (ELU)",
    "servicio": "Servicio (ELS)",
}


#: Grupos de la barra de dibujo del edificio: ícono plegado y herramientas, en orden.
GRUPOS_EDIFICIO = {
    "Elementos": ("columnas", ("ejes", "columnas", "vigas", "losas", "muros", "huecos")),
    "Generar": ("grilla_ejes", ("grilla_ejes", "vigas_auto", "losas_auto")),
    # Las cargas en planta (U19) y el destino de las losas (C8, U11): solo se ven en
    # Cargas, donde no se ve lo de Modelo.
    "Cargas": (
        "carga_zona",
        ("carga_puntual", "carga_lineal", "carga_zona", "asignar_destino"),
    ),
    "Editar": ("mover", ("mover", "copiar", "articular")),
}
#: Los de la estructura de barras.
GRUPOS_BARRAS = {
    "Elementos": ("barras", ("nudo", "barra", "apoyo", "puntual", "repartida")),
}
#: Lugar de la manija que mueve la barra de dibujo y de los bordes de la fila, en píxeles.
MANIJA_BARRA = 24
#: Enganches con nombre en el resumen de la lista; los demás se cuentan (+3).
ENGANCHES_EN_RESUMEN = 2


class MenuEnganches(QMenu):
    """Lista desplegable de enganches (Idea 2): cada uno con su ícono se prende o se
    apaga sin que la lista se cierre, para elegir varios de una vez."""

    def paintEvent(self, evento) -> None:
        super().paintEvent(evento)
        # Tilde a la derecha de los prendidos, en el acento del tema.
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor(estilo.actual.acento), 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        for a in self.actions():
            if a.isCheckable() and a.isChecked():
                r = self.actionGeometry(a)
                x, y = r.right() - 20, r.center().y()
                p.drawPolyline([QPointF(x, y), QPointF(x + 3.5, y + 3.5), QPointF(x + 10, y - 3.5)])
        p.end()

    def mouseReleaseEvent(self, evento) -> None:
        a = self.activeAction()
        if a is not None and a.isCheckable() and a.isEnabled():
            a.trigger()
            return
        super().mouseReleaseEvent(evento)


def _sincronizar_rapido(boton: QToolButton, accion: QAction) -> None:
    """Un botón rápido de la barra de título sigue a su acción: habilitado y ayuda
    (``Deshacer: mover nudo (Ctrl+Z)``)."""
    boton.setEnabled(accion.isEnabled())
    atajo = accion.shortcut().toString(QKeySequence.NativeText)
    boton.setToolTip(f"{accion.text()} ({atajo})" if atajo else accion.text())


def _rotular_enganches(lista: QToolButton) -> None:
    """Ayuda emergente de la lista de enganches con los que están prendidos."""
    prendidos = [a.text().replace("\t", " ") for a in lista.property("acciones") if a.isChecked()]
    lista.setToolTip("Enganches: " + (", ".join(prendidos) if prendidos else "ninguno"))
    # Con lugar, la lista muestra el resumen (``barra.BarraDibujo``).
    mas = len(prendidos) - ENGANCHES_EN_RESUMEN
    resumen = ", ".join(prendidos[:ENGANCHES_EN_RESUMEN]) or "Sin enganches"
    lista.setText(f"{resumen} +{mas}" if mas > 0 else resumen)


def _solo_icono(boton: QAbstractButton, clave: str, ayuda: str | None = None) -> None:
    """Botón sin texto: el ícono ``clave`` del catálogo (lo pinta ``_iconos_dibujo`` con el
    tema) y el nombre en la ayuda emergente (pedido del 01/12/2026: íconos sin palabras)."""
    boton.setText("")
    boton.setProperty("icono", clave)
    boton.setIconSize(QSize(18, 18))
    boton.setToolTip(ayuda or iconos.CATALOGO[clave].nombre)
    if isinstance(boton, QToolButton):
        boton.setToolButtonStyle(Qt.ToolButtonIconOnly)


def icono_trazo(cuerpo: str, color: str, lado: int, escala: float) -> QPixmap:
    """Ícono de trazo de la familia de la barra lateral (``viewBox`` de 24), de ``lado`` px."""
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" '
        f'fill="none" stroke="{color}" stroke-width="1.7" stroke-linecap="round" '
        f'stroke-linejoin="round">{cuerpo}</svg>'
    )
    pix = QPixmap(round(lado * escala), round(lado * escala))
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    QSvgRenderer(QByteArray(svg.encode())).render(p)
    p.end()
    pix.setDevicePixelRatio(escala)
    return pix


#: Tablas del pórtico plano que van en la etapa Cargas (las demás, en Modelo).
LISTAS_CARGAS = ("casos", "cargas_nodales", "cargas_barra", "combinaciones")
AVISO_PRELIMINAR = "Versión preliminar · no apta para proyecto"
#: Margen, en píxeles, con el que la etapa activa vuelve a mostrar su nombre.
HOLGURA_ETAPAS = 24


CLAVE_TEMA = "interfaz/tema"
URL_REPOSITORIO = "https://github.com/jeronimobareiro/nervi"

#: Ícono del catálogo de cada acción que va en un menú (atributo de la ventana).
ICONOS_ACCION = {
    "a_nuevo": "nuevo",
    "a_abrir": "abrir",
    "a_guardar": "guardar",
    "a_importar_dxf": "importar",
    "a_resultados": "exportar",
    "a_tablas": "tabla",
    "a_configuracion": "preferencias",
    "a_deshacer": "deshacer",
    "a_rehacer": "rehacer",
    "a_elegir_todo": "seleccionar",
    "a_elegir_filtro": "filtro",
    "a_mover": "mover",
    "a_copiar": "copiar",
    "a_articular": "articulacion",
    "a_borrar": "borrar",
    "a_buscar": "buscar",
    "a_planta": "vista_planta",
    "a_cotas": "cotas",
    "a_alambrica": "vista_alambrica",
    "a_vista2d": "vista_alzado",
    "a_vista3d": "vista_3d",
    "a_plantas": "plantas",
    "a_grilla": "grilla_ejes",
    "a_vigas_auto": "vigas_auto",
    "a_losas_auto": "losas_auto",
    "a_materiales": "materiales",
    "a_revision_geometria": "revision_geometria",
    "a_cargas_piso": "pisos",
    "a_viento": "viento",
    "a_combinaciones": "combinaciones",
    "a_calcular": "calcular",
    "a_dinamica": "modal",
    "a_deformada": "ventana_deformada",
    "a_disenar": "dimensionar",
    "a_revision": "revision_geometria",
    "a_ver_memoria": "memoria",
    "a_memoria": "exportar",
    "a_primeros_pasos": "ayuda",
}
#: Ícono de las tablas de una estructura de barras en los menús.
ICONOS_TABLA = {
    "nudos": "nudos",
    "barras": "barras",
    "apoyos": "apoyos",
    "casos": "cargas",
    "cargas_nodales": "carga_puntual",
    "cargas_barra": "carga_repartida",
    "combinaciones": "combinaciones",
}


def tema_guardado() -> str:
    """Tema elegido la última vez ("claro" u "oscuro")."""
    return ajustes.leer(CLAVE_TEMA)


def icono() -> QIcon:
    return QIcon(str(RECURSOS / "nervi.svg"))


#: Ícono del catálogo de cada tipo de proyecto (Idea 10).
ICONOS_TIPO = {"edificio": "plantas", "barras": "barras"}

#: Nombres viejos de las vistas (antes había una vista 2D y una 3D separadas).
ALIAS_VISTAS = {"2D": "frente", "2d": "frente", "3D": "3d"}


class Ventana(QMainWindow):
    def __init__(self, sesion: Sesion | None = None) -> None:
        super().__init__()
        self._grupos_dimensionamiento = False
        #: Lo último que se pintó de la etapa Dimensionamiento (para no repintar el 3D).
        self._clave_dimensionamiento: tuple = ()
        self._ventana_deformada: VentanaDeformada | None = None
        self.sesion = sesion or Sesion()
        self.canal = CanalVentana(self.sesion, self)
        self.setWindowIcon(icono())
        self.resize(1440, 900)
        estilo.aplicar(tema=ajustes.tema())
        # Modelo físico del edificio (#73): piso que se ve y elemento elegido.
        self.edificio = EstadoEdificio(self.sesion)
        # La planta y la vista 2D se crean antes que las barras: la barra contextual
        # lleva sus herramientas de dibujo.
        self.planta = PlantaEdificio(self.edificio)
        self.vista = Vista2D(self.sesion)
        self.vista.brujula.show()
        self._conectar_brujula(self.vista.brujula)
        self.vista.giro_pedido.connect(self._girar_desde_frente)
        self.vista.giro_arrastre.connect(self._seguir_giro)
        self.vista.giro_terminado.connect(self._terminar_giro)
        self.modo = "calculo"
        #: La pantalla de inicio mientras se ve, los paneles sueltos que esconde y la
        #: vista 3D que hay que reponer al cerrarla.
        self.inicio: PantallaInicio | None = None
        self._flotantes: list[QDockWidget] = []
        self._vista_tapada: QWidget | None = None
        #: Evita que acomodar la barra de dibujo se llame a sí mismo al cambiar de fila.
        self._ajustando_dibujo = False
        #: Vista que eligió la persona en cada etapa (se recuerda durante la sesión).
        self._vista_etapa: dict[int, str] = {}
        #: El último diagrama de la planta, con los datos de los que salió.
        self._diagrama_guardado: tuple[tuple, DiagramaPlanta] | None = None
        #: Filas de la lista *Caso* que se ven, para no rehacerla sin cambios.
        self._filas_casos: list[FilaCaso] = []
        #: Etapa que se ve (la última aplicada); -1 antes de armar la ventana.
        self._etapa = -1
        self._acciones()

        # Barras fijas: arriba la superior y la contextual, a la izquierda el riel de
        # menús. Van en QToolBar para que los paneles se acoplen entre ellas y la vista.
        barra_superior = self._barra_fija("superior", self._barra_superior(), Qt.TopToolBarArea)
        self.addToolBarBreak(Qt.TopToolBarArea)
        self._contexto = self._barra_contextual()
        self._barra_fija("contextual", self._contexto, Qt.TopToolBarArea)
        # En la misma fila que la contextual (22/12/2026); baja a una propia si no entra.
        self.barra_dibujo = self._barra_herramientas_dibujo()
        self._barra_fija("riel", self._riel(), Qt.LeftToolBarArea)

        # El visor 3D se crea la primera vez que se lo pide: VTK tarda en arrancar
        # y es una dependencia opcional (nervi[visor3d]).
        self.vista3d: QWidget | None = None
        self.vistas = QStackedWidget(objectName="raiz")
        self.vistas.addWidget(self.vista)
        self.vistas.addWidget(self.planta)
        # Etapa Memoria (U10): árbol de capítulos, páginas del PDF y carátula.
        self.etapa_memoria = EtapaMemoria(self.sesion)
        self.vistas.addWidget(self.etapa_memoria.paginas)
        self.setCentralWidget(self.vistas)

        # Paneles acoplables (nervi.gui.paneles): se mueven, se apilan, se desacoplan
        # y se cierran; el menú Ver > Paneles los vuelve a abrir.
        self.setDockOptions(
            QMainWindow.AnimatedDocks | QMainWindow.AllowNestedDocks | QMainWindow.AllowTabbedDocks
        )
        self.setCorner(Qt.BottomLeftCorner, Qt.LeftDockWidgetArea)
        self.setCorner(Qt.BottomRightCorner, Qt.RightDockWidgetArea)
        self.panel_inferior = self._panel_inferior()
        # Sin esto, el ancho de las pestañas y las tablas fija el ancho mínimo de la
        # ventana; las pestañas que no entran se recorren con flechas.
        self.panel_inferior.setMinimumWidth(360)
        # Panel del asistente de IA: junto a la barra lateral, se abre con su ícono.
        self.asistente = PanelAsistente(self.sesion, self.canal)
        self.paneles = {
            "asistente": crear_panel(self, "asistente", "Asistente de IA", self.asistente),
            "estructura": crear_panel(self, "estructura", "Estructura", self._explorador()),
            "propiedades": crear_panel(self, "propiedades", "Propiedades", self._propiedades()),
            "inferior": crear_panel(self, "inferior", "Tablas y resultados", self.panel_inferior),
            "consola": crear_panel(self, "consola", "Consola Python", self.consola),
        }
        d = self.paneles
        # *Elegir por filtro*, en el título del árbol del edificio (22/12/2026).
        self.filtro = FiltroElementos(self.edificio, self)
        self.b_filtro = self._titulo_estructura().agregar_boton("filtro", "Elegir por filtro")
        self.b_filtro.clicked.connect(self.elegir_por_filtro)
        # Distribución de fábrica (Idea 11, 02/12/2026): a la izquierda, junto al riel,
        # una columna con el árbol arriba y Propiedades abajo, apilados (no en pestañas)
        # y Propiedades con algo más de la mitad del alto; el lienzo a la derecha y las
        # tablas debajo del lienzo.
        self.addDockWidget(Qt.LeftDockWidgetArea, d["estructura"])
        self.addDockWidget(Qt.BottomDockWidgetArea, d["inferior"])
        self.addDockWidget(Qt.LeftDockWidgetArea, d["asistente"])
        self.addDockWidget(Qt.BottomDockWidgetArea, d["consola"])
        self.tabifyDockWidget(d["inferior"], d["consola"])
        d["consola"].hide()
        self.splitDockWidget(d["asistente"], d["estructura"], Qt.Horizontal)
        self.splitDockWidget(d["estructura"], d["propiedades"], Qt.Vertical)
        d["asistente"].hide()
        self.resizeDocks([d["estructura"]], [290], Qt.Horizontal)
        self.resizeDocks([d["estructura"], d["propiedades"]], [340, 430], Qt.Vertical)
        self.resizeDocks([d["inferior"]], [250], Qt.Vertical)
        d["asistente"].toggleViewAction().toggled.connect(
            lambda v: self.botones_riel["ia"].setChecked(v)
        )
        #: Distribución de fábrica, para *Restablecer*.
        self._distribucion_inicial = self.saveState(paneles.VERSION)
        self._barra_estado()

        s = self.sesion
        s.archivo_cambiado.connect(self._actualizar_titulo)
        s.archivo_cambiado.connect(self._sincronizar_segundo_orden)
        s.modelo_cambiado.connect(self._actualizar_explorador)
        s.modelo_cambiado.connect(self._actualizar_etapas)
        s.resultados_cambiados.connect(self._actualizar_resultados)
        s.seleccion_cambiada.connect(self._actualizar_propiedades)
        s.diseno_cambiado.connect(self._actualizar_diseno)
        s.historial_cambiado.connect(self._actualizar_deshacer)
        self.asistente.pendientes_cambiadas.connect(self._actualizar_insignia)
        self.canal.estado_cambiado.connect(self.a_conectar_ia.setChecked)
        self.asistente.mensaje.connect(lambda texto: self.statusBar().showMessage(texto, 6000))
        self._actualizar_insignia(len(s.propuestas))
        self._actualizar_deshacer()
        s.diseno_cambiado.connect(self._actualizar_explorador)
        s.seleccion_cambiada.connect(self._marcar_arbol)
        s.resultados_cambiados.connect(self._marcar_arbol)
        self.vista.diagrama_cambiado.connect(self._marcar_diagrama)
        self.edificio.cambiado.connect(self._actualizar_edificio)
        self.edificio.cambiado.connect(self._resaltar_en_3d)
        self.edificio.cambiado.connect(self._panel_dimensionamiento)
        s.fisico_cambiado.connect(self._resaltar_en_3d)
        # Un script o la consola pueden volver edificio un proyecto (editar_fisico).
        s.fisico_cambiado.connect(self._seguir_tipo)
        self.edificio.mensaje.connect(lambda t: self.statusBar().showMessage(f"✕ {t}", 6000))
        self.vista.dibujo.mensaje.connect(lambda t: self.statusBar().showMessage(f"✕ {t}", 6000))
        # Barra de título propia (nervi.gui.marco): la fila superior hace de barra de
        # título y lleva los botones de la ventana; la de sistema queda en Preferencias.
        self.marco: marco.Marco | None = None
        if self.botones_ventana is not None:
            self.marco = marco.Marco(
                self, self.findChild(QWidget, "barra"), self.botones_ventana, barra_superior
            )
        self.botones_etapa[MODELO].setChecked(True)
        self._actualizar_todo()
        self._modo_del_proyecto()
        self._aplicar_experiencia()
        paneles.recuperar(self)
        self._ver_barra_dibujo()

    def _barra_fija(self, clave: str, widget: QWidget, area) -> QToolBar:
        """Una barra que no se mueve ni se cierra (la superior, la contextual, el riel)."""
        barra = QToolBar(objectName=f"barra_{clave}")
        barra.setMovable(False)
        barra.setFloatable(False)
        barra.setContextMenuPolicy(Qt.PreventContextMenu)
        barra.toggleViewAction().setVisible(False)
        vertical = area in (Qt.LeftToolBarArea, Qt.RightToolBarArea)
        widget.setSizePolicy(
            QSizePolicy.Preferred if vertical else QSizePolicy.Expanding,
            QSizePolicy.Expanding if vertical else QSizePolicy.Preferred,
        )
        barra.addWidget(widget)
        self.addToolBar(area, barra)
        return barra

    def _barra_herramientas_dibujo(self) -> QToolBar:
        """Barra *Dibujo* con las herramientas del modo que se ve. Se puede mover a otro
        borde (se pone vertical a los costados), desacoplar o cerrar desde *Ver >
        Paneles*."""
        barra = QToolBar("Barra de dibujo", objectName="barra_dibujo")
        barra.setMovable(True)
        barra.setFloatable(True)
        self.dibujo_edificio = self._barra_dibujo()
        self.dibujo_calculo = self._barra_dibujo(
            self.vista.dibujo, HERRAMIENTAS_CALCULO, ENGANCHES_CALCULO
        )
        self._accion_dibujo = {
            "edificio": barra.addWidget(self.dibujo_edificio),
            "calculo": barra.addWidget(self.dibujo_calculo),
        }
        self._accion_dibujo["edificio"].setVisible(False)
        barra.orientationChanged.connect(self._orientar_dibujo)
        self.addToolBar(Qt.TopToolBarArea, barra)
        return barra

    def _orientar_dibujo(self, orientacion) -> None:
        direccion = QBoxLayout.TopToBottom if orientacion == Qt.Vertical else QBoxLayout.LeftToRight
        for w in (self.dibujo_edificio, self.dibujo_calculo):
            w.orientar(direccion)
        self._ajustar_dibujo()

    def _ver_barra_dibujo(self) -> bool:
        """La barra de dibujo se ve en las etapas que dibujan. También después de recuperar
        una distribución, que guarda la barra como estaba en otra etapa."""
        # En el edificio, Cargas dibuja las cargas en planta (U19).
        con_dibujo = self._etapa in (MODELO, CARGAS)
        self.barra_dibujo.setVisible(con_dibujo)
        self._ajustar_dibujo()
        return con_dibujo

    def _ajustar_dibujo(self) -> None:
        """La barra de dibujo comparte la fila con la contextual: usa el lugar que queda,
        pliega sus grupos si es poco y, si ni así entra, baja a una fila propia."""
        if getattr(self, "_barra_titulo", None) is None or self._ajustando_dibujo:
            return
        barra = self.barra_dibujo
        dibujo = self.dibujo_edificio if self.modo == "edificio" else self.dibujo_calculo
        arriba = self.toolBarArea(barra) == Qt.TopToolBarArea and not barra.isFloating()
        if not arriba:
            # A un costado o suelta no comparte fila: va abierta, sin el resumen.
            dibujo.poner_nivel(1)
            return
        if barra.isHidden():
            return
        self._ajustando_dibujo = True
        try:
            manija = MANIJA_BARRA
            # A la derecha del riel no hay nada: la fila va de lado a lado.
            libre = self.width() - self._contexto.sizeHint().width() - manija
            nivel = dibujo.nivel_que_entra(libre)
            aparte = nivel is None
            if nivel is None:
                nivel = dibujo.nivel_que_entra(self.width() - manija)
            dibujo.poner_nivel(len(NIVELES) - 1 if nivel is None else nivel)
            if aparte != self.toolBarBreak(barra):
                if aparte:
                    self.insertToolBarBreak(barra)
                else:
                    self.removeToolBarBreak(barra)
        finally:
            self._ajustando_dibujo = False

    # --- Paneles y distribuciones ---------------------------------------------------
    def _menu_paneles(self) -> QMenu:
        """*Ver › Paneles*. Se llena al abrirse: el riel se arma antes que los paneles."""
        self.menu_paneles = QMenu("Paneles", self)
        self.menu_paneles.aboutToShow.connect(self._llenar_paneles)
        self.menu_distribuciones = QMenu("Distribuciones guardadas", self)
        self.menu_distribuciones.aboutToShow.connect(self._llenar_distribuciones)
        return self.menu_paneles

    def _llenar_paneles(self) -> None:
        menu = self.menu_paneles
        menu.clear()
        for clave in ("estructura", "propiedades", "inferior", "consola", "asistente"):
            if clave == "consola" and not self.a_consola.isVisible():
                continue
            menu.addAction(self.paneles[clave].toggleViewAction())
        menu.addAction(self.barra_dibujo.toggleViewAction())
        menu.addSeparator()
        menu.addAction(self.a_guardar_distribucion)
        menu.addMenu(self.menu_distribuciones)

    def _llenar_distribuciones(self) -> None:
        m = self.menu_distribuciones
        m.clear()
        nombres = paneles.distribuciones()
        for nombre in nombres:
            m.addAction(nombre, lambda n=nombre: self.aplicar_distribucion(n))
        if not nombres:
            m.addAction("Ninguna todavía").setEnabled(False)
            return
        m.addSeparator()
        borrar = m.addMenu("Borrar")
        for nombre in nombres:
            borrar.addAction(nombre, lambda n=nombre: paneles.borrar_distribucion(n))

    def guardar_distribucion(self, nombre: str | None = None) -> str | None:
        """Guarda la distribución de los paneles con un nombre (lo pide si falta)."""
        if nombre is None:
            nombre, ok = QInputDialog.getText(
                self, "Guardar distribución", "Nombre de la distribución:"
            )
            if not ok:
                return None
        try:
            nombre = paneles.guardar_distribucion(self, nombre)
        except ValueError as e:
            self.statusBar().showMessage(f"✕ {e}", 6000)
            return None
        self.statusBar().showMessage(f"Distribución «{nombre}» guardada", 4000)
        return nombre

    def aplicar_distribucion(self, nombre: str) -> bool:
        ok = paneles.aplicar_distribucion(self, nombre)
        self._ver_barra_dibujo()
        if not ok:
            self.statusBar().showMessage(f"✕ No se pudo usar la distribución «{nombre}»", 6000)
        return ok

    def restablecer_distribucion(self) -> None:
        """Vuelve los paneles a la distribución de fábrica."""
        for dock in self.paneles.values():
            dock.setFloating(False)
        self.restoreState(self._distribucion_inicial, paneles.VERSION)
        self._ver_barra_dibujo()

    # --- Acciones y menú ------------------------------------------------------------
    def _accion(self, texto: str, funcion, atajo: str | QKeySequence | None = None) -> QAction:
        a = QAction(texto, self)
        if atajo:
            a.setShortcut(QKeySequence(atajo))
        # triggered(bool) pasa el estado de la casilla a quien acepte un argumento: sin
        # este envoltorio, Ctrl+P llamaba a exportar_memoria(ruta=False) y fallaba en
        # silencio (error E2), y Ctrl+N creaba un pórtico en vez de un edificio.
        a.triggered.connect(lambda _marcada=False, f=funcion: f())
        self.addAction(a)
        return a

    def _acciones(self) -> None:
        self.a_nuevo = self._accion("Nuevo proyecto", self.mostrar_inicio, QKeySequence.New)
        self.a_ejemplo = self._accion("Abrir ejemplo: pórtico simple", self.abrir_ejemplo)
        self.a_abrir = self._accion("Abrir", self.abrir_dialogo, QKeySequence.Open)
        self.a_importar_dxf = self._accion("Importar DXF", self.importar_dxf_dialogo)
        self.a_guardar = self._accion("Guardar", self.guardar, QKeySequence.Save)
        self.a_guardar_como = self._accion("Guardar como", self.guardar_como, QKeySequence.SaveAs)
        self.a_deshacer = self._accion("Deshacer", self.deshacer, QKeySequence.Undo)
        self.a_rehacer = self._accion("Rehacer", self.rehacer, QKeySequence.Redo)
        self.a_calcular = self._accion("Calcular", self.calcular, "F5")
        self.a_disenar = self._accion("Dimensionar vigas y columnas", self.disenar, "F6")
        self.a_dinamica = self._accion("Análisis modal y espectral", self.analizar_dinamica)
        self.a_deformada = self._accion("Ventana de deformada", lambda: self.abrir_deformada())
        self.a_memoria = self._accion(
            "Exportar memoria de cálculo (PDF)", self.exportar_memoria, "Ctrl+P"
        )
        self.a_resultados = self._accion(
            "Exportar resultados a precisión completa (JSON)", self.exportar_resultados
        )
        self.a_tablas = self._accion("Exportar tablas a planilla", self.exportar_tablas)
        self.a_conectar_ia = self._accion("Conectar con mi IA", self.conectar_ia)
        self.a_conectar_ia.setCheckable(True)
        self.a_configurar_ia = self._accion(
            "Configurar en mi IA", lambda: self.asistente.configurar()
        )
        self.a_buscar = self._accion("Buscar comando o elemento", self.abrir_paleta, "Ctrl+K")
        self.a_salir = self._accion("Salir", self.close, QKeySequence.Quit)
        self.a_preferencias = self._accion("Preferencias", self.abrir_preferencias, "Ctrl+,")
        self.a_configuracion = self._accion(
            "Configuración del proyecto", self.configurar_proyecto, "Ctrl+Shift+,"
        )
        self.a_consola = self._accion("Consola Python", self.mostrar_consola)
        self.a_revision = self._accion("Revisar el modelo antes de calcular", self.mostrar_revision)
        self.a_acerca = self._accion("Acerca de Nervi", self.acerca_de)
        self.a_informar = self._accion(
            "Informar un error",
            lambda: QDesktopServices.openUrl(QUrl(URL_REPOSITORIO + "/issues")),
        )
        self.a_codigo = self._accion(
            "Código fuente y documentación",
            lambda: QDesktopServices.openUrl(QUrl(URL_REPOSITORIO)),
        )
        self.a_diagramas = {}
        for clave, nombre in DIAGRAMAS.items():
            atajo = {"M": "M", "V": "V", "N": "N", "D": "D"}[clave]
            self.a_diagramas[clave] = self._accion(
                f"{nombre} {'δ' if clave == 'D' else clave}",
                lambda _=False, c=clave: self.elegir_diagrama(c),
                atajo,
            )
            self.a_diagramas[clave].setShortcutContext(Qt.WidgetWithChildrenShortcut)
        self.a_orto = self._accion(
            "Orto: dibujar en horizontal y vertical",
            self.alternar_orto,
            "F8",
        )
        self.a_guardar_distribucion = self._accion(
            "Guardar distribución…", lambda: self.guardar_distribucion()
        )
        self.a_restablecer_distribucion = self._accion(
            "Restablecer distribución", self.restablecer_distribucion
        )
        self.a_plantas = self._accion("Gestor de plantas", self.gestionar_plantas)
        self.a_combinaciones = self._accion(
            "Combinaciones del edificio", lambda: self.editar_combinaciones()
        )
        self.a_subir = self._accion("Subir una planta", lambda: self.subir_planta(1), "PgUp")
        self.a_bajar = self._accion("Bajar una planta", lambda: self.subir_planta(-1), "PgDown")
        # Re Pág y Av Pág solo en el modo Edificio (fuera del menú: en Cálculo están
        # inactivas para que las tablas usen esas teclas).
        self.a_subir.setEnabled(False)
        self.a_bajar.setEnabled(False)
        self.a_planta = self._accion("Vista en planta", lambda: self.mostrar_vista("planta"))
        self.a_vista2d = self._accion("Vista de frente", lambda: self.mostrar_vista("frente"))
        self.a_vista3d = self._accion("Vista 3D", lambda: self.mostrar_vista("3d"))
        # Cotas entre ejes y luces de las vigas en la planta (Idea 1, U9). Lo mismo que
        # Preferencias > Interfaz > Cotas en la planta.
        self.a_cotas = self._accion("Cotas", lambda: self.mostrar_cotas(self.a_cotas.isChecked()))
        self.a_cotas.setCheckable(True)
        self.planta.boton_cotas.boton.toggled.connect(self.mostrar_cotas)
        # Vista sólida del edificio por defecto y alámbrica como opción (26/12/2026). Lo
        # mismo que Preferencias > Interfaz > Vista alámbrica del edificio.
        self.a_alambrica = self._accion(
            "Vista alámbrica", lambda: self.mostrar_alambrica(self.a_alambrica.isChecked())
        )
        self.a_alambrica.setCheckable(True)
        self.planta.b_alambrica.toggled.connect(self.mostrar_alambrica)
        #: Ctrl+1 a Ctrl+5: Modelo, Cargas, Cálculo, Dimensionamiento y Memoria.
        self.a_etapas = [
            self._accion(f"Ir a {nombre}", lambda _=False, n=n: self.ir_a_etapa(n), f"Ctrl+{n + 1}")
            for n, nombre in enumerate(ETAPAS)
        ]
        self._acciones_por_etapa()
        self.a_temas = {}
        grupo_temas = QActionGroup(self)
        for clave, tema in estilo.TEMAS.items():
            a = self._accion(
                f"Tema {tema.nombre.lower()}", lambda _=False, c=clave: self.elegir_tema(c)
            )
            a.setCheckable(True)
            a.setChecked(clave == tema_guardado())
            grupo_temas.addAction(a)
            self.a_temas[clave] = a

    def _acciones_por_etapa(self) -> None:
        """Acciones de los menús Editar, Modelo, Cargas, Memoria y Ayuda que antes solo
        estaban en una barra o en una tabla."""

        def herramienta(texto: str, clave: str) -> QAction:
            return self._accion(texto, lambda: self.elegir_herramienta(clave))

        self.a_elegir_todo = self._accion("Seleccionar todo el piso", self.elegir_todo)
        self.a_elegir_filtro = self._accion("Seleccionar por filtro", self.elegir_por_filtro)
        self.a_mover = herramienta("Mover", "mover")
        self.a_copiar = herramienta("Copiar", "copiar")
        self.a_articular = herramienta("Articular un extremo de viga", "articular")
        self.a_borrar = self._accion("Borrar lo elegido", self.borrar_eleccion)
        # Atajos del lienzo: se leen en el menú, pero los atiende la planta o la vista,
        # para que Ctrl+A y Supr sigan siendo de las tablas y los campos.
        self.a_elegir_todo.setShortcut(QKeySequence.SelectAll)
        self.a_borrar.setShortcut(QKeySequence.Delete)
        for a in (self.a_elegir_todo, self.a_borrar):
            a.setShortcutContext(Qt.WidgetShortcut)
        self.planta.addAction(self.a_elegir_todo)
        self.a_grilla = herramienta("Grilla de ejes", "grilla_ejes")
        self.a_vigas_auto = herramienta("Vigas automáticas", "vigas_auto")
        self.a_losas_auto = herramienta("Losas automáticas", "losas_auto")
        self.a_materiales = self._accion(
            "Materiales y secciones", lambda: self.mostrar_tabla_edificio("materiales")
        )
        self.a_revision_geometria = self._accion(
            "Revisión de geometría", lambda: self.mostrar_tabla_edificio("revision")
        )
        self.a_cargas_piso = self._accion(
            "Cargas por piso", lambda: self.mostrar_cargas("permanente")
        )
        self.a_viento = self._accion("Viento por piso", lambda: self.mostrar_cargas("viento"))
        self.a_ver_memoria = self._accion(
            "Vista previa de la memoria", lambda: self.ir_a_etapa(MEMORIA)
        )
        self.a_caratula = self._accion(
            "Datos de la carátula", lambda: self.configurar_proyecto("Datos del proyecto")
        )
        self.a_primeros_pasos = self._accion("Primeros pasos", self.mostrar_primeros_pasos, "F1")
        self.a_atajos = self._accion("Atajos de teclado", self.mostrar_atajos)
        #: Acciones que solo tienen sentido en un edificio.
        self._solo_edificio = (
            self.a_tablas,
            self.a_plantas,
            self.a_elegir_todo,
            self.a_elegir_filtro,
            self.a_mover,
            self.a_copiar,
            self.a_articular,
            self.a_grilla,
            self.a_vigas_auto,
            self.a_losas_auto,
            self.a_materiales,
            self.a_revision_geometria,
            self.a_cargas_piso,
            self.a_viento,
            self.a_combinaciones,
        )
        for atributo, clave in ICONOS_ACCION.items():
            getattr(self, atributo).setProperty("icono", clave)
        for clave, a in self.a_diagramas.items():
            a.setProperty("icono", ICONOS_DIAGRAMA[clave])

    def _barra_superior(self) -> QWidget:
        barra = QWidget(objectName="barra")
        capa = QHBoxLayout(barra)
        capa.setContentsMargins(8, 6, 10, 6)
        capa.setSpacing(10)
        menu = QMenu(self)
        for a in (
            self.a_nuevo,
            self.a_abrir,
            self.a_ejemplo,
            self.a_importar_dxf,
            None,
            self.a_guardar,
            self.a_guardar_como,
            self.a_memoria,
            self.a_tablas,
            self.a_resultados,
            self.a_configuracion,
            None,
            self.a_deshacer,
            self.a_rehacer,
            None,
            *self.a_temas.values(),
            self.a_preferencias,
            None,
            self.a_salir,
        ):
            menu.addSeparator() if a is None else menu.addAction(a)
        self.boton_menu = QToolButton()
        self.boton_menu.setIcon(icono())
        self.boton_menu.setIconSize(QSize(16, 22))
        self.boton_menu.setMenu(menu)
        self.boton_menu.setPopupMode(QToolButton.InstantPopup)
        self.boton_menu.setToolTip("Archivo")
        capa.addWidget(self.boton_menu)
        # Botones rápidos junto al logo (Idea 3, U2): las mismas acciones del menú.
        rapidos = QWidget(objectName="rapidos")
        cr = QHBoxLayout(rapidos)
        cr.setContentsMargins(0, 0, 0, 0)
        cr.setSpacing(0)
        self.botones_rapidos: dict[str, QToolButton] = {}
        for clave, accion in (
            ("guardar", self.a_guardar),
            ("abrir", self.a_abrir),
            ("deshacer", self.a_deshacer),
            ("rehacer", self.a_rehacer),
        ):
            b = QToolButton(objectName="rapido")
            _solo_icono(b, clave)
            b.setIconSize(QSize(16, 16))
            b.setAccessibleName(iconos.CATALOGO[clave].nombre)
            b.setFocusPolicy(Qt.NoFocus)
            b.clicked.connect(accion.trigger)
            accion.changed.connect(lambda b=b, a=accion: _sincronizar_rapido(b, a))
            _sincronizar_rapido(b, accion)
            self.botones_rapidos[clave] = b
            cr.addWidget(b)
        capa.addWidget(rapidos)
        #: Con la ventana angosta se ocultan (quedan en el menú y con su atajo).
        self._rapidos = rapidos
        self.lbl_titulo = EtiquetaRecortable(objectName="titulo")
        self.lbl_guardado = EtiquetaRecortable(objectName="tenue")
        capa.addWidget(self.lbl_titulo)
        # Tipo de proyecto (Idea 10): siempre a la vista junto al nombre. Es un rótulo,
        # no un control: el tipo se elige al crear el proyecto y no cambia.
        self.tipo_proyecto = QWidget(objectName="tipo_proyecto")
        ct = QHBoxLayout(self.tipo_proyecto)
        ct.setContentsMargins(6, 0, 8, 0)
        ct.setSpacing(5)
        self.tipo_proyecto.setFixedHeight(22)
        self.ico_tipo = QLabel()
        self.lbl_tipo = EtiquetaRecortable(objectName="tipo")
        ct.addWidget(self.ico_tipo)
        ct.addWidget(self.lbl_tipo)
        capa.addWidget(self.tipo_proyecto, 0, Qt.AlignVCenter)
        capa.addWidget(self.lbl_guardado)
        capa.addStretch()

        self.etapas = QButtonGroup(self)
        self.botones_etapa: list[QPushButton] = []
        #: Con la ventana angosta, la etapa activa muestra solo su ícono (E1).
        self._etapas_compactas = False
        #: Preferencias, apartado Interfaz: con nombres (guiado) o solo íconos (experto).
        self._guiado = True
        #: Ancho mínimo de la fila con el nombre de la etapa activa (``_ajustar_etapas``).
        self._ancho_con_nombre = 0
        self._barra_titulo = barra
        #: Flechas entre etapas: en el acento hasta la activa (``_rotular_etapas``).
        self.flechas_etapa: list[FlechaEtapa] = []
        #: Etapas con su ✓ (``_rotular_etapas``).
        self._etapas_listas: tuple[bool, ...] = ()
        for n, nombre in enumerate(ETAPAS):
            if n:
                flecha = FlechaEtapa()
                capa.addWidget(flecha, 0, Qt.AlignVCenter)
                self.flechas_etapa.append(flecha)
            # Solo el ícono; la etapa activa suma su nombre (pedido del 01/12/2026).
            b = QPushButton(nombre, objectName="etapa", checkable=True)
            b.setProperty("icono", et.ICONOS[n])
            b.setIconSize(QSize(18, 18))
            b.setAccessibleName(nombre)
            if nombre == "Memoria":
                b.setToolTip(
                    f"Memoria de cálculo en PDF: capítulos, páginas y carátula · Ctrl+{n + 1}"
                )
            elif nombre == "Dimensionamiento":
                b.setToolTip(
                    "Dimensionamiento de vigas y columnas de hormigón según ACI 318-19 "
                    f"(experimental) · Ctrl+{n + 1}"
                )
            else:
                b.setToolTip(f"{nombre} · Ctrl+{n + 1}")
            self.etapas.addButton(b, n)
            self.botones_etapa.append(b)
            capa.addWidget(b)
        self.etapas.idClicked.connect(self.ir_a_etapa)
        capa.addStretch()

        buscar = QPushButton(objectName="buscar")
        _solo_icono(buscar, "buscar", "Buscar comando o elemento (Ctrl+K)")
        buscar.setAccessibleName("Buscar comando o elemento")
        buscar.clicked.connect(self.abrir_paleta)
        self.b_buscar = buscar
        self.b_calcular = BotonCalcular()
        self.b_calcular.clicked.connect(self.calcular)
        capa.addWidget(buscar)
        capa.addWidget(self.b_calcular)
        #: Minimizar, maximizar y cerrar, si la fila superior es la barra de título.
        self.botones_ventana: marco.BotonesVentana | None = None
        if marco.usar_propia():
            capa.setContentsMargins(8, 0, 0, 0)
            barra.setFixedHeight(marco.ALTO_BARRA)
            capa.addSpacing(8)
            capa.addWidget(marco.separador())
            capa.addSpacing(2)
            self.botones_ventana = marco.BotonesVentana(self)
            capa.addWidget(self.botones_ventana)
        return barra

    # --- Barra lateral de menús -------------------------------------------------------
    def _riel(self) -> QWidget:
        """Riel de menús a la izquierda (``nervi.gui.riel``): cada botón abre su menú
        hacia la derecha. Los menús solo tienen acciones que ya existen
        (``docs/diseno-interfaz.md`` §Menús y ajustes)."""
        self.menus_riel = self._menus_riel()
        self.riel = Riel(self.menus_riel, self.abrir_menu_riel)
        self.botones_riel = self.riel.botones
        self.insignia_ia = self.riel.insignia
        self._iconos_riel()
        return self.riel

    def _menus_riel(self) -> dict[str, QMenu]:
        """Un menú por botón. ``None`` separa grupos y un texto les pone título."""

        def menu(*items: QAction | QMenu | str | None) -> QMenu:
            m = QMenu(self)
            for a in items:
                if a is None:
                    m.addSeparator()
                elif isinstance(a, str):
                    m.addAction(TituloMenu(a, m))
                elif isinstance(a, QMenu):
                    m.addMenu(a)
                else:
                    m.addAction(a)
            return m

        self.menu_recientes = QMenu("Abrir reciente", self)
        self.menu_recientes.aboutToShow.connect(self._llenar_recientes)
        self.menu_norma_cargas = QMenu("Norma de cargas", self)
        self.menu_norma_cargas.aboutToShow.connect(self._llenar_norma_cargas)
        #: Tablas del modelo de cálculo armado a mano: solo en una estructura de barras.
        self._acciones_tablas: list[QAction] = []
        tablas: dict[int, list[QAction]] = {MODELO: [], CARGAS: []}
        for lista, (titulo, _cols) in LISTAS.items():
            a = QAction(titulo, self)
            a.triggered.connect(lambda _=False, l=lista: self.mostrar_tabla(l))
            if lista in ICONOS_TABLA:
                a.setProperty("icono", ICONOS_TABLA[lista])
            self._acciones_tablas.append(a)
            tablas[CARGAS if lista in LISTAS_CARGAS else MODELO].append(a)
        #: Grupo del menú Ayuda que se prende en Preferencias, apartado Interfaz.
        self._titulo_desarrolladores = TituloMenu("Para desarrolladores", self)
        menus = {
            "archivo": menu(
                self.a_nuevo,
                self.a_abrir,
                self.menu_recientes,
                self.a_ejemplo,
                None,
                self.a_guardar,
                self.a_guardar_como,
                None,
                "Intercambio",
                self.a_importar_dxf,
                self.a_tablas,
                self.a_resultados,
                None,
                self.a_configuracion,
                None,
                self.a_salir,
            ),
            "editar": menu(
                self.a_deshacer,
                self.a_rehacer,
                None,
                self.a_elegir_todo,
                self.a_elegir_filtro,
                None,
                self.a_mover,
                self.a_copiar,
                self.a_articular,
                self.a_borrar,
                None,
                self.a_buscar,
            ),
            "ver": menu(
                "Vista",
                self.a_planta,
                self.a_vista2d,
                self.a_vista3d,
                None,
                "Diagramas (Cálculo)",
                *self.a_diagramas.values(),
                None,
                self.a_cotas,
                self.a_alambrica,
                self._menu_paneles(),
                self.a_restablecer_distribucion,
            ),
            "modelo": menu(
                self.a_plantas,
                self.a_grilla,
                self.a_vigas_auto,
                self.a_losas_auto,
                None,
                self.a_materiales,
                self.a_revision_geometria,
                *tablas[MODELO],
            ),
            "cargas": menu(
                self.a_cargas_piso,
                self.a_viento,
                self.a_combinaciones,
                *tablas[CARGAS],
                None,
                self.menu_norma_cargas,
            ),
            "calcular": menu(
                self.a_calcular,
                self.a_dinamica,
                self.a_deformada,
                None,
                self.a_disenar,
                None,
                self.a_revision,
            ),
            "memoria": menu(self.a_ver_memoria, self.a_memoria, None, self.a_caratula),
            "ayuda": menu(
                self.a_primeros_pasos,
                self.a_atajos,
                self.a_ejemplo,
                None,
                self.a_informar,
                self.a_acerca,
                None,
                self._titulo_desarrolladores,
                self.a_codigo,
                self.a_consola,
                self.a_configurar_ia,
            ),
        }
        menus["editar"].aboutToShow.connect(self._actualizar_editar)
        menus["cargas"].aboutToShow.connect(self._rotular_norma_cargas)
        return menus

    def _actualizar_editar(self) -> None:
        """*Seleccionar todo* y *Borrar* solo cuando hay sobre qué actuar."""
        edificio = self.modo == "edificio"
        en_modelo = self._etapa == MODELO
        self.a_elegir_todo.setEnabled(edificio and bool(self.edificio.del_piso()))
        if edificio:
            self.a_borrar.setEnabled(en_modelo and bool(self.edificio.elegidos))
        else:
            self.a_borrar.setEnabled(
                (en_modelo or self._etapa == CARGAS) and self.sesion.seleccion is not None
            )

    def _rotular_norma_cargas(self) -> None:
        self.menu_norma_cargas.setTitle(
            f"Norma de cargas: {normas.activas(self.sesion.diseno)['cargas'].id}"
        )

    def _llenar_norma_cargas(self) -> None:
        """Las normas de cargas registradas, con la activa marcada."""
        menu = self.menu_norma_cargas
        menu.clear()
        activa = normas.activas(self.sesion.diseno)["cargas"].id
        for n in normas.disponibles("cargas"):
            a = menu.addAction(n.id if n.implementada else f"{n.id} · en preparación")
            a.setCheckable(True)
            a.setChecked(n.id == activa)
            a.setEnabled(n.implementada)
            a.triggered.connect(lambda _=False, i=n.id: self._poner_norma("cargas", i))
        menu.addSeparator()
        menu.addAction("Configurar normas", lambda: self.configurar_proyecto("Normas"))

    def elegir_todo(self) -> None:
        """Elige todos los elementos del piso que se ve (Ctrl+A)."""
        if self.modo != "edificio":
            return
        self.elegir_herramienta("seleccionar")
        self.edificio.elegir_varios(self.edificio.del_piso())

    def _titulo_estructura(self) -> paneles.TituloPanel:
        titulo = self.paneles["estructura"].titleBarWidget()
        assert isinstance(titulo, paneles.TituloPanel)
        return titulo

    def elegir_por_filtro(self) -> None:
        """Abre *Elegir por filtro* debajo de su ícono, en el título del árbol."""
        if self.modo != "edificio":
            return
        self.ir_a_etapa(MODELO)
        self.elegir_herramienta("seleccionar")
        dock = self.paneles["estructura"]
        dock.show()
        dock.raise_()
        self.filtro.abrir(self.b_filtro)

    def borrar_eleccion(self) -> bool:
        """Borra lo elegido, como Supr en el lienzo; solo en las etapas que editan."""
        self._actualizar_editar()
        if not self.a_borrar.isEnabled():
            return False
        if self.modo == "edificio":
            return self.planta.borrar_eleccion()
        return self.vista.dibujo.borrar(self.sesion.seleccion)

    def mostrar_cargas(self, columna: str) -> None:
        """Tabla *Pisos* de la etapa Cargas, con ``columna`` a la vista."""
        if self.modo != "edificio":
            return
        self.ir_a_etapa(CARGAS)
        self.tablas_edificio.mostrar("pisos")
        self.tablas_edificio.ver_columna("pisos", columna)

    def _aplicar_experiencia(self) -> None:
        """Lo elegido en *Preferencias › Interfaz*: nombres o solo íconos, el asistente
        en el riel, las herramientas para desarrolladores y las cotas de la planta."""
        self._guiado = ajustes.leer("interfaz/experiencia") == "guiado"
        self.riel.poner_guiado(self._guiado)
        self.riel.mostrar("ia", ajustes.leer("interfaz/asistente") == "si")
        desarrollo = ajustes.leer("interfaz/desarrolladores") == "si"
        for a in (
            self._titulo_desarrolladores,
            self.a_codigo,
            self.a_consola,
            self.a_configurar_ia,
        ):
            a.setVisible(desarrollo)
        self._actualizar_insignia(len(self.sesion.propuestas))
        self._rotular_etapas()
        cotas = ajustes.leer("interfaz/cotas") == "si"
        self.a_cotas.setChecked(cotas)
        self.planta.boton_cotas.poner(cotas)
        if self.planta.ver_cotas != cotas:
            self.planta.ver_cotas = cotas
            self.planta.update()
        alambrica = ajustes.leer("interfaz/alambrica") == "si"
        self.a_alambrica.setChecked(alambrica)
        b = self.planta.b_alambrica
        b.blockSignals(True)
        b.setChecked(alambrica)
        b.blockSignals(False)
        if self.planta.vista_solida == alambrica:
            self.planta.vista_solida = not alambrica
            self.planta.update()
        if isinstance(self.vista3d, Vista3D):
            self.vista3d.poner_solida(not alambrica)

    def mostrar_alambrica(self, alambrica: bool) -> None:
        """*Ver › Vista alámbrica*: el edificio en alambre (piezas translúcidas con
        aristas finas) o sólido con el color de su material, en la planta y el 3D. Se
        guarda en las preferencias."""
        ajustes.guardar("interfaz/alambrica", "si" if alambrica else "no")
        self._aplicar_experiencia()

    def mostrar_cotas(self, visibles: bool) -> None:
        """*Ver › Cotas*: muestra u oculta las cotas de la planta y lo guarda en las
        preferencias, para que la próxima vez se abra igual."""
        ajustes.guardar("interfaz/cotas", "si" if visibles else "no")
        self._aplicar_experiencia()

    def _pintar_tipo(self) -> None:
        """Rótulo del tipo de proyecto en la barra de título, con el color del tema."""
        if not hasattr(self, "tipo_proyecto"):
            return
        s = self.sesion
        self.lbl_tipo.setText(s.nombre_tipo)
        self.ico_tipo.setPixmap(
            iconos.pixmap(ICONOS_TIPO[s.tipo], estilo.TEXTO_2, 14, self.devicePixelRatioF())
        )
        ayuda = {
            "edificio": "Edificio: se dibujan ejes, columnas, vigas, losas y muros, y el "
            "modelo de cálculo se genera solo",
            "barras": "Estructura de barras: pórticos, cerchas y vigas continuas armados "
            "con nudos, barras y apoyos",
        }[s.tipo]
        self.tipo_proyecto.setToolTip(ayuda)
        self.tipo_proyecto.setAccessibleName(f"Tipo de proyecto: {s.nombre_tipo}")

    def _iconos_riel(self) -> None:
        self._pintar_tipo()
        self._iconos_dibujo()
        for dock in getattr(self, "paneles", {}).values():
            dock.titleBarWidget().actualizar_iconos()
        # Ícono del gestor de plantas: tres losas apiladas, con el color del tema.
        self.b_plantas.setIcon(
            QIcon(icono_trazo(ICONO_PLANTAS, estilo.TEXTO_2, 20, self.devicePixelRatioF()))
        )
        for boton, cuerpo in ((self.b_subir, ICONO_SUBIR), (self.b_bajar, ICONO_BAJAR)):
            icono = QIcon(icono_trazo(cuerpo, estilo.TEXTO_2, 18, self.devicePixelRatioF()))
            icono.addPixmap(
                icono_trazo(cuerpo, estilo.TEXTO_3, 18, self.devicePixelRatioF()), QIcon.Disabled
            )
            boton.setIcon(icono)
        rutas = estilo.iconos_menu(estilo.actual)
        for clave, b in self.botones_riel.items():
            icono_b = QIcon()
            icono_b.addFile(rutas[clave], QSize(), QIcon.Normal, QIcon.Off)
            icono_b.addFile(rutas[clave + "_activo"], QSize(), QIcon.Normal, QIcon.On)
            b.setIcon(icono_b)

    def abrir_menu_riel(self, clave: str) -> None:
        """Abre el menú de ese ícono a su derecha; *Preferencias* abre su ventana."""
        b = self.botones_riel[clave]
        if clave == "ia":
            self.mostrar_asistente(not self.asistente.isVisible())
            return
        if clave == "preferencias":
            b.setChecked(False)
            self.abrir_preferencias()
            return
        menu = self.menus_riel[clave]
        b.setChecked(True)
        menu.popup(b.mapToGlobal(QPoint(b.width() + 8, 0)))

    def _llenar_recientes(self) -> None:
        self.menu_recientes.clear()
        rutas = ajustes.recientes()
        for ruta in rutas:
            a = self.menu_recientes.addAction(Path(ruta).name)
            a.triggered.connect(lambda _=False, r=ruta: self.abrir_reciente(r))
            a.setToolTip(ruta)
        if not rutas:
            self.menu_recientes.addAction("Todavía no hay proyectos recientes").setEnabled(False)

    def _selector_vista(self) -> QWidget:
        """Vista: Planta | 3D en un edificio, Frente | 3D en un pórtico plano (y
        Paralela | Perspectiva en 3D). Es el primer control del visor."""
        self.selector_vista = QWidget()
        capa = QHBoxLayout(self.selector_vista)
        capa.setContentsMargins(0, 0, 0, 0)
        capa.setSpacing(10)
        # Visor único: la vista de frente (plana, con dibujo y enganche) y la 3D son
        # dos formas de mirar el mismo modelo (docs/diseno-interfaz.md, Visor).
        vistas = QWidget(objectName="grupo")
        v = QHBoxLayout(vistas)
        v.setContentsMargins(2, 2, 2, 2)
        v.setSpacing(2)
        self.grupo_vistas = QButtonGroup(self)
        self.botones_vista: dict[str, QToolButton] = {}
        for nombre, texto, icono, ayuda in (
            ("planta", "Planta", "vista_planta", "Planta del edificio: se dibuja piso por piso"),
            ("frente", "Frente", "vista_alzado", "Vista de frente: se dibuja y se engancha"),
            ("3d", "3D", "vista_3d", "Vista 3D: arrastrar con el botón derecho gira"),
        ):
            b = QToolButton(objectName="segmento", checkable=True)
            _solo_icono(b, icono, f"{texto}: {ayuda[0].lower()}{ayuda[1:]}")
            b.setAccessibleName(texto)
            b.clicked.connect(lambda _=False, n=nombre: self.mostrar_vista(n))
            self.grupo_vistas.addButton(b)
            self.botones_vista[nombre] = b
            v.addWidget(b)
        self.botones_vista["frente"].setChecked(True)
        capa.addWidget(vistas)
        # Paralela o perspectiva: solo en la vista 3D.
        self.grupo_proyeccion = QWidget(objectName="grupo")
        g = QHBoxLayout(self.grupo_proyeccion)
        g.setContentsMargins(2, 2, 2, 2)
        g.setSpacing(2)
        proyeccion = QButtonGroup(self)
        self.botones_proyeccion: dict[str, QPushButton] = {}
        for clave, icono in (
            ("paralela", "proyeccion_paralela"),
            ("perspectiva", "proyeccion_perspectiva"),
        ):
            b = QPushButton(objectName="segmento", checkable=True)
            _solo_icono(b, icono)
            b.clicked.connect(lambda _=False, c=clave: self.elegir_proyeccion(c))
            proyeccion.addButton(b)
            self.botones_proyeccion[clave] = b
            g.addWidget(b)
        self.botones_proyeccion["paralela"].setChecked(True)
        self.grupo_proyeccion.hide()
        capa.addWidget(self.grupo_proyeccion)
        return self.selector_vista

    def _barra_contextual(self) -> QWidget:
        barra = QWidget(objectName="contexto")
        # Dos filas: con la ventana angosta, los controles de Cálculo bajan a la segunda
        # (``_rotular_etapas``) para no fijar el ancho mínimo de la ventana (error E1).
        filas = QVBoxLayout(barra)
        filas.setContentsMargins(12, 5, 12, 5)
        filas.setSpacing(6)
        capa = QHBoxLayout()
        capa.setSpacing(10)
        filas.addLayout(capa)
        self._fila_contexto = capa
        self._fila_contexto_2 = QHBoxLayout()
        self._fila_contexto_2.setSpacing(10)
        filas.addLayout(self._fila_contexto_2)
        # Sin selector Edificio | Cálculo: el proyecto dice qué es (edificio o pórtico
        # plano) y el modelo de cálculo del edificio se genera solo (#74).
        capa.addWidget(self._selector_vista())
        # Controles del modo Edificio: planta que se ve, ▲▼ y el gestor de plantas.
        self.ctx_edificio = QWidget()
        e = QHBoxLayout(self.ctx_edificio)
        e.setContentsMargins(0, 0, 0, 0)
        e.setSpacing(6)
        self.combo_planta = Lista()
        self.combo_planta.setToolTip("Planta que se ve")
        self.combo_planta.setMinimumWidth(150)
        self.combo_planta.activated.connect(
            lambda i: self._ir_a_piso_de_la_lista(self.combo_planta.itemData(i))
        )
        # El piso y las flechas forman un solo control: ▼ Piso 1  +3,00 m ▲.
        self.b_bajar = QToolButton(objectName="paso")
        self.b_bajar.setToolTip("Bajar una planta (Av Pág)")
        self.b_bajar.setAccessibleName("Bajar una planta")
        self.b_bajar.clicked.connect(lambda: self.subir_planta(-1))
        self.b_subir = QToolButton(objectName="paso")
        self.b_subir.setToolTip("Subir una planta (Re Pág)")
        self.b_subir.setAccessibleName("Subir una planta")
        self.b_subir.clicked.connect(lambda: self.subir_planta(1))
        piso = QWidget(objectName="piso")
        f = QHBoxLayout(piso)
        f.setContentsMargins(1, 1, 1, 1)
        f.setSpacing(0)
        for w in (self.b_bajar, self.combo_planta, self.b_subir):
            if isinstance(w, QToolButton):
                w.setIconSize(QSize(16, 16))
            f.addWidget(w)
        e.addWidget(piso)
        self.b_plantas = QToolButton()
        self.b_plantas.setToolTip("Gestor de plantas: agregar, editar, quitar y copiar")
        self.b_plantas.setAccessibleName("Plantas")
        self.b_plantas.setIconSize(QSize(20, 20))
        self.b_plantas.clicked.connect(self.gestionar_plantas)
        e.addWidget(self.b_plantas)
        # Calco (Idea 5, M30): capas del DXF detrás de la planta. Lista desplegable con
        # ícono (P4): cada capa se muestra u oculta sin cerrar la lista.
        self.b_calco = QToolButton(objectName="calco")
        _solo_icono(self.b_calco, "capas", "Calco")
        self.b_calco.setAccessibleName("Calco")
        self.b_calco.setPopupMode(QToolButton.InstantPopup)
        self.b_calco.setMenu(MenuEnganches(self.b_calco))
        self.b_calco.hide()
        e.addWidget(self.b_calco)

        e.addSpacing(8)
        # Cargas por planta (#78): en la etapa Cargas, el caso que se ve en la planta.
        self.combo_caso = Lista()
        self.combo_caso.activated.connect(
            lambda i: self.edificio.mostrar_cargas(True, self.combo_caso.itemData(i))
        )
        self.combo_caso.setToolTip("Caso de carga que se ve en la planta")
        # Que el botón Combinaciones (U5) entre en la ventana más chica: con poco ancho
        # la lista se achica (al abrirse muestra los nombres enteros).
        self.combo_caso.setMinimumWidth(96)
        e.addWidget(self.combo_caso)
        # Combinaciones del edificio (U5): ventana emergente de la etapa Cargas.
        self.b_combinaciones = QPushButton(objectName="segmento")
        _solo_icono(self.b_combinaciones, "combinaciones", "Combinaciones del edificio")
        self.b_combinaciones.setAccessibleName("Combinaciones del edificio")
        self.b_combinaciones.clicked.connect(lambda: self.editar_combinaciones())
        self.b_combinaciones.hide()
        e.addWidget(self.b_combinaciones)
        self.ctx_edificio.hide()
        capa.addWidget(self.ctx_edificio)
        # Predimensionado (C8, U11): prende la capa en la planta y abre su pestaña; al
        # lado, aplicar las propuestas marcadas (un Ctrl+Z). Con la ventana angosta baja
        # a la segunda fila, como los controles de Cálculo.
        self.ctx_predim = QWidget()
        cp = QHBoxLayout(self.ctx_predim)
        cp.setContentsMargins(0, 0, 0, 0)
        cp.setSpacing(6)
        self.b_predim = QPushButton(objectName="segmento", checkable=True)
        _solo_icono(self.b_predim, "predimensionar", "Predimensionado")
        self.b_predim.setAccessibleName("Predimensionado")
        self.b_predim.toggled.connect(self.mostrar_predimensionado)
        cp.addWidget(self.b_predim)
        self.b_aplicar_predim = QPushButton(objectName="primario")
        self.b_aplicar_predim.setToolTip(
            "Aplica las propuestas marcadas en la pestaña Predimensionado (Ctrl+Z lo deshace)"
        )
        self.b_aplicar_predim.hide()
        cp.addWidget(self.b_aplicar_predim)
        self.ctx_predim.hide()
        capa.addWidget(self.ctx_predim)
        # Etapa Memoria (U10): abrir el PDF en el visor del sistema y exportarlo.
        self.ctx_memoria = QWidget()
        m = QHBoxLayout(self.ctx_memoria)
        m.setContentsMargins(0, 0, 0, 0)
        m.setSpacing(6)
        self.b_abrir_pdf = QToolButton(objectName="segmento")
        _solo_icono(
            self.b_abrir_pdf, "imprimir", "Abrir el PDF en el visor del sistema para imprimirlo"
        )
        self.b_abrir_pdf.setAccessibleName("Abrir el PDF para imprimir")
        self.b_abrir_pdf.clicked.connect(self.abrir_memoria_pdf)
        m.addWidget(self.b_abrir_pdf)
        self.b_exportar_memoria = QPushButton(objectName="primario")
        _solo_icono(self.b_exportar_memoria, "exportar", "Exportar la memoria en PDF (Ctrl+P)")
        self.b_exportar_memoria.setAccessibleName("Exportar la memoria en PDF")
        self.b_exportar_memoria.setProperty("sobre_primario", True)
        self.b_exportar_memoria.setFixedWidth(44)
        self.b_exportar_memoria.clicked.connect(lambda: self.exportar_memoria())
        m.addWidget(self.b_exportar_memoria)
        self.ctx_memoria.hide()
        capa.addWidget(self.ctx_memoria)

        self.ctx_calculo = QWidget()
        capa_calculo = capa
        capa = QHBoxLayout(self.ctx_calculo)
        capa.setContentsMargins(0, 0, 0, 0)
        capa.setSpacing(10)
        grupo = QWidget(objectName="grupo")
        g = QHBoxLayout(grupo)
        g.setContentsMargins(2, 2, 2, 2)
        g.setSpacing(2)
        self.segmentos = QButtonGroup(self)
        self.botones_diagrama: dict[str, QPushButton] = {}
        for clave, nombre in DIAGRAMAS.items():
            b = QPushButton(objectName="segmento", checkable=True)
            _solo_icono(b, ICONOS_DIAGRAMA[clave], f"{nombre} ({clave})")
            # Con su letra, como en los planos (22/12/2026): M, V, N y δ.
            b.setText(LETRAS_DIAGRAMA[clave])
            b.clicked.connect(lambda _=False, c=clave: self.elegir_diagrama(c))
            self.segmentos.addButton(b)
            self.botones_diagrama[clave] = b
            g.addWidget(b)
        capa.addWidget(grupo)
        # Edificio (U6): plano local de los diagramas y pórtico que se mira de frente.
        self.grupo_plano = QWidget(objectName="grupo")
        g = QHBoxLayout(self.grupo_plano)
        g.setContentsMargins(2, 2, 2, 2)
        g.setSpacing(2)
        planos = QButtonGroup(self)
        self.botones_plano: dict[str, QPushButton] = {}
        for clave, nombre in escena3d.PLANOS.items():
            b = QPushButton(objectName="segmento", checkable=True, checked=clave == "xy")
            _solo_icono(b, ICONOS_PLANO[clave], nombre)
            b.clicked.connect(lambda _=False, c=clave: self.elegir_plano(c))
            planos.addButton(b)
            self.botones_plano[clave] = b
            g.addWidget(b)
        capa.addWidget(self.grupo_plano)
        self.combo_portico = QComboBox()
        self.combo_portico.setToolTip("Pórtico: mirar de frente el pórtico de un eje")
        self.combo_portico.setAccessibleName("Pórtico")
        # Angosto, como el caso de la planta (U5): al abrirse muestra los nombres enteros
        # y la barra de Cálculo sigue entrando en la ventana chica (error E1).
        self.combo_portico.setMinimumWidth(90)
        self.combo_portico.addItem(self._icono_portico("vista_3d"), TODO_EL_EDIFICIO, "")
        self.combo_portico.activated.connect(
            lambda i: self.elegir_portico(self.combo_portico.itemData(i) or "")
        )
        capa.addWidget(self.combo_portico)
        self._espacio_combinacion = QSpacerItem(8, 0, QSizePolicy.Fixed, QSizePolicy.Minimum)
        capa.addItem(self._espacio_combinacion)
        self.combo = Lista()
        self.combo.setToolTip("Combinación o caso de los diagramas")
        self.combo.setMinimumWidth(170)
        self.combo.currentTextChanged.connect(
            lambda t: self.sesion.elegir_combinacion(t) if t else None
        )
        capa.addWidget(self.combo)
        # Segundo orden P-Δ del edificio (#19, muestra aprobada el 23/12/2026): prende o
        # apaga el análisis y calcula de nuevo; se guarda en el proyecto.
        self.b_pdelta = QPushButton(objectName="segmento", checkable=True)
        _solo_icono(
            self.b_pdelta,
            "p_delta",
            "Segundo orden P-Δ: cada combinación con el efecto de las cargas verticales "
            "sobre la estructura desplazada",
        )
        self.b_pdelta.setAccessibleName("Segundo orden P-Δ")
        self.b_pdelta.toggled.connect(self._segundo_orden)
        capa.addWidget(self.b_pdelta)
        # Ventana de deformada del edificio (Idea 13, aprobada el 03/12/2026).
        self.b_deformada = QPushButton(objectName="segmento")
        _solo_icono(
            self.b_deformada,
            "ventana_deformada",
            "Ventana de deformada: caso, variable, emulación y vistas sincronizadas",
        )
        self.b_deformada.setAccessibleName("Ventana de deformada")
        self.b_deformada.clicked.connect(lambda: self.abrir_deformada())
        capa.addWidget(self.b_deformada)
        self.b_valores = QPushButton(objectName="segmento", checkable=True, checked=True)
        _solo_icono(self.b_valores, "valores", "Valores sobre los diagramas")
        self.b_valores.toggled.connect(self._valores)
        capa.addWidget(self.b_valores)
        capa_calculo.addWidget(self.ctx_calculo)
        capa_calculo.addWidget(self._control_norma())
        capa_calculo.addStretch()
        self._fila_contexto_2.addStretch()
        return barra

    def _ir_a_piso_de_la_lista(self, piso: int | None) -> None:
        if piso is not None:  # None: la fila del gestor de plantas
            self.edificio.ir_a_piso(piso)

    def _casos_planta(self, mf) -> None:
        """El selector de caso de la planta: el total, las cargas gravitatorias y, solo
        si el edificio los tiene (#150), el viento y el empuje. A la derecha, el valor
        del piso que se ve; si el caso que se veía ya no está, vuelve al total."""
        filas = filas_casos(mf, self.edificio.piso)
        if filas == self._filas_casos:
            return
        self._filas_casos = filas
        combo = self.combo_caso
        combo.clear()
        grupo = ""
        for f in filas:
            if f.grupo != grupo:
                combo.titulo(f.grupo)
                grupo = f.grupo
            combo.agregar(
                CASOS_VISTA[f.caso],
                f.caso,
                simbolo=f.simbolo,
                nombre=f.nombre,
                dato=f.dato,
                tenue=f.vacio,
            )
        casos = [f.caso for f in filas]
        caso = self.edificio.caso if self.edificio.caso in casos else "total"
        combo.setCurrentIndex(combo.findData(caso))
        if caso != self.edificio.caso:
            self.edificio.mostrar_cargas(self.edificio.cargas_visibles, caso)

    def _llenar_combinaciones(self) -> None:
        """La lista *Combinación*: en un edificio, las de resistencia, las de servicio
        (si las hay propias) y los casos solos, con su rótulo corto; en una estructura de
        barras, los nombres que les puso la persona."""
        s, combo = self.sesion, self.combo
        nombres = s.nombres_resultado()
        combo.blockSignals(True)
        combo.clear()
        if s.es_edificio:
            grupo = ""
            for nombre, juntas in s.envolventes_edificio().items():
                combo.agregar(nombre, dato=f"{len(juntas)} comb.", ayuda=AYUDA_ENVOLVENTE)
            for nombre, r in s.rotulos_combinacion().items():
                if r.estado != grupo:
                    combo.titulo(TITULOS_ESTADO_LIMITE[r.estado])
                    grupo = r.estado
                combo.agregar(nombre, simbolo=r.corto, nombre=r.nombre, ayuda=r.ayuda)
            casos = list(s.casos_edificio())
            if casos:
                combo.titulo("Casos solos")
            for caso in casos:
                combo.agregar(caso, simbolo=caso, nombre=rotulos.NOMBRES_CASO.get(caso, caso))
        else:
            de_modelo = [c["nombre"] for c in s.modelo.get("combinaciones", [])]
            casos = [c["nombre"] for c in s.modelo["casos"]]
            otros = [n for n in nombres if n not in de_modelo and n not in casos]
            for titulo, grupo_n in (
                ("Combinaciones", de_modelo),
                ("Casos solos", casos),
                ("Modos y espectros", otros),
            ):
                if grupo_n:
                    combo.titulo(titulo)
                for nombre in grupo_n:
                    combo.agregar(nombre)
        if s.combinacion in nombres:
            combo.setCurrentText(s.combinacion)
        elif combo.opciones():
            combo.setCurrentIndex(combo.opciones()[0])
        combo.setToolTip("Combinación o caso de los diagramas")
        combo.blockSignals(False)

    def _control_norma(self) -> QWidget:
        """Norma de hormigón activa en la barra de Dimensionamiento: el ícono (abre
        Configuración › Normas) y un desplegable que la muestra y la cambia. Es el mismo
        dato que en Configuración del proyecto (``docs/normas.md``)."""
        self.ctx_norma = QWidget()
        h = QHBoxLayout(self.ctx_norma)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(6)
        self.b_norma = QToolButton(objectName="segmento")
        _solo_icono(self.b_norma, "norma", "Norma de hormigón · Configuración › Normas")
        self.b_norma.setAccessibleName("Norma de hormigón")
        self.b_norma.clicked.connect(lambda: self.configurar_proyecto("Normas"))
        h.addWidget(self.b_norma)
        self.combo_norma = combo_normas("hormigon", 130)
        self.combo_norma.setMaximumWidth(160)
        self.combo_norma.setToolTip("Norma de hormigón")
        self.combo_norma.setAccessibleName("Norma de hormigón")
        self.combo_norma.activated.connect(self._elegir_norma)
        h.addWidget(self.combo_norma)
        # Edificio (U7): Dimensionar vigas y columnas, el botón principal de la etapa.
        self.b_dimensionar = QPushButton(objectName="primario")
        _solo_icono(self.b_dimensionar, "dimensionar", "Dimensionar vigas y columnas (F6)")
        self.b_dimensionar.setAccessibleName("Dimensionar vigas y columnas")
        self.b_dimensionar.setProperty("sobre_primario", True)
        self.b_dimensionar.setFixedWidth(44)
        self.b_dimensionar.clicked.connect(self.disenar)
        h.addWidget(self.b_dimensionar)
        # Editor de armados (Idea 12): elegir una viga y abrir la ventana Armado de viga.
        self.b_editar_armado = QToolButton(objectName="segmento")
        _solo_icono(self.b_editar_armado, "editar_armado", "Editar armado de una viga")
        self.b_editar_armado.setAccessibleName("Editar armado")
        self.b_editar_armado.clicked.connect(self.editar_armado)
        h.addWidget(self.b_editar_armado)
        # Lo que no cumple, con su cantidad: abre Resolver no cumplimientos (§3.1, P9).
        self.b_resolver = QPushButton(objectName="segmento")
        self.b_resolver.setIcon(iconos.qicon("aviso", estilo.actual, 18, self.devicePixelRatioF()))
        self.b_resolver.setAccessibleName("Resolver no cumplimientos")
        self.b_resolver.setStyleSheet(
            f"color: {estilo.NEGATIVO}; font-weight: 600; border: 1px solid {estilo.NEGATIVO};"
            " padding: 4px 10px;"
        )
        self.b_resolver.clicked.connect(self.resolver_no_cumplimientos)
        self.b_resolver.hide()
        h.addWidget(self.b_resolver)
        self.ctx_norma.hide()
        return self.ctx_norma

    def _elegir_norma(self, i: int) -> None:
        """Cambia la norma de hormigón del proyecto desde la barra de Dimensionamiento."""
        self._poner_norma("hormigon", self.combo_norma.itemData(i))

    def _poner_norma(self, familia: str, id_norma: str) -> None:
        """Cambia la norma de ``familia`` del proyecto, si es otra (un Ctrl+Z)."""
        d = self.sesion.diseno
        if normas.activas(d)[familia].id == id_norma:
            return
        d = copy.deepcopy(d)
        d.setdefault("normas", dict(normas.POR_DEFECTO))[familia] = id_norma
        self.sesion.editar_diseno(d)

    def _barra_dibujo(self, dibujo=None, herramientas=HERRAMIENTAS, enganches=ENGANCHES):
        """Herramientas de dibujo y enganches de un lienzo (``nervi.gui.dibujo``). Sin
        ``dibujo``, los de la planta del edificio."""
        calculo = dibujo is not None
        dibujo = dibujo or self.planta.dibujo
        barra = BarraDibujo()
        botones_h: dict[str, QToolButton] = {}

        def herramienta(clave: str) -> QToolButton:
            icono_clave, nombre = herramientas[clave]
            b = QToolButton(objectName="segmento", checkable=True)
            _solo_icono(b, icono_clave, "Seleccionar (Esc)" if clave == "seleccionar" else nombre)
            b.setAccessibleName(nombre)
            b.clicked.connect(lambda: self._tocar_herramienta(clave, calculo))
            botones_h[clave] = b
            return b

        barra.agregar(herramienta("seleccionar"))
        for nombre_g, (icono_g, claves) in (GRUPOS_BARRAS if calculo else GRUPOS_EDIFICIO).items():
            grupo = GrupoPlegable(nombre_g, icono_g, fijo=nombre_g == "Generar")
            grupo.pintar = self._pintar_icono
            for clave in claves:
                grupo.agregar(herramienta(clave))
            if nombre_g == "Editar":
                self.b_borrar = QToolButton(objectName="segmento")
                _solo_icono(self.b_borrar, "borrar", "Borrar lo elegido (Supr)")
                self.b_borrar.setAccessibleName("Borrar")
                self.b_borrar.clicked.connect(self.borrar_eleccion)
                grupo.agregar(self.b_borrar)
            barra.agregar(grupo)
        grupo_e = QWidget()
        ge = QBoxLayout(QBoxLayout.LeftToRight, grupo_e)
        ge.setContentsMargins(0, 0, 0, 0)
        ge.setSpacing(2)
        # Los enganches van en una lista desplegable con un ícono cada uno (Idea 2, U3);
        # Orto (F8) queda afuera como botón porque se prende y apaga dibujando.
        botones_e: dict[str, QPushButton | QAction] = {}
        lista = QToolButton(objectName="enganches")
        _solo_icono(lista, "enganches", "Enganches")
        lista.setAccessibleName("Enganches")
        lista.setPopupMode(QToolButton.InstantPopup)
        menu = MenuEnganches(lista)
        grupos = [(t, c) for t, claves in GRUPOS_ENGANCHE for c in claves if c in enganches]
        titulo = ""
        for grupo, clave in grupos:
            if grupo != titulo:
                menu.addAction(TituloMenu(grupo, menu))
                titulo = grupo
            texto = enganches[clave]
            if clave == "grilla":
                # Lo que sigue al tabulador va en la columna de la derecha.
                texto += f"\t{rotulos.coma(PASO_GRILLA_M, 2)} m"
            a = menu.addAction(texto)
            a.setCheckable(True)
            a.setProperty("icono", ICONOS_ENGANCHE[clave])
            a.setChecked(dibujo.opciones.enganches[clave])
            a.toggled.connect(lambda v, c=clave, d=dibujo: d.poner_enganche(c, v))
            botones_e[clave] = a
        lista.setMenu(menu)
        lista.setProperty("acciones", list(botones_e.values()))
        ge.addWidget(lista)
        if "orto" in enganches:
            b = QPushButton(objectName="segmento", checkable=True)
            _solo_icono(b, ICONOS_ENGANCHE["orto"], "Enganche: Orto (F8)")
            b.setAccessibleName(enganches["orto"])
            b.setChecked(dibujo.opciones.enganches["orto"])
            b.toggled.connect(lambda v, d=dibujo: d.poner_enganche("orto", v))
            botones_e["orto"] = b
            ge.addWidget(b)
        barra.agregar(grupo_e, ge)
        barra.enganches = lista
        _rotular_enganches(lista)
        if calculo:
            self.botones_herramienta_calculo, self.botones_enganche_calculo = botones_h, botones_e
        else:
            self.botones_herramienta, self.botones_enganche = botones_h, botones_e
        dibujo.cambiado.connect(self._actualizar_dibujo)
        return barra

    def _tocar_herramienta(self, clave: str, calculo: bool) -> None:
        self.elegir_herramienta(clave, calculo)
        # Tocar la que ya estaba la deja marcada: siempre hay una elegida.
        self._actualizar_dibujo()

    def _dibujos(self):
        """(dibujo, botones de herramientas, botones de enganche) de cada lienzo."""
        salida = [(self.planta.dibujo, self.botones_herramienta, self.botones_enganche)]
        if hasattr(self, "botones_herramienta_calculo"):
            salida.append(
                (self.vista.dibujo, self.botones_herramienta_calculo, self.botones_enganche_calculo)
            )
        return salida

    def elegir_herramienta(self, clave: str, calculo: bool = False) -> None:
        """Elige una herramienta de dibujo de la planta del edificio o, con ``calculo``,
        de la vista 2D (pasa al modo y a la vista que corresponde)."""
        modo = "calculo" if calculo else "edificio"
        if (modo == "edificio") != self.sesion.es_edificio:
            # Idea 10: cada tipo de proyecto tiene sus herramientas. En un edificio el
            # modelo de cálculo no se dibuja; en una estructura de barras no hay planta.
            return
        if self.modo != modo:
            self.elegir_modo(modo)
        etapa = et.etapa_de_herramienta(clave, edificio=not calculo)
        if clave != "seleccionar" and self.etapas.checkedId() != etapa:
            self.ir_a_etapa(etapa)
        if calculo:
            self.mostrar_vista("2D")
            self.vista.dibujo.elegir(clave)
            self.vista.setFocus()
        else:
            self.planta.dibujo.elegir(clave)
            self.planta.setFocus()
            if clave == "grilla_ejes":
                self.abrir_grilla()

    def abrir_grilla(self):
        """Ventana emergente *Grilla de ejes* (Idea 5, M14), no modal: la planta muestra
        los ejes nuevos mientras se escribe. Al cerrarla se vuelve a Seleccionar."""
        from .generacion import DialogoGrilla

        dibujo = self.planta.dibujo
        if dibujo.herramienta != "grilla_ejes":
            self.elegir_herramienta("grilla_ejes")
            return self._grilla
        dialogo = DialogoGrilla(dibujo, self)
        dialogo.setAttribute(Qt.WA_DeleteOnClose)
        dialogo.finished.connect(
            lambda _: dibujo.elegir("seleccionar") if dibujo.herramienta == "grilla_ejes" else None
        )
        dialogo.show()
        self._grilla = dialogo
        return dialogo

    def alternar_orto(self) -> None:
        """F8: Orto del lienzo del modo que se ve."""
        botones = self.botones_enganche_calculo if self.modo == "calculo" else self.botones_enganche
        botones["orto"].toggle()

    def _actualizar_dibujo(self) -> None:
        for dibujo, botones_h, botones_e in self._dibujos():
            for clave, b in botones_h.items():
                b.setChecked(clave == dibujo.herramienta)
            for clave, b in botones_e.items():
                b.blockSignals(True)
                b.setChecked(dibujo.opciones.enganches[clave])
                b.blockSignals(False)
        for lista in self.findChildren(QToolButton, "enganches"):
            _rotular_enganches(lista)
        self._ajustar_dibujo()
        if not hasattr(self, "pila_prop") or self._etapa == MEMORIA:
            return
        if self.modo == "edificio":
            self.pila_prop.setCurrentWidget(
                self.panel_herramienta if self.planta.dibujo.activo else self.prop_edificio
            )
        else:
            self.pila_prop.setCurrentWidget(
                self.panel_calculo if self.vista.dibujo.activo else self.pila_prop.widget(0)
            )

    def _pintar_icono(self, b: QAbstractButton) -> None:
        """El ícono de la propiedad ``icono`` de ``b``, con el tema actual."""
        t = estilo.actual
        if b.property("sobre_primario"):
            t = replace(t, texto_2=t.sobre_primario, acento=t.sobre_primario)
        lado = b.iconSize().width()
        b.setIcon(iconos.qicon(b.property("icono"), t, lado, self.devicePixelRatioF()))

    def _iconos_dibujo(self) -> None:
        """Vuelve a pedir, con el tema actual, el ícono de cada botón que lo lleva en su
        propiedad ``icono`` (barras, etapas, Buscar y Calcular)."""
        for b in self.findChildren(QAbstractButton):
            if b.property("icono"):
                self._pintar_icono(b)
        escala, tema = self.devicePixelRatioF(), estilo.actual
        # Las opciones de las listas desplegables (enganches) llevan su ícono.
        for a in self.findChildren(QAction):
            clave = a.property("icono")
            if clave:
                a.setIcon(iconos.qicon(clave, tema, 18, escala))

    def _explorador(self) -> QWidget:
        panel = QWidget(objectName="panel")
        capa = QVBoxLayout(panel)
        capa.setContentsMargins(0, 10, 0, 8)
        capa.setSpacing(6)
        self.arbol = ArbolModelo()
        self.arbol.elegido.connect(self._item_explorador)
        self.arbol_edificio = ArbolModelo()
        self.arbol_edificio.elegido.connect(self._item_explorador)
        self.pila_arbol = QStackedWidget()
        self.pila_arbol.addWidget(self.arbol)
        self.pila_arbol.addWidget(self.arbol_edificio)
        self.pila_arbol.addWidget(self.etapa_memoria.arbol)
        capa.addWidget(self.pila_arbol)
        panel.setMinimumWidth(240)
        return panel

    def _propiedades(self) -> QWidget:
        panel = QWidget(objectName="panel")
        self.capa_prop = QVBoxLayout(panel)
        self.capa_prop.setContentsMargins(14, 12, 14, 12)
        self.capa_prop.setSpacing(8)
        self.lbl_tipo_sel = QLabel(objectName="seccion")
        self.lbl_sel = QLabel(objectName="titulo")
        self.lbl_sel.setStyleSheet("font-size: 12pt;")
        self.form = QFormLayout()
        self.form.setHorizontalSpacing(12)
        self.form.setVerticalSpacing(6)
        self.lbl_res = QLabel("RESULTADOS", objectName="seccion")
        self.form_res = QFormLayout()
        self.form_res.setVerticalSpacing(6)
        self.lbl_dis = QLabel("DISEÑO · ACI 318-19 (experimental)", objectName="seccion")
        self.form_dis = QFormLayout()
        self.form_dis.setVerticalSpacing(6)
        for w in (self.lbl_tipo_sel, self.lbl_sel):
            self.capa_prop.addWidget(w)
        self.capa_prop.addLayout(self.form)
        self.capa_prop.addSpacing(6)
        self.capa_prop.addWidget(self.lbl_res)
        self.capa_prop.addLayout(self.form_res)
        self.capa_prop.addSpacing(6)
        self.capa_prop.addWidget(self.lbl_dis)
        self.capa_prop.addLayout(self.form_dis)
        self.capa_prop.addStretch()
        panel.setMinimumWidth(240)
        self.prop_edificio = PropiedadesEdificio(self.edificio)
        self.prop_edificio.esfuerzos = self._esfuerzos_edificio
        self.pila_prop = QStackedWidget()
        self.pila_prop.addWidget(panel)
        self.pila_prop.addWidget(self.prop_edificio)
        self.panel_herramienta = PanelHerramienta(self.planta.dibujo)
        self.pila_prop.addWidget(self.panel_herramienta)
        self.panel_calculo = PanelCalculo(self.vista.dibujo)
        self.pila_prop.addWidget(self.panel_calculo)
        self.pila_prop.addWidget(self.etapa_memoria.panel)
        self._actualizar_dibujo()
        return self.pila_prop

    def _panel_inferior(self) -> QTabWidget:
        """Panel inferior sin pestañas de primer nivel: la etapa elegida arriba
        (Geometría › Cargas › Análisis › Resultados › Diseño) dice qué se ve, y solo
        quedan las pestañas de esa etapa (``docs/diseno-interfaz.md`` §Etapas)."""
        tabs = QTabWidget()
        tabs.setDocumentMode(True)
        tabs.tabBar().hide()
        # Geometría y Cargas del pórtico plano: las tablas de modelo.json.
        self.tabs_modelo = QTabWidget()
        self.tabs_modelo.setDocumentMode(True)
        for lista, (titulo, _cols) in LISTAS.items():
            self.tabs_modelo.addTab(EditorLista(self.sesion, lista), titulo)
        tabs.addTab(self.tabs_modelo, "Modelo")
        # Geometría y Cargas del edificio: las tablas del modelo físico.
        self.tablas_edificio = TablasEdificio(self.edificio)
        self.tablas_edificio.setDocumentMode(True)
        self.tablas_edificio.exportar.connect(self.exportar_tablas)
        self.tablas_edificio.revision.ver.connect(self.ver_en_planta)
        self.tablas_edificio.predim.ver.connect(self.ver_en_planta)
        self.tablas_edificio.predim.marcadas_cambiadas.connect(self._contar_propuestas)
        self.b_aplicar_predim.clicked.connect(self.tablas_edificio.predim.aplicar)
        tabs.addTab(self.tablas_edificio, "Edificio")

        # Cálculo junta el análisis y sus resultados: en el pórtico, Reacciones, Fuerzas
        # de extremo, Desplazamientos, Revisión y Dinámica; en el edificio, Por elemento,
        # Reacciones, Desplazamientos, Derivas, Modelo de cálculo y Revisión.
        self.revision = QListWidget()
        self.revision_edificio = QListWidget()
        self.panel_modelo_calculo = PanelModeloCalculo(self.sesion)
        self.panel_dinamica = PanelDinamica(self.sesion)
        self.panel_dinamica.resultado_elegido.connect(self.ver_resultado_dinamica)
        self.panel_dinamica.animar.connect(self.animar_modo)
        self._reloj = QTimer(self)
        self._reloj.setInterval(40)
        self._reloj.timeout.connect(self._cuadro_animacion)
        self._tiempo = QElapsedTimer()

        # Resultados del pórtico plano y del edificio.
        self.tabs_res = QTabWidget()
        self.tabs_res.setDocumentMode(True)
        for tipo, titulo in (
            ("reacciones", "Reacciones"),
            ("fuerzas_extremo", "Fuerzas de extremo"),
            ("desplazamientos", "Desplazamientos"),
        ):
            self.tabs_res.addTab(vista_tabla(TablaResultados(self.sesion, tipo)), titulo)
        self.tabs_res.addTab(self.revision, "Revisión")
        self.tabs_res.addTab(self.panel_dinamica, "Dinámica")
        tabs.addTab(self.tabs_res, "Cálculo")
        self.res_edificio = PanelResultadosEdificio(self.sesion)
        self.res_edificio.elemento_elegido.connect(lambda l, i: self.edificio.elegir(l, i))
        self.res_edificio.addTab(self.panel_modelo_calculo, "Modelo de cálculo")
        self.res_edificio.addTab(self.revision_edificio, "Revisión")
        tabs.addTab(self.res_edificio, "Cálculo del edificio")

        self.panel_diseno = PanelDiseno(self.sesion)
        self.panel_diseno.disenado.connect(lambda: self.ir_a_etapa(DIMENSIONAMIENTO))
        tabs.addTab(self.panel_diseno, "Diseño")
        self.diseno_edificio = PanelDisenoEdificio(self.sesion, lambda: self.edificio.piso)
        self.diseno_edificio.elemento_elegido.connect(lambda l, i: self.edificio.elegir(l, i))
        self.diseno_edificio.armado_pedido.connect(self.editar_armado_de)
        tabs.addTab(self.diseno_edificio, "Diseño del edificio")
        for senal in (
            self.sesion.diseno_cambiado,
            self.sesion.fisico_cambiado,
            self.sesion.resultados_cambiados,
        ):
            senal.connect(self._actualizar_dimensionamiento)
        self._actualizar_dimensionamiento()

        # La consola no es de ninguna etapa: es un panel propio, desde Ayuda.
        self.consola = Consola(self.sesion)
        return tabs

    def _barra_estado(self) -> None:
        barra = self.statusBar()
        barra.setSizeGripEnabled(False)
        # Recortables: el largo de los textos no fija el ancho mínimo de la ventana (E1).
        self.lbl_estado = EtiquetaRecortable()
        # El estado es lo primero que tiene que leerse: con poco lugar se recorta el resto.
        self.lbl_estado.setSizePolicy(QSizePolicy.Minimum, QSizePolicy.Preferred)
        self.punto_estado = PuntoEstado()
        self.b_unidades = BotonPie("Unidades del proyecto (abre su configuración)")
        self.b_unidades.clicked.connect(lambda: self.configurar_proyecto("Unidades"))
        self.b_propuestas = BotonPie("Propuestas pendientes (abre el asistente de IA)")
        self.b_propuestas.setProperty("icono", "ia")
        self.b_propuestas.setIconSize(QSize(12, 12))
        self.b_propuestas.clicked.connect(lambda: self.mostrar_asistente(True))
        self.b_propuestas.hide()
        self.b_normas = BotonPie("Normas de cargas y de hormigón (abre su configuración)")
        self.b_normas.setProperty("icono", "norma")
        self.b_normas.setIconSize(QSize(12, 12))
        self.b_normas.clicked.connect(lambda: self.configurar_proyecto("Normas"))
        self.sesion.diseno_cambiado.connect(self._actualizar_normas)
        self.lbl_tamano = EtiquetaRecortable()
        # Todo en un solo control: QStatusBar lo oculta entero mientras muestra un mensaje y
        # lo vuelve a mostrar, sin tocar lo que cada pieza tenga oculto por su cuenta.
        self.pie = QWidget()
        capa = QHBoxLayout(self.pie)
        capa.setContentsMargins(0, 0, 0, 0)
        capa.setSpacing(6)
        for w in (
            self.punto_estado,
            self.lbl_estado,
            self.b_unidades,
            self.b_normas,
            self.b_propuestas,
            self.lbl_tamano,
        ):
            capa.addWidget(w)
        barra.addWidget(self.pie)
        aviso = EtiquetaRecortable(AVISO_PRELIMINAR, objectName="etiqueta")
        aviso.setToolTip(
            "Análisis lineal elástico verificado contra soluciones analíticas. "
            "El diseño de vigas y columnas según ACI 318-19 es experimental y no fue revisado "
            "por un ingeniero estructural."
        )
        barra.addPermanentWidget(aviso)

    # --- Actualización de la vista ---------------------------------------------------
    def _actualizar_todo(self) -> None:
        self._actualizar_titulo()
        self._actualizar_explorador()
        self._actualizar_resultados()
        self._actualizar_propiedades()
        self._marcar_diagrama(self.vista.diagrama)

    def _actualizar_titulo(self) -> None:
        s = self.sesion
        self.lbl_titulo.setText(s.titulo)
        self._pintar_tipo()
        self.lbl_guardado.setText("Sin guardar" if s.modificado or s.ruta is None else "Guardado")
        self.setWindowTitle(f"{'• ' if s.modificado else ''}{s.titulo} — Nervi")

    def _actualizar_normas(self) -> None:
        """Normas activas de cargas y de hormigón en la barra de estado."""
        activas = normas.activas(self.sesion.diseno)
        self.b_normas.setText(f"{activas['cargas'].id} · {activas['hormigon'].id}")

    def _actualizar_etapas(self) -> None:
        self._actualizar_normas()
        if self.modo == "edificio":
            self._actualizar_etapas_edificio()
            return
        m = self.sesion.modelo
        listos = (
            bool(m["nudos"] and m["barras"] and m.get("apoyos")),
            bool(m["casos"]),
            self.sesion.al_dia,
            self.sesion.diseno_al_dia,
        )
        self._rotular_etapas(listos)
        u = m["unidades"]
        self.b_unidades.setText(f"Unidades: {u['longitud']} · {u['fuerza']} ▾")
        n, b = len(m["nudos"]), len(m["barras"])
        self.lbl_tamano.setText(f"{n} nudos · {b} barras · {3 * n} GDL")

    def _actualizar_etapas_edificio(self) -> None:
        """✓ en las etapas del edificio: Modelo con elementos, Cargas con losas
        cargadas y Cálculo con los resultados al día."""
        s = self.sesion
        mf = self.edificio.modelo()
        # Las losas siempre cargan su peso propio.
        cargas = bool(mf.lista("losas"))
        listos = (len(mf) > 0, cargas, s.edificio_al_dia, False)
        self._rotular_etapas(listos)

    def _rotular_etapas(self, listos: tuple[bool, ...] | None = None) -> None:
        """Cada etapa muestra su ícono; la activa suma su nombre y las que están al día,
        un ✓ (el nombre completo queda en la ayuda emergente)."""
        if listos is not None:
            self._etapas_listas = tuple(listos)
        activa = self.etapas.checkedId()
        for n, (b, nombre) in enumerate(zip(self.botones_etapa, ETAPAS, strict=True)):
            listo = n < len(self._etapas_listas) and self._etapas_listas[n]
            if n == activa and not self._etapas_compactas:
                b.setText(f"✓ {nombre}" if listo else nombre)
            else:
                b.setText("✓" if listo else "")
        for n, flecha in enumerate(self.flechas_etapa):
            flecha.marcar(n < activa)
        con_nombres = self._guiado and not self._etapas_compactas
        self.b_calcular.poner_compacto(not con_nombres)
        self.b_buscar.setText(" Buscar  Ctrl+K" if con_nombres else "")
        self.b_buscar.setFixedWidth(self.b_buscar.sizeHint().width() + 16 if con_nombres else 40)
        # Compacta, la fila también deja las flechas entre etapas y el «Sin guardar» y
        # junta un poco los controles.
        for w in (*self.flechas_etapa, self.lbl_guardado, self._rapidos, self.lbl_tipo):
            w.setVisible(not self._etapas_compactas)
        # En la barra de estado queda el estado y el tamaño; las unidades y las normas
        # siguen en Configuración del proyecto.
        for w in (getattr(self, "b_unidades", None), getattr(self, "b_normas", None)):
            if w is not None:
                w.setVisible(not self._etapas_compactas)
        if getattr(self, "_barra_titulo", None) is not None:
            self._barra_titulo.layout().setSpacing(4 if self._etapas_compactas else 10)
        # Los controles de Cálculo (diagrama, combinación, valores) y la norma de
        # Dimensionamiento bajan a otra fila, en el mismo orden.
        fila = self._fila_contexto_2 if self._etapas_compactas else self._fila_contexto
        otra = self._fila_contexto if fila is self._fila_contexto_2 else self._fila_contexto_2
        # Compacta, los desplegables de Cálculo se angostan y los controles se acercan
        # (error E1): así también entra el botón P-Δ.
        self.combo.setMinimumWidth(84 if self._etapas_compactas else 170)
        self.ctx_calculo.layout().setSpacing(4 if self._etapas_compactas else 10)
        self._espacio_combinacion.changeSize(
            0 if self._etapas_compactas else 8, 0, QSizePolicy.Fixed, QSizePolicy.Minimum
        )
        # Compacta, la ventana de deformada queda en el menú Calcular y el buscador (E1).
        self._ver_b_deformada()
        # Compacta, los diagramas quedan solo con su ícono.
        for clave, b in self.botones_diagrama.items():
            b.setText("" if self._etapas_compactas else LETRAS_DIAGRAMA[clave])
        for w in (self.ctx_predim, self.ctx_calculo, self.ctx_norma):
            if fila.indexOf(w) < 0:
                otra.removeWidget(w)
                fila.insertWidget(fila.count() - 1, w)
        self._ajustar_etapas()

    def _ajustar_etapas(self) -> None:
        """Si la fila superior no tiene lugar, la etapa activa pierde su nombre (queda en
        la ayuda emergente), se van las flechas entre etapas, el «Sin guardar» y los botones
        rápidos, y los controles de Cálculo y la norma de la barra contextual bajan a una
        segunda fila. Así el
        nombre no fija el ancho mínimo de la ventana: en Windows, una distribución de
        Snap más angosta que ese mínimo dejaba la ventana recortada, sin el botón de
        cerrar ni la parte de abajo (error E1)."""
        capa = self.layout()
        if getattr(self, "_barra_titulo", None) is None or capa is None:
            return
        if self.etapas.checkedId() < 0:
            return
        if not self._etapas_compactas:
            # Ancho mínimo de toda la ventana con el nombre a la vista.
            self._ancho_con_nombre = capa.totalMinimumSize().width()
        compactas = self.width() < self._ancho_con_nombre + HOLGURA_ETAPAS
        if compactas != self._etapas_compactas:
            self._etapas_compactas = compactas
            self._rotular_etapas()
            # El mínimo nuevo vale ya, sin esperar a que Qt lo propague de a una capa
            # por vuelta del bucle de eventos.
            barra = self._barra_titulo
            barra.layout().activate()
            barra.updateGeometry()
            if barra.parentWidget() is not None:
                barra.parentWidget().updateGeometry()
            capa.invalidate()
            capa.activate()

    def resizeEvent(self, evento) -> None:
        super().resizeEvent(evento)
        self._ajustar_etapas()
        self._ajustar_dibujo()

    def _actualizar_explorador(self) -> None:
        m = self.sesion.modelo
        try:
            elementos = proyecto.elementos(m, self.sesion.diseno)
        except (KeyError, ValueError, ZeroDivisionError):
            elementos = None  # sección sin A o I válidos: el árbol muestra solo los nudos
        filas = arbol_filas(m, elementos)
        etapa = max(self.etapas.checkedId(), MODELO)
        if etapa in et.SECCIONES_PORTICO:
            filas = et.filtrar_secciones(filas, et.SECCIONES_PORTICO[etapa])
        self.arbol.mostrar_filas(filas)
        self._marcar_arbol()
        self._actualizar_etapas()
        self._actualizar_revision()

    def _actualizar_revision(self) -> None:
        marcas = {"ok": "✓", "info": "ⓘ", "error": "✕"}
        colores = {"ok": estilo.OK, "info": estilo.ACENTO, "error": estilo.NEGATIVO}
        for lista in (self.revision, self.revision_edificio):
            lista.clear()
            for aviso in self.sesion.avisos:
                item = QListWidgetItem(f"{marcas[aviso.nivel]}   {aviso.texto}")
                item.setForeground(
                    QColor(colores[aviso.nivel] if aviso.nivel != "info" else estilo.TEXTO)
                )
                lista.addItem(item)

    def _actualizar_resultados(self) -> None:
        s = self.sesion
        self._llenar_combinaciones()
        self._seguir_combinacion()
        self.planta.update()
        if self.modo == "edificio":
            al_dia, hay = s.edificio_al_dia, s.resultados_edificio is not None
            vacio = not s.es_edificio or len(self.edificio.modelo()) == 0
        else:
            al_dia, hay = s.al_dia, s.resultados is not None
            vacio = not s.modelo["barras"]
        if vacio:
            estado = EstadoCalculo.VACIO
        elif al_dia:
            estado = EstadoCalculo.AL_DIA
        elif hay:
            estado = EstadoCalculo.DESACTUALIZADO
        else:
            estado = EstadoCalculo.SIN_CALCULAR
        self.lbl_estado.setText(TEXTOS_ESTADO[estado])
        self.punto_estado.poner(estado)
        self.b_calcular.poner_estado(estado)
        color = estilo.OK if estado is EstadoCalculo.AL_DIA else estilo.TEXTO_2
        self.lbl_estado.setStyleSheet(f"color: {color};")
        self._actualizar_etapas()
        self._actualizar_revision()
        self._actualizar_propiedades()
        if hasattr(self, "botones_vista") and self.modo == "edificio" and s.es_edificio:
            # Cálculo: el árbol marca la combinación y Propiedades muestra sus esfuerzos.
            self._actualizar_edificio()
            if self.prop_edificio.etapa == "lectura":
                self.prop_edificio.actualizar()

    def _actualizar_diseno(self) -> None:
        s = self.sesion
        norma = proyecto.norma_hormigon(s.diseno).id
        self.combo_norma.setCurrentIndex(max(self.combo_norma.findData(norma), 0))
        en_diseno = self.etapas.checkedId() == DIMENSIONAMIENTO
        self.vista.colores_barra = (
            {r.elemento.barra: color_estado(r.estado) for r in s.resultados_diseno or []}
            if en_diseno and s.diseno_al_dia
            else {}
        )
        self.vista.update()
        self._actualizar_etapas()
        self._actualizar_propiedades()

    def _propiedades_diseno(self, barra: int) -> None:
        r = self.sesion.resultado_diseno(barra)
        if r is None:
            return
        norma = proyecto.norma_hormigon(self.sesion.diseno).id
        self.lbl_dis.setText(f"DISEÑO · {norma} (experimental)")
        self.lbl_dis.setVisible(True)
        el = r.elemento
        self.form_dis.addRow("Elemento", _valor(f"{el.tipo.capitalize()} {el.b:g} × {el.h:g} mm"))
        for nombre, texto in r.armadura.items():
            self.form_dis.addRow(nombre, _valor(texto))
        rel = r.relacion
        if rel is not None:
            color = estilo.OK if r.estado == "cumple" else estilo.NEGATIVO
            lbl = _valor(f"{rel:.2f} · {r.estado}")
            lbl.setStyleSheet(f"color: {color};")
            self.form_dis.addRow("Relación máx.", lbl)
        for m in r.mensajes:
            self.form_dis.addRow(_tenue(m))

    def _actualizar_propiedades(self) -> None:
        for form in (self.form, self.form_res, self.form_dis):
            while form.rowCount():
                form.removeRow(0)
        sel = self.sesion.seleccion
        m = self.sesion.modelo
        u = m["unidades"]
        f, l = u["fuerza"], u["longitud"]
        # Modelo: la geometría; Cargas: sus cargas; Cálculo: los resultados;
        # Dimensionamiento: el diseño.
        etapa = max(self.etapas.checkedId(), MODELO)
        self.lbl_res.setVisible(False)
        self.lbl_dis.setVisible(False)
        if sel is None:
            self.lbl_tipo_sel.setText("PROPIEDADES")
            self.lbl_sel.setText("Nada seleccionado")
            self.form.addRow(_tenue("Hacé clic en una barra o un nudo de la vista."))
            return
        if sel.tipo == "nudo":
            nudo = next((n for n in m["nudos"] if n["id"] == sel.id), None)
            if nudo is None:
                return
            self.lbl_tipo_sel.setText("NUDO")
            self.lbl_sel.setText(f"N{nudo['id']}")
            self.form.addRow("x", _valor(f"{nudo['x']:.3f} {l}"))
            self.form.addRow("y", _valor(f"{nudo['y']:.3f} {l}"))
            apoyo = next((a for a in m.get("apoyos", []) if a["nudo"] == sel.id), None)
            if apoyo:
                gdl = [g for g in ("ux", "uy", "rz") if apoyo.get(g)]
                self.form.addRow("Apoyo", _valor(", ".join(gdl) or "libre"))
            res = self.sesion.resultado() if etapa == CALCULO else None
            if res is not None and self.sesion.indices is not None:
                k = self.sesion.indices.nudos[sel.id]
                self.lbl_res.setVisible(True)
                ux, uy, rz = res.desplazamientos[k]
                self.form_res.addRow("ux", _valor(_num(ux, ".4g") + f" {l}"))
                self.form_res.addRow("uy", _valor(_num(uy, ".4g") + f" {l}"))
                self.form_res.addRow("rz", _valor(_num(rz, ".4g") + " rad"))
                if apoyo:
                    rx, ry, mz = res.reacciones[k]
                    self.form_res.addRow("Rx", _valor(_num(rx) + f" {f}"))
                    self.form_res.addRow("Ry", _valor(_num(ry) + f" {f}"))
                    self.form_res.addRow("Mz", _valor(_num(mz) + f" {f}·{l}"))
            return
        barra = next((b for b in m["barras"] if b["id"] == sel.id), None)
        if barra is None:
            return
        nudos = {n["id"]: n for n in m["nudos"]}
        ni, nj = nudos.get(barra["i"]), nudos.get(barra["j"])
        self.lbl_tipo_sel.setText("BARRA")
        self.lbl_sel.setText(f"B{barra['id']}")
        self.form.addRow("Nudos", _valor(f"N{barra['i']} → N{barra['j']}"))
        if ni and nj:
            largo = ((nj["x"] - ni["x"]) ** 2 + (nj["y"] - ni["y"]) ** 2) ** 0.5
            self.form.addRow("Longitud", _valor(f"{largo:.3f} {l}"))
        self.form.addRow("E", _valor(f"{barra['E']:.4g}"))
        self.form.addRow("A", _valor(f"{barra['A']:.4g}"))
        self.form.addRow("I", _valor(f"{barra['I']:.4g}"))
        lib = barra.get("liberaciones") or [False] * 6
        extremos = [e for e, libre in (("i", lib[2]), ("j", lib[5])) if libre]
        self.form.addRow("Articulada", _valor(" y ".join(extremos) or "no"))
        casos = {c["id"]: c["nombre"] for c in m["casos"]}
        for c in m.get("cargas_barra", []) if etapa == CARGAS else []:
            if c["barra"] == barra["id"]:
                if c["tipo"] == "uniforme":
                    texto = f"q = {_num(c.get('qy', 0.0))} {f}/{l} ({c['ejes']})"
                elif c["tipo"] == "trapezoidal":
                    fin = f"{c['b']:g}" if "b" in c else "L"
                    texto = (
                        f"q = {_num(c.get('qy1', 0.0))} → {_num(c.get('qy2', 0.0))} {f}/{l} "
                        f"en [{c.get('a', 0.0):g}, {fin}] ({c['ejes']})"
                    )
                elif c["tipo"] == "momento":
                    texto = f"M = {_num(c.get('mz', 0.0))} {f}·{l} en a = {c['a']:g}"
                elif c["tipo"] == "termica":
                    texto = (
                        f"ΔT = {_num(c.get('dt', 0.0))}, ΔTg = {_num(c.get('gradiente', 0.0))} "
                        f"(α = {c['alfa']:g})"
                    )
                else:
                    texto = f"P = {_num(c.get('py', 0.0))} {f} en a = {c['a']:g} ({c['ejes']})"
                self.form.addRow(casos.get(c["caso"], "?"), _valor(texto))
        res = self.sesion.resultado() if etapa in (CALCULO, DIMENSIONAMIENTO) else None
        if res is not None and self.sesion.indices is not None:
            d = res.diagrama(self.sesion.indices.barras[sel.id])
            self.lbl_res.setVisible(True)
            self.lbl_res.setText(f"RESULTADOS · {res.nombre}")
            self.form_res.addRow("M máx +", _valor(_num(max(d["M"].max(), 0.0)) + f" {f}·{l}"))
            self.form_res.addRow("M máx −", _valor(_num(min(d["M"].min(), 0.0)) + f" {f}·{l}"))
            self.form_res.addRow("|V| máx", _valor(_num(abs(d["V"]).max()) + f" {f}"))
            self.form_res.addRow("N", _valor(_num(d["N"][0]) + f" {f}"))
            self.form_res.addRow("|v| máx", _valor(_num(abs(d["v"]).max(), ".4g") + f" {l}"))
        if etapa == DIMENSIONAMIENTO:
            self._propiedades_diseno(barra["id"])

    def _marcar_diagrama(self, clave: str) -> None:
        self.botones_diagrama[clave].setChecked(True)

    def _segundo_orden(self, activo: bool) -> None:
        """Prende o apaga P-Δ (un Ctrl+Z) y, si ya había resultados, calcula de nuevo
        para que lo que se ve corresponda al botón."""
        s = self.sesion
        if not s.es_edificio or activo == s.segundo_orden:
            return
        habia = s.resultados_edificio is not None
        s.poner_segundo_orden(activo)
        if habia:
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                self.calcular()
            finally:
                QApplication.restoreOverrideCursor()

    def _sincronizar_segundo_orden(self) -> None:
        """El botón P-Δ sigue al proyecto (abrir, deshacer, rehacer)."""
        activo = self.sesion.es_edificio and self.sesion.segundo_orden
        if self.b_pdelta.isChecked() != activo:
            self.b_pdelta.blockSignals(True)
            self.b_pdelta.setChecked(activo)
            self.b_pdelta.blockSignals(False)

    def _valores(self, activo: bool) -> None:
        self.vista.mostrar_valores = self.planta.mostrar_valores = activo
        self.vista.update()
        self.planta.update()
        if isinstance(self.vista3d, Vista3D):
            self.vista3d.mostrar_valores = activo
            self.vista3d.actualizar()

    def elegir_diagrama(self, clave: str) -> None:
        """Mismo diagrama en la planta, en la vista de frente y en la 3D."""
        self.vista.elegir_diagrama(clave)
        self.planta.update()
        if isinstance(self.vista3d, Vista3D):
            self.vista3d.elegir_diagrama(clave)

    def elegir_plano(self, plano: str) -> None:
        """Plano local de los diagramas del edificio (U6), en la planta y en 3D."""
        self.botones_plano[plano].setChecked(True)
        self.planta.update()
        if isinstance(self.vista3d, Vista3D):
            self.vista3d.elegir_plano(plano)

    def elegir_portico(self, eje: str) -> None:
        """Mira de frente el pórtico del eje ``eje`` del edificio en la vista 3D (U6), con
        los diagramas en su plano. Con ``""`` vuelve a todo el edificio en la vista que
        se tiene."""
        i = self.combo_portico.findData(eje)
        self.combo_portico.setCurrentIndex(max(i, 0))
        self.grupo_plano.setEnabled(not eje)
        if eje and self.vista_visible() != "3d":
            self.mostrar_vista("3d")
        if isinstance(self.vista3d, Vista3D):
            self.vista3d.elegir_eje(eje)

    def _icono_portico(self, clave: str):
        return iconos.qicon(clave, estilo.actual, 16, self.devicePixelRatioF())

    def _porticos(self, mf) -> None:
        """Los ejes del edificio en el desplegable *Pórtico*."""
        ejes = list(escena3d.ejes_portico(mf))
        actuales = [self.combo_portico.itemData(i) for i in range(1, self.combo_portico.count())]
        if actuales == ejes:
            return
        eje = self.combo_portico.currentData() or ""
        self.combo_portico.clear()
        self.combo_portico.addItem(self._icono_portico("vista_3d"), TODO_EL_EDIFICIO, "")
        icono = self._icono_portico("vista_alzado")
        for nombre in ejes:
            self.combo_portico.addItem(icono, f"Pórtico {nombre}", nombre)
        if eje not in ejes:
            eje = ""
            self.grupo_plano.setEnabled(True)
            if isinstance(self.vista3d, Vista3D):
                self.vista3d.eje = ""
        self.combo_portico.setCurrentIndex(max(self.combo_portico.findData(eje), 0))

    def _vista3d(self) -> QWidget:
        """El visor 3D, creado la primera vez (VTK tarda en arrancar)."""
        if self.vista3d is None:
            self.vista3d = vista3d.crear(self.sesion)
            if isinstance(self.vista3d, Vista3D):
                self.vista3d.mostrar_valores = self.vista.mostrar_valores
                self.vista3d.plano = next(c for c, b in self.botones_plano.items() if b.isChecked())
                self.vista3d.eje = self.combo_portico.currentData() or ""
                self.vista3d.ver_resultados = self.vista.ver_resultados
                self.vista3d.elegir_diagrama(self.vista.diagrama)
                self.vista3d.perspectiva = self.botones_proyeccion["perspectiva"].isChecked()
                self._conectar_brujula(self.vista3d.brujula)
                self.vista3d.barra_pulsada.connect(self._barra_del_edificio)
                self.vista3d.solida = ajustes.leer("interfaz/alambrica") != "si"
                self.vista3d.b_alambrica.setChecked(not self.vista3d.solida)
                self.vista3d.b_alambrica.toggled.connect(self.mostrar_alambrica)
                self.vista3d.botones_navegacion.actualizar_iconos()
                self.vista3d.mostrar_edificio(self.modo == "edificio")
                self._resaltar_en_3d()
            self.vistas.addWidget(self.vista3d)
        return self.vista3d

    def _camara_de_frente(self):
        """La cámara 3D que muestra exactamente lo que muestra la vista de frente."""
        v = self.vista.vista_actual()
        if v is None:
            return None
        return camara3d.Camara3D.de_frente(v.escala, v.cx, v.cy)

    def vista_visible(self) -> str:
        """``"planta"``, ``"frente"`` o ``"3d"``: la vista que se ve."""
        for nombre in ("3d", "planta"):
            if self.botones_vista[nombre].isChecked():
                return nombre
        return "frente"

    def mostrar_vista(self, nombre: str, animar: bool = True) -> None:
        """Muestra la vista ``"planta"`` (edificio), ``"frente"`` (pórtico plano) o
        ``"3d"`` en el centro de la ventana.

        Es un solo visor: en el pórtico, al pasar de frente a 3D y volver, la cámara se
        mueve con una transición corta desde donde se lo miraba de frente."""
        if self._etapa == MEMORIA:
            # La etapa Memoria muestra sus páginas, no un visor.
            return
        nombre = ALIAS_VISTAS.get(nombre, nombre)
        edificio = self.modo == "edificio"
        # Un edificio se mira en planta o en 3D; un pórtico plano, de frente o en 3D.
        if nombre in ("planta", "frente"):
            nombre = "planta" if edificio else "frente"
        actual = self.vistas.currentWidget()
        # El diagrama y la combinación son de los resultados: solo en Cálculo.
        en_calculo = self.etapas.checkedId() == CALCULO
        self.ctx_calculo.setVisible(en_calculo)
        if nombre == "planta" and self.combo_portico.currentData():
            self.elegir_portico("")  # la planta es de todo el edificio
        en_cargas = self.etapas.checkedId() == CARGAS and nombre == "planta"
        self.combo_caso.setVisible(en_cargas)
        self._actualizar_calco(nombre)
        controles = et.CONTROLES_BARRA.get(self.etapas.checkedId(), ())
        self.b_combinaciones.setVisible(edificio and "combinaciones" in controles)
        predim = edificio and "predimensionado" in controles and nombre == "planta"
        self.ctx_predim.setVisible(predim)
        self.b_aplicar_predim.setVisible(predim and self.b_predim.isChecked())
        if self.edificio.ver_predim != (predim and self.b_predim.isChecked()):
            # Fuera de Modelo la capa se apaga (vuelve al volver).
            self.edificio.mostrar_predim(predim and self.b_predim.isChecked())
        self.ctx_norma.setVisible("norma" in controles)
        # En el pórtico se diseña con el botón del panel Diseño.
        self.b_dimensionar.setVisible(edificio)
        self.b_editar_armado.setVisible(edificio)
        self._actualizar_dimensionamiento()
        if nombre == "planta":
            self.vistas.setCurrentWidget(self.planta)
        elif edificio:
            if self.planta.dibujo.activo:
                self.planta.dibujo.elegir("seleccionar")
            w = self._vista3d()
            self.vistas.setCurrentWidget(w)
        elif nombre == "3d":
            # Se dibuja en la vista de frente: al pasar a 3D se vuelve a Seleccionar.
            if self.vista.dibujo.activo:
                self.vista.dibujo.elegir("seleccionar")
            w = self._vista3d()
            if isinstance(w, Vista3D) and actual is not w:
                frente = self._camara_de_frente()
                if frente is not None:
                    w.poner(replace(frente, perspectiva=w.perspectiva))
                self.vistas.setCurrentWidget(w)
                if animar and w.escena is not None and w.escena.barras:
                    w.ir_a("isometrica")
            else:
                self.vistas.setCurrentWidget(w)
        else:
            w = self.vista3d
            frente = self._camara_de_frente()
            if isinstance(w, Vista3D) and actual is w and animar and frente is not None:
                w.animar_a(
                    replace(frente, perspectiva=False),
                    lambda: self.vistas.setCurrentWidget(self.vista),
                )
            else:
                self.vistas.setCurrentWidget(self.vista)
        self.botones_vista[nombre].setChecked(True)
        self.grupo_proyeccion.setVisible(nombre == "3d")
        self._ajustar_dibujo()
        if nombre == "3d" and isinstance(self.vista3d, Vista3D) and actual is not self.vista3d:
            # Cómo se maneja el visor, en la barra de estado: sobre el dibujo no flota
            # nada más que los superpuestos de las cuatro esquinas (Idea 9).
            self.statusBar().showMessage(Vista3D.AYUDA, 8000)
        if self.etapas.checkedId() >= 0:
            self._vista_etapa[self.etapas.checkedId()] = nombre

    def elegir_proyeccion(self, clave: str) -> None:
        """``"paralela"`` o ``"perspectiva"`` en la vista 3D."""
        self.botones_proyeccion[clave].setChecked(True)
        if isinstance(self.vista3d, Vista3D):
            self.vista3d.elegir_perspectiva(clave == "perspectiva")

    def _barra_del_edificio(self, barra) -> None:
        """Clic en una barra del edificio en 3D: elige el elemento del que sale."""
        if barra is None or not self.sesion.es_edificio:
            self.edificio.elegir(None)
            return
        o = self.sesion.modelo_calculo().origenes[barra]
        self.edificio.elegir(o.lista, o.id)

    def _resaltar_en_3d(self) -> None:
        """Resalta en 3D las barras del elemento elegido del edificio."""
        if not isinstance(self.vista3d, Vista3D):
            return
        barras: list[int] = []
        eleccion = self.edificio.eleccion
        if eleccion is not None and eleccion[0] in ("columnas", "vigas", "muros"):
            try:
                barras = self.sesion.modelo_calculo().barras_de(*eleccion)
            except (ValueError, KeyError):
                barras = []
        pieza = None
        if eleccion is not None and eleccion[0] in ("columnas", "vigas", "muros", "losas"):
            pieza = (str(eleccion[0]), int(eleccion[1]))
        self.vista3d.resaltar(barras, pieza)

    def _conectar_brujula(self, b) -> None:
        """Pedidos del cubo de vistas (Idea 8), en la vista de frente y en la 3D."""
        b.orientacion_pedida.connect(lambda a, e: self._vista_desde_brujula((a, e)))
        b.giro_pedido.connect(self._girar_desde_brujula)
        b.proyeccion_pedida.connect(
            lambda p: self.elegir_proyeccion("perspectiva" if p else "paralela")
        )

    def _vista_desde_brujula(self, vista) -> None:
        """Clic en la brújula: ``(acimut, elevación)`` o un extremo de eje (``"-Y"``…).
        De frente es la vista plana del pórtico; las demás, y todas en un edificio, la 3D."""
        if isinstance(vista, str):
            vista = camara3d.EXTREMOS[vista]
        acimut, elevacion = vista
        frente = abs(camara3d._normalizar(acimut)) < 1e-6 and abs(elevacion) < 1e-6
        if frente and self.modo != "edificio":
            self.mostrar_vista("frente")
            return
        self.mostrar_vista("3d", animar=False)
        if isinstance(self.vista3d, Vista3D):
            self.vista3d.ir_a((acimut, elevacion))

    def _girar_desde_brujula(self, acimut: float, elevacion: float) -> None:
        """Órbita arrastrando el cubo o el anillo: gira sin cambiar el encuadre."""
        if self.vista_visible() != "3d":
            self.mostrar_vista("3d", animar=False)
        if isinstance(self.vista3d, Vista3D):
            self.vista3d.orientar(acimut, elevacion)

    def _girar_desde_frente(self, pos: QPointF, x: float, y: float) -> None:
        """Arrastre con el botón derecho en la vista de frente: pasa a 3D sin saltos y
        gira alrededor del punto donde empezó el arrastre."""
        self.mostrar_vista("3d", animar=False)
        if isinstance(self.vista3d, Vista3D):
            self.vista3d.empezar_giro(pos, (x, 0.0, y))

    def _seguir_giro(self, dx: float, dy: float) -> None:
        if isinstance(self.vista3d, Vista3D):
            self.vista3d.girar(dx, dy)

    def _terminar_giro(self) -> None:
        if isinstance(self.vista3d, Vista3D):
            self.vista3d.terminar_arrastre()

    def _item_explorador(self, tipo: str, valor) -> None:
        if tipo == "edificio":
            self.edificio.elegir(*valor)
        elif tipo == "tabla_edificio":
            self.mostrar_tabla_edificio(valor)
        elif tipo in ("barra", "nudo"):
            self.sesion.seleccionar(Seleccion(tipo, valor))
        elif tipo == "tabla":
            self.mostrar_tabla(valor)
        elif tipo == "resultado":
            # En Cargas los casos y combinaciones se leen; en Cálculo eligen el diagrama.
            if self.modo == "edificio" and self.etapas.checkedId() == CARGAS:
                return
            self.combo.setCurrentText(valor)

    def _marcar_arbol(self) -> None:
        """Resalta en el árbol la barra o el nudo elegido y el caso o la combinación que se ve."""
        sel = self.sesion.seleccion
        if sel is not None and sel.tipo in ("barra", "nudo"):
            clave = "barras" if sel.tipo == "barra" else "nudos"
            self.arbol.marcar(clave, f"{sel.tipo[0].upper()}{sel.id}")
        else:
            self.arbol.marcar(None, None)
        nombre = self.sesion.combinacion
        casos = {c["nombre"] for c in self.sesion.modelo["casos"]}
        self.arbol.marcar_activo("cargas" if nombre in casos else "combinaciones", nombre)

    def mostrar_tabla(self, lista: str) -> None:
        """Tabla ``lista`` de la estructura de barras, en la etapa que le toca (Modelo o
        Cargas). En un edificio no hace nada: su modelo de cálculo no se edita."""
        if self.sesion.es_edificio:
            return
        self.ir_a_etapa(CARGAS if lista in LISTAS_CARGAS else MODELO)
        self.tabs_modelo.setCurrentIndex(list(LISTAS).index(lista))

    # --- Modelo físico del edificio (#73) ------------------------------------------
    def _modo_del_proyecto(self) -> None:
        """Pone la ventana para el tipo del proyecto (Idea 10): *Edificio* o *Estructura
        de barras*. No hay selector: el tipo se elige al crear el proyecto. En un
        edificio el modelo de cálculo se genera solo (#74) y no se edita, así que no
        están las tablas de nudos y barras, e Importar DXF deja las capas de calco en
        vez de armar barras; en una estructura de barras no hay plantas."""
        edificio = self.sesion.es_edificio
        for a in self._solo_edificio:
            a.setVisible(edificio)
        # El análisis modal de la ventana es del pórtico plano; el del edificio, U6.
        self.a_dinamica.setVisible(not edificio)
        for a in getattr(self, "_acciones_tablas", ()):
            a.setVisible(not edificio)
        self.elegir_modo("edificio" if edificio else "calculo")
        self._pintar_tipo()

    def _seguir_tipo(self) -> None:
        if self.sesion.es_edificio != (self.modo == "edificio"):
            self._modo_del_proyecto()

    def elegir_modo(self, modo: str) -> None:
        """Pone la ventana para un edificio (``"edificio"``) o para un pórtico plano
        armado a mano (``"calculo"``). Lo decide el proyecto
        (:meth:`_modo_del_proyecto`), no un control de la ventana."""
        if modo != self.modo:
            self._vista_etapa.clear()
        self.modo = modo
        edificio = modo == "edificio"
        self.ctx_edificio.setVisible(edificio)
        self.botones_vista["planta"].setVisible(edificio)
        self.botones_vista["frente"].setVisible(not edificio)
        self.a_planta.setVisible(edificio)
        self.a_vista2d.setVisible(not edificio)
        self._accion_dibujo["edificio"].setVisible(edificio)
        self._accion_dibujo["calculo"].setVisible(not edificio)
        # QToolBar muestra el widget de una acción recién visible al rehacer su
        # distribución; se rehace ya para que la barra del modo se vea en seguida.
        self.barra_dibujo.layout().activate()
        if self._etapa != MEMORIA:
            self.pila_arbol.setCurrentWidget(self.arbol_edificio if edificio else self.arbol)
        self._actualizar_dibujo()
        if isinstance(self.vista3d, Vista3D):
            self.vista3d.mostrar_edificio(edificio)
        if self.vista_visible() == "3d":
            self.mostrar_vista("3d", animar=False)
        else:
            self.mostrar_vista("planta" if edificio else "frente", animar=False)
        # Re Pág y Av Pág cambian de planta solo en un edificio; en un pórtico son de
        # las tablas.
        self.a_subir.setEnabled(edificio)
        self.a_bajar.setEnabled(edificio)
        self._actualizar_edificio()
        self._actualizar_resultados()
        self._aplicar_etapa(max(self.etapas.checkedId(), MODELO))

    def subir_planta(self, pasos: int) -> None:
        """▲ (``pasos`` = 1) o ▼ (``pasos`` = -1): la planta de arriba o la de abajo."""
        if self.modo == "edificio":
            self.edificio.subir(pasos)

    def gestionar_plantas(self) -> GestorPlantas:
        """Abre el gestor de plantas (no modal: lo aplica *Aceptar*)."""
        if not self.sesion.es_edificio:
            return None
        if self.modo != "edificio":
            self.elegir_modo("edificio")
        dialogo = GestorPlantas(self.edificio, self)
        dialogo.setAttribute(Qt.WA_DeleteOnClose)
        dialogo.show()
        self._gestor_plantas = dialogo
        return dialogo

    def mostrar_tabla_edificio(self, lista: str) -> None:
        """Tabla ``lista`` del edificio: en Cargas si es una de las suyas (Pisos y Losas);
        si no, en Modelo."""
        cargas = self.etapas.checkedId() == CARGAS and lista in et.TABLAS_EDIFICIO[CARGAS]
        if not cargas and self.etapas.checkedId() != MODELO:
            self.ir_a_etapa(MODELO)
        self.tablas_edificio.mostrar(lista)

    def mostrar_predimensionado(self, visible: bool) -> None:
        """Prende o apaga la capa de predimensionado (C8, U11) y abre su pestaña."""
        self.edificio.mostrar_predim(visible)
        self.b_aplicar_predim.setVisible(visible and self.ctx_predim.isVisible())
        self.tablas_edificio.ver_pestanas()
        if visible:
            self.tablas_edificio.predim.actualizar()
            self.tablas_edificio.mostrar("predimensionado")
        self.planta.update()

    def _contar_propuestas(self, n: int) -> None:
        self.b_aplicar_predim.setText(f"Aplicar propuestas ({n})")
        self.b_aplicar_predim.setEnabled(n > 0)

    def ver_en_planta(self, x: float, y: float) -> None:
        """Muestra la planta del edificio centrada y acercada en ``(x, y)`` (Ver de la
        revisión de geometría)."""
        if self.vistas.currentWidget() is not self.planta:
            self.mostrar_vista("planta", animar=False)
        self.planta.centrar(x, y)

    def _actualizar_calco(self, vista: str | None = None) -> None:
        """La lista *Calco* de la barra: se ve en Modelo, en la planta, si la planta tiene
        algún calco. Una opción por capa (se muestra u oculta) y una para quitar cada
        calco (un paso de Ctrl+Z)."""
        est = self.edificio
        en_planta = (
            vista == "planta" if vista is not None else self.vistas.currentWidget() is self.planta
        )
        calcos = est.calcos_del_piso() if self.modo == "edificio" else []
        self.b_calco.setVisible(bool(calcos) and en_planta and self.planta.ver_calco)
        menu = self.b_calco.menu()
        clave = [(c["id"], c["nombre"], tuple(k["nombre"] for k in c["capas"])) for c in calcos]
        total = sum(len(c["capas"]) for c in calcos)
        visibles = sum(
            (c["id"], k["nombre"]) not in est.calco_oculto for c in calcos for k in c["capas"]
        )
        self.b_calco.setToolTip(f"Calco: {visibles} de {total} capas a la vista")
        if clave == getattr(self, "_clave_calco", None):
            # Mismas capas: solo cambian las tildes. No se rehace la lista, que puede
            # estar abierta (la opción tocada es la que avisó el cambio).
            for a in menu.actions():
                capa = a.property("capa_calco")
                if capa is not None:
                    a.blockSignals(True)
                    a.setChecked(tuple(capa) not in est.calco_oculto)
                    a.blockSignals(False)
            return
        self._clave_calco = clave
        menu.clear()
        if not calcos:
            return
        tema = estilo.actual
        for calco in calcos:
            menu.addAction(TituloMenu(calco["nombre"], menu))
            for capa in calco["capas"]:
                a = menu.addAction(capa["nombre"])
                a.setCheckable(True)
                a.setProperty("icono", "capas")
                a.setIcon(iconos.qicon("capas", tema, 18, self.devicePixelRatioF()))
                a.setProperty("capa_calco", [calco["id"], capa["nombre"]])
                a.setChecked((calco["id"], capa["nombre"]) not in est.calco_oculto)
                a.toggled.connect(
                    lambda v, c=calco["id"], n=capa["nombre"]: est.mostrar_capa_calco(c, n, v)
                )
            quitar = menu.addAction(f"Quitar el calco {calco['nombre']}")
            quitar.setProperty("icono", "borrar")
            quitar.setIcon(iconos.qicon("borrar", tema, 18, self.devicePixelRatioF()))
            quitar.triggered.connect(
                lambda _=False, c=calco["id"]: QTimer.singleShot(0, lambda: est.quitar_calco(c))
            )

    def _actualizar_edificio(self) -> None:
        """Árbol, selector de planta, ▲▼ y barra de estado del modo Edificio."""
        est = self.edificio
        self._actualizar_calco()
        mf = est.modelo()
        if est.piso is not None and est.piso not in {p["id"] for p in mf.lista("pisos")}:
            return  # otro proyecto: el estado se revisa y avisa de nuevo
        if est.eleccion is not None:
            # La sección del elemento elegido se abre para que se vea marcado.
            lista = est.eleccion[0]
            self.arbol_edificio.abiertas.add(lista if lista != "secciones" else "materiales")
        etapa = max(self.etapas.checkedId(), MODELO)
        if etapa == CARGAS:
            self._casos_planta(mf)
            # Panel Cargas: casos, cargas por piso, losas, combinaciones y variables.
            self.arbol_edificio.mostrar_filas(
                et.filas_cargas(
                    mf,
                    est.piso,
                    self.sesion.combinaciones_edificio(),
                    normas.activas(self.sesion.diseno)["cargas"].id,
                    propias=self.sesion.edificio.get("combinaciones"),
                )
            )
            if est.eleccion is not None and est.eleccion[0] == "losas":
                losa = mf.elemento("losas", est.eleccion[1])
                self.arbol_edificio.marcar("losas", nombre_elemento("losas", losa))
            elif est.eleccion is not None and est.eleccion[0] == "cargas":
                carga = mf.elemento("cargas", est.eleccion[1])
                self.arbol_edificio.marcar("cargas_planta", et.nombre_carga(carga))
            elif est.piso is not None:
                self.arbol_edificio.marcar("pisos", mf.elemento("pisos", est.piso)["nombre"])
            else:
                self.arbol_edificio.marcar(None, None)
        elif etapa == CALCULO:
            self._porticos(mf)
            # Panel Cálculo: estado, combinaciones (eligen el diagrama), casos y modelo.
            self.arbol_edificio.mostrar_filas(et.filas_calculo(self.sesion))
            self.arbol_edificio.marcar(None, None)
            nombre = self.sesion.combinacion
            clave = "cargas" if nombre in CASOS_EDIFICIO else "combinaciones"
            self.arbol_edificio.marcar_activo(clave, nombre)
        elif etapa == DIMENSIONAMIENTO:
            self._arbol_dimensionamiento(mf)
        else:
            self.arbol_edificio.mostrar_filas(filas_arbol(mf, est.piso))
        if etapa not in (CARGAS, CALCULO):
            self._marcar_arbol_edificio(mf)
        self.combo_planta.blockSignals(True)
        self.combo_planta.clear()
        for p in reversed(mf.pisos_ordenados()):
            self.combo_planta.agregar(
                p["nombre"], p["id"], dato=f"{rotulos.nivel(p['nivel'])} {mf.longitud}"
            )
        self.combo_planta.separar()
        self.combo_planta.accion("Gestor de plantas", self.gestionar_plantas)
        if est.piso is not None:
            self.combo_planta.setCurrentIndex(self.combo_planta.findData(est.piso))
        self.combo_planta.blockSignals(False)
        self.b_subir.setEnabled(est.puede(1))
        self.b_bajar.setEnabled(est.puede(-1))
        if self.modo == "edificio":
            n = {k: len(mf.lista(k)) for k in ("pisos", "columnas", "vigas", "losas", "muros")}
            self.b_unidades.setText(f"Unidades: {mf.longitud} · kN · MPa ▾")
            texto = (
                f"{n['pisos']} pisos · {n['columnas']} columnas · {n['vigas']} vigas · "
                f"{n['losas']} losas · {n['muros']} muros"
            )
            if self.sesion.es_edificio and len(mf):
                try:
                    mc = self.sesion.modelo_calculo()
                    texto += f"  →  {len(mc.nudos)} nudos · {mc.n_barras} barras"
                except (ValueError, KeyError):
                    pass
            self.lbl_tamano.setText(texto)

    def _ir_a_piso_con_vigas(self) -> None:
        """Cálculo muestra los diagramas de las vigas: si la planta que se ve no tiene (la
        base), pasa a la más baja que tenga."""
        datos = self.sesion.fisico or {}
        con_vigas = {v["piso"] for v in datos.get("vigas", ())}
        pisos = [p for p in datos.get("pisos", ()) if p["id"] in con_vigas]
        if pisos and self.edificio.piso not in con_vigas:
            self.edificio.ir_a_piso(min(pisos, key=lambda p: p["nivel"])["id"])

    def _diagrama_planta(self, piso: int) -> tuple[DiagramaPlanta | None, str]:
        """El diagrama elegido en la planta ``piso`` y su rótulo. Se guarda el último: la
        planta se vuelve a pintar con cada movimiento."""
        s = self.sesion
        res = s.envolvente_edificio() or s.resultado_edificio()
        if res is None or s.resultados_edificio is None:
            return None, "sin resultados: calculá con F5"
        clave = self.vista.diagrama
        plano = next(c for c, b in self.botones_plano.items() if b.isChecked())
        datos = (res, piso, clave, plano)
        if self._diagrama_guardado is None or self._diagrama_guardado[0] != datos:
            mc, mf = s.modelo_calculo(), self.edificio.modelo()
            d = diagramas_planta.armar(mc, mf, piso, res, s.resultados_edificio.ejes, clave, plano)
            self._diagrama_guardado = (datos, d)
        nombre = "δ" if clave == "D" else escena3d.ESFUERZO_PLANO[plano][clave]
        unidad = {"M": "kN·m", "D": "mm"}.get(clave, "kN")
        return self._diagrama_guardado[1], f"{nombre} · {s.rotulo_resultado()} · {unidad}"

    def _seguir_combinacion(self) -> None:
        """Una envolvente no tiene deformada (cada combinación tiene la suya): su botón se
        apaga y, si estaba elegida, se pasa al momento."""
        envolvente = self.modo == "edificio" and (
            self.sesion.combinacion in self.sesion.envolventes_edificio()
        )
        b = self.botones_diagrama["D"]
        b.setEnabled(not envolvente)
        b.setToolTip(
            "Deformada: elegí una combinación, una envolvente no tiene"
            if envolvente
            else f"{DIAGRAMAS['D']} (δ)"
        )
        if envolvente and self.vista.diagrama == "D":
            self.elegir_diagrama("M")

    def _esfuerzos_edificio(self, lista: str, id: int) -> list[tuple[str, list]]:
        """Esfuerzos del elemento del edificio en la combinación que se ve (Propiedades
        en Cálculo); en Dimensionamiento, el resumen de su diseño (U7)."""
        if self._etapa == DIMENSIONAMIENTO:
            s = self.sesion
            if s.diseno_edificio is None or not s.diseno_edificio_al_dia:
                return []
            diseno = de_gui.propiedades(
                s.diseno_edificio, self.edificio.modelo(), lista, id, self.edificio.piso
            )
            return [] if diseno is None else [diseno]
        return self.res_edificio.esfuerzos(lista, id)

    def _marcar_arbol_edificio(self, mf) -> None:
        est = self.edificio
        if est.eleccion is not None:
            self.arbol_edificio.marcar_varias(
                [
                    (
                        lista if lista != "secciones" else "materiales",
                        nombre_elemento(lista, mf.elemento(lista, id)),
                    )
                    for lista, id in (est.elegidos or [est.eleccion])
                ]
            )
        elif est.piso is not None:
            self.arbol_edificio.marcar("pisos", mf.elemento("pisos", est.piso)["nombre"])
        else:
            self.arbol_edificio.marcar(None, None)

    def ir_a_etapa(self, n: int) -> None:
        """Etapa ``n`` (``etapas.MODELO`` … ``etapas.DIMENSIONAMIENTO``). La etapa manda
        sobre toda la ventana: barras, herramientas, árbol, propiedades y tablas."""
        if not self.botones_etapa[n].isEnabled():
            return
        # El clic en el botón ya lo marca: la etapa que se ve es la última aplicada.
        if n == self._etapa:
            self.botones_etapa[n].setChecked(True)
            return
        self.botones_etapa[n].setChecked(True)
        edificio = self.modo == "edificio"
        if n == MODELO:
            if edificio:
                self.tablas_edificio.mostrar("pisos")
            else:
                self.tabs_modelo.setCurrentIndex(list(LISTAS).index("nudos"))
        elif n == CARGAS:
            if edificio:
                self.tablas_edificio.mostrar("losas")
            else:
                self.tabs_modelo.setCurrentIndex(list(LISTAS).index("cargas_barra"))
        elif n == CALCULO:
            # Sin resultados, lo primero que sirve es la revisión del modelo.
            hay = self.sesion.edificio_al_dia if edificio else self.sesion.al_dia
            tabs = self.res_edificio if edificio else self.tabs_res
            revision = self.revision_edificio if edificio else self.revision
            tabs.setCurrentWidget(tabs.widget(0) if hay else revision)
        self._aplicar_etapa(n)
        if n == DIMENSIONAMIENTO and not edificio:
            # La tabla de diseño necesita más alto que las tablas del modelo.
            self._agrandar_panel_inferior()

    def _aplicar_etapa(self, n: int) -> None:
        """Lo que se ve en la etapa ``n``: panel inferior, barras, herramientas, árbol y
        propiedades. No cambia de pestaña dentro de la etapa."""
        edificio = self.modo == "edificio"
        anterior = self._etapa
        self._etapa = n
        self._rotular_etapas()
        if n == MEMORIA:
            self._aplicar_memoria(anterior)
            return
        if anterior == MEMORIA:
            self._salir_de_memoria()
        self._mostrar_etapa(n)
        editable = et.editable(n)
        # Dibujar: en Modelo (geometría; nudos, barras y apoyos) y en Cargas (cargas en
        # planta del edificio, U19; cargas puntuales y repartidas del pórtico).
        con_dibujo = self._ver_barra_dibujo()
        if edificio and n in (MODELO, CARGAS):
            self._herramientas_de_etapa(n)
        self.grupo_plano.setVisible(edificio)
        self.combo_portico.setVisible(edificio)
        # El motor tiene P-Δ solo en el pórtico espacial del edificio.
        self.b_pdelta.setVisible(edificio)
        self._ver_b_deformada()
        self._sincronizar_segundo_orden()
        if not edificio and n in et.HERRAMIENTAS_PORTICO:
            for clave, b in self.botones_herramienta_calculo.items():
                if clave != "seleccionar":
                    grupo = self.dibujo_calculo.grupos["Elementos"]
                    grupo.poner_en_etapa(b, clave in et.HERRAMIENTAS_PORTICO[n])
            if self.vista.dibujo.herramienta not in et.HERRAMIENTAS_PORTICO[n]:
                self.vista.dibujo.elegir("seleccionar")
        if not con_dibujo:
            for dibujo in (self.planta.dibujo, self.vista.dibujo):
                if dibujo.activo:
                    dibujo.elegir("seleccionar")
        self.planta.solo_lectura = self.vista.solo_lectura = not editable
        # El calco se ve y se engancha solo en Modelo, donde se dibuja encima (M30).
        self.planta.ver_calco = "calco" in et.CONTROLES_BARRA.get(n, ())
        # Las luces de las vigas, fuera de Cálculo: ahí van los diagramas sobre las vigas.
        self.planta.luces_vigas = n in et.LUCES_VIGAS
        self.planta.dibujo._invalidar()
        self.planta.emergentes = et.EMERGENTES.get(n, ())
        # Los diagramas de resultados, solo en Cálculo; en Cargas, la planta con sus cargas.
        en_calculo = n == CALCULO
        self.vista.ver_resultados = en_calculo
        self.planta.resultados = self._diagrama_planta if edificio and en_calculo else None
        if edificio and en_calculo:
            self._ir_a_piso_con_vigas()
        self.vista.update()
        if isinstance(self.vista3d, Vista3D):
            self.vista3d.ver_resultados = en_calculo
            self.vista3d.actualizar()
        if edificio and self.edificio.cargas_visibles != (n == CARGAS):
            self.edificio.mostrar_cargas(n == CARGAS)
        self.prop_edificio.poner_etapa(
            "modelo" if n == MODELO else "cargas" if n == CARGAS else "lectura"
        )
        self.tablas_edificio.poner_etapa(n == CARGAS)
        self.b_filtro.setVisible(edificio and n == MODELO)
        titulo = et.TITULOS_PANEL.get(n, "Edificio" if edificio else "Estructura")
        self.paneles["estructura"].setWindowTitle(titulo)
        # Cada etapa recuerda su vista; en un edificio, Cálculo abre en la planta con el
        # diagrama (22/12/2026).
        vista = self._vista_etapa.get(n)
        if vista is None:
            vista = "planta" if edificio else "frente"
        nuevo_3d = vista == "3d" and self.vista3d is None
        if vista == "3d" and not isinstance(self._vista3d(), Vista3D):
            vista = "planta" if edificio else "frente"
        self.mostrar_vista(vista, animar=False)
        if nuevo_3d and isinstance(self.vista3d, Vista3D):
            # Recién creado y todavía sin tamaño: se encuadra cuando ya se ve.
            self.vista3d.encuadrar("isometrica")
        self._actualizar_explorador()
        self._actualizar_edificio()
        self._actualizar_diseno()
        # La etapa muestra u oculta controles de la barra contextual: su mínimo nuevo
        # vale ya, así un achique pedido enseguida no queda en el de la etapa anterior
        # (error E1).
        padre: QWidget | None = self.ctx_edificio
        while padre is not None:
            capa = padre.layout()
            if capa is not None:
                capa.invalidate()
                capa.activate()
            padre = padre.parentWidget()
        self._ajustar_etapas()
        self._ajustar_dibujo()

    def _herramientas_de_etapa(self, n: int) -> None:
        """Herramientas de la planta del edificio que se ven en la etapa ``n``: la
        geometría en Modelo y las cargas en planta en Cargas (U19)."""
        for grupo in self.dibujo_edificio.grupos.values():
            for b in grupo.botones:
                clave = next((c for c, x in self.botones_herramienta.items() if x is b), None)
                if clave is not None:
                    grupo.poner_en_etapa(b, et.herramienta_visible(clave, n))
        self._ajustar_dibujo()
        if not et.herramienta_visible(self.planta.dibujo.herramienta, n):
            self.planta.dibujo.elegir("seleccionar")

    def _aplicar_memoria(self, anterior: int) -> None:
        """Etapa Memoria (U10): el árbol de capítulos, las páginas en el lienzo y la
        carátula en Propiedades; sin barra de dibujo ni panel inferior (no tiene
        tablas, ``docs/interfaz.md`` §2). Arma la memoria si cambió algo."""
        for dibujo in (self.planta.dibujo, self.vista.dibujo):
            if dibujo.activo:
                dibujo.elegir("seleccionar")
        self.barra_dibujo.setVisible(False)
        for w in (
            self.selector_vista,
            self.ctx_edificio,
            self.ctx_calculo,
            self.ctx_norma,
            self.ctx_predim,
        ):
            w.setVisible(False)
        self.ctx_memoria.setVisible(True)
        if anterior != MEMORIA:
            self._inferior_visible = self.paneles["inferior"].isVisible()
        self.paneles["inferior"].setVisible(False)
        self.paneles["estructura"].setWindowTitle("Memoria")
        self.pila_arbol.setCurrentWidget(self.etapa_memoria.arbol)
        self.pila_prop.setCurrentWidget(self.etapa_memoria.panel)
        self.vistas.setCurrentWidget(self.etapa_memoria.paginas)
        self._iconos_dibujo()
        self.etapa_memoria.activa = True
        if self.etapa_memoria.actualizar(self.isVisible()):
            g = self.etapa_memoria.generada
            if g is not None:
                self.statusBar().showMessage(
                    f"Memoria al día · {g.paginas} páginas · Ctrl+P exporta el PDF", 8000
                )

    def _salir_de_memoria(self) -> None:
        """Vuelve a poner lo que la etapa Memoria tapó."""
        edificio = self.modo == "edificio"
        self.etapa_memoria.activa = False
        self.ctx_memoria.setVisible(False)
        self.selector_vista.setVisible(True)
        self.ctx_edificio.setVisible(edificio)
        self.paneles["inferior"].setVisible(getattr(self, "_inferior_visible", True))
        self.pila_arbol.setCurrentWidget(self.arbol_edificio if edificio else self.arbol)
        self._actualizar_dibujo()

    def abrir_memoria_pdf(self) -> bool:
        """Abre la memoria generada en el visor de PDF del sistema, para imprimirla."""
        g = self.etapa_memoria.generada
        if g is None or not self.etapa_memoria.al_dia:
            if not self.etapa_memoria.actualizar(self.isVisible()):
                return False
            g = self.etapa_memoria.generada
        if g is None:
            return False
        return QDesktopServices.openUrl(QUrl.fromLocalFile(str(g.ruta)))

    def _mostrar_etapa(self, n: int) -> None:
        """Muestra en el panel inferior la página de la etapa ``n`` y solo sus pestañas."""
        edificio = self.modo == "edificio"
        tabs = self.panel_inferior
        if n in (MODELO, CARGAS):
            pagina = self.tablas_edificio if edificio else self.tabs_modelo
        elif n == CALCULO:
            pagina = self.res_edificio if edificio else self.tabs_res
        else:
            pagina = self.diseno_edificio if edificio else self.panel_diseno
        tabs.setCurrentWidget(pagina)
        # Pórtico: Modelo y Cargas reparten las tablas de modelo.json.
        if pagina is self.tabs_modelo:
            cargas = n == CARGAS
            for k, lista in enumerate(LISTAS):
                self.tabs_modelo.setTabVisible(k, (lista in LISTAS_CARGAS) == cargas)

    def mostrar_dinamica(self) -> None:
        """Análisis › Dinámica (del pórtico plano; la del edificio llega después)."""
        if self.modo == "edificio":
            self.statusBar().showMessage(
                "El análisis modal y espectral del edificio llega en una próxima versión",
                8000,
            )
            return
        self.ir_a_etapa(CALCULO)
        self.tabs_res.setCurrentWidget(self.panel_dinamica)
        self._agrandar_panel_inferior()

    def _agrandar_panel_inferior(self) -> None:
        """Lleva el panel de tablas y resultados al 45 % del alto, si está acoplado abajo
        y es más bajo (Diseño y Dinámica necesitan más alto que las tablas)."""
        dock = self.paneles["inferior"]
        if dock.isFloating() or self.dockWidgetArea(dock) != Qt.BottomDockWidgetArea:
            return
        alto = self.vistas.height() + dock.height()
        if dock.height() < 0.42 * alto:
            self.resizeDocks([dock], [alto - int(0.55 * alto)], Qt.Vertical)

    def analizar_dinamica(self) -> bool:
        """Va a la pestaña Dinámica y hace el análisis modal y espectral."""
        self.mostrar_dinamica()
        return self.panel_dinamica.analizar()

    def ver_resultado_dinamica(self, nombre: str) -> None:
        """Muestra un modo (su forma, como deformada) o un espectro (su momento)."""
        self.combo.setCurrentText(nombre)
        din = self.sesion.resultados_dinamica
        if din is not None and nombre in din.modos:
            self.elegir_diagrama("D")
        elif self.vista.diagrama == "D":
            self.elegir_diagrama("M")

    def animar_modo(self, activo: bool) -> None:
        if activo:
            self.elegir_diagrama("D")
            self._tiempo.start()
            self._reloj.start()
        else:
            self._reloj.stop()
            self.vista.fase = 1.0
            self.vista.update()

    def _cuadro_animacion(self) -> None:
        self.vista.fase = fase(self._tiempo.elapsed() / 1000.0)
        self.vista.update()

    def disenar(self) -> bool:
        """Va a la etapa Dimensionamiento y diseña todas las barras; en un edificio,
        dimensiona sus vigas y columnas (:meth:`dimensionar_edificio`)."""
        if self.sesion.es_edificio:
            return self.dimensionar_edificio()
        self.ir_a_etapa(DIMENSIONAMIENTO)
        return self.panel_diseno.disenar()

    def editar_armado(self) -> None:
        """Editar armado (Idea 12): con una viga elegida abre la ventana *Armado de
        viga*; si no, espera que se elija una en la planta o en 3D. Dimensiona antes si
        hace falta."""
        from .armado import ElegirArmado

        if not self.sesion.es_edificio:
            return
        if not self.sesion.diseno_edificio_al_dia and not self.dimensionar_edificio():
            return
        if getattr(self, "_elegir_armado", None) is None:
            self._elegir_armado = ElegirArmado(self)
        self._elegir_armado.iniciar()

    def editar_armado_de(self, id: int) -> None:
        """Abre la ventana *Armado de viga* con la viga ``id`` (doble clic en el panel
        de la etapa)."""
        self.edificio.elegir("vigas", id)
        self.editar_armado()

    def _estado_diseno(self, lista: str, id: int, piso: int | None):
        return de_gui.estado_en(self.sesion.diseno_edificio, lista, id, piso)

    def _actualizar_dimensionamiento(self) -> None:
        """La etapa Dimensionamiento del edificio (U7): colores de la planta y del 3D,
        panel por elemento, botón Resolver y Propiedades, según el diseño al día."""
        if not hasattr(self, "b_resolver"):
            return
        s = self.sesion
        r = s.diseno_edificio
        al_dia = r is not None and s.diseno_edificio_al_dia and s.es_edificio
        en_etapa = self._etapa == DIMENSIONAMIENTO and self.modo == "edificio"
        estados = self._estado_diseno if al_dia and en_etapa else None
        n = len(r.no_cumplen) if al_dia and r is not None else 0
        self.b_resolver.setText(f" {n}")
        self.b_resolver.setToolTip(f"Resolver no cumplimientos ({n})")
        self.b_resolver.setVisible(en_etapa and n > 0)
        clave = (id(r), al_dia, en_etapa)
        if clave != self._clave_dimensionamiento:
            self._clave_dimensionamiento = clave
            self.planta.estados = estados
            self.planta.update()
            if isinstance(self.vista3d, Vista3D):
                self.vista3d.estados = estados
                if self.vista3d.isVisible():
                    self.vista3d.actualizar()
            if en_etapa:
                self.prop_edificio.actualizar()
                mf = self.edificio.modelo()
                self._arbol_dimensionamiento(mf)
                self._marcar_arbol_edificio(mf)
        self._panel_dimensionamiento()

    def _arbol_dimensionamiento(self, mf) -> None:
        """Panel Dimensionamiento (U7): estado, lo que no cumple y la planta que se ve."""
        s = self.sesion
        if not self._grupos_dimensionamiento:
            self.arbol_edificio.abiertas.update(de_gui.GRUPOS_ARBOL)
            self._grupos_dimensionamiento = True
        self.arbol_edificio.mostrar_filas(
            de_gui.filas_arbol(mf, s.diseno_edificio, self.edificio.piso, s.diseno_edificio_al_dia)
        )

    def _panel_dimensionamiento(self) -> None:
        """La tabla del panel sigue a la planta que se ve y a lo elegido."""
        if self._etapa == DIMENSIONAMIENTO and self.modo == "edificio":
            self.diseno_edificio.actualizar()
            self.diseno_edificio.marcar(self.edificio.eleccion)

    def resolver_no_cumplimientos(self) -> DialogoResolver:
        """Ventana emergente *Resolver no cumplimientos* (U7, paso 5)."""
        d = DialogoResolver(self.sesion, self)
        d.ver_en_planta.connect(lambda l, i: self.edificio.elegir(l, i))
        d.ver_en_modelo.connect(self._ver_en_modelo)
        d.aplicada.connect(lambda texto: self.statusBar().showMessage(texto, 6000))
        d.open()
        return d

    def editar_combinaciones(self) -> DialogoCombinaciones | None:
        """Ventana emergente *Combinaciones del edificio* (U5). Pasa a la etapa Cargas,
        donde vive; en una estructura de barras no hace nada."""
        if not self.sesion.es_edificio:
            self.statusBar().showMessage(
                "✕ Las combinaciones de una estructura de barras se editan en su tabla", 6000
            )
            return None
        if self.etapas.checkedId() != CARGAS:
            self.ir_a_etapa(CARGAS)
        d = DialogoCombinaciones(self.sesion, self)
        d.aplicada.connect(lambda texto: self.statusBar().showMessage(texto, 6000))
        d.open()
        return d

    def _ver_b_deformada(self) -> None:
        """El botón de la ventana de deformada, solo en un edificio y con la ventana
        ancha: angosta, queda en el menú *Calcular* y en el buscador (error E1)."""
        if hasattr(self, "b_deformada"):
            compacta = getattr(self, "_etapas_compactas", False)
            self.b_deformada.setVisible(self.modo == "edificio" and not compacta)

    def abrir_deformada(self) -> VentanaDeformada | None:
        """Ventana de deformada del edificio (Idea 13). Calcula si los resultados no
        están al día y pasa a la etapa Cálculo; si ya está abierta, la trae al frente."""
        if not self.sesion.es_edificio:
            self.statusBar().showMessage(
                "✕ La ventana de deformada es del edificio: en una estructura de barras, "
                "elegí el diagrama δ",
                6000,
            )
            return None
        if not (self.sesion.edificio_al_dia and self.sesion.resultados_edificio is not None):
            if not self.calcular():
                return None
        if self.etapas.checkedId() != CALCULO:
            self.ir_a_etapa(CALCULO)
        abierta = self._ventana_deformada
        if abierta is not None and abierta.isVisible():
            abierta.raise_()
            abierta.activateWindow()
            return abierta
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            v = abrir_deformada(self.sesion, self)
        finally:
            QApplication.restoreOverrideCursor()
        # Resultados nuevos (otro cálculo, un cambio del modelo): la ventana se cierra
        # para no mostrar una deformada vencida.
        self.sesion.resultados_cambiados.connect(v.revisar_vigencia)
        self.sesion.fisico_cambiado.connect(v.revisar_vigencia)
        self._ventana_deformada = v
        return v

    def _ver_en_modelo(self, lista: str, id: int) -> None:
        self.ir_a_etapa(MODELO)
        self.edificio.elegir(lista, id)

    def dimensionar_edificio(self) -> bool:
        """Dimensiona las vigas y columnas del edificio (U7, F6): calcula si hace falta
        y pasa a la etapa Dimensionamiento. Un error del cálculo se avisa como el de
        Calcular; uno del diseño (norma sin diseño en Nervi), con un aviso."""
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            r = self.sesion.disenar_edificio()
        except formato.FormatoError as e:
            self._error_calculo(f"El modelo tiene un error: {e}")
            return False
        except InestabilidadError:
            self._error_calculo(self.sesion.avisos[0].texto)
            return False
        except MecanismoError as e:
            ines = self.sesion.inestabilidad
            self._error_calculo(ines.texto() if ines else f"La estructura es inestable: {e}")
            return False
        except CondicionamientoError as e:
            self._error_calculo(f"Matriz de rigidez mal condicionada: {e}")
            return False
        except ValueError as e:
            avisos.aviso(self, "No se pudo dimensionar", str(e)[:1].upper() + str(e)[1:] + ".")
            return False
        finally:
            QApplication.restoreOverrideCursor()
        self.ir_a_etapa(DIMENSIONAMIENTO)
        self.statusBar().showMessage(
            f"Dimensionado: {len(r.vigas)} vigas y {len(r.columnas)} columnas · "
            f"{len(r.no_cumplen)} no cumplen · {len(r.pendientes)} sin diseño",
            6000,
        )
        return True

    # --- Comandos --------------------------------------------------------------------
    def _seguir_si_hay_cambios(self) -> bool:
        if not self.sesion.modificado:
            return True
        r = avisos.pregunta(
            self,
            "Cambios sin guardar",
            "Hay cambios sin guardar. ¿Descartarlos?",
            QMessageBox.Discard | QMessageBox.Cancel,
        )
        return r == QMessageBox.Discard

    def nuevo(self, edificio: bool = True) -> None:
        """Un proyecto vacío con las normas y unidades por defecto: un edificio, que se
        dibuja en planta, o con ``edificio=False`` una estructura de barras (pórticos,
        cerchas y vigas continuas), armada a mano. El tipo no cambia después (Idea 10)."""
        self._empezar(formato.Documento.nuevo("edificio" if edificio else "barras"))

    def _empezar(self, doc: formato.Documento) -> bool:
        """Pone ``doc`` como proyecto sin guardar, en la etapa Modelo. ``False`` si la
        persona prefirió no perder los cambios del que estaba."""
        if not self._seguir_si_hay_cambios():
            return False
        self.sesion.nuevo(doc)
        self._vista_tapada = None
        self._modo_del_proyecto()
        self._encuadrar_vistas()
        self.ir_a_etapa(0)
        return True

    # --- Pantalla de inicio -----------------------------------------------------------
    def mostrar_inicio(self, con_proyecto: bool = True) -> PantallaInicio:
        """La pantalla de inicio sobre la ventana (*Archivo › Nuevo proyecto*, Ctrl+N, y
        al abrir Nervi). ``con_proyecto``: se puede volver al que está abierto."""
        if self.inicio is not None:
            return self.inicio
        # El 3D es una ventana nativa: taparía la pantalla. Mientras tanto va la otra vista.
        self._vista_tapada = None
        if self.vista3d is not None and self.vistas.currentWidget() is self.vista3d:
            self._vista_tapada = self.vista3d
            self.vistas.setCurrentWidget(self.planta if self.modo == "edificio" else self.vista)
        self._flotantes = ocultar_flotantes(self)
        botones = marco.BotonesVentana(self) if self.marco is not None else None
        inicio = PantallaInicio(
            self, con_proyecto=con_proyecto, destino=self._lugar_logo, botones=botones
        )
        if self.marco is not None and botones is not None:
            self.marco.poner_barra(inicio.franja, botones)
        inicio.crear.connect(lambda p: self._empezar(p.documento()) and self._entrar())
        inicio.abrir.connect(lambda: self.abrir_dialogo() and self._entrar())
        inicio.abrir_dxf.connect(lambda p: self._empezar_desde_dxf(p.documento(), inicio))
        inicio.reciente.connect(lambda ruta: self.abrir_reciente(ruta) and self._entrar())
        inicio.ejemplo.connect(lambda clave: self.abrir_ejemplo(clave) and self._entrar())
        inicio.volver.connect(self._entrar)
        inicio.preferencias.connect(self.abrir_preferencias)
        inicio.ayuda.connect(self._primeros_pasos_en_inicio)
        inicio.cerrada.connect(self._inicio_cerrado)
        self.inicio = inicio
        inicio.mostrar()
        return inicio

    def _primeros_pasos_en_inicio(self) -> None:
        """*Primeros pasos* desde la pantalla de inicio: se leen, sin ir a las etapas."""
        dialogo = PrimerosPasos(self.inicio is None or self.inicio.tipo() == "edificio", None, self)
        dialogo.open()

    def _lugar_logo(self) -> QRect:
        """Dónde está el isotipo de la barra, en coordenadas de la ventana."""
        boton = self.boton_menu
        lado = boton.iconSize()
        centro = boton.mapTo(self, boton.rect().center())
        return QRect(
            centro.x() - lado.width() // 2 + 1,
            centro.y() - lado.height() // 2 + 1,
            lado.width(),
            lado.height(),
        )

    def _inicio_cerrado(self) -> None:
        self.inicio = None
        if self.marco is not None:
            self.marco.reponer_barra()
        for d in self._flotantes:
            d.show()
        self._flotantes = []
        vista = self._vista_tapada
        self._vista_tapada = None
        if vista is not None:
            self.vistas.setCurrentWidget(vista)
        self.vistas.currentWidget().setFocus()

    def _empezar_desde_dxf(self, doc: formato.Documento, inicio: PantallaInicio) -> None:
        """Primero se elige el dibujo: si la persona se arrepiente, sigue en el inicio."""
        ruta, _ = QFileDialog.getOpenFileName(self, "Importar DXF", "", "Dibujos DXF (*.dxf *.DXF)")
        if ruta and self._empezar(doc):
            inicio.cerrada.connect(lambda: self.importar_dxf(ruta))
            self._entrar()

    def _entrar(self) -> None:
        """Sale de la pantalla de inicio. Si queda la vista 3D, que es una ventana nativa
        y se vería por encima de la animación, sale sin ella."""
        if self.inicio is None:
            return
        if self.vista3d is not None and self.vistas.currentWidget() is self.vista3d:
            self.inicio.cerrar()
        else:
            self.inicio.entrar()

    def _encuadrar_vistas(self) -> None:
        """Un proyecto nuevo o abierto se ve entero, sin el zoom del anterior."""
        self.vista.encuadrar()
        self.planta.encuadrar()

    def abrir_ejemplo(self, clave: str = "portico") -> bool:
        """El pórtico simple o, con ``"edificio"``, el edificio de 4 pisos."""
        return self._empezar(
            ejemplos.documento_edificio() if clave == "edificio" else documento_ejemplo()
        )

    def abrir_dialogo(self) -> bool:
        """Elige un proyecto y lo abre. ``False`` si no se abrió ninguno."""
        if not self._seguir_si_hay_cambios():
            return False
        ruta, _ = QFileDialog.getOpenFileName(
            self, "Abrir proyecto", "", "Proyectos de Nervi (*.nrv)"
        )
        return bool(ruta) and self.abrir(ruta)

    def importar_dxf_dialogo(self) -> None:
        ruta, _ = QFileDialog.getOpenFileName(self, "Importar DXF", "", "Dibujos DXF (*.dxf *.DXF)")
        if ruta:
            self.importar_dxf(ruta)

    def importar_dxf(self, ruta: str | Path):
        """Abre el diálogo de importación de un DXF. Devuelve el diálogo (o ``None``
        si el archivo no se pudo leer)."""
        from ..importar.dxf import DXFError
        from .importar import DialogoCalcoDXF, DialogoImportarDXF

        try:
            if self.sesion.es_edificio:
                # En un edificio, las capas quedan de calco para dibujar encima (M30).
                dialogo = DialogoCalcoDXF(self.sesion, ruta, self.edificio.piso, self)
                dialogo.accepted.connect(lambda: self.ir_a_etapa(MODELO))
            else:
                dialogo = DialogoImportarDXF(self.sesion, ruta, self)
        except (DXFError, OSError) as e:
            avisos.aviso(self, "No se pudo importar el DXF", str(e))
            return None
        dialogo.setAttribute(Qt.WA_DeleteOnClose)
        dialogo.open()
        return dialogo

    def abrir_reciente(self, ruta: str) -> bool:
        return self._seguir_si_hay_cambios() and self.abrir(ruta)

    def abrir(self, ruta: str | Path) -> bool:
        try:
            self.sesion.abrir(ruta)
        except (formato.FormatoError, OSError) as e:
            avisos.aviso(self, "No se pudo abrir el proyecto", str(e))
            return False
        ajustes.agregar_reciente(self.sesion.ruta)
        self._vista_tapada = None
        self._modo_del_proyecto()
        self._encuadrar_vistas()
        doc = self.sesion.doc
        if doc.migrado_desde:
            partes = ", ".join(
                f"{nombre} {v} → {formato.MODULOS[nombre].version}"
                for nombre, v in doc.migrado_desde.items()
            )
            avisos.informacion(
                self,
                "Formato actualizado",
                f"El archivo usaba versiones anteriores del formato ({partes}). Al guardarlo "
                "se actualiza y se deja una copia .bak.",
            )
        if doc.avisos:
            avisos.informacion(self, "Partes del proyecto sin leer", "\n\n".join(doc.avisos))
        return True

    def guardar(self) -> bool:
        if self.sesion.ruta is None:
            return self.guardar_como()
        return self._guardar_en(self.sesion.ruta)

    def guardar_como(self) -> bool:
        ruta, _ = QFileDialog.getSaveFileName(
            self, "Guardar proyecto", self.sesion.titulo, "Proyectos de Nervi (*.nrv)"
        )
        return self._guardar_en(ruta) if ruta else False

    def _guardar_en(self, ruta) -> bool:
        try:
            self.sesion.guardar(ruta)
        except (formato.FormatoError, OSError) as e:
            avisos.aviso(self, "No se pudo guardar", str(e))
            return False
        ajustes.agregar_reciente(self.sesion.ruta)
        return True

    # --- Deshacer y rehacer -------------------------------------------------------------
    def _actualizar_deshacer(self) -> None:
        s = self.sesion
        self.a_deshacer.setEnabled(s.puede_deshacer)
        self.a_rehacer.setEnabled(s.puede_rehacer)
        self.a_deshacer.setText(f"Deshacer: {s.que_deshacer}" if s.que_deshacer else "Deshacer")
        self.a_rehacer.setText(f"Rehacer: {s.que_rehacer}" if s.que_rehacer else "Rehacer")

    def deshacer(self) -> bool:
        cambio = self.sesion.deshacer()
        if cambio is not None:
            self.statusBar().showMessage(f"Deshecho: {cambio.descripcion}", 4000)
        return cambio is not None

    def rehacer(self) -> bool:
        cambio = self.sesion.rehacer()
        if cambio is not None:
            self.statusBar().showMessage(f"Rehecho: {cambio.descripcion}", 4000)
        return cambio is not None

    def exportar_tablas(self, ruta: str | Path | None = None) -> bool:
        """Guarda las tablas del edificio en una planilla ``.xlsx``, una por hoja; con los
        resultados al día, también los esfuerzos de la combinación que se ve."""
        if not self.sesion.es_edificio:
            return False
        if ruta is None:
            base = self.sesion.ruta.stem if self.sesion.ruta else "edificio"
            ruta, _ = QFileDialog.getSaveFileName(
                self, "Exportar tablas a planilla", f"{base}.xlsx", "Planilla (*.xlsx)"
            )
            if not ruta:
                return False
        try:
            hojas = [*self.tablas_edificio.planillas(), *self.res_edificio.planillas()]
            planilla.escribir(ruta, hojas)
        except (OSError, ValueError) as e:
            avisos.aviso(self, "No se pudieron exportar las tablas", str(e))
            return False
        self.statusBar().showMessage(f"Tablas guardadas en {ruta}", 6000)
        return True

    def exportar_resultados(self, ruta: str | Path | None = None) -> bool:
        """Calcula si hace falta y guarda todos los resultados sin redondear (JSON)."""
        if not self.sesion.al_dia and not self.calcular():
            return False
        if ruta is None:
            base = (
                self.sesion.ruta.with_suffix(".resultados.json").name
                if self.sesion.ruta
                else "resultados.json"
            )
            ruta, _ = QFileDialog.getSaveFileName(
                self, "Exportar resultados", base, "Resultados de Nervi (*.json)"
            )
            if not ruta:
                return False
        try:
            self.sesion.exportar_resultados(ruta)
        except (OSError, ValueError) as e:
            avisos.aviso(self, "No se pudieron exportar los resultados", str(e))
            return False
        self.statusBar().showMessage(f"Resultados guardados en {ruta}", 6000)
        return True

    def exportar_memoria(self, ruta: str | Path | None = None) -> bool:
        """Guarda la memoria de cálculo en PDF, sin los capítulos quitados en la etapa
        Memoria. Calcula y dimensiona si hace falta."""
        if not self.sesion.es_edificio and not self.sesion.al_dia and not self.calcular():
            return False
        if ruta is None:
            base = self.sesion.ruta.with_suffix(".pdf").name if self.sesion.ruta else "memoria.pdf"
            ruta, _ = QFileDialog.getSaveFileName(
                self, "Exportar memoria de cálculo", base, "Documentos PDF (*.pdf)"
            )
            if not ruta:
                return False
        try:
            self.sesion.memoria().guardar_pdf(ruta)
        except ImportError as e:
            avisos.aviso(self, "Falta un componente", str(e))
            return False
        except (OSError, ValueError, MecanismoError, CondicionamientoError) as e:
            avisos.aviso(self, "No se pudo exportar la memoria", str(e))
            return False
        self.statusBar().showMessage(f"Memoria de cálculo guardada en {ruta}", 6000)
        return True

    def calcular(self) -> bool:
        try:
            self.sesion.calcular()
        except formato.FormatoError as e:
            self._error_calculo(f"El modelo tiene un error: {e}")
            return False
        except InestabilidadError:
            # Con P-Δ: la sesión ya dejó el aviso con la combinación que pandea.
            self._error_calculo(self.sesion.avisos[0].texto)
            return False
        except MecanismoError as e:
            # El mensaje del motor usa índices internos; la sesión lo traduce a los
            # id de los nudos que ve el usuario.
            ines = self.sesion.inestabilidad
            self._error_calculo(ines.texto() if ines else f"La estructura es inestable: {e}")
            return False
        except CondicionamientoError as e:
            self._error_calculo(f"Matriz de rigidez mal condicionada: {e}")
            return False
        except ValueError as e:
            self._error_calculo(str(e))
            return False
        self.ir_a_etapa(CALCULO)
        res = self.res_edificio if self.modo == "edificio" else self.tabs_res
        res.setCurrentIndex(0)
        return True

    def _error_calculo(self, texto: str) -> None:
        self._actualizar_revision()
        self.mostrar_revision()
        self.statusBar().showMessage(texto, 8000)

    def entradas_paleta(self) -> list[Entrada]:
        # Solo los comandos del tipo de proyecto (Idea 10): los ocultos o apagados no.
        self._actualizar_editar()
        entradas = [
            Entrada(a.text().replace("&", ""), "Comando", a.shortcut().toString(), a.trigger)
            for a in self.actions()
            if a.isVisible() and a.isEnabled()
        ]
        for lista, (titulo, _c) in ({} if self.sesion.es_edificio else LISTAS).items():
            entradas.append(
                Entrada(
                    f"Editar {titulo.lower()}", "Tabla", "", lambda l=lista: self.mostrar_tabla(l)
                )
            )
        cortos = self.sesion.rotulos_combinacion() if self.sesion.es_edificio else {}
        for nombre in self.sesion.nombres_resultado():
            r = cortos.get(nombre)
            entradas.append(
                Entrada(
                    f"Ver resultados de {f'{r.corto} · {r.nombre}' if r else nombre}",
                    "Combinación",
                    "",
                    lambda t=nombre: self.combo.setCurrentText(t),
                )
            )
        m = self.sesion.modelo
        for b in m["barras"]:
            entradas.append(
                Entrada(
                    f"B{b['id']}  N{b['i']} → N{b['j']}",
                    "Barra",
                    "Ir a",
                    lambda i=b["id"]: self.sesion.seleccionar(Seleccion("barra", i)),
                )
            )
        for n in m["nudos"]:
            entradas.append(
                Entrada(
                    f"N{n['id']}  ({n['x']:g}, {n['y']:g})",
                    "Nudo",
                    "Ir a",
                    lambda i=n["id"]: self.sesion.seleccionar(Seleccion("nudo", i)),
                )
            )
        return entradas

    def abrir_paleta(self) -> Paleta:
        paleta = Paleta(self.entradas_paleta(), self)
        geo = self.geometry()
        paleta.move(geo.x() + (geo.width() - paleta.width()) // 2, geo.y() + 110)
        paleta.show()
        paleta.campo.setFocus()
        return paleta

    # --- Ajustes ------------------------------------------------------------------------
    def abrir_preferencias(self) -> Preferencias:
        dialogo = Preferencias(self)
        dialogo.aplicado.connect(lambda: self.elegir_tema(ajustes.leer(CLAVE_TEMA)))
        dialogo.aplicado.connect(self._aplicar_experiencia)
        dialogo.open()
        return dialogo

    def configurar_proyecto(self, apartado: str | None = None) -> ConfiguracionProyecto:
        dialogo = ConfiguracionProyecto(self.sesion, self)
        if apartado:
            dialogo.elegir_apartado(apartado)
        dialogo.open()
        return dialogo

    def mostrar_consola(self) -> None:
        """Abre el panel de la consola Python (*Ayuda › Para desarrolladores*)."""
        dock = self.paneles["consola"]
        dock.show()
        dock.raise_()
        self.consola.setFocus()

    def mostrar_primeros_pasos(self) -> PrimerosPasos:
        dialogo = PrimerosPasos(self.sesion.es_edificio, self.ir_a_etapa, self)
        dialogo.open()
        return dialogo

    def mostrar_atajos(self) -> AtajosTeclado:
        dialogo = AtajosTeclado(self.actions(), self)
        dialogo.open()
        return dialogo

    def mostrar_revision(self) -> None:
        self.ir_a_etapa(CALCULO)
        if self.modo == "edificio":
            self.res_edificio.setCurrentWidget(self.revision_edificio)
        else:
            self.tabs_res.setCurrentWidget(self.revision)

    def acerca_de(self) -> None:
        version = formato.contenedor._version_programa()
        QMessageBox.about(
            self,
            "Acerca de Nervi",
            f"<b>Nervi</b> {version}<br>Software libre de análisis y dimensionamiento "
            "estructural.<br><br>Licencia GPL-3.0-or-later. "
            f'<a href="{URL_REPOSITORIO}">{URL_REPOSITORIO}</a>',
        )

    def elegir_tema(self, clave: str) -> None:
        """Cambia entre el tema claro y el oscuro y lo recuerda para la próxima vez.
        Toma el tamaño de letra de las preferencias."""
        ajustes.guardar(CLAVE_TEMA, clave)
        estilo.aplicar(tema=ajustes.tema(clave))
        self.a_temas[clave].setChecked(True)
        self._iconos_riel()
        for lienzo in (self.vista, self.planta):
            lienzo.botones_navegacion.actualizar_iconos()
        self.planta.boton_cotas.actualizar_iconos()
        if isinstance(self.vista3d, Vista3D):
            self.vista3d.botones_navegacion.actualizar_iconos()
        self._actualizar_explorador()
        self._actualizar_resultados()
        self._actualizar_propiedades()
        self.tablas_edificio.revision.repintar()
        self.vista.update()
        if self.botones_ventana is not None:
            self.botones_ventana.actualizar_iconos()
        if self.inicio is not None:
            self.inicio.repintar()
        if isinstance(self.vista3d, Vista3D):
            self.vista3d.actualizar()

    def mostrar_asistente(self, mostrar: bool = True) -> None:
        """Abre o cierra el panel del asistente de IA junto a la barra lateral."""
        dock = self.paneles["asistente"]
        if mostrar and not dock.isVisible():
            dock.show()
            if not dock.isFloating():
                self.resizeDocks([dock], [370], Qt.Horizontal)
            dock.raise_()
        elif not mostrar:
            dock.hide()
        self.botones_riel["ia"].setChecked(mostrar)

    def _actualizar_insignia(self, pendientes: int) -> None:
        # Sin el asistente en el riel, las propuestas avisan en la barra de estado.
        sin_boton = self.botones_riel["ia"].isHidden()
        self.b_propuestas.setText(
            f"{pendientes} propuesta{'s' if pendientes != 1 else ''} de la IA"
        )
        self.b_propuestas.setVisible(sin_boton and pendientes > 0)
        self.insignia_ia.setText(str(pendientes) if pendientes < 10 else "9+")
        self.insignia_ia.setVisible(pendientes > 0)
        self.botones_riel["ia"].setToolTip(
            f"Asistente de IA · {pendientes} propuesta{'s' if pendientes != 1 else ''} pendiente"
            f"{'s' if pendientes != 1 else ''}"
            if pendientes
            else "Asistente de IA"
        )

    def conectar_ia(self, conectar: bool | None = None) -> bool:
        """Abre o cierra el canal local para que la app de IA de la persona use
        ``nervi-mcp`` con este proyecto (``docs/agentes-ia.md``)."""
        if conectar is None or not isinstance(conectar, bool):
            conectar = not self.canal.activo
        try:
            self.canal.abrir() if conectar else self.canal.cerrar()
        except OSError as e:
            avisos.aviso(self, "Conectar con mi IA", str(e))
        self.statusBar().showMessage(
            "IA conectada: tu app de IA ya puede usar nervi-mcp con este proyecto"
            if self.canal.activo
            else "IA desconectada",
            6000,
        )
        return self.canal.activo

    def nativeEvent(self, tipo, mensaje):
        """En Windows, la barra de título propia atiende los mensajes del marco."""
        if self.marco is not None:
            respuesta = self.marco.evento_nativo(tipo, mensaje)
            if respuesta is not None:
                return respuesta
        return super().nativeEvent(tipo, mensaje)

    def paintEvent(self, evento) -> None:
        super().paintEvent(evento)
        if self.marco is not None:
            self.marco.pintar_borde(self)

    def closeEvent(self, evento) -> None:
        if self._seguir_si_hay_cambios():
            paneles.guardar_al_cerrar(self)
            self.canal.cerrar()
            if isinstance(self.vista3d, Vista3D):
                self.vista3d.plotter.close()
            evento.accept()
        else:
            evento.ignore()


def _num(v: float, fmt: str = ".2f") -> str:
    return format(float(v), fmt).replace(".", ",").replace("-", "−")


def _valor(texto: str) -> QLabel:
    lbl = QLabel(texto)
    lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
    return lbl


def _tenue(texto: str) -> QLabel:
    lbl = QLabel(texto, objectName="tenue")
    lbl.setWordWrap(True)
    return lbl
