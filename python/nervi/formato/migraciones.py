# SPDX-License-Identifier: GPL-3.0-or-later
"""Migraciones del formato ``.nrv`` (``docs/formato-nrv.md`` §6).

Cada módulo del proyecto (``modelo``, y más adelante ``diseno``, ``resultados``…)
tiene su propia versión y su propia cadena de migraciones. Una migración es una
función pura ``migrar(datos) -> datos`` que lleva el módulo de la versión ``N``
a la ``N + 1``; ``datos`` es un diccionario ``miembro del ZIP -> JSON``.

Reglas que no se rompen (``AGENTS.md``): una migración publicada **nunca** se
borra ni se cambia, y cada versión de cada módulo tiene un archivo de referencia
en ``tests/datos/nrv/`` que el CI abre en cada cambio.
"""

from __future__ import annotations

from collections.abc import Callable

Datos = dict[str, dict]
Migracion = Callable[[Datos], Datos]


def diseno_1_a_2(datos: Datos) -> Datos:
    """``diseno`` 1 → 2: agrega ``criterios.diametros_columna`` con todos los
    diámetros, que es lo que la versión 1 usaba sin guardarlo. Los resultados no
    cambian."""
    d = dict(datos)
    diseno = dict(d["diseno.json"])
    criterios = dict(diseno.get("criterios", {}))
    criterios.setdefault("diametros_columna", [12, 16, 20, 25, 32])
    diseno["criterios"] = criterios
    d["diseno.json"] = diseno
    return d


def diseno_2_a_3(datos: Datos) -> Datos:
    """``diseno`` 2 → 3: ``norma`` (la de hormigón, siempre ``"ACI 318-19"``) pasa a
    ``normas``, con una norma por familia. Las familias que la versión 2 no guardaba
    toman las que usaba sin decirlo: las combinaciones de ACI 318-19 §5.3.1, que son
    las de ASCE/SEI 7-16 §2.3.1, y AISC 360-22 para el acero (todavía sin diseño).
    Los resultados no cambian."""
    d = dict(datos)
    diseno = {
        ("normas" if k == "norma" else k): (
            {"cargas": "ASCE 7-16", "hormigon": v, "acero": "AISC 360-22"} if k == "norma" else v
        )
        for k, v in d["diseno.json"].items()
    }
    d["diseno.json"] = diseno
    return d


def fisico_1_a_2(datos: Datos) -> Datos:
    """``fisico`` 1 → 2: la versión 2 solo suma claves opcionales (cargas de
    superficie de pisos y losas y peso específico de los materiales), así que un
    ``fisico.json`` 1 ya es válido como 2 y no cambia."""
    return dict(datos)


def fisico_2_a_3(datos: Datos) -> Datos:
    """``fisico`` 2 → 3: la versión 3 solo suma claves opcionales (``apoyo`` y
    ``resortes`` de columnas y muros, articulaciones en los extremos de vigas y
    columnas). Sin ellas, columnas y muros siguen empotrados en la base y las barras
    continuas, como en la versión 2: el ``fisico.json`` no cambia."""
    return dict(datos)


def fisico_3_a_4(datos: Datos) -> Datos:
    """``fisico`` 3 → 4: la versión 4 solo suma claves opcionales de las columnas
    (``tramos``, ``pandeo`` y ``recubrimiento``, Idea 6). Sin ellas, cada columna
    tiene una sola sección en toda su altura, como en la versión 3, y el diseño usa
    sus valores por defecto: el ``fisico.json`` no cambia."""
    return dict(datos)


def fisico_4_a_5(datos: Datos) -> Datos:
    """``fisico`` 4 → 5: la versión 5 solo suma claves opcionales (``techo``, ``nieve``
    y ``viento`` de pisos, ``techo`` y ``nieve`` de losas y ``empuje`` de muros, issue
    #150). Sin ellas el edificio tiene solo los casos ``D`` y ``L``, como en la
    versión 4: el ``fisico.json`` no cambia."""
    return dict(datos)


def fisico_5_a_6(datos: Datos) -> Datos:
    """``fisico`` 5 → 6: la versión 6 solo suma la lista ``huecos`` (aberturas en
    las losas, issue #148). Sin ella no hay huecos, como en la versión 5: el
    ``fisico.json`` no cambia."""
    return dict(datos)


