# SPDX-License-Identifier: GPL-3.0-or-later
"""Barra de dibujo en grupos, en la misma fila que la contextual (``docs/interfaz.md``,
zona 3; aprobada con maqueta el 22/12/2026).

Seleccionar, *Elementos*, *Generar*, *Editar* y enganches van separados por una línea. Si
la fila no alcanza, los grupos se pliegan de a uno en un desplegable; si ni así entra, la
barra baja a una fila propia (``Ventana._ajustar_dibujo``)."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (
    QBoxLayout,
    QFrame,
    QMenu,
    QToolBar,
    QToolButton,
    QWidget,
)

SEPARACION = 6
#: Lo que se pliega en cada nivel, de menos a más: el resumen de los enganches y grupos.
NIVELES: tuple[tuple[bool, tuple[str, ...]], ...] = (
    (True, ()),
    (False, ()),
    (False, ("Editar",)),
    (False, ("Editar", "Elementos")),
)
_HORIZONTAL = QBoxLayout.Direction.LeftToRight


class GrupoPlegable(QWidget):
    """Botones de una familia que, plegados, quedan en un desplegable con el ícono de la
    herramienta marcada o, si no hay ninguna, el del grupo."""

    def __init__(self, nombre: str, icono: str, *, fijo: bool = False) -> None:
        super().__init__()
        self.nombre, self.icono = nombre, icono
        #: Siempre plegado, tenga o no lugar (*Generar*).
        self.fijo = fijo
        self.botones: list[QToolButton] = []
        #: Pinta el ícono de un botón según su propiedad ``icono`` (lo pone la ventana).
        self.pintar: Callable[[QToolButton], None] | None = None
        self.capa = QBoxLayout(_HORIZONTAL, self)
        self.capa.setContentsMargins(0, 0, 0, 0)
        self.capa.setSpacing(2)
        self.desplegable = QToolButton()
        self.desplegable.setObjectName("plegable")
        self.desplegable.setCheckable(True)
        self.desplegable.setProperty("icono", icono)
        self.desplegable.setIconSize(QSize(18, 18))
        self.desplegable.setToolTip(nombre)
        self.desplegable.setAccessibleName(nombre)
        self.desplegable.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(self.desplegable)
        menu.aboutToShow.connect(self._llenar)
        self.desplegable.setMenu(menu)
        self.capa.addWidget(self.desplegable)
        self.plegado = True
        self.plegar(False)

    def agregar(self, boton: QToolButton) -> None:
        self.botones.append(boton)
        self.capa.addWidget(boton)
        boton.toggled.connect(lambda _: self.actualizar())
        # Los botones que la etapa oculta se guardan aparte: plegar no los muestra.
        boton.setProperty("en_etapa", True)
        self._ver()

    def en_etapa(self, boton: QToolButton) -> bool:
        return bool(boton.property("en_etapa"))

    def poner_en_etapa(self, boton: QToolButton, si: bool) -> None:
        """Muestra u oculta ``boton`` según la etapa, plegado o no."""
        boton.setProperty("en_etapa", si)
        self._ver()

    def plegar(self, si: bool) -> None:
        if (si or self.fijo) != self.plegado:
            self.plegado = si or self.fijo
            self._ver()

    def _ver(self) -> None:
        for b in self.botones:
            b.setVisible(not self.plegado and self.en_etapa(b))
        hay = any(map(self.en_etapa, self.botones))
        self.desplegable.setVisible(self.plegado and hay)
        self.setVisible(hay)
        self.actualizar()

    def actualizar(self) -> None:
        """El desplegable toma el ícono y la marca de la herramienta elegida."""
        marcado = next((b for b in self.botones if b.isChecked()), None)
        clave = marcado.property("icono") if marcado else self.icono
        self.desplegable.setChecked(marcado is not None)
        nombre = marcado.accessibleName() if marcado else ""
        self.desplegable.setToolTip(f"{self.nombre}: {nombre}" if nombre else self.nombre)
        if clave != self.desplegable.property("icono"):
            self.desplegable.setProperty("icono", clave)
            if self.pintar is not None:
                self.pintar(self.desplegable)

    def _llenar(self) -> None:
        menu = self.desplegable.menu()
        menu.clear()
        for b in filter(self.en_etapa, self.botones):
            a = menu.addAction(b.icon(), b.accessibleName())
            a.setEnabled(b.isEnabled())
            a.triggered.connect(lambda _=False, b=b: b.click())
        # Abrir la lista no marca el desplegable: lo marca la herramienta elegida.
        self.actualizar()

    def ancho(self, plegado: bool) -> int:
        """Ancho del grupo, plegado o abierto, sin cambiarlo."""
        visibles = [b for b in self.botones if self.en_etapa(b)]
        if not visibles:
            return 0
        if plegado or self.fijo:
            return self.desplegable.sizeHint().width()
        return sum(b.sizeHint().width() + 2 for b in visibles) - 2


class BarraDibujo(QWidget):
    """Los grupos de la barra de dibujo de un lienzo, separados por líneas."""

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("dibujo")
        self.capa = QBoxLayout(_HORIZONTAL, self)
        self.capa.setContentsMargins(8, 5, 8, 5)
        self.capa.setSpacing(SEPARACION)
        self.capas: list[QBoxLayout] = [self.capa]
        self.partes: list[QWidget] = []
        self.lineas: list[QFrame] = []
        self.grupos: dict[str, GrupoPlegable] = {}
        self.nivel = 0
        #: Lista de enganches: con lugar, muestra el resumen de los prendidos.
        self.enganches: QToolButton | None = None
        self.capa.addStretch()

    def agregar(self, parte: QWidget, capa: QBoxLayout | None = None) -> None:
        if self.partes:
            linea = QFrame()
            linea.setObjectName("linea_barra")
            linea.setFixedSize(1, 22)
            self.lineas.append(linea)
            self.capa.insertWidget(self.capa.count() - 1, linea)
        self.partes.append(parte)
        if isinstance(parte, GrupoPlegable):
            self.grupos[parte.nombre] = parte
            capa = parte.capa
        if capa is not None:
            self.capas.append(capa)
        en_contra = Qt.AlignmentFlag.AlignVCenter
        self.capa.insertWidget(self.capa.count() - 1, parte, 0, en_contra)

    def orientar(self, direccion: QBoxLayout.Direction) -> None:
        for capa in self.capas:
            capa.setDirection(direccion)
        horizontal = direccion == _HORIZONTAL
        for linea in self.lineas:
            linea.setFixedSize(*((1, 22) if horizontal else (22, 1)))
        centro = Qt.AlignmentFlag
        for w in (*self.partes, *self.lineas):
            self.capa.setAlignment(w, centro.AlignVCenter if horizontal else centro.AlignHCenter)
        self.updateGeometry()

    # --- Plegado --------------------------------------------------------------------
    def poner_nivel(self, nivel: int) -> None:
        """Pliega lo que dice :data:`NIVELES` para ``nivel``."""
        self.nivel = nivel
        con_resumen, plegados = NIVELES[nivel]
        for nombre, grupo in self.grupos.items():
            grupo.plegar(nombre in plegados)
        for parte, linea in zip(self.partes[1:], self.lineas, strict=True):
            linea.setVisible(not parte.isHidden())
        if self.enganches is not None:
            self._con_resumen(self.enganches, con_resumen)

    @staticmethod
    def _con_resumen(boton: QToolButton, si: bool) -> None:
        estilo = Qt.ToolButtonStyle
        boton.setToolButtonStyle(
            estilo.ToolButtonTextBesideIcon if si else estilo.ToolButtonIconOnly
        )

    def ancho(self, nivel: int) -> int:
        """Ancho que pide la barra en ``nivel``, sin plegarla."""
        con_resumen, plegados = NIVELES[nivel]
        total, cuantos = 16, 0
        for parte in self.partes:
            if isinstance(parte, GrupoPlegable):
                w = parte.ancho(parte.nombre in plegados)
            else:
                w = parte.sizeHint().width()
                if self.enganches is not None and parte.isAncestorOf(self.enganches):
                    antes = self.enganches.toolButtonStyle()
                    w -= self.enganches.sizeHint().width()
                    self._con_resumen(self.enganches, con_resumen)
                    w += self.enganches.sizeHint().width()
                    self.enganches.setToolButtonStyle(antes)
            if w:
                total += w
                cuantos += 1
        return total + max(cuantos - 1, 0) * (2 * SEPARACION + 1)

    def nivel_que_entra(self, ancho: int) -> int | None:
        """El nivel menos plegado que entra en ``ancho``; ``None`` si no entra ninguno."""
        return next((n for n in range(len(NIVELES)) if self.ancho(n) <= ancho), None)

    def _a_lo_ancho(self) -> bool:
        barra = self.parentWidget()
        return (
            isinstance(barra, QToolBar)
            and not barra.isFloating()
            and barra.orientation() == Qt.Orientation.Horizontal
        )

    def sizeHint(self) -> QSize:
        s = super().sizeHint()
        # Acoplada arriba, la barra usa el lugar que queda y se pliega: no fija el ancho
        # mínimo de la ventana (error E1).
        return QSize(40, s.height()) if self._a_lo_ancho() else s

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()
