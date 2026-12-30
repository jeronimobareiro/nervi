# SPDX-License-Identifier: GPL-3.0-or-later
"""Panel del asistente de IA, junto a la barra lateral (``docs/diseno-interfaz.md``).

La persona conversa con su IA en su propia app (Claude Desktop u otra con MCP); este
panel no tiene chat. Muestra si la IA está conectada (:class:`CanalVentana`), las
propuestas de cambio pendientes para aplicar o descartar, y las consultas que hizo el
agente, para que se vea qué leyó.
"""

from __future__ import annotations

import copy
import dataclasses
import time

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QFontDatabase, QGuiApplication
from PySide6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLayout,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ..ia import clientes
from . import avisos
from .canal import CanalVentana
from .sesion import Propuesta, Sesion

URL_AYUDA = "https://github.com/jeronimobareiro/nervi/blob/main/docs/agentes-ia.md"
#: Consultas del agente que se muestran (las más recientes).
MAX_CONSULTAS = 40


def _etiqueta(texto: str, nombre: str | None = None, ajustar: bool = False) -> QLabel:
    lbl = QLabel(texto)
    if nombre:
        lbl.setObjectName(nombre)
    lbl.setWordWrap(ajustar)
    return lbl


def _boton(texto: str, nombre: str) -> QPushButton:
    boton = QPushButton(texto)
    boton.setObjectName(nombre)
    return boton


def _marco(nombre: str) -> QFrame:
    marco = QFrame()
    marco.setObjectName(nombre)
    return marco


