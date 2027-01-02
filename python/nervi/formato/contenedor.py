# SPDX-License-Identifier: GPL-3.0-or-later
"""Contenedor ZIP de los proyectos ``.nrv`` (``docs/formato-nrv.md`` §2, §3 y §6)."""

from __future__ import annotations

import json
import os
import re
import shutil
import zipfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, NoReturn

from . import armados as _armados
from . import calco as _calco
from . import dinamica as _dinamica
from . import diseno as _diseno
from . import edificio as _edificio
from . import fisico as _fisico
from . import historial as _historial
from . import migraciones
from . import modelo as _modelo
from . import proyecto as _proyecto
from .errores import FormatoError

if TYPE_CHECKING:
    from ..modelo import Modelo

MIMETYPE = "application/vnd.nervi.proyecto+zip"
#: Versión del contenedor (ZIP + manifiesto). Cambia solo si cambia la estructura
#: del contenedor, no cuando un módulo agrega datos (§6).
VERSION_ESQUEMA = 1
FORMATO = "nervi.proyecto"
MANIFIESTO = "nervi.json"

#: Límites del lector (§2.2).
MAX_BYTES_MIEMBRO = 200 * 1024 * 1024
MAX_MIEMBROS = 10_000

_NOMBRE_MODULO = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)*$")


@dataclass(frozen=True)
class Modulo:
    """Un módulo que este programa sabe leer y escribir (§3.1)."""

    nombre: str
    version: int
    miembros: tuple[str, ...]
    requerido: bool

    def entrada(self) -> dict:
        return {
            "version": self.version,
            "miembros": list(self.miembros),
            "requerido": self.requerido,
        }


#: Módulos que conoce esta versión de Nervi y la versión que escribe de cada uno.
MODULOS: dict[str, Modulo] = {
    "modelo": Modulo("modelo", 1, (_modelo.MIEMBRO,), requerido=True),
    # Datos de diseño (Fase 3): se escribe solo si el proyecto los tiene.
    # Versión 2: agrega los diámetros permitidos para columnas (migración en migraciones.py).
    "diseno": Modulo("diseno", 3, (_diseno.MIEMBRO,), requerido=False),
    # Datos del análisis modal y espectral (Fase 2b): solo si el proyecto los tiene.
    "dinamica": Modulo("dinamica", 1, (_dinamica.MIEMBRO,), requerido=False),
    # Cambios propuestos por un agente de IA, un importador o un complemento y
    # aplicados por la persona: solo si el proyecto tiene alguno.
    "historial": Modulo("historial", 2, (_historial.MIEMBRO,), requerido=False),
    # Datos del proyecto para la carátula de la memoria: solo si el proyecto los tiene.
    "proyecto": Modulo("proyecto", 2, (_proyecto.MIEMBRO,), requerido=False),
    # Modelo físico del edificio (Fase 7, #73): pisos, ejes, vigas, columnas, losas y
    # muros. Solo si el proyecto lo tiene; no cambia el modelo analítico.
    # Versión 3: vínculo con la fundación de columnas y muros y articulaciones en los
    # extremos de vigas y columnas (C4). Migración en migraciones.py.
    # Versión 5: casos Lr, S, W y H (techo, nieve, viento por piso y empuje en muros, #150).
    # Versión 6: huecos en las losas de un piso (#148).
    "fisico": Modulo("fisico", 9, (_fisico.MIEMBRO,), requerido=False),
    # Cálculo del edificio (C4): combinaciones propias y datos del análisis modal del
    # modelo generado. Solo si el proyecto los tiene.
    # Versión 2: las combinaciones y la masa admiten los casos Lr, S, H, Wx y Wy (#150).
    # Versión 3: segundo orden P-Δ (analisis). Versión 4: el sismo de diseño (sismo) y
    # el caso E en las combinaciones (C11, #81).
    "edificio": Modulo("edificio", 4, (_edificio.MIEMBRO,), requerido=False),
    # Calcos del edificio (Idea 5, M30): capas de un DXF que se ven detrás de una planta
    # para dibujar encima. Solo si el proyecto tiene alguno.
    "calco": Modulo("calco", 1, (_calco.MIEMBRO,), requerido=False),
    # Armados editados a mano de las vigas del edificio (Idea 12): solo si el proyecto
    # tiene alguno.
    "armados": Modulo("armados", 1, (_armados.MIEMBRO,), requerido=False),
}