def fisico_6_a_7(datos: Datos) -> Datos:
    """``fisico`` 6 → 7: la versión 7 solo suma la clave opcional ``fijo`` de las
    columnas (punto fijo, issue #144). Sin ella vale ``"centro"``: ``punto`` es el eje
    de la columna, como en la versión 6, y el ``fisico.json`` no cambia."""
    return dict(datos)


def fisico_7_a_8(datos: Datos) -> Datos:
    """``fisico`` 7 → 8: la versión 8 solo suma la lista ``cargas`` (cargas puntuales,
    lineales y en zonas en la planta, U19). Sin ella no hay cargas en planta, como en
    la versión 7: el ``fisico.json`` no cambia."""
    return dict(datos)


def fisico_8_a_9(datos: Datos) -> Datos:
    """``fisico`` 8 → 9: la versión 9 solo suma la lista ``destinos`` y la clave
    opcional ``destino`` de pisos y losas (cargas por uso, C8). Sin ellas las cargas
    son las de cada piso y losa, como en la versión 8: el ``fisico.json`` no cambia."""
    return dict(datos)


def edificio_1_a_2(datos: Datos) -> Datos:
    """``edificio`` 1 → 2: la versión 2 solo admite más casos en las combinaciones
    propias y en la masa (``Lr``, ``S``, ``H``, ``Wx`` y ``Wy``, issue #150), así que un
    ``edificio.json`` 1 ya es válido como 2 y no cambia."""
    return dict(datos)


def edificio_2_a_3(datos: Datos) -> Datos:
    """``edificio`` 2 → 3: la versión 3 solo suma la clave opcional ``analisis``
    (segundo orden P-Δ, issue #19). Sin ella el análisis es lineal, como en la versión 2,
    así que un ``edificio.json`` 2 ya es válido como 3 y no cambia."""
    return dict(datos)


def edificio_3_a_4(datos: Datos) -> Datos:
    """``edificio`` 3 → 4: la versión 4 solo suma la clave opcional ``sismo`` (el sismo
    de diseño, C11, #81) y, con ella, el caso ``E`` en las combinaciones. Sin ella no
    hay sismo, como en la versión 3, así que un ``edificio.json`` 3 ya es válido como 4
    y no cambia."""
    return dict(datos)


def historial_1_a_2(datos: Datos) -> Datos:
    """``historial`` 1 → 2: la versión 2 solo admite dos partes más en cada cambio
    (``fisico`` y ``edificio``), así que un ``historial.json`` 1 ya es válido como 2
    y no cambia."""
    return dict(datos)


def proyecto_1_a_2(datos: Datos) -> Datos:
    """``proyecto`` 1 → 2: la versión 2 solo suma la clave opcional ``memoria``
    (capítulos quitados de la memoria, U10). Un ``proyecto.json`` 1 ya es válido como 2
    y no cambia."""
    return dict(datos)


#: módulo -> versión de origen -> función que lleva a la versión siguiente.
MIGRACIONES: dict[str, dict[int, Migracion]] = {
    "modelo": {},
    "diseno": {1: diseno_1_a_2, 2: diseno_2_a_3},
    "dinamica": {},
    "proyecto": {1: proyecto_1_a_2},
    "historial": {1: historial_1_a_2},
    "fisico": {
        1: fisico_1_a_2,
        2: fisico_2_a_3,
        3: fisico_3_a_4,
        4: fisico_4_a_5,
        5: fisico_5_a_6,
        6: fisico_6_a_7,
        7: fisico_7_a_8,
        8: fisico_8_a_9,
    },
    "edificio": {1: edificio_1_a_2, 2: edificio_2_a_3, 3: edificio_3_a_4},
    "calco": {},
    "armados": {},
}


def migrar(modulo: str, datos: Datos, desde: int, hasta: int) -> Datos:
    """Aplica en cadena las migraciones de ``modulo`` desde ``desde`` hasta ``hasta``."""
    cadena = MIGRACIONES.get(modulo, {})
    version = desde
    while version < hasta:
        if version not in cadena:
            raise LookupError(
                f"falta la migración del módulo {modulo!r} de {version} a {version + 1}"
            )
        datos = cadena[version](datos)
        version += 1
    return datos
