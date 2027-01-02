# SPDX-License-Identifier: GPL-3.0-or-later
"""Registro de normas: qué norma rige cada familia de un proyecto.

Nervi separa las normas en tres **familias** que se eligen por proyecto:

- ``cargas``: tipos de carga y combinaciones (y, más adelante, viento y espectro sísmico);
- ``hormigon``: diseño de hormigón armado (materiales, factores φ, verificaciones);
- ``acero``: diseño de estructuras de acero (Fase 9).

Cada norma se registra una vez con :func:`registrar` y el resto del programa (el
diseño, la memoria, la interfaz y el formato ``.nrv``) la consulta por su
identificador en vez de nombrarla a mano. Sumar una norma nueva es escribir su
módulo y registrarlo acá; ver ``docs/normas.md``.

>>> from nervi import normas
>>> normas.POR_DEFECTO["cargas"], normas.POR_DEFECTO["hormigon"]
('ASCE 7-16', 'ACI 318-19')
>>> n = normas.obtener("hormigon", "ACI 318-19")
>>> n.implementada, n.modulo
(True, 'nervi.design.aci318')
>>> [x.id for x in normas.disponibles("hormigon")]
['ACI 318-19', 'ACI 318-25', 'CIRSOC 201-2005']
>>> [x.id for x in normas.disponibles("acero")]
['AISC 360-22']
>>> normas.obtener("acero", "AISC 360-22").implementada
False
"""

from __future__ import annotations

import importlib
from dataclasses import dataclass
from types import ModuleType

#: Familias de norma y su nombre para mostrar.
FAMILIAS: dict[str, str] = {
    "cargas": "Cargas y combinaciones",
    "hormigon": "Hormigón armado",
    "acero": "Acero",
}


@dataclass(frozen=True)
class Norma:
    """Una norma registrada."""

    #: Identificador, el que se guarda en ``diseno.json`` (por ejemplo ``"ACI 318-19"``).
    id: str
    #: Una de :data:`FAMILIAS`.
    familia: str
    #: Cita completa para la hoja de normativa de la memoria.
    titulo: str
    #: Módulo de Python que la implementa (``None`` si todavía no está implementada).
    modulo: str | None = None
    #: Si sus resultados vienen de un módulo sin revisión de un ingeniero estructural.
    experimental: bool = True
    #: Prefijo con que se citan sus artículos (``"ACI 318-19 §22.5.1.1"``).
    prefijo: str = ""
    #: Otros nombres aceptados (por ejemplo ``"aci318-19"`` en ``design.generar``).
    alias: tuple[str, ...] = ()

    @property
    def implementada(self) -> bool:
        return self.modulo is not None

    @property
    def nombre(self) -> str:
        """Nombre corto para la interfaz: el identificador."""
        return self.id

    def cargar(self) -> ModuleType:
        """Importa el módulo que implementa la norma."""
        if self.modulo is None:
            raise ValueError(f"la norma {self.id} todavía no está implementada en Nervi")
        return importlib.import_module(self.modulo)

    def articulo(self, numero: str) -> str:
        """Cita de un artículo: ``articulo("22.5.1.1")`` → ``"ACI 318-19 §22.5.1.1"``."""
        return f"{self.prefijo or self.id} §{numero}"


_REGISTRO: dict[str, dict[str, Norma]] = {f: {} for f in FAMILIAS}

#: Norma de cada familia en un proyecto nuevo.
POR_DEFECTO: dict[str, str] = {
    "cargas": "ASCE 7-16",
    "hormigon": "ACI 318-19",
    "acero": "AISC 360-22",
}


def registrar(norma: Norma) -> Norma:
    """Registra ``norma`` en su familia. Un identificador repetido es un error."""
    if norma.familia not in FAMILIAS:
        raise ValueError(f"familia {norma.familia!r} desconocida; válidas: {list(FAMILIAS)}")
    fam = _REGISTRO[norma.familia]
    for clave in (norma.id, *norma.alias):
        if clave in fam or any(clave in n.alias for n in fam.values()):
            raise ValueError(f"la norma {clave!r} ya está registrada en {norma.familia!r}")
    fam[norma.id] = norma
    return norma


