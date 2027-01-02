# SPDX-License-Identifier: GPL-3.0-or-later
"""Herramientas sobre un proyecto, para agentes de IA.

Son funciones comunes de Python sobre :class:`nervi.proyecto.Proyecto`: el servidor
MCP (:mod:`nervi.ia.servidor`) las publica tal cual, y se pueden usar y probar sin
MCP. Todo lo que devuelven es JSON (diccionarios, listas, textos y números) y cada
número es el ``float64`` del motor, sin redondear.

Nudos y barras se nombran con los ``id`` de ``modelo.json`` (``N3``, ``B2``); las
herramientas aceptan el número solo (``3``) o con su letra (``"N3"``). Los
elementos del edificio se nombran por su ``id`` o su nombre (``"C1"``, ``"V2"``).

Hay tres fuentes:

* :class:`FuenteArchivo`, un ``.nrv`` de solo lectura (``nervi-mcp proyecto.nrv``).
* :class:`FuenteProyecto`, la ventana abierta («Conectar con mi IA»). Las consultas
  trabajan sobre una copia del proyecto, así que calcular, diseñar o analizar para
  responder no toca lo que ve la persona. Las herramientas de edición
  (:data:`NOMBRES_EDICION`) y las de la ventana (:data:`NOMBRES_VENTANA`) dejan
  **propuestas** que la persona aplica o descarta.
* :class:`FuenteTrabajo`, el proyecto propio del agente (``nervi-mcp --editar``):
  las herramientas de edición cambian ese proyecto directamente, cada cambio se
  puede deshacer y queda en el historial del ``.nrv`` con su origen, y
  :data:`NOMBRES_TRABAJO` crean, abren y guardan proyectos.

Todo cálculo (análisis, envolventes, modos, diseño) lo hace el motor en Rust por
la misma API que usa la interfaz; aquí solo se arman los pedidos y las respuestas.

>>> from nervi.proyecto import Proyecto, documento_ejemplo
>>> h = Herramientas(FuenteProyecto(Proyecto(documento_ejemplo())))
>>> h.resumen_proyecto()["cantidades"]
{'nudos': 4, 'barras': 3, 'apoyos': 2, 'casos': 3, 'combinaciones': 3}
"""

from __future__ import annotations

import copy
import math
import os
import warnings
from pathlib import Path
from typing import TYPE_CHECKING, Any

import numpy as np

from .. import CondicionamientoError, InestabilidadError, MecanismoError, formato
from ..proyecto import PARTES_PROPONIBLES, Proyecto, resumir_parte
from . import operaciones as ops

if TYPE_CHECKING:
    from collections.abc import Iterable

    from numpy.typing import ArrayLike

    from ..design.edificio import DisenoEdificio, TramoColumnaDiseno
    from ..fisico import ModeloFisico
    from ..formato.modelo import Indices
    from ..idealizacion import ModeloCalculo
    from ..modelo import ResultadoCaso, Resultados
    from ..modelo3d import ResultadoCaso3D, Resultados3D

#: Orden de las componentes que devuelven las herramientas.
COMPONENTES_NUDO = ("ux", "uy", "rz")
COMPONENTES_REACCION = ("Rx", "Ry", "Mz")
#: Reacciones de un apoyo del edificio (ejes globales).
COMPONENTES_REACCION_3D = ("Rx", "Ry", "Rz", "Mx", "My", "Mz")
COMPONENTES_EXTREMO = ("N_i", "V_i", "M_i", "N_j", "V_j", "M_j")
ESFUERZOS = ("N", "V", "M")

#: De qué carga del edificio sale un caso que no viene del reparto de las losas
#: (:data:`nervi.idealizacion.CASOS` da los demás).
ORIGEN_CASO = {"H": ("empuje de muros",), "Wx": ("viento de pisos",), "Wy": ("viento de pisos",)}

#: Origen de las propuestas que llegan por MCP (``Proyecto.proponer``).
ORIGEN = "ia: agente MCP"


class ErrorConsulta(ValueError):
    """La consulta no se puede responder (un id que no existe, falta calcular algo)."""


class FuenteProyecto:
    """Un proyecto abierto (el de la ventana). Las consultas usan una copia, que se
    renueva cuando cambian el modelo, el diseño o la dinámica; ``vivo`` es el
    proyecto mismo, para leer la selección y dejar propuestas."""

    def __init__(self, proyecto: Proyecto) -> None:
        self.vivo = proyecto
        self._copia: tuple | None = None

    @property
    def descripcion(self) -> str:
        return self.vivo.titulo

    def proyecto(self) -> Proyecto:
        from ..resultados import huella

        doc = self.vivo.doc
        clave = tuple(
            huella(x) if x is not None else None
            for x in (doc.modelo, doc.diseno, doc.dinamica, doc.fisico, doc.edificio)
        )
        if self._copia is None or self._copia[0] != clave:
            self._copia = (clave, Proyecto(copy.deepcopy(doc)))
        return self._copia[1]


class FuenteArchivo:
    """Un ``.nrv`` en disco, de solo lectura. Si la persona lo vuelve a guardar, la
    siguiente consulta lo abre de nuevo, así el agente ve siempre lo guardado."""

    def __init__(self, ruta: str | os.PathLike) -> None:
        self.ruta = Path(ruta)
        self._proyecto: Proyecto | None = None
        self._marca: tuple[int, int] | None = None

    @property
    def descripcion(self) -> str:
        return str(self.ruta)

    def proyecto(self) -> Proyecto:
        try:
            st = self.ruta.stat()
        except OSError as e:
            raise ErrorConsulta(f"No se puede leer {self.ruta}: {e.strerror}.") from None
        marca = (st.st_mtime_ns, st.st_size)
        if self._proyecto is None or marca != self._marca:
            p = Proyecto()
            try:
                p.abrir(self.ruta)
            except formato.FormatoError as e:
                raise ErrorConsulta(f"No se pudo abrir {self.ruta.name}: {e}") from None
            self._proyecto, self._marca = p, marca
        return self._proyecto


class FuenteTrabajo:
    """El proyecto propio del agente (``nervi-mcp --editar``): un proyecto nuevo o
    abierto desde un ``.nrv``, que las herramientas de edición cambian directamente.
    Cada cambio se puede deshacer y queda en el historial del ``.nrv``; el archivo
    solo cambia con ``guardar_proyecto``."""

    def __init__(self, ruta: str | os.PathLike | None = None, tipo: str = "edificio") -> None:
        self.vivo = Proyecto(formato.Documento.nuevo(tipo))
        if ruta is not None:
            try:
                self.vivo.abrir(Path(ruta).expanduser())
            except OSError as e:
                raise ErrorConsulta(f"No se puede leer {ruta}: {e.strerror}.") from None
            except formato.FormatoError as e:
                raise ErrorConsulta(f"No se pudo abrir {Path(ruta).name}: {e}") from None

    @property
    def descripcion(self) -> str:
        p = self.vivo
        nombre = str(p.ruta) if p.ruta else "proyecto nuevo sin guardar"
        return nombre + (" (con cambios sin guardar)" if p.modificado else "")

    def proyecto(self) -> Proyecto:
        return self.vivo


def codigo_elemento(lista: str, el: dict) -> str:
    """Cómo se nombra un elemento del edificio, igual que en la interfaz: su nombre o,
    si no tiene, la letra de su lista y su ``id`` (``C3``, ``V2``, ``M1``)."""
    from ..proyecto import codigo_elemento as codigo

    return codigo(lista, el)


def _id(valor: int | str, letra: str) -> int:
    """``3``, ``"3"`` o ``"N3"`` → ``3``."""
    if isinstance(valor, bool):
        raise ErrorConsulta(f"{valor!r} no es un id de {'nudo' if letra == 'N' else 'barra'}")
    if isinstance(valor, int):
        return valor
    texto = str(valor).strip().upper()
    if texto.startswith(letra):
        texto = texto[1:]
    try:
        return int(texto)
    except ValueError:
        raise ErrorConsulta(
            f"{valor!r} no es un id de {'nudo' if letra == 'N' else 'barra'} "
            f"(se escribe {letra}3 o 3)"
        ) from None


def _cita(norma: str, tipo: str) -> str | None:
    """Dónde define la norma de cargas ``norma`` el caso o las combinaciones ``tipo``
    (``"ASCE 7-16 §4.3"``); ``None`` si su módulo no lo dice."""
    from .. import normas

    cita = normas.cita_caso(norma, tipo)
    return f"{norma} {cita}" if cita else None


def _lista(a: ArrayLike) -> list:
    return np.asarray(a, dtype=np.float64).tolist()


def _por_componente(valores: Iterable[float], nombres: Iterable[str]) -> dict[str, float]:
    return {n: float(v) for n, v in zip(nombres, valores, strict=True)}


def _tramo_columna(t: TramoColumnaDiseno, pisos: dict[int, str], secciones: dict[int, str]) -> dict:
    """Un tramo de columna del edificio a JSON: la armadura elegida, lo que manda y
    las verificaciones, sin redondear. No lleva cada solicitación verificada (son
    todas las estaciones de todas las combinaciones): manda la ``critica``."""
    salida: dict[str, Any] = {
        "barra": t.barra,
        "desde": {"id": t.desde, "nombre": pisos.get(t.desde, str(t.desde))},
        "hasta": {"id": t.hasta, "nombre": pisos.get(t.hasta, str(t.hasta))},
        "seccion": {"id": t.seccion, "nombre": secciones.get(t.seccion, str(t.seccion))},
        "dimensiones": ops.a_json(t.dimensiones),
        "estado": t.estado,
        "relacion": ops.a_json(t.relacion),
        "armadura": None,
        "verificaciones": ops.a_json(t.verificaciones),
        "mensajes": list(t.mensajes),
    }
    d = t.diseno
    if d is not None:
        s = d.seccion
        diametros = s.barras[:, 2]
        salida["armadura"] = {
            "descripcion": s.descripcion,
            "barras": [
                {"cantidad": int(np.count_nonzero(diametros == x)), "diametro": float(x)}
                for x in sorted({float(x) for x in diametros}, reverse=True)
            ],
            "Ast": s.Ast,
            "cuantia": s.cuantia,
            "recubrimiento": s.recubrimiento,
            "d_estribo": s.d_estribo,
        }
        salida["axial"] = ops.a_json(d.axial)
        salida["critica"] = ops.a_json(d.critica)
        salida["esbeltez"] = ops.a_json(d.esbeltez.get(d.critica.combinacion, {}))
        salida["solicitaciones_verificadas"] = len(d.demandas)
    return salida