def _version_programa() -> str:
    from importlib.metadata import PackageNotFoundError, version

    try:
        return version("nervi")
    except PackageNotFoundError:  # sin metadatos (por ejemplo, desde el código fuente)
        return "desconocida"


def _ahora() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


#: Tipos de proyecto (Idea 10) y su nombre en la interfaz.
TIPOS = {"edificio": "Edificio", "barras": "Estructura de barras"}


@dataclass
class Documento:
    """Un proyecto de Nervi en memoria.

    ``modelo`` es el diccionario de ``modelo.json``; ``otros`` guarda, sin
    interpretarlos, los miembros del ZIP que este programa no conoce
    (``vista.json``, ``adjuntos/…``, módulos de versiones más nuevas) para
    escribirlos igual al guardar. ``migrado_desde`` dice, por módulo, la versión
    original si al abrir hubo que migrarlo (``{"modelo": 1}``), y ``avisos``
    explica lo que se conservó sin leer. ``diseno`` es el diccionario de
    ``diseno.json`` (``None`` si el proyecto todavía no tiene datos de diseño) y
    ``dinamica`` el de ``dinamica.json`` (``None`` sin datos de dinámica),
    ``historial`` el de ``historial.json`` (``None`` si nadie más que la persona
    cambió el proyecto), ``proyecto`` el de ``proyecto.json`` (``None`` sin datos
    del proyecto), ``fisico`` el de ``fisico.json`` (``None`` sin modelo físico) y
    ``edificio`` el de ``edificio.json`` (``None`` si el edificio se calcula con las
    combinaciones de la norma y la masa por defecto) y ``calco`` el de ``calco.json``
    (``None`` sin calcos) y ``armados`` el de ``armados.json`` (``None`` sin armados
    editados)."""

    modelo: dict
    manifiesto: dict = field(default_factory=dict)
    otros: dict[str, bytes] = field(default_factory=dict)
    migrado_desde: dict[str, int] | None = None
    avisos: list[str] = field(default_factory=list)
    diseno: dict | None = None
    dinamica: dict | None = None
    historial: dict | None = None
    proyecto: dict | None = None
    fisico: dict | None = None
    edificio: dict | None = None
    calco: dict | None = None
    armados: dict | None = None

    @classmethod
    def nuevo(cls, tipo: str = "barras") -> Documento:
        """Un proyecto vacío del ``tipo`` dado (:data:`TIPOS`): ``"barras"`` (estructura
        de barras, solo ``modelo.json``) o ``"edificio"`` (con ``fisico.json`` vacío)."""
        if tipo not in TIPOS:
            raise ValueError(f"tipo de proyecto desconocido: {tipo!r}; válidos {tuple(TIPOS)}")
        doc = cls(_modelo.nuevo(), {"formato": FORMATO, "version_esquema": VERSION_ESQUEMA})
        if tipo == "edificio":
            doc.fisico = _fisico.nuevo()
        return doc

    @property
    def tipo(self) -> str:
        """Tipo de proyecto (Idea 10, ``docs/formato-nrv.md`` §3.2): ``"edificio"`` si
        tiene modelo físico (``fisico.json``), del que se genera el modelo de cálculo;
        si no, ``"barras"``, una estructura de barras armada a mano en ``modelo.json``.
        Se deduce de los módulos, así que todo archivo guardado antes lo tiene."""
        return "edificio" if self.fisico is not None else "barras"

    @classmethod
    def desde_modelo(
        cls, m: Modelo, combinaciones: dict[str, dict[str, float]] | None = None
    ) -> Documento:
        doc = cls.nuevo()
        doc.modelo = _modelo.desde_modelo(m, combinaciones)
        return doc


def tipo_de_archivo(ruta: str | Path) -> str:
    """Tipo de proyecto (:data:`TIPOS`) de un ``.nrv`` sin abrirlo entero: alcanza con
    los módulos de su manifiesto (ver :attr:`Documento.tipo`)."""
    try:
        with zipfile.ZipFile(ruta) as zf:
            modulos = _modulos_del_manifiesto(_leer_json(zf, MANIFIESTO))
    except (zipfile.BadZipFile, OSError) as e:
        raise FormatoError(f"no se pudo leer el archivo ({e})", str(ruta)) from e
    return "edificio" if "fisico" in modulos else "barras"


