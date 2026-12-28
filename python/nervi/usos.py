# SPDX-License-Identifier: GPL-3.0-or-later
"""Cargas por uso de los locales (C8, issue #79).

Cada norma de cargas trae su catálogo de **destinos** (vivienda, oficinas,
cubierta…) con la tabla donde da la sobrecarga mínima de ese uso. Nervi cita la
tabla y no transcribe sus valores (``docs/normas.md``): quien proyecta carga los
kN/m² una vez, en su **biblioteca** (un diccionario ``clave → kN/m²`` que la interfaz
guarda entre proyectos), y cada proyecto los toma de ahí.

En el modelo físico, un destino es un elemento de la lista ``destinos`` (``.nrv``
``fisico`` 9) y los pisos y las losas lo nombran con ``destino``; el reparto de
cargas toma su valor (:func:`nervi.reparto.cargas_losa`).

>>> from nervi.fisico import ModeloFisico
>>> mf = ModeloFisico()
>>> [d.clave for d in catalogo("ASCE 7-16")][:3]
['vivienda', 'hotel', 'oficina']
>>> catalogo("CIRSOC 101-2005")[0].cita
'CIRSOC 101-2005 Tabla 4.1'
>>> v = agregar_destino(mf, "vivienda", "ASCE 7-16", biblioteca={"vivienda": 2.0})
>>> mf.elemento("destinos", v)["valor"]
2.0
>>> reducible(mf.elemento("destinos", v))
True
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING

from . import normas

if TYPE_CHECKING:
    from .fisico import ModeloFisico

#: Por encima de esta sobrecarga no se reduce, cualquiera sea el destino (ASCE 7-16
#: §4.7.3; CIRSOC 101-2005 §4.8). Igual a
#: ``nervi_core::predimensionado::SOBRECARGA_MAXIMA_REDUCIBLE``.
SOBRECARGA_MAXIMA_REDUCIBLE = 4.79


@dataclass(frozen=True)
class DestinoNorma:
    """Un destino del catálogo de una norma de cargas."""

    clave: str
    nombre: str
    #: ``"sobrecarga"`` (caso ``L``) o ``"techo"`` (caso ``Lr``).
    caso: str
    #: Si su sobrecarga se puede reducir por área de influencia.
    reducible: bool
    #: Dónde da la norma su sobrecarga mínima (``"ASCE 7-16 Tabla 4.3-1"``).
    cita: str


def catalogo(norma_cargas: str) -> list[DestinoNorma]:
    """Destinos de la norma de cargas ``norma_cargas`` (vacío si no tiene catálogo)."""
    norma = normas.obtener("cargas", norma_cargas)
    if not norma.implementada:
        return []
    modulo = norma.cargar()
    destinos: tuple[tuple[str, str, str, bool], ...] = getattr(modulo, "DESTINOS", ())
    citas: dict[str, str] = getattr(modulo, "CITAS_DESTINOS", {})
    prefijo = norma.prefijo or norma.id
    return [
        DestinoNorma(clave, nombre, caso, red, f"{prefijo} {citas.get(caso, '')}".strip())
        for clave, nombre, caso, red in destinos
    ]


def del_catalogo(norma_cargas: str, clave: str) -> DestinoNorma:
    """El destino ``clave`` del catálogo de ``norma_cargas``."""
    for d in catalogo(norma_cargas):
        if d.clave == clave:
            return d
    raise KeyError(f"la norma {norma_cargas} no tiene el destino {clave!r}")


def agregar_destino(
    mf: ModeloFisico,
    clave: str,
    norma_cargas: str,
    *,
    valor: float | None = None,
    biblioteca: Mapping[str, float] | None = None,
) -> int:
    """Suma al modelo físico ``mf`` el destino ``clave`` del catálogo, con su nombre y
    su caso. Su ``valor`` (kN/m²) es el dado o, si no, el de la ``biblioteca``; si no
    hay ninguno, queda sin valor hasta que se lo carguen. Devuelve su id."""
    d = del_catalogo(norma_cargas, clave)
    if valor is None and biblioteca is not None:
        valor = biblioteca.get(clave)
    return mf.agregar_destino(d.nombre, d.caso, clave=clave, valor=valor)


def reducible(destino: Mapping, norma_cargas: str | None = None) -> bool:
    """Si la sobrecarga del ``destino`` (elemento de ``fisico.json``) se puede reducir
    por área de influencia: la que diga el destino o, si no, el catálogo (sí, para un
    destino propio), y nunca con más de 4,79 kN/m² ni en cubiertas inaccesibles."""
    if destino["caso"] != "sobrecarga":
        return False
    if float(destino.get("valor", 0.0)) > SOBRECARGA_MAXIMA_REDUCIBLE:
        return False
    if "reducible" in destino:
        return bool(destino["reducible"])
    clave = destino.get("clave")
    if clave is None:
        return True
    for d in catalogo(norma_cargas or normas.POR_DEFECTO["cargas"]):
        if d.clave == clave:
            return d.reducible
    return True


def sin_valor(mf: ModeloFisico) -> list[int]:
    """Ids de los destinos que todavía no tienen su carga."""
    return [d["id"] for d in mf.lista("destinos") if "valor" not in d]
