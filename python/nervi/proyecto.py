# SPDX-License-Identifier: GPL-3.0-or-later
"""Proyecto abierto, sin interfaz gráfica: documento, cálculo, diseño, dinámica y memoria.

Todo cambio pasa por el diccionario de ``modelo.json`` del documento
(``nervi.formato``), y el cálculo se hace con ``nervi.formato.construir_modelo`` +
``Modelo.resolver``. La interfaz de escritorio (``nervi.gui.sesion.Sesion``) hereda
:class:`Proyecto` y solo le agrega las señales de Qt, así que lo que se hace desde
acá da los mismos resultados que en la interfaz.

No confundir con ``nervi.design.proyecto``, que diseña los elementos de un proyecto.
"""

from __future__ import annotations

import copy
import itertools
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Any

from . import CondicionamientoError, InestabilidadError, MecanismoError, formato, rotulos
from .modelo import ResultadoCaso, Resultados
from .rotulos import RotuloCombinacion

#: El sismo de diseño en las combinaciones del edificio (``edificio.json``, versión 4).
CASO_SISMO = formato.edificio.CASO_SISMO

if TYPE_CHECKING:
    from .design.armado import VigaArmable
    from .design.edificio import DisenoEdificio
    from .design.proyecto import ResultadoElemento
    from .design.soluciones import ResultadoTodo, Solucion
    from .dinamica import ResultadosModal3D
    from .dinamica_plana import ResultadoEspectroPlano, ResultadosModalPlano
    from .envolvente import EnvolventeEdificio
    from .fisico import ModeloFisico
    from .formato.modelo import Indices
    from .idealizacion import ModeloCalculo
    from .memoria.documento import Memoria
    from .modelo import Modelo
    from .modelo3d import ResultadoCaso3D, Resultados3D


@dataclass(frozen=True)
class Seleccion:
    tipo: str  # "barra" o "nudo"
    id: int


@dataclass(frozen=True)
class Inestabilidad:
    """Dónde es inestable el modelo, con los ``id`` de ``modelo.json``.

    ``nudo`` y ``gdl`` son el nudo y el grado de libertad que se mueven sin
    rigidez (``None`` si el motor no pudo localizarlo) y ``nudos`` todos los
    nudos que se mueven en los modos de mecanismo (issue #9).
    """

    nudo: int | None
    gdl: str | None
    nudos: frozenset[int]

    def texto(self) -> str:
        if self.nudo is None:
            return "Estructura inestable (mecanismo): revisá apoyos y articulaciones."
        texto = (
            f"Estructura inestable: N{self.nudo} se puede mover en {self.gdl} "
            "sin que nada lo impida"
        )
        otros = sorted(self.nudos - {self.nudo})
        if otros:
            texto += " (también se mueven " + ", ".join(f"N{n}" for n in otros) + ")"
        return texto + "."


@dataclass
class ResultadosDinamica:
    """Análisis modal y espectral del proyecto (``nervi.dinamica_plana``).

    ``modos`` y ``espectros`` son resultados del pórtico plano que las vistas
    dibujan como cualquier caso: ``Modo 1``, ``Modo 2``… y un resultado por
    espectro, con su nombre."""

    modal: ResultadosModalPlano
    modos: dict[str, ResultadoCaso]
    espectros: dict[str, ResultadoEspectroPlano]
    #: Gravedad usada (unidades de longitud del modelo por s²).
    gravedad: float

    def resultado(self, nombre: str) -> ResultadoCaso | ResultadoEspectroPlano | None:
        return self.modos.get(nombre) or self.espectros.get(nombre)

    @property
    def nombres(self) -> list[str]:
        return [*self.modos, *self.espectros]


@dataclass
class Aviso:
    nivel: str  # "ok", "info", "error"
    texto: str


def documento_ejemplo() -> formato.Documento:
    """Pórtico de una crujía de ``examples/portico_simple.py`` (kN, m)."""
    from .modelo import Modelo

    E = 2.5e7
    a_col, i_col = 0.30 * 0.30, 0.30 * 0.30**3 / 12
    a_viga, i_viga = 0.25 * 0.50, 0.25 * 0.50**3 / 12
    m = Modelo()
    a, b = m.agregar_nudo(0.0, 0.0), m.agregar_nudo(0.0, 3.0)
    c, d = m.agregar_nudo(6.0, 3.0), m.agregar_nudo(6.0, 0.0)
    m.agregar_barra(a, b, E=E, A=a_col, I=i_col)
    v = m.agregar_barra(b, c, E=E, A=a_viga, I=i_viga)
    m.agregar_barra(d, c, E=E, A=a_col, I=i_col)
    m.apoyar(a)
    m.apoyar(d)
    m.carga_uniforme("D", v, qy=-20.0)
    m.carga_uniforme("L", v, qy=-10.0)
    m.carga_nodal("W", b, fx=15.0)
    return formato.Documento.desde_modelo(
        m,
        {
            "1.4D": {"D": 1.4},
            "1.2D+1.6L": {"D": 1.2, "L": 1.6},
            "1.2D+1.0L+1.0W": {"D": 1.2, "L": 1.0, "W": 1.0},
        },
    )


#: Origen de los cambios que hace la persona a mano.
PERSONA = "persona"
#: Cambios que se pueden deshacer, como máximo (los más viejos se descartan).
LIMITE_DESHACER = 100


@dataclass(frozen=True)
class Cambio:
    """Un cambio que se puede deshacer: una parte del proyecto antes y después."""

    parte: str  # "modelo", "diseno" o "dinamica"
    antes: dict | None
    despues: dict | None
    origen: str
    descripcion: str


#: Partes del proyecto que puede proponer quien no es la persona: el modelo de barras
#: (``modelo``), el edificio (``fisico``), los datos de diseño, el cálculo del
#: edificio (``edificio``: combinaciones y modal) y la dinámica del pórtico plano.
PARTES_PROPONIBLES = ("modelo", "fisico", "diseno", "edificio", "dinamica")


@dataclass
class Propuesta:
    """Cambio de una parte del proyecto que propone alguien que no es la persona (un
    agente de IA, un importador, un complemento). No cambia nada hasta que la
    persona lo aplica.

    ``datos`` son los datos completos propuestos para la ``parte``
    (:data:`PARTES_PROPONIBLES`: ``modelo.json``, ``fisico.json``…). ``base`` es la
    huella de esa parte cuando se hizo la propuesta: si cambió después, la propuesta
    ya no se puede aplicar."""

    id: int
    origen: str
    descripcion: str
    datos: dict
    base: str
    resumen: list[str] = field(default_factory=list)
    parte: str = "modelo"


def _por_clave(lista: list, clave: str) -> dict:
    return {x[clave]: x for x in lista if isinstance(x, dict) and clave in x}


def resumir_cambios(antes: dict, despues: dict) -> list[str]:
    """Qué cambia entre dos ``modelo.json``, en frases cortas con los ``id`` del
    usuario: ``"Agrega N5"``, ``"Cambia B2 (I)"``, ``"Cargas en barras: 2 → 3"``."""
    lineas: list[str] = []
    if antes.get("unidades") != despues.get("unidades"):
        lineas.append("Cambia las unidades")
    for lista, clave, letra in (
        ("nudos", "id", "N"),
        ("barras", "id", "B"),
        ("apoyos", "nudo", "apoyo en N"),
        ("resortes", "nudo", "resorte en N"),
        ("casos", "id", "caso "),
        ("combinaciones", "nombre", "combinación "),
    ):
        a = _por_clave(antes.get(lista, []), clave)
        d = _por_clave(despues.get(lista, []), clave)

        def nombre(k: object, x: dict, letra: str = letra, lista: str = lista) -> str:
            return f"{letra}{x.get('nombre', k)}" if lista == "casos" else f"{letra}{k}"

        for k in d.keys() - a.keys():
            lineas.append(f"Agrega {nombre(k, d[k])}")
        for k in a.keys() - d.keys():
            lineas.append(f"Quita {nombre(k, a[k])}")
        for k in a.keys() & d.keys():
            if a[k] != d[k]:
                campos = sorted(c for c in a[k].keys() | d[k].keys() if a[k].get(c) != d[k].get(c))
                lineas.append(f"Cambia {nombre(k, d[k])} ({', '.join(campos)})")
    for lista, titulo in (
        ("cargas_nodales", "Cargas en nudos"),
        ("cargas_barra", "Cargas en barras"),
        ("desplazamientos_impuestos", "Desplazamientos impuestos"),
    ):
        a, d = antes.get(lista, []), despues.get(lista, [])
        if a != d:
            lineas.append(
                f"{titulo}: {len(a)} → {len(d)}" if len(a) != len(d) else f"Cambia {titulo.lower()}"
            )
    return sorted(lineas, key=lambda t: (not t.startswith("Cambia las"), t))


#: Nombre de cada lista del modelo físico en singular, para los resúmenes.
_SINGULAR = {
    "pisos": "piso",
    "ejes": "eje",
    "materiales": "material",
    "secciones": "sección",
    "columnas": "columna",
    "vigas": "viga",
    "losas": "losa",
    "muros": "muro",
}


#: Letra del código de los elementos sin nombre (la de la interfaz).
_LETRA = {"columnas": "C", "vigas": "V", "losas": "L", "muros": "M"}