def _nombre_seguro(nombre: str) -> bool:
    p = PurePosixPath(nombre)
    return (
        bool(nombre)
        and "\\" not in nombre
        and not p.is_absolute()
        and ".." not in p.parts
        and not (len(nombre) > 1 and nombre[1] == ":")
    )


def _leer_json(zf: zipfile.ZipFile, nombre: str) -> dict:
    try:
        datos = zf.read(nombre)
    except KeyError:
        raise FormatoError("falta este miembro obligatorio", nombre) from None
    try:
        valor = json.loads(datos.decode("utf-8"), parse_constant=_rechazar_constante)
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        raise FormatoError(f"JSON inválido ({e})", nombre) from None
    if not isinstance(valor, dict):
        raise FormatoError("tiene que ser un objeto JSON", nombre)
    return valor


def _rechazar_constante(nombre: str) -> NoReturn:
    raise json.JSONDecodeError(f"{nombre} no está permitido", nombre, 0)


def _modulos_del_manifiesto(manifiesto: dict) -> dict[str, dict]:
    """Lee y valida ``modulos`` (§3.1). Un manifiesto sin ``modulos`` es de un
    archivo guardado antes de que existieran: tiene solo el módulo ``modelo``."""
    if "modulos" not in manifiesto:
        return {"modelo": MODULOS["modelo"].entrada() | {"version": 1}}
    modulos = manifiesto["modulos"]
    if not isinstance(modulos, dict):
        raise FormatoError("tiene que ser un objeto", MANIFIESTO, "modulos")
    for nombre, entrada in modulos.items():
        ruta = f"modulos.{nombre}"
        if not _NOMBRE_MODULO.match(nombre):
            raise FormatoError("nombre de módulo no permitido", MANIFIESTO, ruta)
        if not isinstance(entrada, dict):
            raise FormatoError("tiene que ser un objeto", MANIFIESTO, ruta)
        version = entrada.get("version")
        if not isinstance(version, int) or isinstance(version, bool) or version < 1:
            raise FormatoError("tiene que ser un entero ≥ 1", MANIFIESTO, f"{ruta}.version")
        miembros = entrada.get("miembros")
        if (
            not isinstance(miembros, list)
            or not miembros
            or not all(isinstance(m, str) and _nombre_seguro(m) for m in miembros)
        ):
            raise FormatoError(
                "tiene que ser una lista de nombres de miembros", MANIFIESTO, f"{ruta}.miembros"
            )
        if not isinstance(entrada.get("requerido", False), bool):
            raise FormatoError("tiene que ser true o false", MANIFIESTO, f"{ruta}.requerido")
    if "modelo" not in modulos:
        raise FormatoError("falta el módulo obligatorio 'modelo'", MANIFIESTO, "modulos")
    return modulos