Fuente = FuenteProyecto | FuenteArchivo | FuenteTrabajo


class Herramientas:
    """Herramientas sobre el proyecto que da ``fuente``."""

    def __init__(self, fuente: Fuente, origen: str = ORIGEN) -> None:
        self.fuente = fuente
        self.origen = origen
        self._cache: tuple | None = None
        self._cache_edificio: tuple | None = None
        self._cache_p_delta: tuple | None = None

    @property
    def nombres(self) -> tuple[str, ...]:
        """Herramientas disponibles con esta fuente."""
        return nombres_de(self.fuente)

    def ejecutar(self, nombre: str, argumentos: dict | None = None) -> object:
        """Llama a la herramienta ``nombre`` con ``argumentos`` (lo que llega por el
        canal de la ventana). Lanza :class:`ErrorConsulta` si no existe o si los
        argumentos no corresponden."""
        if nombre not in self.nombres:
            raise ErrorConsulta(f"No hay una herramienta {nombre!r}.")
        if argumentos is None:
            argumentos = {}
        if not isinstance(argumentos, dict):
            raise ErrorConsulta("Los argumentos tienen que ser un objeto.")
        try:
            return getattr(self, nombre)(**argumentos)
        except TypeError as e:
            raise ErrorConsulta(f"Argumentos que no corresponden a {nombre}: {e}") from None

    # --- Acceso al proyecto y a sus resultados ---------------------------------------
    def _proyecto(self) -> Proyecto:
        return self.fuente.proyecto()

    def _resuelto(self) -> tuple[Proyecto, Resultados, Indices]:
        """``(proyecto, Resultados con combinaciones, Indices)``, calculado si hace falta."""
        from ..resultados import huella

        p = self._proyecto()
        clave = (id(p), huella(p.modelo))
        if self._cache is not None and self._cache[0] == clave:
            return p, *self._cache[1:]
        try:
            _modelo, res, indices = p._resolver_con_combinaciones()
        except MecanismoError as e:
            try:
                p.calcular()
            except MecanismoError:
                pass
            texto = p.inestabilidad.texto() if p.inestabilidad else str(e)
            raise ErrorConsulta(f"El modelo no se puede calcular. {texto}") from None
        except (formato.FormatoError, ValueError) as e:
            raise ErrorConsulta(f"El modelo tiene un error: {e}") from None
        self._cache = (clave, res, indices)
        return p, res, indices

    def _resultado(self, res: Resultados, nombre: str) -> ResultadoCaso:
        if nombre not in res.casos and nombre not in res.combinaciones:
            raise ErrorConsulta(
                f"No hay un caso ni una combinación {nombre!r}. Hay: "
                + ", ".join([*res.combinaciones, *res.casos])
                + "."
            )
        return res[nombre]

    def _indice_nudo(self, indices: Indices, nudo: int | str) -> tuple[int, int]:
        n = _id(nudo, "N")
        if n not in indices.nudos:
            raise ErrorConsulta(
                f"No existe el nudo N{n}. Nudos: " + ", ".join(f"N{k}" for k in indices.nudos)
            )
        return n, indices.nudos[n]

    def _indice_barra(self, indices: Indices, barra: int | str) -> tuple[int, int]:
        b = _id(barra, "B")
        if b not in indices.barras:
            raise ErrorConsulta(
                f"No existe la barra B{b}. Barras: " + ", ".join(f"B{k}" for k in indices.barras)
            )
        return b, indices.barras[b]

    # --- Herramientas ------------------------------------------------------------------
    def resumen_proyecto(self) -> dict:
        """Qué hay en el proyecto: unidades, cantidades, casos, combinaciones, apoyos,
        si tiene datos de diseño y de dinámica, y la revisión del modelo."""
        from ..resultados import huella

        p = self._proyecto()
        m = p.modelo
        return {
            "proyecto": self.fuente.descripcion,
            "unidades": dict(m["unidades"]),
            "cantidades": {
                "nudos": len(m["nudos"]),
                "barras": len(m["barras"]),
                "apoyos": len(m.get("apoyos", [])),
                "casos": len(m["casos"]),
                "combinaciones": len(m.get("combinaciones", [])),
            },
            "casos": [c["nombre"] for c in m["casos"]],
            "combinaciones": {c["nombre"]: c["factores"] for c in m.get("combinaciones", [])},
            "apoyos": [
                {"nudo": f"N{a['nudo']}", **{g: bool(a.get(g, False)) for g in COMPONENTES_NUDO}}
                for a in m.get("apoyos", [])
            ],
            "tiene_datos_de_diseno": p.doc.diseno is not None,
            "tiene_datos_de_dinamica": p.doc.dinamica is not None,
            "revision": [{"nivel": a.nivel, "texto": a.texto} for a in p.revisar()],
            "huella_modelo": huella(m),
        }

    def leer_modelo(self) -> dict:
        """El ``modelo.json`` completo (nudos, barras, apoyos, cargas, casos y
        combinaciones). Formato en ``docs/formato-nrv.md`` §4."""
        return self._proyecto().copia_modelo()

    def revisar_modelo(self) -> list[dict]:
        """Avisos de la revisión del modelo, los mismos del panel de la interfaz."""
        return [{"nivel": a.nivel, "texto": a.texto} for a in self._proyecto().revisar()]

    def listar_resultados(self) -> dict:
        """Nombres de los casos de carga y de las combinaciones calculadas."""
        _p, res, _i = self._resuelto()
        return {"casos": res.casos, "combinaciones": res.combinaciones}

    def leer_nudo(self, nudo: int | str, resultado: str | None = None) -> dict:
        """Desplazamientos ``[ux, uy, rz]`` del nudo y, si tiene apoyo, reacciones
        ``[Rx, Ry, Mz]`` (ejes globales). Sin ``resultado``, para todos los casos y
        combinaciones."""
        p, res, indices = self._resuelto()
        n, k = self._indice_nudo(indices, nudo)
        apoyado = any(a["nudo"] == n for a in p.modelo.get("apoyos", []))
        nombres = [resultado] if resultado else [*res.combinaciones, *res.casos]
        salida = {}
        for nombre in nombres:
            r = self._resultado(res, nombre)
            fila = {"desplazamientos": _por_componente(r.desplazamientos[k], COMPONENTES_NUDO)}
            if apoyado:
                fila["reacciones"] = _por_componente(r.reacciones[k], COMPONENTES_REACCION)
            salida[nombre] = fila
        return {"nudo": f"N{n}", "unidades": dict(p.modelo["unidades"]), "resultados": salida}

    def leer_barra(self, barra: int | str, resultado: str) -> dict:
        """Fuerzas de extremo (ejes locales) y diagramas N, V, M y deformada local de la
        barra en un caso o combinación, por estación, con el máximo y el mínimo de N, V
        y M y dónde ocurren. Las estaciones incluyen los puntos de carga y los de
        cortante nulo, así que el extremo de M está entre ellas."""
        p, res, indices = self._resuelto()
        b, k = self._indice_barra(indices, barra)
        r = self._resultado(res, resultado)
        diagrama = r.diagrama(k)
        x = diagrama["x"]
        extremos = {}
        for c in ESFUERZOS:
            v = diagrama[c]
            imax, imin = int(np.argmax(v)), int(np.argmin(v))
            extremos[c] = {
                "max": float(v[imax]),
                "x_max": float(x[imax]),
                "min": float(v[imin]),
                "x_min": float(x[imin]),
            }
        return {
            "barra": f"B{b}",
            "resultado": resultado,
            "longitud": float(x[-1]),
            "unidades": dict(p.modelo["unidades"]),
            "fuerzas_extremo": _por_componente(r.fuerzas_extremo[k], COMPONENTES_EXTREMO),
            "extremos": extremos,
            "diagrama": {c: _lista(v) for c, v in diagrama.items()},
        }

    def envolvente_barra(self, barra: int | str) -> dict:
        """Máximo y mínimo de N, V y M de la barra sobre todas las combinaciones, con la
        combinación y la posición de cada uno."""
        from ..design.envolvente import envolvente

        p, res, indices = self._resuelto()
        b, k = self._indice_barra(indices, barra)
        if not res.combinaciones:
            raise ErrorConsulta("El proyecto no tiene combinaciones de carga.")
        env = envolvente(res, k)
        x = env["x"]
        salida = {}
        for c in ESFUERZOS:
            vmax, vmin = env[f"{c}_max"], env[f"{c}_min"]
            imax, imin = int(np.argmax(vmax)), int(np.argmin(vmin))
            salida[c] = {
                "max": float(vmax[imax]),
                "x_max": float(x[imax]),
                "combinacion_max": str(env[f"{c}_max_comb"][imax]),
                "min": float(vmin[imin]),
                "x_min": float(x[imin]),
                "combinacion_min": str(env[f"{c}_min_comb"][imin]),
            }
        return {"barra": f"B{b}", "unidades": dict(p.modelo["unidades"]), "envolvente": salida}

    def leer_reacciones(self, resultado: str | None = None) -> dict:
        """Reacciones ``[Rx, Ry, Mz]`` de cada apoyo en un caso o combinación; sin
        ``resultado``, la envolvente (máximo y mínimo con su combinación)."""
        from ..design.envolvente import envolvente_reacciones

        p, res, indices = self._resuelto()
        apoyos = [a["nudo"] for a in p.modelo.get("apoyos", [])]
        if resultado:
            r = self._resultado(res, resultado)
            datos = {
                f"N{n}": _por_componente(r.reacciones[indices.nudos[n]], COMPONENTES_REACCION)
                for n in apoyos
            }
            return {"resultado": resultado, "unidades": dict(p.modelo["unidades"]), "apoyos": datos}
        if not res.combinaciones:
            raise ErrorConsulta("Sin combinaciones no hay envolvente: indicá un caso.")
        env = envolvente_reacciones(res)
        envolventes: dict[str, dict[str, dict[str, float | str]]] = {}
        for n in apoyos:
            k = indices.nudos[n]
            envolventes[f"N{n}"] = {
                g: {
                    "max": float(env["max"][k, j]),
                    "combinacion_max": str(env["max_comb"][k, j]),
                    "min": float(env["min"][k, j]),
                    "combinacion_min": str(env["min_comb"][k, j]),
                }
                for j, g in enumerate(COMPONENTES_REACCION)
            }
        return {
            "resultado": "envolvente",
            "unidades": dict(p.modelo["unidades"]),
            "apoyos": envolventes,
        }

    def leer_verificaciones(self, barra: int | str | None = None) -> dict:
        """Diseño de hormigón armado (ACI 318-19 o CIRSOC 201-2005 según los datos de
        diseño, experimental): estado, armadura y cada verificación con
        solicitación, resistencia, relación y artículo. Solo si el
        proyecto tiene datos de diseño; se calcula sobre una copia, sin tocar el
        proyecto."""
        from ..design import proyecto as diseno_proyecto
        from ..resultados import _diseno

        p, _res, indices = self._resuelto()
        if p.doc.diseno is None:
            raise ErrorConsulta(
                "El proyecto no tiene datos de diseño (materiales y secciones). La persona "
                "tiene que cargarlos en la etapa Diseño de la interfaz."
            )
        if not p.diseno_al_dia:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                p.disenar()
        if p.resultados_diseno is None:
            raise ErrorConsulta("El diseño del proyecto no está calculado.")
        elementos = _diseno(p.resultados_diseno)
        if barra is not None:
            b, _k = self._indice_barra(indices, barra)
            elementos = [e for e in elementos if e["barra"] == f"B{b}"]
        return {
            "aviso": diseno_proyecto.AVISO_EXPERIMENTAL,
            "norma": diseno_proyecto.norma_hormigon(p.diseno).titulo,
            "elementos": elementos,
        }

    def leer_modos(self) -> dict:
        """Análisis modal del pórtico: periodo, frecuencia y fracción de masa
        participante en X e Y de cada modo. Solo si el proyecto tiene datos de dinámica
        con masa; se calcula sobre una copia, sin tocar el proyecto."""
        p, _res, _i = self._resuelto()
        if p.doc.dinamica is None or not any(p.dinamica["masas"]["casos"].values()):
            raise ErrorConsulta(
                "El proyecto no tiene datos de dinámica con masa. La persona los carga en "
                "la pestaña Dinámica de la interfaz."
            )
        if not p.dinamica_al_dia:
            try:
                p.analizar_dinamica()
            except ValueError as e:
                raise ErrorConsulta(str(e)) from None
        if p.resultados_dinamica is None:
            raise ErrorConsulta("El análisis dinámico del proyecto no está calculado.")
        modal = p.resultados_dinamica.modal
        return {
            "gravedad": p.resultados_dinamica.gravedad,
            "masa_total": _por_componente(modal.masa_total, ("X", "Y")),
            "modos": [
                {
                    "modo": k + 1,
                    "periodo_s": float(modal.periodos[k]),
                    "frecuencia_hz": float(modal.frecuencias[k]),
                    "masa_participante": _por_componente(modal.masa_participante[k], ("X", "Y")),
                }
                for k in range(modal.n_modos)
            ],
        }

    def resultados_completos(self) -> dict:
        """Todos los resultados sin redondear (formato ``nervi-resultados``)."""
        return self._proyecto().resultados_completos()

    # --- Datos de cualquier parte y cálculo ---------------------------------------------
    def leer_datos(self, parte: str) -> dict:
        """Los datos completos de una parte del proyecto, como se guardan en el .nrv:
        "modelo" (estructura de barras: nudos, barras, apoyos, cargas, casos y
        combinaciones), "fisico" (edificio: pisos, ejes, materiales, secciones,
        columnas, vigas, losas, muros, huecos y cargas), "diseno" (normas, acero y
        criterios de diseño), "edificio" (combinaciones y análisis modal del edificio) o
        "dinamica" (masas y espectros de la estructura de barras). Si el proyecto no
        tiene la parte, da los datos por defecto con "por_defecto": true. Formato en
        docs/formato-nrv.md."""
        p = self._proyecto()
        try:
            datos = p.datos_parte(parte)
        except ValueError as e:
            raise ErrorConsulta(str(e)) from None
        por_defecto = datos is None
        if datos is None:
            datos = {
                "modelo": p.modelo,
                "fisico": None,
                "diseno": p.diseno,
                "edificio": p.edificio,
                "dinamica": p.dinamica,
            }[parte]
        if datos is None:
            raise ErrorConsulta("El proyecto es una estructura de barras: no tiene modelo físico.")
        return {
            "parte": parte,
            "tipo_proyecto": p.tipo,
            "por_defecto": por_defecto,
            "datos": copy.deepcopy(datos),
        }

    def calcular(self) -> dict:
        """Calcula el proyecto con el motor de Nervi y dice si se pudo: en una
        estructura de barras resuelve los casos y las combinaciones del modelo; en un
        edificio genera el modelo de cálculo (pórtico espacial con brazos rígidos y
        diafragmas) y lo resuelve con D, L y las combinaciones del edificio. Si el
        modelo es un mecanismo, el error dice qué nudo se mueve. Después se leen los
        resultados con las otras herramientas."""
        p = self._proyecto()
        if not p.es_edificio:
            _p, res_barras, _i = self._resuelto()
            return {
                "tipo_proyecto": "barras",
                "estable": True,
                "casos": res_barras.casos,
                "combinaciones": res_barras.combinaciones,
                "revision": [{"nivel": a.nivel, "texto": a.texto} for a in p.revisar()],
            }
        _p, mf, mc, res = self._edificio()
        return {
            "tipo_proyecto": "edificio",
            "estable": True,
            "unidades": {"fuerza": "kN", "longitud": mf.longitud},
            "modelo_calculo": {
                "nudos": len(mc.nudos),
                "barras": mc.n_barras,
                "apoyos": len(mc.apoyos),
                "diafragmas": len(mc.maestros),
            },
            "elementos": {
                lista: len(mf.lista(lista)) for lista in ("columnas", "vigas", "losas", "muros")
            },
            "casos": res.casos,
            "combinaciones": {n: res.factores(n) for n in res.combinaciones},
            "avisos": [a.texto(mf) for a in mc.avisos],
        }

    # --- Edificio: resultados por elemento físico y diseño ----------------------------
    def _edificio(self) -> tuple[Proyecto, ModeloFisico, ModeloCalculo, Resultados3D]:
        """``(proyecto, ModeloFisico, ModeloCalculo, Resultados3D con envolvente)``,
        calculado si hace falta (una sola llamada al motor en Rust)."""
        from ..fisico import ModeloFisico
        from ..resultados import huella

        p = self._proyecto()
        if not p.es_edificio:
            raise ErrorConsulta(
                "El proyecto es una estructura de barras: los resultados se leen con "
                "leer_nudo, leer_barra, envolvente_barra y leer_reacciones."
            )
        combinaciones = p.combinaciones_edificio()
        clave = (id(p), huella(p.fisico or {}), huella(combinaciones))
        if self._cache_edificio is not None and self._cache_edificio[0] == clave:
            return p, *self._cache_edificio[1:]
        try:
            mf = ModeloFisico.desde_json(p.fisico or {})
            mc = p.modelo_calculo()
            if mc.n_barras == 0:
                raise ErrorConsulta("El edificio todavía no tiene columnas, vigas ni muros.")
            res = mc.resolver(combinaciones, envolvente=True)
        except MecanismoError as e:
            raise ErrorConsulta(f"El edificio no se puede calcular: {e}") from None
        except CondicionamientoError as e:
            raise ErrorConsulta(f"El edificio está mal condicionado: {e}") from None
        except (formato.FormatoError, KeyError, ValueError) as e:
            raise ErrorConsulta(f"El edificio tiene un error: {e}") from None
        self._cache_edificio = (clave, mf, mc, res)
        return p, mf, mc, res

    @staticmethod
    def _lista_estructural(lista: str) -> str:
        if lista not in ("columnas", "vigas", "muros"):
            raise ErrorConsulta('La lista es "columnas", "vigas" o "muros".')
        return lista

    @staticmethod
    def _id_elemento(mf: ModeloFisico, lista: str, elemento: int | str) -> int:
        """``3``, ``"3"`` o el código (``"C3"``, su nombre o letra e id) → ``id``."""
        if isinstance(elemento, bool):
            raise ErrorConsulta(f"{elemento!r} no es un elemento")
        if isinstance(elemento, int):
            ids = {e["id"] for e in mf.lista(lista)}
            if elemento in ids:
                return elemento
        else:
            texto = str(elemento).strip().upper()
            for e in mf.lista(lista):
                if codigo_elemento(lista, e).upper() == texto:
                    return int(e["id"])
            if texto.isdigit() and int(texto) in {e["id"] for e in mf.lista(lista)}:
                return int(texto)
        nombres = ", ".join(codigo_elemento(lista, e) for e in mf.lista(lista))
        raise ErrorConsulta(f"No existe {elemento!r} en {lista}. Hay: {nombres or 'ninguno'}.")

    def _resultado_edificio(self, res: Resultados3D, nombre: str) -> ResultadoCaso3D:
        if nombre not in res.casos and nombre not in res.combinaciones:
            raise ErrorConsulta(
                f"No hay un caso ni una combinación {nombre!r}. Hay: "
                + ", ".join([*res.combinaciones, *res.casos])
                + "."
            )
        return res[nombre]

    def esfuerzos_edificio(self, lista: str, resultado: str | None = None) -> dict:
        """Esfuerzos de cada columna, viga o muro del edificio ("columnas", "vigas" o
        "muros") leídos sobre todas sus barras: N, Vy, Vz, T, My y Mz al principio
        (_i, en p1 o en la base), al final (_j), máximo y mínimo, y V_max (cortante
        resultante). Sin resultado, la envolvente de las combinaciones: máximo y
        mínimo de cada esfuerzo con su combinación. Calcula si hace falta. En vigas,
        Mz es el momento de flexión vertical (negativo sobre los apoyos). Fuerzas en
        kN y momentos en kN por la unidad de longitud del edificio."""
        lista = self._lista_estructural(lista)
        _p, mf, mc, res = self._edificio()
        nombres = {e["id"]: codigo_elemento(lista, e) for e in mf.lista(lista)}
        if resultado is not None:
            r = self._resultado_edificio(res, resultado)
            resumen = mc.resumen(r, lista)
            claves = [k for k in resumen if k not in ("id", "barras")]
            elementos = [
                {
                    "id": int(i),
                    "nombre": nombres.get(int(i), str(int(i))),
                    "barras": int(resumen["barras"][k]),
                    **{c: float(resumen[c][k]) for c in claves},
                }
                for k, i in enumerate(resumen["id"])
            ]
            return {"lista": lista, "resultado": resultado, "elementos": elementos}
        if not res.combinaciones:
            raise ErrorConsulta("El edificio no tiene combinaciones: indicá un caso.")
        from ..idealizacion import ESFUERZOS

        elementos = []
        for id_, nombre in nombres.items():
            env = mc.envolvente(res, lista, id_)
            if not env:
                elementos.append({"id": id_, "nombre": nombre, "barras": 0})
                continue
            fila: dict = {"id": id_, "nombre": nombre, "barras": len(mc.barras_de(lista, id_))}
            for e in ESFUERZOS:
                imax = int(np.argmax(env[f"{e}_max"]))
                imin = int(np.argmin(env[f"{e}_min"]))
                fila[e] = {
                    "max": float(env[f"{e}_max"][imax]),
                    "s_max": float(env["s"][imax]),
                    "combinacion_max": str(env[f"{e}_max_comb"][imax]),
                    "min": float(env[f"{e}_min"][imin]),
                    "s_min": float(env["s"][imin]),
                    "combinacion_min": str(env[f"{e}_min_comb"][imin]),
                }
            elementos.append(fila)
        return {"lista": lista, "resultado": "envolvente", "elementos": elementos}

    def leer_elemento_edificio(
        self, lista: str, elemento: int | str, resultado: str | None = None
    ) -> dict:
        """Diagramas de una columna, viga o muro del edificio por estación, con ``s``
        (abscisa sobre su eje desde p1 o la base) y la barra del modelo de cálculo de
        cada estación. Con resultado (caso o combinación): N, Vy, Vz, T, My, Mz y los
        desplazamientos locales. Sin resultado: la envolvente de las combinaciones,
        con el máximo y el mínimo de cada esfuerzo y la combinación que lo da en cada
        estación. Entre brazos rígidos no hay estaciones."""
        lista = self._lista_estructural(lista)
        _p, mf, mc, res = self._edificio()
        id_ = self._id_elemento(mf, lista, elemento)
        if resultado is not None:
            r = self._resultado_edificio(res, resultado)
            datos = mc.diagrama(r, lista, id_)
        else:
            if not res.combinaciones:
                raise ErrorConsulta("El edificio no tiene combinaciones: indicá un caso.")
            datos = mc.envolvente(res, lista, id_)
        if not datos:
            raise ErrorConsulta(
                f"{elemento} no tiene barras en el modelo de cálculo (por ejemplo, una viga "
                "apoyada sobre un muro en todo su largo)."
            )
        return {
            "lista": lista,
            "id": id_,
            "resultado": resultado or "envolvente",
            "unidades": {"fuerza": "kN", "longitud": mf.longitud},
            "diagrama": ops.a_json(datos),
        }

    def modos_edificio(self) -> dict:
        """Análisis modal del edificio (masa de los casos con los factores del
        edificio, concentrada en el maestro de cada diafragma): periodo, frecuencia
        y fracción de masa participante en X, Y y Z de cada modo, y la masa de cada
        piso con su centro de masa. Calcula sobre el modelo de cálculo generado."""
        p, _mf, _mc, _res = self._edificio()
        try:
            modal = p.calcular_modal_edificio()
        except (MecanismoError, ValueError) as e:
            raise ErrorConsulta(f"No se pudo hacer el análisis modal: {e}") from None
        return {
            "masa_casos": p.masa_edificio(),
            "masa_total": _por_componente(modal.masa_total, ("X", "Y", "Z")),
            "modos": [
                {
                    "modo": k + 1,
                    "periodo_s": float(modal.periodos[k]),
                    "frecuencia_hz": float(modal.frecuencias[k]),
                    "masa_participante": _por_componente(
                        modal.masa_participante[k], ("X", "Y", "Z")
                    ),
                }
                for k in range(modal.n_modos)
            ],
            "diafragmas": ops.a_json(modal.diafragmas),
        }

    def disenar_edificio(self, vigas: list[int | str] | None = None) -> dict:
        """Dimensiona las vigas del edificio como vigas continuas de hormigón armado
        (experimental) sobre la envolvente 3D de las combinaciones: armadura superior
        en cada apoyo, inferior en cada tramo y estribos, con cada verificación
        (solicitación, resistencia, relación y artículo de la norma). Sin vigas,
        todas. La norma, el acero y los criterios son los de los datos de diseño
        (leer_datos "diseno"); el hormigón y la sección, los de cada viga. Se
        calcula sin cambiar el proyecto."""
        from ..design import edificio as diseno_edificio
        from ..design import proyecto as diseno_proyecto

        p, mf, mc, res = self._edificio()
        ids = None if vigas is None else [self._id_elemento(mf, "vigas", v) for v in vigas]
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                resultados = diseno_edificio.disenar_vigas(mc, res, mf, p.diseno, ids)
        except ValueError as e:
            raise ErrorConsulta(str(e)) from None
        return {
            "aviso": diseno_proyecto.AVISO_EXPERIMENTAL,
            "norma": diseno_proyecto.norma_hormigon(p.diseno).titulo,
            "unidades": {
                "secciones": "mm",
                "momentos": "kN·m",
                "cortantes": "kN",
                "s": mf.longitud,
            },
            "vigas": ops.a_json(resultados),
        }

    def disenar_columnas(self, columnas: list[int | str] | None = None) -> dict:
        """Dimensiona las columnas del edificio de hormigón armado (experimental) a
        flexocompresión biaxial, un diseño por cada tramo entre pisos, sobre todas
        las estaciones de todas las combinaciones con sus Pu, Mz y My simultáneos y
        los momentos magnificados si el tramo es esbelto (ACI 318-19 §6.6.4.5 o
        CIRSOC 201-2005 §10.12.3). Cada
        tramo da su armadura (la de menor área con barras iguales en el perímetro),
        la solicitación que manda, la resistencia axial, la esbeltez de la
        combinación que manda y cada verificación (solicitación, resistencia,
        relación y artículo de la norma). Sin columnas, todas. La norma, el acero y
        los criterios son los de los datos de diseño (leer_datos "diseno"); el
        hormigón, la sección de cada tramo, el pandeo y el recubrimiento, los de
        cada columna. Los estribos de columnas todavía no se diseñan. Se calcula
        sin cambiar el proyecto."""
        from ..design import edificio as diseno_edificio
        from ..design import proyecto as diseno_proyecto

        p, mf, mc, res = self._edificio()
        ids = None if columnas is None else [self._id_elemento(mf, "columnas", c) for c in columnas]
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                resultados = diseno_edificio.disenar_columnas(mc, res, mf, p.diseno, ids)
        except ValueError as e:
            raise ErrorConsulta(str(e)) from None
        pisos = {int(e["id"]): str(e["nombre"]) for e in mf.lista("pisos")}
        secciones = {int(e["id"]): str(e["nombre"]) for e in mf.lista("secciones")}
        return {
            "aviso": diseno_proyecto.AVISO_EXPERIMENTAL,
            "norma": diseno_proyecto.norma_hormigon(p.diseno).titulo,
            "unidades": {
                "secciones": "mm (también lu y r de la esbeltez)",
                "areas": "mm²",
                "fuerzas": "kN",
                "momentos": "kN·m",
                "x": "m (posición sobre la barra del tramo)",
            },
            "columnas": [
                {
                    "id": r.id,
                    "nombre": r.nombre,
                    "estado": r.estado,
                    "relacion": ops.a_json(r.relacion),
                    "mensajes": list(r.mensajes),
                    "tramos": [_tramo_columna(t, pisos, secciones) for t in r.tramos],
                }
                for r in resultados
            ],
        }

    # --- Edificio: reacciones, derivas, reparto y soluciones ---------------------------
    def reacciones_edificio(self, resultado: str | None = None) -> dict:
        """Reacciones de cada apoyo del edificio (la base de columnas y muros) en ejes
        globales: Rx, Ry, Rz en kN y Mx, My, Mz en kN por la unidad de longitud del
        edificio, con la posición del apoyo. Con resultado (caso o combinación), sus
        valores y la suma de todas (equilibrio con las cargas); sin resultado, la
        envolvente de las combinaciones: máximo y mínimo de cada componente con la
        combinación que lo da (no son simultáneos). Sirven para las fundaciones. Los
        nudos se nombran como en la tabla Reacciones de la etapa Cálculo (N1, N2…)."""
        from .. import _core

        _p, _mf, mc, res = self._edificio()
        apoyos = np.array(mc.apoyos, dtype=np.int64)
        nombres = [f"N{int(k) + 1}" for k in apoyos]
        posiciones = mc.nudos[apoyos]
        unidades = {"fuerza": "kN", "longitud": mc.longitud}
        if resultado is not None:
            r = self._resultado_edificio(res, resultado)
            valores = r.reacciones[apoyos]
            return {
                "resultado": resultado,
                "unidades": unidades,
                "apoyos": [
                    {
                        "nudo": nombre,
                        "posicion": _por_componente(posiciones[k], ("x", "y", "z")),
                        **_por_componente(valores[k], COMPONENTES_REACCION_3D),
                    }
                    for k, nombre in enumerate(nombres)
                ],
                "suma": _por_componente(valores.sum(axis=0), COMPONENTES_REACCION_3D),
            }
        if not res.combinaciones:
            raise ErrorConsulta("El edificio no tiene combinaciones: indicá un caso.")
        combinaciones = list(res.combinaciones)
        env = _core.extremos_por_valor(
            [np.ascontiguousarray(res[c].reacciones[apoyos]) for c in combinaciones]
        )
        apoyos_env = []
        for k, nombre in enumerate(nombres):
            fila: dict[str, Any] = {
                "nudo": nombre,
                "posicion": _por_componente(posiciones[k], ("x", "y", "z")),
            }
            for j, g in enumerate(COMPONENTES_REACCION_3D):
                fila[g] = {
                    "max": float(env["max"][k, j]),
                    "combinacion_max": combinaciones[int(env["max_comb"][k, j])],
                    "min": float(env["min"][k, j]),
                    "combinacion_min": combinaciones[int(env["min_comb"][k, j])],
                }
            apoyos_env.append(fila)
        return {"resultado": "envolvente", "unidades": unidades, "apoyos": apoyos_env}

    def derivas_edificio(self, resultado: str | None = None) -> dict:
        """Desplazamientos (ux, uy, rz) del centro de cada piso con diafragma y deriva
        de piso en X e Y (diferencia de desplazamiento con el piso de abajo dividida
        por la altura de entrepiso; el primero se compara con la base), de abajo hacia
        arriba, con su nivel z y su altura h. Con resultado (caso o combinación), sus
        valores; sin resultado, la envolvente de las combinaciones con la combinación
        que da cada máximo y mínimo. Si el edificio tiene prendido el segundo orden
        P-Δ y se pide una combinación, suma por piso la deriva de primer orden, la
        P-Δ y su amplificación (P-Δ / primer orden; null donde la de primer orden es
        nula). Los límites de deriva los fija la norma y el proyecto: comparalos y
        citá de dónde salen. Desplazamientos en la unidad de longitud del edificio."""
        from .. import _core

        p, mf, mc, res = self._edificio()
        nombres_piso = {int(e["id"]): str(e["nombre"]) for e in mf.lista("pisos")}
        piso_de = {nudo: piso for piso, nudo in mc.maestros.items()}
        unidades = {"longitud": mc.longitud, "deriva": "adimensional"}
        try:
            if resultado is not None:
                r = self._resultado_edificio(res, resultado)
                todas = [res.derivas(r)]
                combinaciones = [resultado]
            else:
                if not res.combinaciones:
                    raise ErrorConsulta("El edificio no tiene combinaciones: indicá un caso.")
                combinaciones = list(res.combinaciones)
                todas = [res.derivas(c) for c in combinaciones]
        except ValueError:
            raise ErrorConsulta(
                "El edificio no tiene diafragmas (pisos con losas): no hay derivas de piso."
            ) from None
        base = todas[0]

        def nombre(maestro: int) -> str:
            piso = piso_de.get(int(maestro))
            return nombres_piso.get(piso, str(piso)) if piso is not None else f"N{maestro + 1}"

        pisos = [
            {"piso": nombre(int(m)), "z": float(base["z"][k]), "h": float(base["h"][k])}
            for k, m in enumerate(base["maestro"])
        ]
        columnas = ("ux", "uy", "rz", "deriva_x", "deriva_y")
        if resultado is not None:
            for k, fila in enumerate(pisos):
                fila.update({c: float(base[c][k]) for c in columnas})
            salida: dict[str, Any] = {"resultado": resultado, "unidades": unidades, "pisos": pisos}
            if p.segundo_orden and resultado in res.combinaciones:
                salida["segundo_orden"] = self._derivas_p_delta(p, mc, resultado, pisos)
            return salida
        env = _core.extremos_por_valor(
            [np.ascontiguousarray(np.column_stack([d[c] for c in columnas])) for d in todas]
        )
        for k, fila in enumerate(pisos):
            for j, c in enumerate(columnas):
                fila[c] = {
                    "max": float(env["max"][k, j]),
                    "combinacion_max": combinaciones[int(env["max_comb"][k, j])],
                    "min": float(env["min"][k, j]),
                    "combinacion_min": combinaciones[int(env["min_comb"][k, j])],
                }
        return {"resultado": "envolvente", "unidades": unidades, "pisos": pisos}

    def _derivas_p_delta(
        self, p: Proyecto, mc: ModeloCalculo, nombre: str, pisos: list[dict]
    ) -> list[dict]:
        """Por piso, la deriva de primer orden, la P-Δ y su amplificación en la
        combinación ``nombre`` (:func:`nervi.amplificacion.pisos`), resuelto con las
        combinaciones del edificio en segundo orden (una llamada al motor)."""
        from .. import amplificacion
        from ..resultados import huella

        combinaciones = p.combinaciones_edificio()
        clave = (id(p), huella(p.fisico or {}), huella(combinaciones))
        if self._cache_p_delta is None or self._cache_p_delta[0] != clave:
            try:
                res2 = mc.resolver(combinaciones, segundo_orden=True)
            except (MecanismoError, CondicionamientoError, ValueError) as e:
                raise ErrorConsulta(f"No se pudo resolver el segundo orden P-Δ: {e}") from None
            self._cache_p_delta = (clave, res2)
        comparacion = amplificacion.pisos(self._cache_p_delta[1], nombre)
        salida = []
        for k, fila in enumerate(pisos):
            dato: dict[str, Any] = {"piso": fila["piso"]}
            for d in "xy":
                a = float(comparacion[f"amplificacion_{d}"][k])
                dato[f"deriva_{d}_primer_orden"] = float(comparacion[f"deriva_{d}_1"][k])
                dato[f"deriva_{d}_p_delta"] = float(comparacion[f"deriva_{d}_2"][k])
                dato[f"amplificacion_{d}"] = a if np.isfinite(a) else None
            salida.append(dato)
        return salida

    def reparto_losas(self, piso: str | int | None = None, elemento: str | None = None) -> dict:
        """Cómo llegan las cargas de las losas y de las cargas en planta a las vigas y
        los muros (áreas tributarias, el reparto que usa el modelo de cálculo). Sin
        elemento: por cada viga y muro (de un piso, si se indica por nombre o id), el
        área tributaria y la fuerza total que recibe en cada caso (peso_propio,
        permanente, sobrecarga, techo, nieve; en kN), más los totales del reparto y el
        equilibrio (lo que dan las losas y las cargas en planta contra lo que reciben
        vigas y muros) y los avisos (losas que no se reparten, cargas que no llegan a
        ningún apoyo). Con elemento (una viga o un muro: "V2", "M1" o su nombre): sus
        tramos de carga trapezoidal (de a a b desde su p1, en la unidad de longitud;
        ancho tributario y carga lineal en kN/m en a y en b por caso, y la losa o la
        carga en planta de la que sale) y las fuerzas concentradas de las cargas en
        planta. Sirve para explicar de dónde sale la carga de una viga."""
        from ..fisico import ModeloFisico

        p = self._proyecto()
        if not p.es_edificio:
            raise ErrorConsulta("El proyecto es una estructura de barras: no tiene losas.")
        try:
            mf = ModeloFisico.desde_json(p.fisico or {})
            r = mf.repartir_cargas()
        except (formato.FormatoError, KeyError, ValueError) as e:
            raise ErrorConsulta(f"El edificio tiene un error: {e}") from None
        from ..reparto import CASOS

        pisos = {int(e["id"]): str(e["nombre"]) for e in mf.lista("pisos")}
        unidades = {
            "fuerza": "kN",
            "carga_lineal": "kN/m",
            "longitud": mf.longitud,
            "area": f"{mf.longitud}²",
        }
        if elemento is not None:
            lista, id_ = self._apoyo_reparto(mf, elemento)
            el = mf.elemento(lista, id_)
            return {
                "elemento": codigo_elemento(lista, el),
                "lista": lista,
                "unidades": unidades,
                "area_tributaria": r.area_tributaria((lista, id_)),
                "resultante": {c: r.resultante((lista, id_), c) for c in CASOS},
                "tramos": [
                    {
                        "desde": (
                            {"losa": codigo_elemento("losas", mf.elemento("losas", t.losa))}
                            if t.losa is not None
                            else {"carga_en_planta": t.carga}
                        ),
                        "a": t.a,
                        "b": t.b,
                        "ancho": list(t.ancho),
                        "cargas": {c: list(q) for c, q in t.cargas.items()},
                    }
                    for t in r.de((lista, id_))
                ],
                "puntuales": [
                    {"carga_en_planta": q.carga, "s": q.s, "cargas": dict(q.cargas)}
                    for q in r.puntuales_de((lista, id_))
                ],
            }
        id_piso = None if piso is None else self._id_piso(mf, piso)
        elementos = []
        for lista in ("vigas", "muros"):
            for el in mf.lista(lista):
                if id_piso is not None and lista == "vigas" and el["piso"] != id_piso:
                    continue
                apoyo = (lista, int(el["id"]))
                area = r.area_tributaria(apoyo)
                resultantes = {c: r.resultante(apoyo, c) for c in CASOS}
                if id_piso is not None and lista == "muros":
                    # Un muro puede recibir losas de varios pisos: solo los del pedido.
                    tramos = [t for t in r.de(apoyo) if t.piso == id_piso]
                    puntuales = [q for q in r.puntuales_de(apoyo) if q.piso == id_piso]
                    if not tramos and not puntuales:
                        continue
                    area = math.fsum(0.5 * (t.ancho[0] + t.ancho[1]) * (t.b - t.a) for t in tramos)
                    resultantes = {
                        c: math.fsum(
                            [t.resultante(c) for t in tramos] + [q.cargas[c] for q in puntuales]
                        )
                        for c in CASOS
                    }
                elementos.append(
                    {
                        "elemento": codigo_elemento(lista, el),
                        "lista": lista,
                        "area_tributaria": area,
                        "resultante": resultantes,
                    }
                )
        salida: dict[str, Any] = {
            "piso": None if id_piso is None else pisos[id_piso],
            "unidades": unidades,
            "elementos": elementos,
        }
        if id_piso is None:
            salida["totales"] = {
                c: {
                    "losas": r.total_losas(c),
                    "cargas_en_planta": r.total_cargas(c),
                    "vigas_y_muros": r.total(c),
                }
                for c in CASOS
            }
        salida["avisos"] = [a.texto for a in r.avisos] + [a.texto for a in r.avisos_cargas]
        return salida

    @staticmethod
    def _id_piso(mf: ModeloFisico, piso: str | int) -> int:
        """Un piso por su ``id`` o su nombre."""
        if isinstance(piso, bool):
            raise ErrorConsulta(f"{piso!r} no es un piso")
        for e in mf.lista("pisos"):
            if piso == e["id"] or str(piso).strip().upper() == str(e["nombre"]).upper():
                return int(e["id"])
        if isinstance(piso, str) and piso.strip().isdigit():
            return Herramientas._id_piso(mf, int(piso.strip()))
        nombres = ", ".join(str(e["nombre"]) for e in mf.lista("pisos"))
        raise ErrorConsulta(f"No existe el piso {piso!r}. Hay: {nombres or 'ninguno'}.")

    @staticmethod
    def _apoyo_reparto(mf: ModeloFisico, elemento: str) -> tuple[str, int]:
        """Una viga o un muro por su código o su nombre."""
        texto = str(elemento).strip().upper()
        for lista in ("vigas", "muros"):
            for e in mf.lista(lista):
                if codigo_elemento(lista, e).upper() == texto:
                    return lista, int(e["id"])
        # La letra de la lista y el id (V2, M1), aunque el elemento tenga nombre.
        for lista, letra in (("vigas", "V"), ("muros", "M")):
            resto = texto.removeprefix(letra)
            if resto != texto and resto.isdigit():
                if int(resto) in {int(e["id"]) for e in mf.lista(lista)}:
                    return lista, int(resto)
        raise ErrorConsulta(
            f"No existe la viga ni el muro {elemento!r}. Se nombran como en la interfaz "
            "(V2, M1 o su nombre)."
        )

    def _diseno_edificio_copia(self) -> tuple[Proyecto, Any]:
        """Una copia del proyecto con el edificio dimensionado (sin tocar el original)."""
        p = Proyecto(copy.deepcopy(self._proyecto().doc))
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                diseno = p.disenar_edificio()
        except MecanismoError as e:
            raise ErrorConsulta(f"El edificio no se puede calcular: {e}") from None
        except (CondicionamientoError, InestabilidadError, ValueError) as e:
            raise ErrorConsulta(f"No se pudo dimensionar el edificio: {e}") from None
        return p, diseno

    @staticmethod
    def _lista_diseno(lista: str) -> str:
        if lista not in ("vigas", "columnas"):
            raise ErrorConsulta('La lista es "vigas" o "columnas".')
        return lista

    def proponer_soluciones(
        self, lista: str, elemento: int | str, juntos: list[int | str] | None = None
    ) -> dict:
        """Secciones rectangulares más grandes para una viga o columna del edificio
        que no cumple ("vigas" o "columnas"; en una columna, para el tramo que no
        cumple), las mismas que prueba la ventana Resolver no cumplimientos: por cada
        una, dimensiona de nuevo todo el edificio sobre una copia (cambiar una sección
        cambia la rigidez y los esfuerzos de los demás) y dice si los elementos
        cambiados cumplen, con qué relación demanda/capacidad, y qué otros elementos
        dejarían de cumplir. Marca la recomendada (la de menor sección entre las que
        cumplen). juntos suma otros elementos de la misma lista que se cambian a la
        vez; "parecidos" lista los que no cumplen con la misma sección. Una sección
        no rectangular se cambia a mano. Experimental, como el dimensionamiento. No
        cambia el proyecto: para aplicar una, aplicar_solucion con su b y h."""
        from ..design import proyecto as diseno_proyecto
        from ..design import soluciones
        from ..fisico import ModeloFisico

        lista = self._lista_diseno(lista)
        p0 = self._proyecto()
        if not p0.es_edificio:
            raise ErrorConsulta("El proyecto es una estructura de barras: no es un edificio.")
        mf = ModeloFisico.desde_json(p0.fisico or {})
        id_ = self._id_elemento(mf, lista, elemento)
        otros = [self._id_elemento(mf, lista, j) for j in juntos or []]
        otros = [j for j in dict.fromkeys(otros) if j != id_]
        p, diseno = self._diseno_edificio_copia()
        prueba = soluciones.preparar(p, lista, id_, otros)
        candidatas = prueba.candidatas()
        if not candidatas:
            raise ErrorConsulta(
                f"La sección de {codigo_elemento(lista, mf.elemento(lista, id_))} no es "
                "rectangular: se cambia a mano."
            )

        def nombre(lst: str, i: int) -> str:
            return codigo_elemento(lst, mf.elemento(lst, i))

        def estado(d: DisenoEdificio, lst: str, i: int) -> dict:
            el = d.elemento(lst, i)
            return {
                "elemento": nombre(lst, i),
                "estado": d.estado(lst, i),
                "relacion": None if el is None else ops.a_json(el.relacion),
            }

        lista_soluciones = [soluciones.probar(prueba, b, h) for b, h in candidatas]
        mejor = soluciones.recomendada(lista_soluciones)
        return {
            "aviso": diseno_proyecto.AVISO_EXPERIMENTAL,
            "norma": diseno_proyecto.norma_hormigon(p.diseno).titulo,
            "unidades": {"b": "mm", "h": "mm"},
            "seccion_actual": {
                "nombre": str(prueba.seccion["nombre"]),
                "b": float(prueba.seccion["b"]),
                "h": float(prueba.seccion["h"]),
            },
            "antes": [estado(diseno, lst, i) for lst, i in prueba.elementos],
            "parecidos": [
                nombre(lista, i)
                for i in soluciones.parecidos(mf, diseno, lista, id_)
                if i not in otros
            ],
            "soluciones": [
                {
                    "b": s.b,
                    "h": s.h,
                    "cumple": s.cumple,
                    "recomendada": s is mejor,
                    "relacion": ops.a_json(s.relacion),
                    "elementos": [estado(s.diseno, lst, i) for lst, i in s.elementos],
                    "dejan_de_cumplir": [nombre(lst, i) for lst, i in s.nuevas_fallas],
                }
                for s in lista_soluciones
            ],
        }

    def opciones_proyecto(self) -> dict:
        """Qué acepta el proyecto antes de cambiarlo: las normas de cada familia
        (cargas, hormigón y acero) con la activa, cuáles tienen diseño en Nervi y
        cuáles son experimentales; en un edificio, los casos de carga que tiene (con
        su nombre y el artículo de la norma de cargas que lo define) y los que puede
        tener y de qué carga salen, y las combinaciones vigentes (propias del
        edificio o generadas por la norma); los valores válidos de los datos de
        diseño (diámetros, tipos de elemento) y los datos de diseño por defecto.
        Usalo antes de reemplazar_datos para no inventar claves ni nombres de
        norma."""
        from .. import normas, rotulos
        from ..formato import diseno as formato_diseno
        from ..idealizacion import CASOS

        p = self._proyecto()
        activas = normas.activas(p.diseno)
        salida: dict[str, Any] = {
            "tipo_proyecto": p.tipo,
            "normas": {
                familia: {
                    "nombre": titulo,
                    "activa": activas[familia].id,
                    "disponibles": [
                        {
                            "id": n.id,
                            "titulo": n.titulo,
                            "implementada": n.implementada,
                            "experimental": n.experimental,
                        }
                        for n in normas.disponibles(familia)
                    ],
                }
                for familia, titulo in normas.FAMILIAS.items()
            },
            "diseno": {
                "parte": "diseno (leer_datos y reemplazar_datos)",
                "normas": "normas.<familia> = el id de una norma de esa familia",
                "tipos_elemento": list(formato_diseno.TIPOS),
                "diametros_estribo": list(formato_diseno.DIAMETROS_ESTRIBO),
                "diametros_columna": list(formato_diseno.DIAMETROS_COLUMNA),
                "unidades": {"fc, fy, fyt": "MPa", "recubrimiento, d_estribo, d_agregado": "mm"},
                "por_defecto": formato_diseno.nuevo(),
            },
        }
        if p.es_edificio:
            norma_cargas = activas["cargas"].id
            casos = p.casos_edificio()
            propias = p.edificio.get("combinaciones") is not None
            salida["casos"] = {
                "del_edificio": [
                    {
                        "caso": c,
                        "nombre": rotulos.NOMBRES_CASO.get(c, c),
                        "cita": _cita(norma_cargas, c),
                    }
                    for c in casos
                ],
                "posibles": {
                    c: {
                        "nombre": rotulos.NOMBRES_CASO.get(c, c),
                        "de": list(origen) or list(ORIGEN_CASO.get(c, ())) or None,
                    }
                    for c, origen in CASOS.items()
                },
                "nota": "D y L están siempre; los demás aparecen cuando alguna carga del "
                "edificio los usa (techo y nieve de pisos, losas o cargas en planta, viento "
                "de un piso, empuje de un muro).",
            }
            salida["combinaciones"] = {
                "origen": "propias del edificio" if propias else f"generadas por {norma_cargas}",
                "lista": p.combinaciones_edificio(),
                "cita": _cita(norma_cargas, "combinaciones"),
            }
        else:
            salida["casos"] = {"del_modelo": [c["nombre"] for c in p.modelo["casos"]]}
            salida["combinaciones"] = {
                "origen": "propias del modelo",
                "lista": {c["nombre"]: c["factores"] for c in p.modelo.get("combinaciones", [])},
            }
        return salida

    # --- Edición: directa en el proyecto propio, propuesta en la ventana ---------------
    def _editable(self) -> Proyecto:
        if isinstance(self.fuente, FuenteArchivo):
            raise ErrorConsulta(
                "Este proyecto se abrió solo para leer (nervi-mcp proyecto.nrv). Para "
                "editarlo, la persona conecta la ventana de Nervi («Conectar con mi IA») o "
                "lanza nervi-mcp --editar."
            )
        return self.fuente.vivo

    def _cambiar(self, parte: str, datos: dict, descripcion: str) -> dict:
        """Aplica el cambio en el proyecto propio o lo deja como propuesta en la
        ventana."""
        p = self._editable()
        if not isinstance(descripcion, str) or not descripcion.strip():
            raise ErrorConsulta("Falta la descripción del cambio.")
        descripcion = descripcion.strip()
        try:
            if isinstance(self.fuente, FuenteProyecto):
                propuesta = p.proponer(datos, self.origen, descripcion, parte)
                return {
                    "propuesta": propuesta.id,
                    "resumen": propuesta.resumen,
                    "estado": "pendiente: la persona la aplica o la descarta en la ventana de "
                    "Nervi",
                }
            resumen = resumir_parte(parte, p.datos_parte(parte), datos)
            p.editar_parte(parte, datos, self.origen, descripcion)
        except formato.FormatoError as e:
            raise ErrorConsulta(f"Los datos propuestos no son válidos: {e}") from None
        except ValueError as e:
            raise ErrorConsulta(str(e)) from None
        return {
            "resumen": resumen,
            "estado": "aplicado en el proyecto del agente (se deshace con deshacer; el "
            "archivo cambia con guardar_proyecto)",
        }

    def editar_edificio(self, operaciones: list[dict], descripcion: str) -> dict:
        """Arma o cambia el edificio con una lista de operaciones que se aplican en orden y
        entran todas o ninguna. Cada operación es un objeto {"operacion": nombre,
        ...argumentos}. Un argumento puede usar lo que devolvió una operación anterior
        del lote: "$k" (resultado de la operación k, desde 0) o "$k[i]". Pisos,
        materiales y secciones se nombran por su id o por su nombre, que es único
        (piso="Piso 1", material="H-25", seccion="C 30x30", también en tramos, destinos
        y cambios, y en id cuando la lista es la suya), incluso si se crearon antes en
        el mismo lote. Coordenadas y niveles en la unidad del edificio (m por omisión),
        secciones y espesores en mm, resistencias en MPa, cargas de superficie en kN/m².
        Las listas son pisos, ejes, materiales, secciones, columnas, vigas, losas, muros
        huecos (aberturas de escalera, ascensor, ductos o rampas: descuentan área,
        peso y cargas de las losas que tocan; no se usan elementos sin peso para
        armarlos) y cargas (en planta: agregar_carga con punto en kN, p1 y p2 en kN/m
        para tabiques y cerramientos, o contorno en kN/m², en el caso permanente,
        sobrecarga, techo o nieve; se reparten solas a vigas y muros, no se usan
        materiales con peso inflado ni vigas ficticias). Con el proyecto propio el
        cambio se aplica (y se puede deshacer); con la ventana queda como propuesta.
        ``descripcion`` dice en pocas palabras qué hace. Devuelve lo que dio cada
        operación (ids creados) y el resumen. Operaciones:"""
        p = self._editable()
        if not p.es_edificio:
            raise ErrorConsulta(
                "El proyecto es una estructura de barras: se edita con editar_barras."
            )
        try:
            nuevo, resultados = ops.aplicar_edificio(p.fisico or {}, operaciones)
        except ops.ErrorOperacion as e:
            raise ErrorConsulta(f"No se aplicó nada. {e}") from None
        return {**self._cambiar("fisico", nuevo, descripcion), "resultados": resultados}

    def editar_barras(self, operaciones: list[dict], descripcion: str) -> dict:
        """Arma o cambia la estructura de barras (pórtico plano) con una lista de
        operaciones que se aplican en orden y entran todas o ninguna. Cada operación
        es un objeto {"operacion": nombre, ...argumentos}. Un argumento puede usar lo
        que devolvió una operación anterior: "$k" o "$k[i]". Coordenadas, cargas y
        propiedades en las unidades del modelo (leer_datos "modelo"). Los casos se
        nombran (D, L, W); una carga en un caso que no existe lo crea. Con el
        proyecto propio el cambio se aplica (y se puede deshacer); con la ventana
        queda como propuesta. Operaciones:"""
        p = self._editable()
        if p.es_edificio:
            raise ErrorConsulta(
                "El proyecto es un edificio: su modelo de barras se genera solo. Se edita "
                "con editar_edificio."
            )
        try:
            nuevo, resultados = ops.aplicar_barras(p.modelo, operaciones)
        except ops.ErrorOperacion as e:
            raise ErrorConsulta(f"No se aplicó nada. {e}") from None
        return {**self._cambiar("modelo", nuevo, descripcion), "resultados": resultados}

    def reemplazar_datos(self, parte: str, datos: dict, descripcion: str) -> dict:
        """Reemplaza una parte completa del proyecto (leela antes con leer_datos y
        cambiá solo lo pedido): "modelo", "fisico", "diseno" (norma, acero y
        criterios de diseño), "edificio" (combinaciones, modal, P-Δ y sismo del edificio) o
        "dinamica". Nervi la valida. Con el proyecto propio se aplica (y se puede
        deshacer); con la ventana queda como propuesta."""
        if parte not in PARTES_PROPONIBLES:
            raise ErrorConsulta(f"La parte es una de {', '.join(PARTES_PROPONIBLES)}.")
        if not isinstance(datos, dict):
            raise ErrorConsulta("Los datos tienen que ser un objeto, como los de leer_datos.")
        return self._cambiar(parte, datos, descripcion)

    def aplicar_solucion(
        self,
        lista: str,
        elemento: int | str,
        b: float,
        h: float,
        juntos: list[int | str] | None = None,
        descripcion: str | None = None,
    ) -> dict:
        """Pone la sección rectangular b x h (mm) en una viga o columna del edificio
        ("vigas" o "columnas"; en una columna, en el tramo que no cumple) y en los
        juntos de la misma lista, como Aplicar en la ventana Resolver no
        cumplimientos: usa una sección igual si ya existe o agrega una ("V 25x60").
        Pensada para una solución de proponer_soluciones, que dice antes si cumple.
        Con el proyecto propio se aplica (y se puede deshacer); con la ventana queda
        como propuesta. Después, disenar_edificio o disenar_columnas para ver el
        resultado."""
        from ..design import soluciones
        from ..fisico import ModeloFisico

        lista = self._lista_diseno(lista)
        p0 = self._editable()
        if not p0.es_edificio:
            raise ErrorConsulta("El proyecto es una estructura de barras: no es un edificio.")
        for valor, nombre in ((b, "b"), (h, "h")):
            if isinstance(valor, bool) or not isinstance(valor, int | float) or not valor > 0:
                raise ErrorConsulta(f"{nombre} tiene que ser un número positivo en mm.")
        mf = ModeloFisico.desde_json(p0.fisico or {})
        id_ = self._id_elemento(mf, lista, elemento)
        otros = [self._id_elemento(mf, lista, j) for j in juntos or []]
        elementos = [(lista, i) for i in dict.fromkeys([id_, *otros])]
        _p, diseno = self._diseno_edificio_copia()
        nuevo = soluciones.aplicar(p0.fisico or {}, diseno, elementos, float(b), float(h))
        nombres = ", ".join(codigo_elemento(lst, mf.elemento(lst, i)) for lst, i in elementos)
        texto = descripcion or f"Sección {float(b) / 10:g}x{float(h) / 10:g} en {nombres}"
        return self._cambiar("fisico", nuevo, texto)

    # --- Proyecto propio del agente (nervi-mcp --editar) -----------------------------
    def _trabajo(self) -> FuenteTrabajo:
        if not isinstance(self.fuente, FuenteTrabajo):
            raise ErrorConsulta("Esta herramienta es del modo nervi-mcp --editar.")
        return self.fuente

    def _sin_cambios_perdidos(self, descartar_cambios: bool) -> None:
        p = self._trabajo().vivo
        if p.modificado and not descartar_cambios:
            raise ErrorConsulta(
                "El proyecto actual tiene cambios sin guardar. Guardalo con guardar_proyecto "
                "o, si la persona está de acuerdo, repetí con descartar_cambios=true."
            )

    def nuevo_proyecto(
        self,
        tipo: str = "edificio",
        longitud: str = "m",
        fuerza: str = "kN",
        descartar_cambios: bool = False,
    ) -> dict:
        """Empieza un proyecto vacío: "edificio" (se arma con editar_edificio; el
        modelo de cálculo se genera solo) o "barras" (pórtico plano armado con
        editar_barras). ``longitud`` es la unidad de las coordenadas (m, cm o mm) y
        ``fuerza`` la de las fuerzas de la estructura de barras (kN, N, kgf o tf).
        No se guarda hasta guardar_proyecto."""
        self._sin_cambios_perdidos(descartar_cambios)
        if tipo not in formato.TIPOS:
            raise ErrorConsulta(f'El tipo es "edificio" o "barras", no {tipo!r}.')
        doc = formato.Documento.nuevo(tipo)
        try:
            if tipo == "edificio":
                doc.fisico = formato.fisico.nuevo(longitud)
                formato.fisico.validar(doc.fisico)
            else:
                doc.modelo["unidades"] = {"fuerza": fuerza, "longitud": longitud}
                formato.validar(doc.modelo)
        except (formato.FormatoError, ValueError) as e:
            raise ErrorConsulta(f"Unidades no válidas: {e}") from None
        self._trabajo().vivo.nuevo(doc)
        self._cache = self._cache_edificio = None
        return {"tipo": tipo, "proyecto": self.fuente.descripcion}

    def abrir_proyecto(self, ruta: str, descartar_cambios: bool = False) -> dict:
        """Abre un .nrv de esta computadora como proyecto del agente. El archivo no
        cambia hasta guardar_proyecto (que deja la versión anterior como .bak)."""
        self._sin_cambios_perdidos(descartar_cambios)
        if not isinstance(ruta, str) or not ruta.strip():
            raise ErrorConsulta("Falta la ruta del archivo.")
        camino = Path(ruta.strip()).expanduser()
        try:
            self._trabajo().vivo.abrir(camino)
        except OSError as e:
            raise ErrorConsulta(f"No se puede leer {camino}: {e.strerror}.") from None
        except formato.FormatoError as e:
            raise ErrorConsulta(f"No se pudo abrir {camino.name}: {e}") from None
        self._cache = self._cache_edificio = None
        return self.resumen_proyecto()

    def guardar_proyecto(self, ruta: str | None = None, sobrescribir: bool = False) -> dict:
        """Guarda el proyecto del agente en un .nrv. Sin ruta, en el archivo que se
        abrió. Si el archivo ya existe, la versión anterior queda como .nrv.bak; un
        archivo que no es el abierto solo se reemplaza con sobrescribir=true, cuando
        la persona lo pidió."""
        p = self._trabajo().vivo
        if ruta is None or not str(ruta).strip():
            if p.ruta is None:
                raise ErrorConsulta("El proyecto es nuevo: decí en qué ruta guardarlo.")
            destino = p.ruta
        else:
            destino = Path(str(ruta).strip()).expanduser()
            if destino.suffix.lower() != ".nrv":
                destino = destino.with_suffix(".nrv")
        propio = p.ruta is not None and destino.resolve() == p.ruta.resolve()
        existe = destino.exists()
        if existe and not propio and not sobrescribir:
            raise ErrorConsulta(
                f"{destino} ya existe y no es el proyecto abierto. Elegí otra ruta o, si la "
                "persona lo pidió, repetí con sobrescribir=true."
            )
        try:
            p.guardar(destino, copia_bak=existe)
        except OSError as e:
            raise ErrorConsulta(f"No se pudo guardar {destino}: {e.strerror or e}") from None
        return {
            "guardado": str(p.ruta),
            "copia_anterior": f"{p.ruta}.bak" if existe else None,
        }

    def deshacer(self) -> dict:
        """Deshace el último cambio del proyecto del agente."""
        p = self._trabajo().vivo
        cambio = p.deshacer()
        if cambio is None:
            raise ErrorConsulta("No hay nada para deshacer.")
        return {"deshecho": cambio.descripcion, "se_puede_deshacer": p.que_deshacer}

    def rehacer(self) -> dict:
        """Vuelve a aplicar el último cambio deshecho del proyecto del agente."""
        p = self._trabajo().vivo
        cambio = p.rehacer()
        if cambio is None:
            raise ErrorConsulta("No hay nada para rehacer.")
        return {"rehecho": cambio.descripcion, "se_puede_rehacer": p.que_rehacer}

    # --- Herramientas con la ventana abierta -------------------------------------------
    def _vivo(self) -> Proyecto:
        if not isinstance(self.fuente, FuenteProyecto):
            raise ErrorConsulta(
                "Esta herramienta necesita la ventana de Nervi abierta y conectada; con un "
                "archivo solo se puede consultar."
            )
        return self.fuente.vivo

    def leer_seleccion(self) -> dict:
        """Lo que la persona tiene seleccionado en la ventana (un nudo o una barra) y la
        combinación que está mirando. Sirve para "esta barra" o "este nudo"."""
        p = self._vivo()
        sel = p.seleccion
        return {
            "seleccion": None
            if sel is None
            else {"tipo": sel.tipo, "id": f"{'N' if sel.tipo == 'nudo' else 'B'}{sel.id}"},
            "combinacion": p.combinacion or None,
        }

    def proponer_modelo(self, modelo: dict, descripcion: str) -> dict:
        """Propone reemplazar ``modelo.json`` por ``modelo`` (leelo antes con
        leer_modelo y cambiá solo lo pedido). No cambia nada: la persona ve el resumen
        en la ventana y la aplica o la descarta. ``descripcion`` dice en pocas
        palabras qué hace (por ejemplo "Agrega la carga de viento en B1")."""
        p = self._vivo()
        if not isinstance(modelo, dict):
            raise ErrorConsulta("El modelo tiene que ser un objeto, como el de leer_modelo.")
        if not isinstance(descripcion, str) or not descripcion.strip():
            raise ErrorConsulta("Falta la descripción de la propuesta.")
        try:
            propuesta = p.proponer(modelo, self.origen, descripcion.strip())
        except formato.FormatoError as e:
            raise ErrorConsulta(f"El modelo propuesto no es válido: {e}") from None
        except ValueError as e:
            raise ErrorConsulta(str(e)) from None
        return {
            "propuesta": propuesta.id,
            "resumen": propuesta.resumen,
            "estado": "pendiente: la persona la aplica o la descarta en la ventana de Nervi",
        }

    def proponer_dxf(
        self,
        ruta: str,
        capas: list[str] | None = None,
        unidad: str | None = None,
        tolerancia_mm: float = 10.0,
        al_origen: bool = True,
        empotrar_base: bool = False,
    ) -> dict:
        """Propone sumar al modelo las líneas de un dibujo DXF (en texto) de esta
        computadora, con el mismo importador que "Archivo > Importar DXF". No cambia
        nada: queda como propuesta que la persona aplica o descarta. ``capas`` son las
        que se importan (todas si no se dice); ``unidad`` la del dibujo (mm, cm, m, in,
        ft; si no se dice, la que declara el DXF); ``tolerancia_mm`` une puntos más
        cercanos que eso; ``al_origen`` lleva el dibujo al (0, 0) si el modelo está
        vacío; ``empotrar_base`` empotra los nudos nuevos más bajos. Devuelve las capas
        del dibujo, lo que se agrega y los avisos del importador. Los DWG no se leen
        (formato propietario): hay que exportarlos a DXF antes."""
        from ..importar import dxf

        p = self._vivo()
        if not isinstance(ruta, str) or not ruta.strip():
            raise ErrorConsulta("Falta la ruta del archivo DXF.")
        try:
            dibujo = dxf.leer(os.path.expanduser(ruta.strip()))
            r = dxf.importar(
                dibujo,
                capas=capas,
                unidad=unidad,
                base=p.modelo,
                tolerancia=float(tolerancia_mm) / 1000,
                al_origen=bool(al_origen),
                empotrar_base=bool(empotrar_base),
            )
        except OSError as e:
            raise ErrorConsulta(f"No se pudo abrir el archivo: {e.strerror or e}") from None
        except (dxf.DXFError, TypeError, ValueError) as e:
            raise ErrorConsulta(str(e)) from None
        if not r.barras_nuevas:
            raise ErrorConsulta("El dibujo no agrega ninguna barra al modelo.")
        nombre = os.path.basename(ruta.strip())
        propuesta = p.proponer(
            r.modelo,
            self.origen,
            f"Importar {nombre} ({r.nudos_nuevos} nudos, {r.barras_nuevas} barras)",
        )
        return {
            "propuesta": propuesta.id,
            "capas": {c: len(s) for c, s in dibujo.capas.items()},
            "unidad": unidad or dibujo.unidad,
            "nudos_nuevos": r.nudos_nuevos,
            "barras_nuevas": r.barras_nuevas,
            "avisos": r.avisos,
            "resumen": propuesta.resumen,
            "estado": "pendiente: la persona la aplica o la descarta en la ventana de Nervi",
        }

    def listar_propuestas(self) -> list[dict]:
        """Propuestas que siguen pendientes, con su resumen. Una que ya no aparece fue
        aplicada o descartada por la persona."""
        return [
            {
                "propuesta": x.id,
                "origen": x.origen,
                "descripcion": x.descripcion,
                "resumen": x.resumen,
            }
            for x in self._vivo().propuestas
        ]