def codigo_elemento(lista: str, el: dict) -> str:
    """Código de un elemento del modelo físico: su nombre o, si no tiene, en columnas,
    vigas, losas y muros la letra de su lista y su ``id`` (``C3``) y en lo demás el
    ``id``."""
    nombre = el.get("nombre")
    if isinstance(nombre, str) and nombre.strip():
        return nombre
    return f"{_LETRA.get(lista, '')}{el['id']}"


def resumir_fisico(antes: dict | None, despues: dict | None) -> list[str]:
    """Qué cambia entre dos ``fisico.json``, en frases cortas con el nombre de cada
    elemento: ``"Agrega columna C3"``, ``"Cambia viga V2 (seccion)"``."""
    antes, despues = antes or {}, despues or {}
    lineas: list[str] = []
    if antes.get("unidades") != despues.get("unidades"):
        lineas.append("Cambia las unidades")
    for lista, singular in _SINGULAR.items():
        a = _por_clave(antes.get(lista, []), "id")
        d = _por_clave(despues.get(lista, []), "id")

        def nombre(k: int, x: dict, singular: str = singular, lista: str = lista) -> str:
            return f"{singular} {codigo_elemento(lista, x)}"

        for k in sorted(d.keys() - a.keys()):
            lineas.append(f"Agrega {nombre(k, d[k])}")
        for k in sorted(a.keys() - d.keys()):
            lineas.append(f"Quita {nombre(k, a[k])}")
        for k in sorted(a.keys() & d.keys()):
            if a[k] != d[k]:
                campos = sorted(c for c in a[k].keys() | d[k].keys() if a[k].get(c) != d[k].get(c))
                lineas.append(f"Cambia {nombre(k, d[k])} ({', '.join(campos)})")
    return lineas


#: Cómo se nombra cada parte en los resúmenes.
_NOMBRE_PARTE = {
    "diseno": "los datos de diseño",
    "edificio": "el cálculo del edificio",
    "dinamica": "los datos de dinámica",
}


def resumir_parte(parte: str, antes: dict | None, despues: dict | None) -> list[str]:
    """Qué cambia en una parte del proyecto (:data:`PARTES_PROPONIBLES` y las demás):
    el detalle por elemento en el modelo y en el edificio; en las otras, qué claves
    de primer nivel cambian."""
    if parte == "modelo":
        return resumir_cambios(antes or {}, despues or {})
    if parte == "fisico":
        return resumir_fisico(antes, despues)
    a, d = antes or {}, despues or {}
    claves = sorted(k for k in a.keys() | d.keys() if a.get(k) != d.get(k))
    nombre = _NOMBRE_PARTE.get(parte, f"los datos de {parte}")
    return [f"Cambia {nombre} ({', '.join(claves)})"] if claves else []