def abrir(ruta: str | os.PathLike) -> Documento:
    """Abre un ``.nrv``, aplica las migraciones necesarias y valida el modelo.

    Un módulo que este programa no conoce, o de una versión más nueva, se
    conserva sin leer si no es ``requerido`` (queda un aviso en
    ``Documento.avisos``); si es ``requerido``, el archivo no se abre."""
    try:
        zf = zipfile.ZipFile(ruta)
    except zipfile.BadZipFile:
        raise FormatoError("no es un proyecto de Nervi (no es un archivo ZIP)") from None
    with zf:
        infos = zf.infolist()
        if not infos or infos[0].filename != "mimetype":
            raise FormatoError("no es un proyecto de Nervi (falta 'mimetype' al comienzo)")
        if infos[0].compress_type != zipfile.ZIP_STORED:
            raise FormatoError("tiene que estar sin comprimir", "mimetype")
        if zf.read("mimetype") != MIMETYPE.encode("ascii"):
            raise FormatoError(f"no es un proyecto de Nervi (se esperaba {MIMETYPE})", "mimetype")
        if len(infos) > MAX_MIEMBROS:
            raise FormatoError(f"tiene más de {MAX_MIEMBROS} miembros")
        for info in infos:
            if not _nombre_seguro(info.filename):
                raise FormatoError("nombre de miembro no permitido", info.filename)
            if info.file_size > MAX_BYTES_MIEMBRO:
                raise FormatoError("supera los 200 MB descomprimidos", info.filename)

        manifiesto = _leer_json(zf, MANIFIESTO)
        if manifiesto.get("formato") != FORMATO:
            raise FormatoError(f"'formato' tiene que ser {FORMATO!r}", MANIFIESTO, "formato")
        version = manifiesto.get("version_esquema")
        if not isinstance(version, int) or isinstance(version, bool) or version < 1:
            raise FormatoError("tiene que ser un entero ≥ 1", MANIFIESTO, "version_esquema")
        if version > VERSION_ESQUEMA:
            raise FormatoError(
                f"Este archivo es del formato {version}; esta versión de Nervi lee hasta el "
                f"{VERSION_ESQUEMA}. Actualizá Nervi."
            )
        modulos = _modulos_del_manifiesto(manifiesto)

        avisos: list[str] = []
        migrado: dict[str, int] = {}
        leidos: dict[str, dict] = {}
        for nombre, entrada in modulos.items():
            conocido = MODULOS.get(nombre)
            requerido = entrada.get("requerido", False) or nombre == "modelo"
            v = entrada["version"]
            if conocido is None or v > conocido.version:
                motivo = (
                    f"usa el módulo {nombre!r}, que esta versión de Nervi no conoce"
                    if conocido is None
                    else f"usa el módulo {nombre!r} versión {v}; esta versión de Nervi "
                    f"lee hasta la {conocido.version}"
                )
                if requerido:
                    raise FormatoError(f"Este proyecto {motivo}. Actualizá Nervi.")
                avisos.append(
                    f"El proyecto {motivo}. Se conserva sin cambios al guardar, pero no se "
                    "muestra ni se actualiza."
                )
                continue
            datos = {m: _leer_json(zf, m) for m in entrada["miembros"]}
            if v < conocido.version:
                datos = migraciones.migrar(nombre, datos, v, conocido.version)
                migrado[nombre] = v
            leidos.update(datos)

        modelo = leidos[_modelo.MIEMBRO]
        _modelo.validar(modelo)
        diseno = leidos.get(_diseno.MIEMBRO)
        if diseno is not None:
            _diseno.validar(diseno)
            sha = diseno.get("modelo_sha256")
            if sha and sha != _diseno.huella(zf.read(_modelo.MIEMBRO)):
                avisos.append(
                    "El modelo cambió después de guardar los datos de diseño (lo editó un "
                    "programa que no los conoce). Revisá los tipos y las secciones de las "
                    "barras antes de diseñar."
                )
        dinamica = leidos.get(_dinamica.MIEMBRO)
        if dinamica is not None:
            _dinamica.validar(dinamica)
        historial = leidos.get(_historial.MIEMBRO)
        if historial is not None:
            _historial.validar(historial)
        proyecto = leidos.get(_proyecto.MIEMBRO)
        if proyecto is not None:
            _proyecto.validar(proyecto)
        fisico = leidos.get(_fisico.MIEMBRO)
        if fisico is not None:
            _fisico.validar(fisico)
        edificio = leidos.get(_edificio.MIEMBRO)
        if edificio is not None:
            _edificio.validar(edificio)
        calco = leidos.get(_calco.MIEMBRO)
        if calco is not None:
            _calco.validar(calco)
        armados = leidos.get(_armados.MIEMBRO)
        if armados is not None:
            _armados.validar(armados)
        propios = {"mimetype", MANIFIESTO, *leidos}
        otros = {
            i.filename: zf.read(i.filename)
            for i in infos
            if i.filename not in propios and not i.is_dir()
        }
    manifiesto["modulos"] = modulos
    return Documento(
        modelo,
        manifiesto,
        otros,
        migrado or None,
        avisos,
        diseno,
        dinamica,
        historial=historial,
        proyecto=proyecto,
        fisico=fisico,
        edificio=edificio,
        calco=calco,
        armados=armados,
    )


