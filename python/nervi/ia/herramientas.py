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
import os
import warnings
from pathlib import Path
from typing import TYPE_CHECKING, Any

import numpy as np

from .. import CondicionamientoError, MecanismoError, formato
from ..proyecto import PARTES_PROPONIBLES, Proyecto, resumir_parte
from . import operaciones as ops

if TYPE_CHECKING:
    from ..design.edificio import TramoColumnaDiseno

#: Orden de las componentes que devuelven las herramientas.
COMPONENTES_NUDO = ("ux", "uy", "rz")
COMPONENTES_REACCION = ("Rx", "Ry", "Mz")
COMPONENTES_EXTREMO = ("N_i", "V_i", "M_i", "N_j", "V_j", "M_j")
ESFUERZOS = ("N", "V", "M")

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


def _lista(a) -> list:
    return np.asarray(a, dtype=np.float64).tolist()


def _por_componente(valores, nombres) -> dict[str, float]:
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

    @property
    def nombres(self) -> tuple[str, ...]:
        """Herramientas disponibles con esta fuente."""
        return nombres_de(self.fuente)

    def ejecutar(self, nombre: str, argumentos: dict | None = None):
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

    def _resuelto(self):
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

    def _resultado(self, res, nombre: str):
        if nombre not in res.casos and nombre not in res.combinaciones:
            raise ErrorConsulta(
                f"No hay un caso ni una combinación {nombre!r}. Hay: "
                + ", ".join([*res.combinaciones, *res.casos])
                + "."
            )
        return res[nombre]

    def _indice_nudo(self, indices, nudo) -> tuple[int, int]:
        n = _id(nudo, "N")
        if n not in indices.nudos:
            raise ErrorConsulta(
                f"No existe el nudo N{n}. Nudos: " + ", ".join(f"N{k}" for k in indices.nudos)
            )
        return n, indices.nudos[n]

    def _indice_barra(self, indices, barra) -> tuple[int, int]:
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
            _p, res, _i = self._resuelto()
            return {
                "tipo_proyecto": "barras",
                "estable": True,
                "casos": res.casos,
                "combinaciones": res.combinaciones,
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
    def _edificio(self):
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
    def _id_elemento(mf, lista: str, elemento: int | str) -> int:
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

    def _resultado_edificio(self, res, nombre: str):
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
        criterios de diseño), "edificio" (combinaciones y modal del edificio) o
        "dinamica". Nervi la valida. Con el proyecto propio se aplica (y se puede
        deshacer); con la ventana queda como propuesta."""
        if parte not in PARTES_PROPONIBLES:
            raise ErrorConsulta(f"La parte es una de {', '.join(PARTES_PROPONIBLES)}.")
        if not isinstance(datos, dict):
            raise ErrorConsulta("Los datos tienen que ser un objeto, como los de leer_datos.")
        return self._cambiar(parte, datos, descripcion)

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
)
#: Herramientas que necesitan la ventana abierta.
NOMBRES_VENTANA = ("leer_seleccion", "proponer_modelo", "proponer_dxf", "listar_propuestas")
#: Herramientas de edición: directas en el proyecto propio, propuestas en la ventana.
NOMBRES_EDICION = ("editar_edificio", "editar_barras", "reemplazar_datos")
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
