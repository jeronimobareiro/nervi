# SPDX-License-Identifier: GPL-3.0-or-later
"""Riel de menús (zona 4 de ``docs/interfaz.md``): una columna de botones a la izquierda.

En la experiencia *guiada* cada ícono lleva su nombre corto debajo; en la *experta*, solo
el ícono. Si el alto no alcanza para los nombres se van solos, así no suben el mínimo de
la ventana (error E1)."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QResizeEvent
from PySide6.QtWidgets import QLabel, QMenu, QToolButton, QVBoxLayout, QWidget

#: Menús del riel: clave del ícono, nombre completo y rótulo corto. El orden sigue al
#: trabajo: el archivo, lo que se edita y se ve, y después las etapas.
MENUS_RIEL: tuple[tuple[str, str, str], ...] = (
    ("archivo", "Archivo", "Archivo"),
    ("editar", "Editar", "Editar"),
    ("ver", "Ver", "Ver"),
    ("modelo", "Modelo", "Modelo"),
    ("cargas", "Cargas", "Cargas"),
    ("calcular", "Calcular", "Calcular"),
    ("memoria", "Memoria", "Memoria"),
)
MENUS_RIEL_ABAJO: tuple[tuple[str, str, str], ...] = (
    ("ia", "Asistente de IA", "Asistente"),
    ("ayuda", "Ayuda", "Ayuda"),
    ("preferencias", "Preferencias", "Ajustes"),
)

ANCHO_ICONO, ANCHO_NOMBRE = 52, 64
BOTON_ICONO, BOTON_NOMBRE = QSize(40, 40), QSize(58, 46)
#: Con la ventana muy baja, para no subir su mínimo.
BOTON_BAJO = QSize(40, 34)
MARGEN, HUECO = 8, 4
HUECO_BAJO = 2


class Riel(QWidget):
    """Los botones del riel; ``abrir`` recibe la clave del que se toca."""

    def __init__(
        self,
        menus: dict[str, QMenu],
        abrir: Callable[[str], None],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("riel")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self._capa = capa = QVBoxLayout(self)
        capa.setContentsMargins(0, MARGEN, 0, MARGEN)
        capa.setSpacing(HUECO)
        self.guiado = False
        self.con_nombres = False
        self._medida: QSize | None = None
        self.botones: dict[str, QToolButton] = {}
        for grupo in (MENUS_RIEL, MENUS_RIEL_ABAJO):
            if grupo is MENUS_RIEL_ABAJO:
                capa.addStretch()
            for clave, nombre, corto in grupo:
                b = QToolButton()
                b.setObjectName("menu_riel")
                b.setText(corto)
                b.setIconSize(QSize(20, 20))
                b.setCheckable(True)
                b.setToolTip(nombre)
                b.setAccessibleName(nombre)
                b.clicked.connect(lambda _=False, c=clave: abrir(c))
                if clave in menus:
                    menus[clave].aboutToHide.connect(lambda b=b: b.setChecked(False))
                self.botones[clave] = b
                capa.addWidget(b, 0, Qt.AlignmentFlag.AlignHCenter)
        #: Cuántas propuestas de la IA esperan, sobre el ícono del asistente.
        self.insignia = QLabel(self.botones["ia"])
        self.insignia.setObjectName("insignia")
        self.insignia.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.insignia.setFixedSize(14, 14)
        self.insignia.hide()
        self._acomodar()

    def poner_guiado(self, guiado: bool) -> None:
        self.guiado = guiado
        self._acomodar()

    def mostrar(self, clave: str, visible: bool) -> None:
        self.botones[clave].setVisible(visible)
        self._acomodar()

    def _alto(self, boton: QSize) -> int:
        n = sum(not b.isHidden() for b in self.botones.values())
        hueco = HUECO_BAJO if boton is BOTON_BAJO else HUECO
        return n * (boton.height() + hueco) + 2 * MARGEN

    def _acomodar(self) -> None:
        # El mínimo es siempre el de los botones bajos: ni los nombres ni los íconos con
        # aire lo suben.
        self.setMinimumHeight(self._alto(BOTON_BAJO))
        medidas = (BOTON_NOMBRE, BOTON_ICONO) if self.guiado else (BOTON_ICONO,)
        medida = next((m for m in medidas if self.height() >= self._alto(m)), BOTON_BAJO)
        if medida is self._medida:
            return
        self._medida = medida
        self.con_nombres = medida is BOTON_NOMBRE
        self._capa.setSpacing(HUECO_BAJO if medida is BOTON_BAJO else HUECO)
        self.setFixedWidth(ANCHO_NOMBRE if self.con_nombres else ANCHO_ICONO)
        estilo = (
            Qt.ToolButtonStyle.ToolButtonTextUnderIcon
            if self.con_nombres
            else Qt.ToolButtonStyle.ToolButtonIconOnly
        )
        for b in self.botones.values():
            b.setFixedSize(medida)
            b.setToolButtonStyle(estilo)
        self.insignia.move(medida.width() // 2 + 4, 2)

    def resizeEvent(self, evento: QResizeEvent) -> None:
        super().resizeEvent(evento)
        self._acomodar()