class _DialogoPrevia(QDialog):
    """Ventana de la vista previa; guarda la sesión que muestra para que viva lo
    mismo que ella."""

    def __init__(self, sesion: Sesion, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.sesion = sesion


class DialogoConfigurarIA(QDialog):
    """*Configurar en mi IA*: registra ``nervi-mcp`` en la app de IA que elige la
    persona (:mod:`nervi.ia.clientes`), o le da la configuración para pegarla a mano.
    Muestra aprobada el 14/12/2026 (``docs/interfaz.md``). ``mensaje`` lleva lo que
    se hizo a la barra de estado."""

    mensaje = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Configurar en mi IA")
        self.setMinimumWidth(560)
        capa = QVBoxLayout(self)
        capa.setContentsMargins(20, 18, 20, 18)
        capa.setSpacing(6)
        titulo = _etiqueta("Configurar en mi IA", "titulo")
        titulo.setStyleSheet("font-size: 12pt;")
        capa.addWidget(titulo)
        capa.addWidget(
            _etiqueta(
                "Nervi se agrega como servidor MCP en tu app. Se hace una vez; después, desde "
                "la app, tu IA ve las herramientas de Nervi.",
                "tenue",
                True,
            )
        )
        capa.addSpacing(8)
        capa.addWidget(_etiqueta("App de IA", "tenue"))
        self.app = QComboBox()
        for c in clientes.CLIENTES:
            self.app.addItem(c.nombre, c.id)
        capa.addWidget(self.app)
        capa.addSpacing(8)
        capa.addWidget(_etiqueta("Cómo trabaja la IA", "tenue"))
        fila = QHBoxLayout()
        fila.setSpacing(0)
        self.modos = QButtonGroup(self)
        for k, texto in enumerate(
            ("Con la ventana abierta · propuestas", "En su propio proyecto · --editar")
        ):
            b = _boton(texto, "segmento")
            b.setCheckable(True)
            b.setChecked(k == 0)
            # La opción elegida va en negrita: se reserva ese ancho para no cortarla.
            b.setMinimumWidth(b.sizeHint().width() + 24)
            self.modos.addButton(b, k)
            fila.addWidget(b)
        fila.addStretch()
        capa.addLayout(fila)
        capa.addSpacing(8)
        self.destino = _etiqueta("", "tenue", True)
        capa.addWidget(self.destino)
        self.texto = QPlainTextEdit()
        self.texto.setReadOnly(True)
        self.texto.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        self.texto.setFixedHeight(168)
        capa.addWidget(self.texto)
        capa.addSpacing(8)
        botones = QHBoxLayout()
        botones.addStretch()
        self.b_copiar = QPushButton("Copiar configuración")
        self.b_copiar.clicked.connect(self.copiar)
        cancelar = _boton("Cancelar", "fantasma")
        cancelar.clicked.connect(self.reject)
        self.b_configurar = _boton("Configurar", "primario")
        self.b_configurar.clicked.connect(self.configurar)
        for b in (self.b_copiar, cancelar, self.b_configurar):
            botones.addWidget(b)
        capa.addLayout(botones)
        self.app.currentIndexChanged.connect(self._actualizar)
        self.modos.idClicked.connect(self._actualizar)
        self._actualizar()

    @property
    def cliente(self) -> clientes.Cliente:
        return clientes.cliente(str(self.app.currentData()))

    @property
    def modo(self) -> str:
        return clientes.MODOS[max(self.modos.checkedId(), 0)]

    def _actualizar(self, *_: object) -> None:
        c = self.cliente
        ruta = c.ruta()
        self.b_configurar.setEnabled(ruta is not None)
        self.destino.setText(
            f"Se agrega la entrada «nervi» a {ruta}; lo demás queda igual y la versión "
            "anterior queda como .bak."
            if ruta is not None
            else "Copiá esta configuración y pegala donde tu app guarda sus servidores MCP."
        )
        self.texto.setPlainText(clientes.texto_configuracion(c, self.modo))

    def copiar(self) -> None:
        """Copia el bloque de configuración al portapapeles."""
        QGuiApplication.clipboard().setText(self.texto.toPlainText())
        self.mensaje.emit("Configuración de Nervi copiada: pegala en tu app de IA.")

    def configurar(self) -> bool:
        """Escribe la entrada en el archivo de la app elegida."""
        c = self.cliente
        try:
            clientes.configurar(c, self.modo)
        except clientes.ErrorConfiguracion as e:
            avisos.aviso(self, "No se pudo configurar", str(e))
            return False
        nombre = c.nombre.split(" · ")[0]
        self.mensaje.emit(f"Nervi quedó configurado en {nombre}. Reiniciá la app para que lo vea.")
        self.accept()
        return True


def _hace(segundos: float) -> str:
    minutos = int(segundos // 60)
    if minutos < 1:
        return "recién"
    if minutos < 60:
        return f"hace {minutos} min"
    return f"hace {minutos // 60} h"


def _origen(origen: str) -> str:
    """``"ia: Claude Desktop"`` → ``"Claude Desktop"``."""
    return origen.split(":", 1)[1].strip() if ":" in origen else origen


class PanelAsistente(QWidget):
    """Panel del asistente. ``pendientes_cambiadas`` avisa cuántas propuestas hay
    pendientes, para la insignia de la barra lateral."""

    pendientes_cambiadas = Signal(int)
    #: Lo que se hizo, para la barra de estado de la ventana.
    mensaje = Signal(str)

    def __init__(self, sesion: Sesion, canal: CanalVentana, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("panel")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.sesion = sesion
        self.canal = canal
        self.consultas: list[tuple[str, str, bool]] = []  # hora, herramienta, ok
        self._vistas: dict[int, float] = {}  # id de propuesta → cuándo llegó
        self.setMinimumWidth(340)

        capa = QVBoxLayout(self)
        capa.setContentsMargins(14, 12, 14, 12)
        capa.setSpacing(8)
        fila = QHBoxLayout()
        titulo = _etiqueta("Asistente de IA", "titulo")
        titulo.setStyleSheet("font-size: 12pt;")
        self.lbl_conexion = _etiqueta("", "conexion")
        fila.addWidget(titulo)
        fila.addStretch()
        fila.addWidget(self.lbl_conexion)
        capa.addLayout(fila)
        self.lbl_explicacion = _etiqueta("", "tenue", True)
        capa.addWidget(self.lbl_explicacion)
        self.b_conectar = _boton("Conectar con mi IA", "primario")
        self.b_conectar.clicked.connect(lambda: self._conectar(True))
        capa.addWidget(self.b_conectar, 0, Qt.AlignmentFlag.AlignLeft)

        contenido = QWidget()
        self.capa_contenido = QVBoxLayout(contenido)
        self.capa_contenido.setContentsMargins(0, 0, 0, 0)
        self.capa_contenido.setSpacing(8)
        self.lbl_propuestas = _etiqueta("", "seccion")
        self.capa_propuestas = QVBoxLayout()
        self.capa_propuestas.setSpacing(8)
        self.lbl_deshacer = _etiqueta(
            "Aplicar se puede deshacer con Ctrl+Z y queda anotado en el historial del proyecto.",
            "tenue",
            True,
        )
        self.lbl_consultas = _etiqueta("CONSULTAS DEL AGENTE", "seccion")
        self.capa_consultas = QVBoxLayout()
        self.capa_consultas.setSpacing(4)
        for w in (self.lbl_propuestas,):
            self.capa_contenido.addWidget(w)
        self.capa_contenido.addLayout(self.capa_propuestas)
        self.capa_contenido.addWidget(self.lbl_deshacer)
        self.capa_contenido.addSpacing(6)
        self.capa_contenido.addWidget(self.lbl_consultas)
        self.capa_contenido.addLayout(self.capa_consultas)
        self.capa_contenido.addStretch()
        desplazable = QScrollArea()
        desplazable.setWidget(contenido)
        desplazable.setWidgetResizable(True)
        desplazable.setFrameShape(QFrame.Shape.NoFrame)
        desplazable.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        contenido.setObjectName("panel")
        contenido.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        capa.addSpacing(6)
        capa.addWidget(desplazable, 1)

        pie = QHBoxLayout()
        self.b_desconectar = QPushButton("Desconectar")
        self.b_desconectar.clicked.connect(lambda: self._conectar(False))
        self.b_configurar = QPushButton("Configurar en mi IA…")
        self.b_configurar.clicked.connect(self.configurar)
        ayuda = _boton("Ayuda", "fantasma")
        ayuda.setToolTip("Cómo conectar tu app de IA a mano")
        ayuda.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(URL_AYUDA)))
        pie.addWidget(self.b_desconectar)
        pie.addWidget(self.b_configurar)
        pie.addWidget(ayuda)
        pie.addStretch()
        capa.addLayout(pie)
        capa.addWidget(
            _etiqueta(
                "El agente consulta, calcula y propone; con la ventana abierta no cambia "
                "nada sin tu visto bueno. Lo que lee viaja a tu proveedor de IA.",
                "tenue",
                True,
            )
        )

        canal.estado_cambiado.connect(lambda _activo: self._actualizar_conexion())
        canal.consulta.connect(self._anotar_consulta)
        sesion.historial_cambiado.connect(self.actualizar_propuestas)
        sesion.archivo_cambiado.connect(self.actualizar_propuestas)
        self._actualizar_conexion()
        self.actualizar_propuestas()
        self._actualizar_consultas()

    def configurar(self) -> DialogoConfigurarIA:
        """Abre *Configurar en mi IA*."""
        dialogo = DialogoConfigurarIA(self)
        dialogo.mensaje.connect(self.mensaje)
        dialogo.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        dialogo.open()
        return dialogo

    # --- Conexión ----------------------------------------------------------------------
    def _conectar(self, conectar: bool) -> None:
        try:
            self.canal.abrir() if conectar else self.canal.cerrar()
        except OSError as e:
            avisos.aviso(self, "Conectar con mi IA", str(e))

    def _actualizar_conexion(self) -> None:
        activo = self.canal.activo
        self.lbl_conexion.setText("●  Conectado" if activo else "Sin conectar")
        self.lbl_conexion.setProperty("conectado", activo)
        self.lbl_conexion.style().unpolish(self.lbl_conexion)
        self.lbl_conexion.style().polish(self.lbl_conexion)
        self.lbl_explicacion.setText(
            "Tu app de IA ya puede usar nervi-mcp con este proyecto. Conversá allá; acá "
            "decidís qué se aplica."
            if activo
            else "Conectá tu app de IA (Claude Desktop, Claude Code u otra con MCP) para "
            "que consulte este proyecto y te proponga cambios. No hace falta clave de API."
        )
        self.b_conectar.setVisible(not activo)
        self.b_desconectar.setVisible(activo)

    # --- Propuestas --------------------------------------------------------------------
    def actualizar_propuestas(self) -> None:
        _vaciar(self.capa_propuestas)
        propuestas = list(self.sesion.propuestas)
        ahora = time.monotonic()
        for p in propuestas:
            self._vistas.setdefault(p.id, ahora)
        self._vistas = {k: v for k, v in self._vistas.items() if k in {p.id for p in propuestas}}
        self.lbl_propuestas.setText(f"PROPUESTAS PENDIENTES · {len(propuestas)}")
        if not propuestas:
            self.capa_propuestas.addWidget(
                _etiqueta(
                    "No hay propuestas. Cuando tu IA proponga un cambio, aparece acá para "
                    "que lo apliques o lo descartes.",
                    "tenue",
                    True,
                )
            )
        for p in propuestas:
            self.capa_propuestas.addWidget(self._tarjeta(p, ahora))
        self.lbl_deshacer.setVisible(bool(propuestas))
        self.pendientes_cambiadas.emit(len(propuestas))

    def _tarjeta(self, p: Propuesta, ahora: float) -> QFrame:
        tarjeta = _marco("tarjeta")
        tarjeta.setProperty("pendiente", True)
        capa = QVBoxLayout(tarjeta)
        capa.setContentsMargins(12, 10, 12, 10)
        capa.setSpacing(4)
        capa.addWidget(_etiqueta(p.descripcion or "Cambio del modelo", "titulo", True))
        capa.addWidget(
            _etiqueta(f"de {_origen(p.origen)} · {_hace(ahora - self._vistas[p.id])}", "tenue")
        )
        for linea in p.resumen or ["Sin cambios en el modelo"]:
            capa.addWidget(_etiqueta("•  " + linea, ajustar=True))
        botones = QHBoxLayout()
        botones.setSpacing(6)
        aplicar = _boton("Aplicar", "primario")
        aplicar.clicked.connect(lambda: self.aplicar(p.id))
        previa = QPushButton("Vista previa")
        previa.clicked.connect(lambda: self.vista_previa(p.id))
        descartar = _boton("Descartar", "fantasma")
        descartar.clicked.connect(lambda: self.descartar(p.id))
        # La vista previa dibuja el modelo de barras propuesto; las propuestas del
        # edificio, del diseño o de la dinámica se revisan por su resumen.
        for b in (aplicar, previa, descartar) if p.parte == "modelo" else (aplicar, descartar):
            botones.addWidget(b)
        botones.addStretch()
        capa.addSpacing(4)
        capa.addLayout(botones)
        return tarjeta

    def aplicar(self, id: int) -> bool:
        """Aplica la propuesta; si el modelo cambió desde entonces, avisa y no aplica."""
        try:
            self.sesion.aplicar(id)
        except (ValueError, KeyError) as e:
            avisos.aviso(
                self,
                "No se aplicó la propuesta",
                str(e).strip("'") + " Pedile a tu IA que la rehaga.",
            )
            return False
        return True

    def descartar(self, id: int) -> None:
        """Descarta la propuesta sin cambiar nada."""
        if any(x.id == id for x in self.sesion.propuestas):
            self.sesion.descartar(id)

    def vista_previa(self, id: int) -> QDialog | None:
        """Muestra el modelo propuesto en una ventana aparte, sin aplicarlo."""
        from .vista2d import Vista2D

        p = next((x for x in self.sesion.propuestas if x.id == id), None)
        if p is None or p.parte != "modelo":
            return None
        doc = dataclasses.replace(
            copy.deepcopy(self.sesion.doc), modelo=copy.deepcopy(p.datos), historial=None
        )
        previa = Sesion(doc)
        dialogo = _DialogoPrevia(previa, self)
        dialogo.setWindowTitle(f"Vista previa · {p.descripcion or 'propuesta'}")
        dialogo.resize(900, 620)
        capa = QVBoxLayout(dialogo)
        capa.addWidget(_etiqueta("; ".join(p.resumen) or "Sin cambios en el modelo", "tenue", True))
        vista = Vista2D(previa, dialogo)
        capa.addWidget(vista, 1)
        botones = QHBoxLayout()
        botones.addStretch()
        cerrar = _boton("Cerrar", "fantasma")
        cerrar.clicked.connect(dialogo.reject)
        aplicar = _boton("Aplicar", "primario")

        def aplicar_y_cerrar() -> None:
            if self.aplicar(id):
                dialogo.accept()

        aplicar.clicked.connect(aplicar_y_cerrar)
        botones.addWidget(cerrar)
        botones.addWidget(aplicar)
        capa.addLayout(botones)
        dialogo.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        dialogo.show()
        return dialogo

    # --- Consultas ---------------------------------------------------------------------
    def _anotar_consulta(self, herramienta: str, ok: bool) -> None:
        self.consultas.append((time.strftime("%H:%M"), herramienta, ok))
        del self.consultas[:-MAX_CONSULTAS]
        self._actualizar_consultas()

    def _actualizar_consultas(self) -> None:
        _vaciar(self.capa_consultas)
        if not self.consultas:
            self.capa_consultas.addWidget(_etiqueta("Todavía no hubo consultas.", "tenue", True))
        for hora, herramienta, ok in reversed(self.consultas[-12:]):
            fila = QHBoxLayout()
            fila.setSpacing(8)
            fila.addWidget(_etiqueta(hora, "tenue"))
            fila.addWidget(_etiqueta(herramienta, "codigo"))
            fila.addStretch()
            marca = _etiqueta("✓" if ok else "✕", "bien" if ok else "mal")
            marca.setToolTip("Respondió" if ok else "No se pudo responder")
            fila.addWidget(marca)
            self.capa_consultas.addLayout(fila)


def _vaciar(capa: QLayout) -> None:
    while capa.count():
        item = capa.takeAt(0)
        if item is None:  # no pasa: count() > 0 asegura un elemento
            break
        w = item.widget()
        sub = item.layout()
        if w is not None:
            w.hide()  # se borra al volver al bucle de eventos
            w.deleteLater()
        elif sub is not None:
            _vaciar(sub)
            sub.deleteLater()