#: Herramientas de consulta, en orden. Calculan y diseñan sin cambiar el proyecto.
NOMBRES = (
    "resumen_proyecto",
    "leer_modelo",
    "leer_datos",
    "revisar_modelo",
    "calcular",
    "listar_resultados",
    "leer_nudo",
    "leer_barra",
    "envolvente_barra",
    "leer_reacciones",
    "leer_verificaciones",
    "leer_modos",
    "esfuerzos_edificio",
    "leer_elemento_edificio",
    "modos_edificio",
    "disenar_edificio",
    "disenar_columnas",
    "reacciones_edificio",
    "derivas_edificio",
    "reparto_losas",
    "proponer_soluciones",
    "opciones_proyecto",
)
#: Herramientas que necesitan la ventana abierta.
NOMBRES_VENTANA = ("leer_seleccion", "proponer_modelo", "proponer_dxf", "listar_propuestas")
#: Herramientas de edición: directas en el proyecto propio, propuestas en la ventana.
NOMBRES_EDICION = ("editar_edificio", "editar_barras", "reemplazar_datos", "aplicar_solucion")
#: Herramientas del proyecto propio del agente (``nervi-mcp --editar``).
NOMBRES_TRABAJO = (
    "nuevo_proyecto",
    "abrir_proyecto",
    "guardar_proyecto",
    "deshacer",
    "rehacer",
)
#: Las que dejan una propuesta en la ventana.
PROPONEN = ("proponer_modelo", "proponer_dxf", *NOMBRES_EDICION)
#: Las que no son de solo lectura (cambian el proyecto o dejan una propuesta).
ESCRIBEN = (*PROPONEN, *NOMBRES_TRABAJO)


def nombres_de(fuente: Fuente | None) -> tuple[str, ...]:
    """Herramientas disponibles con ``fuente`` (``None``: la ventana, por el canal)."""
    if fuente is None or isinstance(fuente, FuenteProyecto):
        return NOMBRES + NOMBRES_VENTANA + NOMBRES_EDICION
    if isinstance(fuente, FuenteTrabajo):
        return NOMBRES + NOMBRES_EDICION + NOMBRES_TRABAJO
    return NOMBRES


def descripcion(nombre: str) -> str:
    """Descripción de la herramienta ``nombre`` para el agente: su documentación y, en
    las de edición por lotes, el catálogo de operaciones con sus argumentos."""
    texto = " ".join((getattr(Herramientas, nombre).__doc__ or "").split())
    if nombre == "editar_edificio":
        texto += "\n" + ops.catalogo_texto(ops.OPERACIONES_EDIFICIO)
    elif nombre == "editar_barras":
        texto += "\n" + ops.catalogo_texto(ops.OPERACIONES_BARRAS)
    return texto