class Proyecto:
    """Proyecto abierto y su estado, sin interfaz gráfica.

    Es la capa que comparten la interfaz de escritorio (``nervi.gui.Sesion`` la
    hereda y traduce los eventos a señales de Qt), los scripts y las integraciones
    que vengan (servidor MCP para agentes de IA, complementos). Guarda el documento
    (``nervi.formato``), los resultados del último cálculo, de diseño y de
    dinámica, la combinación activa y la selección.

    Cada cambio se avisa con un evento a quien se haya suscripto con
    :meth:`suscribir`: ``"archivo"``, ``"modelo"``, ``"resultados"``,
    ``"seleccion"``, ``"diseno"`` o ``"dinamica"``.

    >>> from nervi.proyecto import Proyecto, documento_ejemplo
    >>> p = Proyecto(documento_ejemplo())
    >>> p.calcular()
    >>> p.combinacion
    '1.4D'
    """

    #: Eventos que puede avisar un proyecto, en el orden de :meth:`_reiniciar`.
    #: ``"historial"`` avisa que cambió lo que se puede deshacer o rehacer, o las
    #: propuestas pendientes; ``"memoria"``, que cambiaron los datos de la carátula o
    #: los capítulos que lleva la memoria.
    EVENTOS = (
        "archivo",
        "modelo",
        "resultados",
        "seleccion",
        "diseno",
        "dinamica",
        "historial",
        "fisico",
        "calco",
        "armados",
        "memoria",
    )

    def __init__(self, doc: formato.Documento | None = None, **kwargs: Any) -> None:
        # Cooperativo: ``Sesion`` hereda de ``Proyecto`` y de ``QObject``.
        super().__init__(**kwargs)
        self._oyentes: list[Callable[[str], None]] = []
        self.doc = doc or formato.Documento.nuevo()
        self.ruta: Path | None = None
        self.modificado = False
        self.resultados: Resultados | None = None
        self.indices: formato.modelo.Indices | None = None
        self.al_dia = False
        self.combinacion = ""
        self.seleccion: Seleccion | None = None
        self.avisos: list[Aviso] = []
        self.inestabilidad: Inestabilidad | None = None
        self.resultados_diseno: list | None = None
        self.diseno_al_dia = False
        self.resultados_dinamica: ResultadosDinamica | None = None
        self.dinamica_al_dia = False
        #: Edificio (#74): el último análisis del modelo de cálculo generado.
        self.resultados_edificio: Resultados3D | None = None
        self.edificio_al_dia = False
        #: Hora local en que se calculó el edificio (la ventana de deformada la muestra).
        self.hora_calculo_edificio: datetime | None = None
        self._calculo_edificio: ModeloCalculo | None = None
        self._combinadas: dict = {}
        #: La última envolvente pedida, con la clave que dice si sigue siendo esa.
        self._envolvente: tuple[tuple, EnvolventeEdificio] | None = None
        #: La envolvente de primer orden de la que se ve con P-Δ, para comparar.
        self._envolvente_lineal: tuple[EnvolventeEdificio, EnvolventeEdificio] | None = None
        #: Edificio (C4): el último análisis modal del modelo de cálculo generado.
        self.modal_edificio: ResultadosModal3D | None = None
        #: Edificio (U7): el último dimensionamiento de vigas y columnas
        #: (:class:`nervi.design.edificio.DisenoEdificio`).
        self.diseno_edificio: DisenoEdificio | None = None
        self.diseno_edificio_al_dia = False
        self._deshacer: list[Cambio] = []
        self._rehacer: list[Cambio] = []
        # Última copia guardada de cada parte: si la parte no cambió desde entonces,
        # el cambio siguiente la reusa como "antes" en vez de copiarla otra vez.
        self._ultimo: dict[str, dict | None] = {}
        self.propuestas: list[Propuesta] = []
        self._ids_propuesta = itertools.count(1)
        self.revisar()

    # --- Eventos -------------------------------------------------------------------
    def suscribir(self, oyente: Callable[[str], None]) -> Callable[[], None]:
        """Llama a ``oyente(evento)`` en cada cambio. Devuelve la función que
        cancela la suscripción."""
        self._oyentes.append(oyente)
        return lambda: self._oyentes.remove(oyente)

    def _avisar(self, evento: str) -> None:
        for oyente in list(self._oyentes):
            oyente(evento)

    # --- Archivo ---------------------------------------------------------------
    @property
    def titulo(self) -> str:
        return self.ruta.name if self.ruta else "Sin título.nrv"

    def nuevo(self, doc: formato.Documento | None = None) -> None:
        self.doc = doc or formato.Documento.nuevo()
        self.ruta = None
        self._reiniciar()

    def abrir(self, ruta: str | Path) -> None:
        """Abre un ``.nrv``. Lanza ``formato.FormatoError`` si no es válido."""
        doc = formato.abrir(ruta)
        self.doc = doc
        self.ruta = Path(ruta)
        self._reiniciar()

    def guardar(self, ruta: str | Path | None = None, copia_bak: bool = False) -> None:
        """Guarda el ``.nrv``. Con ``copia_bak`` (o si el archivo se migró al abrirlo)
        deja el archivo anterior como ``<ruta>.bak``."""
        ruta = Path(ruta) if ruta else self.ruta
        if ruta is None:
            raise ValueError("falta la ruta del archivo")
        if ruta.suffix.lower() != ".nrv":
            ruta = ruta.with_suffix(".nrv")
        formato.guardar(self.doc, ruta, copia_bak=copia_bak or bool(self.doc.migrado_desde))
        self.doc.migrado_desde = None
        self.ruta = ruta
        self.modificado = False
        self._avisar("archivo")

    def _reiniciar(self) -> None:
        self.modificado = False
        self.resultados = None
        self.indices = None
        self.al_dia = False
        self.combinacion = ""
        self.seleccion = None
        self.inestabilidad = None
        self.resultados_diseno = None
        self.diseno_al_dia = False
        self.resultados_dinamica = None
        self.dinamica_al_dia = False
        self.resultados_edificio = None
        self.edificio_al_dia = False
        self._calculo_edificio = None
        self._combinadas.clear()
        self._envolvente = None
        self.modal_edificio = None
        self.diseno_edificio = None
        self.diseno_edificio_al_dia = False
        self._deshacer.clear()
        self._rehacer.clear()
        self._ultimo.clear()
        self.propuestas.clear()
        self.revisar()
        self._avisar("archivo")
        self._avisar("modelo")
        self._avisar("resultados")
        self._avisar("seleccion")
        self._avisar("diseno")
        self._avisar("dinamica")
        self._avisar("historial")
        self._avisar("fisico")
        self._avisar("calco")
        self._avisar("armados")
        self._avisar("memoria")

    # --- Edición -----------------------------------------------------------------
    @property
    def modelo(self) -> dict:
        return self.doc.modelo

    def editar(
        self, nuevo_modelo: dict, origen: str = PERSONA, descripcion: str = "Editar el modelo"
    ) -> None:
        """Reemplaza ``modelo.json`` por una versión editada. Los resultados quedan
        desactualizados hasta volver a calcular. Se puede deshacer."""
        self._registrar("modelo", self.doc.modelo, nuevo_modelo, origen, descripcion)
        self._poner_modelo(nuevo_modelo)
        self._avisar("historial")

    def _poner_modelo(self, nuevo_modelo: dict) -> None:
        self.doc.modelo = nuevo_modelo
        self.modificado = True
        self.al_dia = False
        self.inestabilidad = None
        self.diseno_al_dia = False
        self.dinamica_al_dia = False
        self.revisar()
        self._avisar("archivo")
        self._avisar("modelo")
        self._avisar("resultados")
        self._avisar("diseno")
        self._avisar("dinamica")

    def copia_modelo(self) -> dict:
        return copy.deepcopy(self.doc.modelo)

    def seleccionar(self, sel: Seleccion | None) -> None:
        if sel != self.seleccion:
            self.seleccion = sel
            self._avisar("seleccion")

    # --- Revisión y cálculo ------------------------------------------------------
    def revisar(self) -> list[Aviso]:
        """Revisión del modelo (lo que muestra el panel "Revisión del modelo"). En un
        edificio, la del modelo de cálculo que se genera desde él."""
        if self.es_edificio:
            return self._revisar_edificio()
        avisos: list[Aviso] = []
        m = self.modelo
        try:
            formato.validar(m)
        except formato.FormatoError as e:
            avisos.append(Aviso("error", f"{e.ruta or e.miembro}: {e.motivo}"))
            self.avisos = avisos
            return avisos
        if not m["nudos"] or not m["barras"]:
            avisos.append(Aviso("info", "El modelo todavía no tiene nudos y barras."))
        if not m.get("apoyos"):
            avisos.append(Aviso("error", "No hay apoyos: la estructura es un mecanismo."))
        if not m["casos"]:
            avisos.append(Aviso("info", "No hay casos de carga."))
        usados = {n for b in m["barras"] for n in (b["i"], b["j"])}
        sueltos = [n["id"] for n in m["nudos"] if n["id"] not in usados]
        if sueltos:
            lista = ", ".join(f"N{i}" for i in sueltos)
            avisos.append(Aviso("error", f"Nudos sin barras: {lista}."))
        pares: dict[frozenset[int], int] = {}
        for b in m["barras"]:
            par = frozenset((b["i"], b["j"]))
            if par in pares:
                avisos.append(Aviso("error", f"B{b['id']} se superpone con B{pares[par]}."))
            pares[par] = b["id"]
        en_comb = {n for c in m.get("combinaciones", []) for n in c["factores"]}
        for c in m["casos"]:
            if m.get("combinaciones") and c["nombre"] not in en_comb:
                avisos.append(
                    Aviso("info", f"El caso {c['nombre']} no entra en ninguna combinación.")
                )
        if not any(a.nivel == "error" for a in avisos):
            avisos.insert(0, Aviso("ok", "Datos completos y referencias válidas."))
        self.avisos = avisos
        return avisos

    def nombres_resultado(self) -> list[str]:
        """Casos y combinaciones disponibles para mostrar (en un edificio, los del modelo
        de cálculo generado, con las envolventes primero)."""
        if self.es_edificio:
            return [
                *self.envolventes_edificio(),
                *self.combinaciones_edificio(),
                *self.casos_edificio(),
            ]
        m = self.modelo
        nombres = [c["nombre"] for c in m.get("combinaciones", [])]
        nombres += [c["nombre"] for c in m["casos"]]
        if self.dinamica_al_dia and self.resultados_dinamica is not None:
            nombres += [n for n in self.resultados_dinamica.nombres if n not in nombres]
        return nombres

    def calcular(self) -> None:
        """Resuelve el modelo. Lanza ``FormatoError``, ``ValueError``, ``MecanismoError`` o
        ``CondicionamientoError``.
        En un edificio resuelve el modelo de cálculo generado desde él
        (:meth:`calcular_edificio`)."""
        if self.es_edificio:
            self.calcular_edificio()
            return
        try:
            modelo, indices = formato.construir_modelo(self.modelo)
            resultados = modelo.resolver()
        except MecanismoError as e:
            self.inestabilidad = _inestabilidad(e, indices)
            self.avisos = [Aviso("error", self.inestabilidad.texto())]
            self._avisar("resultados")
            if self.inestabilidad.nudo is not None:
                self.seleccionar(Seleccion("nudo", self.inestabilidad.nudo))
            raise
        except CondicionamientoError as e:
            self.inestabilidad = None
            self.avisos = [Aviso("error", f"Matriz de rigidez mal condicionada: {e}")]
            self._avisar("resultados")
            raise
        self.inestabilidad = None
        self.resultados = resultados
        self.indices = indices
        self.al_dia = True
        nombres = self.nombres_resultado()
        if self.combinacion not in nombres:
            self.combinacion = nombres[0] if nombres else ""
        self.revisar()
        self.avisos.insert(
            1 if self.avisos and self.avisos[0].nivel == "ok" else 0,
            Aviso("ok", "Estructura estable: el sistema de ecuaciones se resolvió."),
        )
        self._avisar("resultados")

    def resultado(self) -> ResultadoCaso | None:
        """Resultado del caso o la combinación activa, si está al día."""
        if not self.al_dia or self.resultados is None or not self.combinacion:
            return None
        for c in self.modelo.get("combinaciones", []):
            if c["nombre"] == self.combinacion:
                return self.resultados.combinar(c["nombre"], c["factores"])
        if self.combinacion in self.resultados.casos:
            return self.resultados[self.combinacion]
        if self.dinamica_al_dia and self.resultados_dinamica is not None:
            return self.resultados_dinamica.resultado(self.combinacion)
        return None

    # --- Dinámica ------------------------------------------------------------------
    @property
    def dinamica(self) -> dict:
        """Datos de ``dinamica.json`` (los de por defecto si el proyecto no tiene)."""
        return self.doc.dinamica if self.doc.dinamica is not None else formato.dinamica.nuevo()

    def editar_dinamica(
        self, nuevo: dict, origen: str = PERSONA, descripcion: str = "Editar la dinámica"
    ) -> None:
        """Reemplaza los datos de dinámica. Lanza ``FormatoError`` si no son válidos.
        Se puede deshacer."""
        formato.dinamica.validar(nuevo)
        self._registrar("dinamica", self.doc.dinamica, nuevo, origen, descripcion)
        self._poner_dinamica(nuevo)
        self._avisar("historial")

    def _poner_dinamica(self, nuevo: dict | None) -> None:
        self.doc.dinamica = nuevo
        self.modificado = True
        self.dinamica_al_dia = False
        self._avisar("archivo")
        self._avisar("dinamica")
        self._avisar("resultados")

    def gravedad(self) -> float:
        """g en las unidades de longitud del modelo (por s²)."""
        from .dinamica_plana import GRAVEDAD

        return GRAVEDAD[self.modelo["unidades"]["longitud"]]

    def analizar_dinamica(self) -> ResultadosDinamica:
        """Análisis modal y por espectro con los datos de :attr:`dinamica`.

        Calcula el modelo si hace falta. Lanza ``ValueError`` si no hay masa o
        un caso de masa no existe, y lo mismo que :meth:`calcular`."""
        from . import dinamica_plana

        if not self.al_dia:
            self.calcular()
        datos = self.dinamica
        casos = {c["nombre"] for c in self.modelo["casos"]}
        masas = {k: v for k, v in datos["masas"]["casos"].items() if v > 0}
        if not masas:
            raise ValueError(
                "Elegí de qué casos de carga sale la masa (por ejemplo D con factor 1)."
            )
        faltan = sorted(set(masas) - casos)
        if faltan:
            raise ValueError("La masa usa casos que no existen: " + ", ".join(faltan) + ".")
        g = self.gravedad()
        modelo, _indices = formato.construir_modelo(self.modelo)
        modal = dinamica_plana.modal(modelo, masas, g, n_modos=datos["n_modos"])
        modos = {r.nombre: r for r in modal.modos()}
        espectros = {}
        for e in datos["espectros"]:
            puntos = [(t, sa * g) for t, sa in e["puntos"]]
            espectros[e["nombre"]] = modal.espectro(
                puntos,
                e["direccion"],
                amortiguamiento=e["amortiguamiento"],
                combinacion=e["combinacion"],
                nombre=e["nombre"],
            )
        if self.doc.dinamica is None:
            # Desde que se analiza, los datos de dinámica son parte del proyecto.
            self.doc.dinamica = datos
            self.modificado = True
            self._avisar("archivo")
        self.resultados_dinamica = ResultadosDinamica(modal, modos, espectros, g)
        self.dinamica_al_dia = True
        self._avisar("dinamica")
        self._avisar("resultados")
        return self.resultados_dinamica

    # --- Datos del proyecto -----------------------------------------------------------
    @property
    def proyecto(self) -> dict:
        """Datos de ``proyecto.json`` (vacíos si el proyecto no tiene)."""
        return self.doc.proyecto if self.doc.proyecto is not None else formato.proyecto.nuevo()

    def editar_proyecto(self, nuevo: dict) -> None:
        """Reemplaza los datos del proyecto. Lanza ``FormatoError`` si no son válidos.
        Sin ningún dato el módulo deja de guardarse."""
        formato.proyecto.validar(nuevo)
        vacio = not nuevo["datos"] and not nuevo.get("extensiones") and not nuevo.get("memoria")
        self.doc.proyecto = None if vacio else nuevo
        self.modificado = True
        self._avisar("archivo")
        self._avisar("memoria")

    @property
    def capitulos_excluidos(self) -> list[str]:
        """Capítulos que se quitan de la memoria (``proyecto.json`` → ``memoria.excluir``,
        claves de :data:`nervi.formato.proyecto.CAPITULOS`)."""
        return formato.proyecto.excluidos(self.doc.proyecto)

    def excluir_capitulos(self, excluir: list[str]) -> None:
        """Cambia los capítulos que se quitan de la memoria. Lanza ``FormatoError`` si
        alguno no es un capítulo."""
        nuevo = formato.proyecto.con_excluidos(self.doc.proyecto, list(excluir))
        if nuevo is not None:
            formato.proyecto.validar(nuevo)
        if nuevo == self.doc.proyecto:
            return
        self.doc.proyecto = nuevo
        self.modificado = True
        self._avisar("archivo")
        self._avisar("memoria")

    # --- Modelo físico ------------------------------------------------------------------
    @property
    def fisico(self) -> dict | None:
        """Datos de ``fisico.json`` (``None`` si el proyecto no tiene modelo físico).
        Para leerlos o armarlos, ``nervi.fisico.ModeloFisico.desde_json``."""
        return self.doc.fisico

    def editar_fisico(
        self,
        nuevo: dict | None,
        descripcion: str = "Editar el modelo físico",
        origen: str = PERSONA,
    ) -> None:
        """Reemplaza el modelo físico (``None`` lo quita). Lanza ``FormatoError`` si no
        es válido. Se puede deshacer. Un cambio que no es de la persona queda en el
        historial del ``.nrv`` con su ``origen``."""
        if nuevo is not None:
            formato.fisico.validar(nuevo)
        self._registrar("fisico", self.doc.fisico, nuevo, origen, descripcion)
        self._poner_fisico(nuevo)
        self._avisar("historial")

    def _poner_fisico(self, nuevo: dict | None) -> None:
        self.doc.fisico = nuevo
        self.modificado = True
        self._calculo_edificio = None
        self._combinadas.clear()
        self._envolvente = None
        self.edificio_al_dia = False
        self.modal_edificio = None
        self.diseno_edificio_al_dia = False
        self.revisar()
        self._avisar("archivo")
        self._avisar("fisico")
        self._avisar("resultados")

    # --- Edificio: modelo de cálculo generado (#74) -----------------------------------
    @property
    def tipo(self) -> str:
        """Tipo de proyecto (Idea 10): ``"edificio"`` o ``"barras"``
        (:attr:`nervi.formato.Documento.tipo`). Se elige al crearlo y no cambia."""
        return self.doc.tipo

    @property
    def nombre_tipo(self) -> str:
        """Nombre del tipo en la interfaz: *Edificio* o *Estructura de barras*."""
        return formato.TIPOS[self.tipo]

    @property
    def es_edificio(self) -> bool:
        """El proyecto es un edificio: manda el modelo físico y el modelo de cálculo
        se genera desde él, sin editarlo (``docs/diseno-interfaz.md`` §Un solo modelo
        y §Tipo de proyecto). Si no, es una estructura de barras armada a mano."""
        return self.tipo == "edificio"

    def modelo_calculo(self) -> ModeloCalculo:
        """El modelo de cálculo generado desde el edificio
        (:class:`nervi.idealizacion.ModeloCalculo`), guardado hasta que el edificio
        cambie. Lanza ``ValueError`` si el proyecto no tiene edificio."""
        if not self.es_edificio:
            raise ValueError("el proyecto no tiene modelo físico")
        if self._calculo_edificio is None:
            from .fisico import ModeloFisico

            self._calculo_edificio = ModeloFisico.desde_json(self.doc.fisico or {}).modelo_calculo()
        return self._calculo_edificio

    def _revisar_edificio(self) -> list[Aviso]:
        avisos: list[Aviso] = []
        try:
            mc = self.modelo_calculo()
        except (ValueError, KeyError) as e:
            avisos.append(Aviso("error", f"No se pudo generar el modelo de cálculo: {e}"))
            self.avisos = avisos
            return avisos
        if mc.n_barras == 0:
            avisos.append(Aviso("info", "El edificio todavía no tiene columnas, vigas ni muros."))
        else:
            avisos.append(
                Aviso(
                    "ok",
                    f"Modelo de cálculo generado del edificio: {len(mc.nudos)} nudos, "
                    f"{mc.n_barras} barras y {len(mc.maestros)} diafragmas.",
                )
            )
            if not mc.apoyos:
                avisos.append(
                    Aviso("error", "No hay apoyos: ninguna columna ni muro llega a la base.")
                )
        from .fisico import ModeloFisico

        mf = None
        for a in mc.avisos:
            mf = mf or ModeloFisico.desde_json(self.doc.fisico or {})
            avisos.append(Aviso("info", a.texto(mf)))
        self.avisos = avisos
        return avisos

    def calcular_edificio(self) -> None:
        """Genera el modelo de cálculo del edificio y lo resuelve con sus casos
        (:meth:`casos_edificio`), las combinaciones de :meth:`combinaciones_edificio` y
        sus envolventes, todo en Rust y en una sola llamada: la de todas, que usa el
        dimensionamiento (:meth:`disenar_edificio`), y las de :meth:`envolventes_edificio`,
        que se muestran. Con :attr:`segundo_orden` las combinaciones son P-Δ y las
        lineales quedan en ``resultados_edificio.primer_orden``, de la misma llamada.
        Con :attr:`sismo` y combinaciones con ``E``, antes resuelve el modal
        (:meth:`calcular_modal_edificio`) y el sismo de diseño
        (:meth:`nervi.idealizacion.ModeloCalculo.sismo`), que entra en las
        combinaciones; no va con P-Δ. Lanza ``ValueError``, ``MecanismoError``,
        ``InestabilidadError`` o ``CondicionamientoError``."""
        mc = self.modelo_calculo()
        combinaciones = self.combinaciones_edificio()
        sismo = None
        datos = self.sismo
        if datos is not None and any(CASO_SISMO in f for f in combinaciones.values()):
            if self.segundo_orden:
                raise ValueError(
                    "el sismo espectral todavía no va con segundo orden P-Δ: apagá P-Δ "
                    "(el diseño amplifica con δs, ACI 318-19 §6.6.4.6)"
                )
            # El sismo sale de los modos del mismo modelo (Idea C11, #81).
            sismo = mc.sismo(datos, self.calcular_modal_edificio())
        try:
            self.resultados_edificio = mc.resolver(
                combinaciones,
                envolvente=bool(combinaciones),
                grupos=self.envolventes_edificio(),
                segundo_orden=self.segundo_orden,
                sismo=sismo,
            )
        except InestabilidadError as e:
            self.avisos = [Aviso("error", self._texto_inestabilidad(e, list(combinaciones)))]
            self._avisar("resultados")
            raise
        self._combinadas.clear()
        self._envolvente = None
        self.edificio_al_dia = True
        self.hora_calculo_edificio = datetime.now()
        nombres = self.nombres_resultado()
        if self.combinacion not in nombres:
            self.combinacion = nombres[0]
        self.revisar()
        self.avisos.append(Aviso("ok", "Estructura estable: el sistema de ecuaciones se resolvió."))
        self._avisar("resultados")

    # --- Calcos del edificio (Idea 5, M30) ---------------------------------------------
    @property
    def calco(self) -> dict:
        """Datos de ``calco.json``: las capas de un DXF que se ven detrás de una planta
        (vacío si el proyecto no tiene calcos). No son parte de la estructura."""
        return self.doc.calco if self.doc.calco is not None else formato.calco.nuevo()

    def editar_calco(self, nuevo: dict | None, descripcion: str = "Editar los calcos") -> None:
        """Reemplaza los calcos (``None`` o sin calcos los quita del ``.nrv``). Lanza
        ``FormatoError`` si no son válidos. Se puede deshacer. No toca los resultados:
        un calco es solo una referencia para dibujar."""
        if nuevo is not None:
            formato.calco.validar(nuevo)
            if not nuevo["calcos"]:
                nuevo = None
        self._registrar("calco", self.doc.calco, nuevo, PERSONA, descripcion)
        self._poner_calco(nuevo)
        self._avisar("historial")

    def _poner_calco(self, nuevo: dict | None) -> None:
        self.doc.calco = nuevo
        self.modificado = True
        self._avisar("archivo")
        self._avisar("calco")

    # --- Armados editados de las vigas (Idea 12) -----------------------------------
    @property
    def armados(self) -> dict:
        """Datos de ``armados.json``: los armados de vigas editados a mano (vacío si no
        hay ninguno)."""
        return self.doc.armados if self.doc.armados is not None else formato.armados.nuevo()

    def armado_viga(self, id: int) -> dict | None:
        """El armado editado de la viga ``id`` (``None`` si se usa el del diseño)."""
        return next((copy.deepcopy(v) for v in self.armados["vigas"] if v["viga"] == id), None)

    def editar_armado(self, id: int, armado: dict | None, descripcion: str = "") -> None:
        """Guarda el armado de la viga ``id`` (``{"barras": [...], "estribos": [...]}``,
        ver :mod:`nervi.formato.armados`); ``None`` lo quita y la viga vuelve al armado
        del diseño. Lanza ``FormatoError`` si no es válido. Se puede deshacer. No
        cambia los resultados ni el dimensionamiento."""
        vigas = [v for v in self.armados["vigas"] if v["viga"] != id]
        if armado is not None:
            entrada = {"viga": id, "barras": armado["barras"], "estribos": armado["estribos"]}
            formato.armados.validar_viga(entrada, f"vigas[{len(vigas)}]")
            vigas.append(copy.deepcopy(entrada))
            vigas.sort(key=lambda v: v["viga"])
        nuevo = {"vigas": vigas} if vigas else None
        texto = descripcion or (
            "Editar armado" if armado is not None else "Volver al armado propuesto"
        )
        self._registrar("armados", self.doc.armados, nuevo, PERSONA, texto)
        self._poner_armados(nuevo)
        self._avisar("historial")

    def viga_armable(self, id: int) -> VigaArmable:
        """Datos de la viga ``id`` para editar su armado
        (:class:`nervi.design.armado.VigaArmable`), con la envolvente del último
        dimensionamiento. Dimensiona si hace falta (:meth:`disenar_edificio`). Lanza
        ``ValueError`` si la viga no se puede armar."""
        from .design import armado as _armado
        from .fisico import ModeloFisico

        if not self.diseno_edificio_al_dia or self.diseno_edificio is None:
            self.disenar_edificio()
        resultados = self.resultados_edificio
        if resultados is None:
            raise ValueError("el edificio no tiene resultados: calculalo primero")
        mf = ModeloFisico.desde_json(self.doc.fisico or {})
        demandas = None if self.diseno_edificio is None else self.diseno_edificio.demandas
        return _armado.viga_armable(
            self.modelo_calculo(), resultados, mf, id, self.diseno, demandas
        )

    def armado_propuesto(self, id: int) -> dict:
        """El armado que propone el diseño automático para la viga ``id``
        (:func:`nervi.design.armado.proponer_armado`). Dimensiona si hace falta."""
        from .design import armado as _armado

        viga = self.viga_armable(id)
        r = self.diseno_edificio.viga(id) if self.diseno_edificio else None
        if r is None:
            raise ValueError(f"la viga {id} no tiene diseño")
        return _armado.proponer_armado(viga, r)

    def _poner_armados(self, nuevo: dict | None) -> None:
        self.doc.armados = nuevo
        self.modificado = True
        self._avisar("archivo")
        self._avisar("armados")

    # --- Edificio: combinaciones y análisis modal (C4) -----------------------------
    @property
    def edificio(self) -> dict:
        """Datos de ``edificio.json`` (vacío si el edificio usa las combinaciones de la
        norma y la masa por defecto)."""
        return self.doc.edificio if self.doc.edificio is not None else formato.edificio.nuevo()

    def editar_edificio(
        self,
        nuevo: dict | None,
        descripcion: str = "Editar el cálculo del edificio",
        origen: str = PERSONA,
    ) -> None:
        """Reemplaza las combinaciones y los datos modales del edificio (``None`` vuelve
        a los de la norma). Lanza ``FormatoError`` si no son válidos. Se puede
        deshacer."""
        if nuevo is not None:
            formato.edificio.validar(nuevo)
        self._registrar("edificio", self.doc.edificio, nuevo, origen, descripcion)
        self._poner_edificio(nuevo)
        self._avisar("historial")

    def _texto_inestabilidad(self, e: InestabilidadError, nombres: list[str]) -> str:
        """El aviso de una combinación que supera la carga crítica con P-Δ, con el
        nombre corto de la combinación en vez de su índice en el motor."""
        k = re.search(r"combinación (\d+)", str(e))
        nombre = nombres[int(k.group(1))] if k and int(k.group(1)) < len(nombres) else None
        rotulo = self.rotulos_combinacion().get(nombre or "")
        cual = f"«{rotulo.corto} · {rotulo.nombre}»" if rotulo else "una combinación"
        return (
            f"Con segundo orden P-Δ, las cargas de {cual} superan la carga crítica de pandeo: "
            "la estructura no tiene equilibrio estable. Revisá la rigidez lateral, o apagá "
            "P-Δ para ver el primer orden."
        )

    @property
    def segundo_orden(self) -> bool:
        """Si las combinaciones del edificio se resuelven con segundo orden P-Δ
        (``edificio.json``, ``analisis.segundo_orden``)."""
        return formato.edificio.segundo_orden(self.edificio)

    def poner_segundo_orden(self, activo: bool) -> None:
        """Prende o apaga el segundo orden P-Δ del edificio. Se guarda en el proyecto, se
        puede deshacer y deja los resultados desactualizados hasta calcular de nuevo."""
        if activo == self.segundo_orden:
            return
        nuevo = formato.edificio.con_segundo_orden(self.edificio, activo)
        texto = "Prender" if activo else "Apagar"
        self.editar_edificio(nuevo or None, f"{texto} el segundo orden P-Δ")

    @property
    def sismo(self) -> dict | None:
        """Datos del sismo de diseño del edificio (``edificio.json`` → ``sismo``,
        ``docs/formato-nrv.md`` §4g), o ``None`` si no tiene."""
        return formato.edificio.sismo(self.edificio)

    def _poner_edificio(self, nuevo: dict | None) -> None:
        if formato.edificio.segundo_orden(nuevo or {}) != self.segundo_orden:
            self.edificio_al_dia = False
        # El sismo sale del cálculo: si cambian sus datos, los resultados vencen.
        if formato.edificio.sismo(nuevo or {}) != self.sismo:
            self.edificio_al_dia = False
        self.doc.edificio = nuevo
        self.modificado = True
        self._combinadas.clear()
        self._envolvente = None
        self.modal_edificio = None
        self.diseno_edificio_al_dia = False
        nombres = self.nombres_resultado()
        if self.combinacion and self.combinacion not in nombres:
            self.combinacion = nombres[0]
        self._avisar("archivo")
        self._avisar("resultados")

    def casos_edificio(self) -> list[str]:
        """Casos de carga del modelo generado desde el edificio: ``D`` y ``L`` y los de
        cubierta, nieve, empuje y viento que el edificio tenga
        (:func:`nervi.idealizacion.casos_de`)."""
        from .idealizacion import casos_de

        return casos_de(self.doc.fisico or {})

    def disenar_edificio(self) -> DisenoEdificio:
        """Dimensiona las vigas y las columnas del edificio (U7, experimental) con la
        norma, el acero y los criterios de :attr:`diseno` y devuelve
        :class:`nervi.design.edificio.DisenoEdificio`. Calcula si hace falta: si el
        último cálculo está al día y ya tiene la envolvente de las combinaciones
        vigentes, la usa sin resolver de nuevo. El diseño queda vencido cuando
        cambian el edificio, sus combinaciones o los datos de diseño. Lanza
        ``ValueError`` (proyecto sin edificio o norma sin diseño en Nervi) y lo mismo
        que :meth:`calcular_edificio`."""
        from .design import edificio as diseno_edificio
        from .fisico import ModeloFisico

        if not self.es_edificio:
            raise ValueError("el proyecto no tiene modelo físico")
        res = self.resultados_edificio
        vigente = (
            self.edificio_al_dia
            and res is not None
            and res.tiene_envolvente
            and self._mismas_combinaciones(res)
        )
        if not vigente:
            self.calcular_edificio()
            self._avisar("resultados")
            res = self.resultados_edificio
        if res is None:
            raise ValueError("el edificio no tiene resultados: calculalo primero")
        mf = ModeloFisico.desde_json(self.doc.fisico or {})
        # Con P-Δ prendido el diseño sigue sobre el análisis lineal y amplifica con δs
        # (ACI 318-19 §6.6.4.6, CIRSOC 201-2005 §10.13.4): usar los esfuerzos P-Δ
        # contaría el efecto dos veces.
        resultado = diseno_edificio.disenar(self.modelo_calculo(), _lineal(res), mf, self.diseno)
        if self.doc.diseno is None:
            # Desde que se diseña, los datos de diseño son parte del proyecto.
            self.doc.diseno = self.diseno
            self.modificado = True
            self._avisar("archivo")
        self.diseno_edificio = resultado
        self.diseno_edificio_al_dia = True
        self._avisar("diseno")
        return resultado

    def aplicar_solucion(self, solucion: Solucion) -> None:
        """Aplica una :class:`nervi.design.soluciones.Solucion` (la sección nueva de
        los elementos que no cumplían) en un solo paso de deshacer y dimensiona de
        nuevo. Excepción de la regla P6 aprobada el 16/12/2026: el único cambio del
        modelo que se hace desde la etapa Dimensionamiento."""
        from .design import soluciones
        from .fisico import ModeloFisico

        anterior = self.diseno_edificio
        if anterior is None:
            raise ValueError("dimensioná el edificio antes de aplicar una solución")
        mf = ModeloFisico.desde_json(self.fisico or {})
        nombres = ", ".join(
            str(mf.elemento(lista, i).get("nombre") or f"{lista[0].upper()}{i}")
            for lista, i in solucion.elementos
        )
        nuevo = soluciones.aplicar(
            self.fisico or {}, anterior, solucion.elementos, solucion.b, solucion.h
        )
        self.editar_fisico(nuevo, f"Sección {solucion.b / 10:g}x{solucion.h / 10:g} en {nombres}")
        self.disenar_edificio()

    def aplicar_resolver_todo(self, resultado: ResultadoTodo) -> None:
        """Aplica el :class:`nervi.design.soluciones.ResultadoTodo` de *Resolver todo*
        en un solo paso de deshacer y dimensiona de nuevo (misma excepción de P6
        que :meth:`aplicar_solucion`). No hace nada si no cambió ninguna sección."""
        if not resultado.cambios:
            return
        if self.diseno_edificio is None:
            raise ValueError("dimensioná el edificio antes de aplicar una solución")
        n = len(resultado.cambios)
        self.editar_fisico(
            resultado.fisico, f"Resolver todo: {n} cambio{'s' if n > 1 else ''} de sección"
        )
        self.disenar_edificio()

    def combinaciones_edificio(self) -> dict[str, dict[str, float]]:
        """Combinaciones del edificio: las propias de ``edificio.json`` si las tiene
        (las de resistencia y de servicio, en su orden) o, si no, las generadas con la
        norma de cargas del proyecto (``diseno.json`` → ``normas.cargas``) para los
        casos que tiene el edificio (:meth:`casos_edificio`; ver
        :func:`nervi.idealizacion.combinaciones`). Con :attr:`sismo`, cada una con el
        caso ``E`` queda en sus dos estados, ``(+E)`` y ``(-E)``
        (:func:`nervi.idealizacion.expandir_sismo`)."""
        propias = self.edificio.get("combinaciones")
        if propias is not None:
            definidas = {c["nombre"]: dict(c["factores"]) for c in propias}
        else:
            definidas = self.combinaciones_norma_edificio()
        from .idealizacion import expandir_sismo

        return expandir_sismo(definidas) if self.sismo is not None else definidas

    def rotulos_combinacion(self) -> dict[str, RotuloCombinacion]:
        """Rótulo corto de cada combinación del edificio, por su nombre."""
        return rotulos.combinaciones(
            self.combinaciones_edificio(), self.edificio.get("combinaciones") or ()
        )

    def rotulo_resultado(self) -> str:
        """Cómo se lee en las vistas y las tablas lo elegido en un edificio: «ELU 2 · 1,2 D
        + 1,6 L», «Envolvente ELU» o «D · Permanente»."""
        nombre = self.combinacion
        caso = rotulos.NOMBRES_CASO.get(nombre)
        if not nombre or caso:
            return f"{nombre} · {caso}" if caso else nombre
        r = self.rotulos_combinacion().get(nombre)
        texto = f"{r.corto} · {r.nombre}" if r is not None else nombre
        # Las combinaciones y sus envolventes van con P-Δ; los casos sueltos, no.
        res = self.resultados_edificio
        return f"{texto} · P-Δ" if res is not None and res.segundo_orden else texto

    def envolventes_edificio(self) -> dict[str, list[str]]:
        """Las envolventes que se pueden mostrar: la de las combinaciones de resistencia
        (ELU) y, si el edificio tiene propias de servicio, la de esas (ELS), con los
        nombres de sus combinaciones. Una combinación propia que se llame igual manda."""
        salida: dict[str, list[str]] = {}
        rotulos_comb = self.rotulos_combinacion()
        for estado, nombre in rotulos.ENVOLVENTES.items():
            de_estado = [n for n, r in rotulos_comb.items() if r.estado == estado]
            if de_estado and nombre not in rotulos_comb:
                salida[nombre] = de_estado
        return salida

    def combinaciones_norma_edificio(self) -> dict[str, dict[str, float]]:
        """Las combinaciones que genera la norma de cargas del proyecto para los casos
        del edificio, aunque el edificio tenga las suyas (para partir de ellas)."""
        from . import normas
        from .idealizacion import combinaciones

        casos = self.casos_edificio()
        datos = self.sismo
        # Con sismo, las combinaciones sísmicas de la norma, con su Ev y su redundancia.
        return combinaciones(
            normas.activas(self.diseno)["cargas"].id,
            [*casos, CASO_SISMO] if datos is not None else casos,
            sismo=datos,
        )

    def masa_edificio(self) -> dict[str, float]:
        """Factores de los casos que dan la masa del análisis modal del edificio: los
        de ``edificio.json`` o los de la norma de cargas del proyecto."""
        masa = self.edificio.get("modal", {}).get("masa")
        if masa is not None:
            return dict(masa)
        from . import normas
        from .idealizacion import masa_por_defecto

        return masa_por_defecto(normas.activas(self.diseno)["cargas"].id)

    def calcular_modal_edificio(self) -> ResultadosModal3D:
        """Análisis modal del modelo de cálculo generado, con la masa de
        :meth:`masa_edificio` y los modos de ``edificio.json`` (12 por omisión).
        Devuelve y guarda :class:`nervi.dinamica.ResultadosModal3D` en
        ``modal_edificio``. Lanza ``ValueError`` o ``MecanismoError``."""
        mc = self.modelo_calculo()
        n_modos = self.edificio.get("modal", {}).get("n_modos", 12)
        self.modal_edificio = mc.modal(self.masa_edificio(), n_modos)
        self._avisar("resultados")
        return self.modal_edificio

    def modelo_fisico(self) -> ModeloFisico:
        """Copia del modelo físico del edificio. ``ValueError`` si el proyecto es un
        pórtico plano (no tiene ``fisico``)."""
        from .fisico import ModeloFisico

        if self.fisico is None:
            raise ValueError("el proyecto no tiene modelo físico: es un pórtico plano")
        return ModeloFisico.desde_json(self.fisico)

    def resultado_edificio(self) -> ResultadoCaso3D | None:
        """Resultado del edificio (``ResultadoCaso3D``) en el caso o la combinación
        activa, si está al día. Con una envolvente es ``None``: no es un resultado, son
        dos curvas (:meth:`envolvente_edificio`)."""
        res = self.resultados_edificio
        if not self.edificio_al_dia or res is None or not self.combinacion:
            return None
        nombre = self.combinacion
        combinaciones = self.combinaciones_edificio()
        if nombre in combinaciones:
            # La resuelta en Rust junto con el modelo, si sigue siendo la misma.
            if nombre in res.combinaciones and res.factores(nombre) == combinaciones[nombre]:
                return res[nombre]
            if res.segundo_orden or CASO_SISMO in combinaciones[nombre]:
                # Con sismo tampoco: es una suma de valores absolutos.
                # En segundo orden no vale la superposición: hay que calcular de nuevo.
                return None
            if nombre not in self._combinadas:
                self._combinadas[nombre] = res.combinar(nombre, combinaciones[nombre])
            return self._combinadas[nombre]
        return res[nombre] if nombre in res.casos else None

    def envolvente_edificio(self) -> EnvolventeEdificio | None:
        """La envolvente que se ve, si es la elegida y los resultados están al día."""
        from .envolvente import EnvolventeEdificio

        nombre, grupos = self.combinacion, self.envolventes_edificio()
        res = self.resultados_edificio
        if not self.edificio_al_dia or res is None or nombre not in grupos:
            return None
        combinaciones = self.combinaciones_edificio()
        clave = (nombre, tuple(grupos[nombre]))
        if self._envolvente is not None and self._envolvente[0] == (clave, combinaciones):
            return self._envolvente[1]
        mc = self.modelo_calculo()
        if nombre not in res.grupos or not self._mismas_combinaciones(res):
            # Las combinaciones cambiaron después de calcular (la norma de cargas o las
            # propias): el modelo es el mismo y solo falta su envolvente.
            sismo = res.sismo[1] if res.sismo is not None else None
            if sismo is None and any(CASO_SISMO in f for f in combinaciones.values()):
                return None
            res = mc.resolver(
                combinaciones,
                envolvente=True,
                grupos=grupos,
                segundo_orden=res.segundo_orden,
                sismo=sismo,
            )
        env = EnvolventeEdificio(nombre, mc, res, grupos[nombre])
        self._envolvente = ((clave, combinaciones), env)
        return env

    def primer_orden_edificio(self) -> ResultadoCaso3D | EnvolventeEdificio | None:
        """Con P-Δ, lo que se ve (una combinación o una envolvente) resuelto en primer
        orden en el mismo cálculo, para comparar (:mod:`nervi.amplificacion`); ``None``
        sin segundo orden, en un caso suelto o sin resultados al día."""
        from .envolvente import EnvolventeEdificio

        env = self.envolvente_edificio()
        if env is not None:
            lineal = env.resultados.primer_orden
            if lineal is None:
                return None
            if self._envolvente_lineal is None or self._envolvente_lineal[0] is not env:
                mc = self.modelo_calculo()
                copia = EnvolventeEdificio(env.nombre, mc, lineal, env.combinaciones)
                self._envolvente_lineal = (env, copia)
            return self._envolvente_lineal[1]
        res = self.resultados_edificio
        actual = self.resultado_edificio()
        if actual is None or res is None or res.primer_orden is None:
            return None
        nombre = self.combinacion
        return res.primer_orden[nombre] if nombre in res.combinaciones else None

    def _mismas_combinaciones(self, res: Resultados3D) -> bool:
        """Si ``res`` se resolvió con las combinaciones que tiene hoy el edificio."""
        combinaciones = self.combinaciones_edificio()
        return list(res.combinaciones) == list(combinaciones) and all(
            res.factores(n) == f for n, f in combinaciones.items()
        )

    # --- Diseño --------------------------------------------------------------------
    @property
    def diseno(self) -> dict:
        """Datos de ``diseno.json`` (los de por defecto si el proyecto no tiene)."""
        return self.doc.diseno if self.doc.diseno is not None else formato.diseno.nuevo()

    def editar_diseno(
        self, nuevo: dict, origen: str = PERSONA, descripcion: str = "Editar el diseño"
    ) -> None:
        """Reemplaza los datos de diseño. Lanza ``FormatoError`` si no son válidos.
        Se puede deshacer."""
        formato.diseno.validar(nuevo)
        self._registrar("diseno", self.doc.diseno, nuevo, origen, descripcion)
        self._poner_diseno(nuevo)
        self._avisar("historial")

    def _poner_diseno(self, nuevo: dict | None) -> None:
        self.doc.diseno = nuevo
        self.modificado = True
        self.diseno_al_dia = False
        self.diseno_edificio_al_dia = False
        self._avisar("archivo")
        self._avisar("diseno")

    def _resolver_con_combinaciones(self) -> tuple[Modelo, Resultados, Indices]:
        m = self.modelo
        modelo, indices = formato.construir_modelo(m)
        combinaciones = {c["nombre"]: c["factores"] for c in m.get("combinaciones", [])}
        return modelo, modelo.resolver(combinaciones=combinaciones or None), indices

    def disenar(self) -> list:
        """Diseña todas las barras (``nervi.design.proyecto``). Calcula si hace falta.

        Lanza ``ValueError`` si no hay combinaciones, y lo mismo que :meth:`calcular`."""
        from .design import proyecto as diseno_proyecto

        if not self.al_dia:
            self.calcular()
        _modelo, res, indices = self._resolver_con_combinaciones()
        resultados = diseno_proyecto.disenar(self.modelo, self.diseno, res, indices)
        if self.doc.diseno is None:
            # Desde que se diseña, los datos de diseño son parte del proyecto.
            self.doc.diseno = self.diseno
            self.modificado = True
            self._avisar("archivo")
        self.resultados_diseno = resultados
        self.diseno_al_dia = True
        self._avisar("diseno")
        return resultados

    def resultado_diseno(self, barra: int) -> ResultadoElemento | None:
        """Resultado de diseño de la barra ``barra`` (id), si está al día."""
        if not self.diseno_al_dia or not self.resultados_diseno:
            return None
        return next((r for r in self.resultados_diseno if r.elemento.barra == barra), None)

    def _datos_caratula(self, datos_proyecto: dict[str, str] | None) -> dict[str, str]:
        datos = {"Proyecto": self.ruta.stem if self.ruta else "Sin título"}
        datos.update(formato.proyecto.para_caratula(self.doc.proyecto))
        datos.update(datos_proyecto or {})
        return datos

    def memoria(
        self, datos_proyecto: dict[str, str] | None = None, completa: bool = False
    ) -> Memoria:
        """Memoria de cálculo (``nervi.memoria.Memoria``) del proyecto abierto, sin los
        capítulos de :attr:`capitulos_excluidos` (con ``completa=True``, con todos). En
        un edificio, la de :func:`nervi.memoria.edificio.memoria_edificio`; en una
        estructura de barras, la del pórtico plano con los ``id`` de nudos y barras que
        ve el usuario. Calcula y dimensiona si hace falta."""
        excluir = [] if completa else self.capitulos_excluidos
        if self.es_edificio:
            return self._memoria_edificio(datos_proyecto, excluir)
        doc = self._memoria_portico(datos_proyecto)
        if excluir:
            from .memoria import CAPITULOS

            titulos = {CAPITULOS[k] for k in excluir if k in CAPITULOS}
            if "diseno" in excluir:
                titulos.add("Diseño de hormigón armado")
            if "dinamica" in excluir:
                titulos.add("Análisis dinámico")
            doc.capitulos = [c for c in doc.capitulos if c.titulo not in titulos]
        return doc

    def capitulos_memoria(self) -> list[tuple[str, str, list[str]]]:
        """``(clave, título, subcapítulos)`` de cada capítulo que puede llevar la memoria
        del proyecto, en orden, para la etapa *Memoria*. No calcula nada."""
        from .memoria import CAPITULOS

        if self.es_edificio:
            from .memoria.edificio import CAPITULOS_EDIFICIO, SUBCAPITULOS

            return [(k, t, list(SUBCAPITULOS.get(k, ()))) for k, t in CAPITULOS_EDIFICIO.items()]
        salida: list[tuple[str, str, list[str]]] = [(k, t, []) for k, t in CAPITULOS.items()]
        if self.doc.dinamica is not None:
            salida.append(("dinamica", "Análisis dinámico", []))
        if self.doc.diseno is not None:
            salida.append(("diseno", "Diseño de hormigón armado", []))
        return salida

    def _memoria_edificio(
        self, datos_proyecto: dict[str, str] | None, excluir: list[str]
    ) -> Memoria:
        from . import normas
        from .design.proyecto import aviso_experimental
        from .fisico import ModeloFisico
        from .memoria.edificio import Normas, memoria_edificio

        diseno = None
        if "dimensionamiento" not in excluir:
            # Dimensiona si hace falta; eso deja también el cálculo al día con la
            # envolvente, que usan los diagramas por pórtico.
            diseno = (
                self.diseno_edificio
                if self.diseno_edificio_al_dia and self.diseno_edificio is not None
                else self.disenar_edificio()
            )
        res = self.resultados_edificio
        combinaciones = self.combinaciones_edificio()
        vigente = (
            self.edificio_al_dia
            and res is not None
            and res.tiene_envolvente
            and self._mismas_combinaciones(res)
        )
        if not vigente:
            self.calcular_edificio()
            res = self.resultados_edificio
        if res is None:
            raise ValueError("el edificio no tiene resultados")
        activas = normas.activas(self.diseno)
        return memoria_edificio(
            ModeloFisico.desde_json(self.doc.fisico or {}),
            self.modelo_calculo(),
            # La memoria documenta el análisis lineal con que se dimensiona.
            _lineal(res),
            combinaciones,
            Normas(activas["cargas"].titulo, activas["hormigon"].titulo),
            diseno=diseno,
            aviso_diseno=aviso_experimental(activas["hormigon"].id),
            datos_proyecto=self._datos_caratula(datos_proyecto),
            excluir=excluir,
        )

    def _memoria_portico(self, datos_proyecto: dict[str, str] | None = None) -> Memoria:
        from .memoria import memoria_de_calculo

        if not self.al_dia or self.resultados is None or self.indices is None:
            self.calcular()
        m = self.modelo
        modelo, res, indices = self._resolver_con_combinaciones()
        datos = self._datos_caratula(datos_proyecto)
        u = m["unidades"]
        doc = memoria_de_calculo(
            modelo,
            res,
            datos_proyecto=datos,
            fuerza=u["fuerza"],
            longitud=u["longitud"],
            nombres_nudos=lambda k: f"N{indices.id_nudo(k)}",
            nombres_barras=lambda k: f"B{indices.id_barra(k)}",
        )
        # Si el proyecto tiene datos de diseño, la memoria suma su capítulo.
        if self.doc.diseno is not None and res.combinaciones:
            from .design import proyecto as diseno_proyecto

            diseno = (
                self.resultados_diseno
                if self.diseno_al_dia and self.resultados_diseno is not None
                else self.disenar()
            )
            doc.agregar(diseno_proyecto.capitulo_memoria(diseno, self.diseno))
            doc.avisos.append(
                diseno_proyecto.aviso_experimental(diseno_proyecto.norma_hormigon(self.diseno).id)
            )
            doc.normas.append(diseno_proyecto.norma_hormigon(self.diseno).titulo)
        # Si el proyecto tiene datos de dinámica con masa, suma el análisis dinámico.
        if self.doc.dinamica is not None and any(self.dinamica["masas"]["casos"].values()):
            from .memoria.dinamica import capitulo_dinamica

            din = (
                self.resultados_dinamica
                if self.dinamica_al_dia and self.resultados_dinamica is not None
                else self.analizar_dinamica()
            )
            capitulo = capitulo_dinamica(
                modelo,
                din.modal,
                self.dinamica,
                din.espectros,
                din.gravedad,
                fuerza=u["fuerza"],
                longitud=u["longitud"],
                nombre_nudo=lambda k: f"N{indices.id_nudo(k)}",
                nombre_barra=lambda k: f"B{indices.id_barra(k)}",
            )
            doc.agregar(capitulo, antes_de="Diseño")
        return doc

    # --- Deshacer, rehacer y propuestas ------------------------------------------------
    def _registrar(
        self, parte: str, antes: dict | None, despues: dict | None, origen: str, descripcion: str
    ) -> None:
        if not isinstance(origen, str) or not origen.strip():
            raise ValueError("el origen de un cambio tiene que ser un texto no vacío")
        # Las copias guardadas no se tocan nunca: al restaurar se copian de nuevo.
        if parte in self._ultimo and self._ultimo[parte] == antes:
            antes = self._ultimo[parte]
        else:
            antes = copy.deepcopy(antes)
        despues = copy.deepcopy(despues)
        self._ultimo[parte] = despues
        cambio = Cambio(parte, antes, despues, origen, descripcion)
        self._deshacer.append(cambio)
        del self._deshacer[:-LIMITE_DESHACER]
        self._rehacer.clear()
        if origen != PERSONA:
            self._anotar("aplicar", cambio)

    @property
    def puede_deshacer(self) -> bool:
        return bool(self._deshacer)

    @property
    def puede_rehacer(self) -> bool:
        return bool(self._rehacer)

    @property
    def que_deshacer(self) -> str | None:
        """Descripción del cambio que desharía :meth:`deshacer` (``None`` si no hay)."""
        return self._deshacer[-1].descripcion if self._deshacer else None

    @property
    def que_rehacer(self) -> str | None:
        return self._rehacer[-1].descripcion if self._rehacer else None

    def deshacer(self) -> Cambio | None:
        """Vuelve la parte que tocó el último cambio a como estaba. Devuelve el
        cambio deshecho (``None`` si no había nada)."""
        if not self._deshacer:
            return None
        cambio = self._deshacer.pop()
        self._rehacer.append(cambio)
        self._restaurar(cambio.parte, cambio.antes)
        if cambio.origen != PERSONA:
            self._anotar("deshacer", cambio)
        self._avisar("historial")
        return cambio

    def rehacer(self) -> Cambio | None:
        """Vuelve a aplicar el último cambio deshecho."""
        if not self._rehacer:
            return None
        cambio = self._rehacer.pop()
        self._deshacer.append(cambio)
        self._restaurar(cambio.parte, cambio.despues)
        if cambio.origen != PERSONA:
            self._anotar("rehacer", cambio)
        self._avisar("historial")
        return cambio

    def _restaurar(self, parte: str, valor: dict | None) -> None:
        self._ultimo[parte] = valor
        valor = copy.deepcopy(valor)
        if parte == "modelo":
            if valor is None:
                raise ValueError("un proyecto siempre tiene modelo.json")
            self._poner_modelo(valor)
        elif parte == "diseno":
            self._poner_diseno(valor)
        elif parte == "fisico":
            self._poner_fisico(valor)
        elif parte == "edificio":
            self._poner_edificio(valor)
        elif parte == "calco":
            self._poner_calco(valor)
        elif parte == "armados":
            self._poner_armados(valor)
        else:
            self._poner_dinamica(valor)

    def _anotar(self, accion: str, cambio: Cambio) -> None:
        """Agrega el cambio al módulo ``historial`` del ``.nrv``."""
        from .resultados import huella

        if self.doc.historial is None:
            self.doc.historial = formato.historial.nuevo()
        antes, despues = (
            (cambio.antes, cambio.despues)
            if accion != "deshacer"
            else (cambio.despues, cambio.antes)
        )
        resumen = (
            resumir_parte(cambio.parte, antes, despues)
            if cambio.parte in ("modelo", "fisico")
            else [f"Cambia los datos de {cambio.parte}"]
        )
        cambios = self.doc.historial["cambios"]
        cambios.append(
            {
                "fecha": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "accion": accion,
                "parte": cambio.parte,
                "origen": cambio.origen,
                "descripcion": cambio.descripcion,
                "resumen": resumen,
                "huella_antes": huella(antes if antes is not None else {}),
                "huella_despues": huella(despues if despues is not None else {}),
            }
        )
        del cambios[: -formato.historial.MAX_CAMBIOS]
        self.modificado = True

    def datos_parte(self, parte: str) -> dict | None:
        """Los datos guardados de una parte de :data:`PARTES_PROPONIBLES` (``None`` si
        el proyecto no la tiene)."""
        if parte not in PARTES_PROPONIBLES:
            raise ValueError(
                f"parte desconocida: {parte!r}; válidas {', '.join(PARTES_PROPONIBLES)}"
            )
        return {
            "modelo": self.doc.modelo,
            "fisico": self.doc.fisico,
            "diseno": self.doc.diseno,
            "edificio": self.doc.edificio,
            "dinamica": self.doc.dinamica,
        }[parte]

    def validar_parte(self, parte: str, datos: dict) -> None:
        """Comprueba que ``datos`` sirvan para la ``parte`` en este proyecto. Lanza
        ``FormatoError`` si no son válidos y ``ValueError`` si la parte no corresponde
        al tipo de proyecto (Idea 10: en un edificio el modelo de barras se genera; en
        una estructura de barras no hay edificio)."""
        self.datos_parte(parte)
        if parte == "modelo" and self.es_edificio:
            raise ValueError(
                "el proyecto es un edificio: su modelo de cálculo se genera desde el modelo "
                "físico y no admite cambios de nudos y barras"
            )
        if parte in ("fisico", "edificio") and not self.es_edificio:
            raise ValueError(
                "el proyecto es una estructura de barras: no tiene modelo físico ni cálculo "
                "de edificio"
            )
        if not isinstance(datos, dict):
            raise ValueError(f"los datos de {parte} tienen que ser un objeto")
        validar = {
            "modelo": formato.validar,
            "fisico": formato.fisico.validar,
            "diseno": formato.diseno.validar,
            "edificio": formato.edificio.validar,
            "dinamica": formato.dinamica.validar,
        }[parte]
        validar(datos)

    def editar_parte(self, parte: str, datos: dict, origen: str, descripcion: str) -> None:
        """Reemplaza una parte de :data:`PARTES_PROPONIBLES` con ``datos`` validados,
        como una edición más (se puede deshacer). Si ``origen`` no es la persona, el
        cambio queda en el historial del ``.nrv``."""
        self.validar_parte(parte, datos)
        if parte == "modelo":
            self.editar(datos, origen=origen, descripcion=descripcion)
        elif parte == "fisico":
            self.editar_fisico(datos, descripcion, origen)
        elif parte == "diseno":
            self.editar_diseno(datos, origen, descripcion)
        elif parte == "edificio":
            self.editar_edificio(datos, descripcion, origen)
        else:
            self.editar_dinamica(datos, origen, descripcion)

    def proponer(
        self, nuevo: dict, origen: str, descripcion: str = "", parte: str = "modelo"
    ) -> Propuesta:
        """Deja pendiente un cambio de una parte del proyecto (por omisión el modelo de
        barras) para que la persona lo revise.

        No cambia el proyecto. Lanza ``FormatoError`` si los datos propuestos no son
        válidos y ``ValueError`` si ``origen`` está vacío o es la persona, o si la
        parte no corresponde al tipo de proyecto."""
        from .resultados import huella

        if not isinstance(origen, str) or not origen.strip() or origen == PERSONA:
            raise ValueError("una propuesta tiene que decir de dónde viene (no de la persona)")
        self.validar_parte(parte, nuevo)
        actual = self.datos_parte(parte)
        propuesta = Propuesta(
            next(self._ids_propuesta),
            origen,
            descripcion,
            copy.deepcopy(nuevo),
            huella(actual if actual is not None else {}),
            resumir_parte(parte, actual, nuevo),
            parte,
        )
        self.propuestas.append(propuesta)
        self._avisar("historial")
        return propuesta

    def _propuesta(self, id: int) -> Propuesta:
        for p in self.propuestas:
            if p.id == id:
                return p
        raise KeyError(f"no hay una propuesta pendiente con id {id}")

    def aplicar(self, id: int) -> None:
        """Aplica la propuesta pendiente ``id``: es la persona la que decide.

        Lanza ``ValueError`` si la parte cambió desde que se hizo la propuesta
        (habría que pedirla de nuevo) y ``KeyError`` si no existe."""
        from .resultados import huella

        p = self._propuesta(id)
        actual = self.datos_parte(p.parte)
        if huella(actual if actual is not None else {}) != p.base:
            que = "El modelo" if p.parte == "modelo" else "El proyecto"
            raise ValueError(
                f"{que} cambió desde que se hizo esta propuesta; hay que pedirla de nuevo."
            )
        self.propuestas.remove(p)
        self.editar_parte(p.parte, copy.deepcopy(p.datos), p.origen, p.descripcion)

    def descartar(self, id: int) -> None:
        """Descarta la propuesta pendiente ``id`` sin cambiar nada."""
        self.propuestas.remove(self._propuesta(id))
        self._avisar("historial")

    def resultados_completos(self) -> dict:
        """Todos los resultados a precisión completa, sin redondear
        (``nervi.resultados.exportar``). Calcula si hace falta."""
        from . import resultados

        return resultados.exportar(self)

    def exportar_resultados(self, ruta: str | Path) -> Path:
        """Escribe :meth:`resultados_completos` en un JSON (``nervi-resultados``)."""
        from . import resultados

        ruta = Path(ruta)
        resultados.guardar(resultados.exportar(self), ruta)
        return ruta

    def elegir_combinacion(self, nombre: str) -> None:
        if nombre != self.combinacion:
            self.combinacion = nombre
            self._avisar("resultados")


def _lineal(res: Resultados3D) -> Resultados3D:
    """Los resultados lineales: los mismos o, si se resolvió con P-Δ, su primer orden."""
    return res.primer_orden if res.primer_orden is not None else res


def _inestabilidad(e: MecanismoError, indices: formato.modelo.Indices) -> Inestabilidad:
    """Traduce los índices del motor que trae ``MecanismoError`` a ``id`` de nudos."""
    a_id = {k: i for i, k in indices.nudos.items()}
    nudo = getattr(e, "nudo", None)
    nudos = {
        a_id[n] for modo in (getattr(e, "modos", None) or []) for n, _g, _v in modo if n in a_id
    }
    if nudo is not None and nudo in a_id:
        nudo = a_id[nudo]
        nudos.add(nudo)
    else:
        nudo = None
    return Inestabilidad(
        nudo, getattr(e, "gdl", None) if nudo is not None else None, frozenset(nudos)
    )