def guardar(doc: Documento, ruta: str | os.PathLike, copia_bak: bool = False) -> None:
    """Guarda el documento con escritura segura: ``.tmp``, ``fsync`` y ``os.replace``.

    Con ``copia_bak=True`` deja el archivo anterior como ``<ruta>.bak``."""
    _modelo.validar(doc.modelo)
    if doc.diseno is not None:
        _diseno.validar(doc.diseno)
    if doc.dinamica is not None:
        _dinamica.validar(doc.dinamica)
    if doc.historial is not None:
        _historial.validar(doc.historial)
    if doc.proyecto is not None:
        _proyecto.validar(doc.proyecto)
    if doc.fisico is not None:
        _fisico.validar(doc.fisico)
    if doc.edificio is not None:
        _edificio.validar(doc.edificio)
    if doc.calco is not None:
        _calco.validar(doc.calco)
    if doc.armados is not None:
        _armados.validar(doc.armados)
    ruta = Path(ruta)
    ahora = _ahora()
    manifiesto = {k: v for k, v in doc.manifiesto.items()}
    manifiesto.update(
        formato=FORMATO,
        version_esquema=VERSION_ESQUEMA,
        generador={"nombre": "Nervi", "version": _version_programa()},
        modificado=ahora,
    )
    manifiesto.setdefault("creado", ahora)
    # Módulos que no se pudieron leer: se conservan tal cual, igual que sus miembros.
    modulos = {
        nombre: entrada
        for nombre, entrada in manifiesto.get("modulos", {}).items()
        if nombre not in MODULOS or entrada["version"] > MODULOS[nombre].version
    }
    presentes = {"modelo"}
    presentes |= {"diseno"} if doc.diseno is not None else set()
    presentes |= {"dinamica"} if doc.dinamica is not None else set()
    presentes |= {"historial"} if doc.historial is not None else set()
    presentes |= {"proyecto"} if doc.proyecto is not None else set()
    presentes |= {"fisico"} if doc.fisico is not None else set()
    presentes |= {"edificio"} if doc.edificio is not None else set()
    presentes |= {"calco"} if doc.calco is not None else set()
    presentes |= {"armados"} if doc.armados is not None else set()
    modulos.update(
        {n: m.entrada() for n, m in MODULOS.items() if n not in modulos and n in presentes}
    )
    manifiesto["modulos"] = modulos

    def _json(valor: object) -> bytes:
        texto = json.dumps(valor, ensure_ascii=False, indent=2, allow_nan=False)
        return (texto + "\n").encode("utf-8")

    miembros = {MANIFIESTO: _json(manifiesto), _modelo.MIEMBRO: _json(doc.modelo)}
    # Si el archivo traía un módulo "diseno" más nuevo, se conserva ese y no se pisa.
    if doc.diseno is not None and modulos["diseno"]["version"] <= MODULOS["diseno"].version:
        # La huella permite saber al abrir si otro programa cambió el modelo.
        doc.diseno["modelo_sha256"] = _diseno.huella(miembros[_modelo.MIEMBRO])
        miembros[_diseno.MIEMBRO] = _json(doc.diseno)
    if doc.dinamica is not None and modulos["dinamica"]["version"] <= MODULOS["dinamica"].version:
        miembros[_dinamica.MIEMBRO] = _json(doc.dinamica)
    if (
        doc.historial is not None
        and modulos["historial"]["version"] <= MODULOS["historial"].version
    ):
        miembros[_historial.MIEMBRO] = _json(doc.historial)
    if doc.proyecto is not None and modulos["proyecto"]["version"] <= MODULOS["proyecto"].version:
        miembros[_proyecto.MIEMBRO] = _json(doc.proyecto)
    if doc.fisico is not None and modulos["fisico"]["version"] <= MODULOS["fisico"].version:
        miembros[_fisico.MIEMBRO] = _json(doc.fisico)
    if doc.edificio is not None and modulos["edificio"]["version"] <= MODULOS["edificio"].version:
        miembros[_edificio.MIEMBRO] = _json(doc.edificio)
    if doc.calco is not None and modulos["calco"]["version"] <= MODULOS["calco"].version:
        miembros[_calco.MIEMBRO] = _json(doc.calco)
    if doc.armados is not None and modulos["armados"]["version"] <= MODULOS["armados"].version:
        miembros[_armados.MIEMBRO] = _json(doc.armados)

    tmp = ruta.with_name(ruta.name + ".tmp")
    with open(tmp, "wb") as f:
        with zipfile.ZipFile(f, "w") as zf:
            info = zipfile.ZipInfo("mimetype", date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_STORED
            zf.writestr(info, MIMETYPE.encode("ascii"))
            for nombre, datos in miembros.items():
                zf.writestr(nombre, datos, zipfile.ZIP_DEFLATED)
            for nombre, datos in doc.otros.items():
                zf.writestr(nombre, datos, zipfile.ZIP_DEFLATED)
        f.flush()
        os.fsync(f.fileno())
    if copia_bak and ruta.exists():
        shutil.copy2(ruta, ruta.with_name(ruta.name + ".bak"))
    os.replace(tmp, ruta)
    doc.manifiesto = manifiesto