def obtener(familia: str, id: str) -> Norma:
    """La norma ``id`` (o uno de sus alias) de ``familia``."""
    if familia not in FAMILIAS:
        raise ValueError(f"familia {familia!r} desconocida; válidas: {list(FAMILIAS)}")
    fam = _REGISTRO[familia]
    if id in fam:
        return fam[id]
    for n in fam.values():
        if id in n.alias:
            return n
    raise ValueError(f"norma {id!r} desconocida para {familia}; disponibles: {ids(familia)}")


def disponibles(familia: str, *, solo_implementadas: bool = False) -> list[Norma]:
    """Normas registradas de ``familia``, en el orden en que se registraron."""
    if familia not in FAMILIAS:
        raise ValueError(f"familia {familia!r} desconocida; válidas: {list(FAMILIAS)}")
    return [n for n in _REGISTRO[familia].values() if n.implementada or not solo_implementadas]


def ids(familia: str) -> list[str]:
    """Identificadores de las normas de ``familia``."""
    return [n.id for n in disponibles(familia)]


def activas(diseno: dict | None) -> dict[str, Norma]:
    """La norma de cada familia según ``diseno.json`` (o las de por defecto)."""
    elegidas = dict(POR_DEFECTO)
    if diseno is not None:
        elegidas.update(diseno.get("normas", {}))
    return {f: obtener(f, elegidas[f]) for f in FAMILIAS}


def cita_caso(id: str, tipo: str) -> str:
    """Dónde define la norma de cargas ``id`` el tipo de carga ``tipo`` (``"D"``,
    ``"L"``, ``"Lr"``, ``"S"``, ``"W"``, ``"H"``, ``"E"`` o ``"combinaciones"``), sin
    el nombre de la norma; ``""`` si su módulo no lo dice o no está implementada.

    >>> cita_caso("ASCE 7-16", "Lr")
    '§4.8'
    >>> cita_caso("ASCE 7-16", "E")
    '§12.4.2'
    >>> cita_caso("ASCE 7-16", "R")
    ''
    """
    norma = obtener("cargas", id)
    if not norma.implementada:
        return ""
    citas: dict[str, str] = getattr(norma.cargar(), "CITAS_CASOS", {})
    return citas.get(tipo, "")


# --- Normas registradas ------------------------------------------------------------

registrar(
    Norma(
        id="ASCE 7-16",
        familia="cargas",
        titulo="ASCE/SEI 7-16 · Minimum Design Loads and Associated Criteria for "
        "Buildings and Other Structures (American Society of Civil Engineers)",
        # Las mismas combinaciones que ACI 318-19 §5.3.1, citando ASCE 7-16.
        modulo="nervi.design.normas.asce7_16",
        prefijo="ASCE 7-16",
    )
)
registrar(
    Norma(
        id="ACI 318-19",
        familia="hormigon",
        titulo="ACI 318-19 · Building Code Requirements for Structural Concrete "
        "(American Concrete Institute)",
        modulo="nervi.design.aci318",
        prefijo="ACI 318-19",
    )
)
registrar(
    Norma(
        id="ACI 318-25",
        familia="hormigon",
        titulo="ACI 318-25 · Building Code Requirements for Structural Concrete "
        "(American Concrete Institute)",
        prefijo="ACI 318-25",
    )
)
registrar(
    Norma(
        id="CIRSOC 101-2005",
        familia="cargas",
        titulo="CIRSOC 101-2005 · Reglamento Argentino de Cargas Permanentes y "
        "Sobrecargas Mínimas de Diseño para Edificios y Otras Estructuras (INTI-CIRSOC), "
        "con las combinaciones de CIRSOC 201-2005 §9.2.1",
        modulo="nervi.design.normas.cirsoc101_2005",
        prefijo="CIRSOC 101-2005",
    )
)
registrar(
    Norma(
        id="CIRSOC 201-2005",
        familia="hormigon",
        titulo="CIRSOC 201-2005 · Reglamento Argentino de Estructuras de Hormigón (INTI-CIRSOC)",
        # Vigas y columnas del pórtico y del edificio (nervi.design.hormigon); las
        # losas y el armado barra por barra todavía no.
        modulo="nervi.design.cirsoc201",
        prefijo="CIRSOC 201-2005",
    )
)
registrar(
    Norma(
        id="AISC 360-22",
        familia="acero",
        titulo="ANSI/AISC 360-22 · Specification for Structural Steel Buildings "
        "(American Institute of Steel Construction)",
        prefijo="AISC 360-22",
    )
)
