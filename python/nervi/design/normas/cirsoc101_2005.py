# SPDX-License-Identifier: GPL-3.0-or-later
"""Cargas según CIRSOC 101-2005 y combinaciones de CIRSOC 201-2005 (experimental).

En la normativa argentina el reglamento de cargas (CIRSOC 101-2005, *Cargas
permanentes y sobrecargas mínimas de diseño*) define las cargas nominales y deja
las combinaciones a cada reglamento de material (§1.1.3). Esta norma de cargas usa
las combinaciones de resistencia del reglamento de hormigón, CIRSOC 201-2005
§9.2.1, ecuaciones (9-1) a (9-7):

- (9-1) ``1.4 D``.
- (9-2) ``1.2 D + 1.6 L + 1.6 H + 0.5 (Lr o S o R)``.
- (9-3) ``1.2 D + 1.6 (Lr o S o R) + (f1 L o 0.8 W)``.
- (9-4) ``1.2 D + 1.6 W + f1 L + 0.5 (Lr o S o R)``.
- (9-5) ``1.2 D + 1.0 E + f1 L + f2 S``.
- (9-6) ``0.9 D + 1.6 W + 1.6 H``.
- (9-7) ``0.9 D + 1.0 E + 1.6 H``.

Diferencias con ASCE 7-16 que hay que tener en cuenta: el viento ``W`` es el de
servicio de CIRSOC 102-2005 (de ahí 1.6 y 0.8, en lugar de 1.0 y 0.5 con el viento
último de ASCE 7-16) y ``H`` entra con 1.6 solo en (9-2), (9-6) y (9-7).

- ``f1`` = 1.0 en lugares de concentración de público, garajes y sobrecargas de más
  de 5 kN/m², y 0.5 en los demás destinos: la opción ``reducir_sobrecarga`` lo baja
  a 0.5 y quien la activa es responsable de que aplique.
- ``f2`` = 0.7 en cubiertas que no dejan escurrir la nieve (por ejemplo en diente de
  sierra) y 0.2 en las demás: la opción ``nieve_sin_evacuar`` elige 0.7.
- ``H``: cuando el empuje del suelo se opone a las demás acciones no se cuenta como
  ``H`` sino del lado de la resistencia (§9.2.1), así que cada combinación con
  ``H`` se genera también sin él y la envolvente toma la que manda.
- Servicio (flechas, §9.5): ``D``, ``D + L`` y ``D + L`` más una carga de cubierta,
  sin mayorar.

Las acciones ``F`` (fluidos) y ``T`` (coacciones) de (9-1) y (9-2) no están
incluidas todavía, igual que en las otras normas de cargas. Se implementa el método
y se cita el artículo; no se transcribe el reglamento.
"""

from __future__ import annotations

from collections.abc import Iterator
from itertools import combinations as subconjuntos

from ..combinaciones import Combinacion, nombre_de

#: Reglamento donde están las combinaciones (CIRSOC 101-2005 §1.1.3 las remite).
_REF = "CIRSOC 201-2005 "


def _sobrecargas(casos_l: list[str], alternar: bool) -> list[list[str]]:
    """Juegos de casos de sobrecarga presentes a la vez."""
    if not casos_l:
        return [[]]
    if not alternar:
        return [list(casos_l)]
    return [list(s) for n in range(len(casos_l), -1, -1) for s in subconjuntos(casos_l, n)]


def _laterales(casos: list[str], invertir: bool) -> list[tuple[str, float]]:
    return [(c, s) for c in casos for s in ((1.0, -1.0) if invertir else (1.0,))]


Parte = tuple[list[str] | str, float]


def combinaciones(grupos: dict[str, list[str]], opciones: dict) -> Iterator[Combinacion]:
    """Combinaciones de CIRSOC 201-2005 §9.2.1 y de servicio (§9.5).

    Los términos "Lr o S o R" se generan con cada caso de cubierta y también sin
    ninguno, porque una carga de cubierta puede aliviar algún esfuerzo.
    """
    d = grupos["D"]
    juegos_l = _sobrecargas(grupos["L"], opciones["alternar_sobrecarga"])
    cubierta = grupos["Lr"] + grupos["S"] + grupos["R"]
    nieve = grupos["S"]
    viento = _laterales(grupos["W"], opciones["invertir_laterales"])
    sismo = _laterales(grupos["E"], opciones["invertir_laterales"])
    f1 = 0.5 if opciones["reducir_sobrecarga"] else 1.0
    f2 = 0.7 if opciones.get("nieve_sin_evacuar", False) else 0.2
    empuje = grupos["H"]
    # §9.2.1: H con 1.6 si suma; si se opone va del lado de la resistencia (sin H).
    con_h: list[list[Parte]] = [[(empuje, 1.6)], []] if empuje else [[]]

    def comb(ecuacion: str, estado: str, *partes: Parte) -> Combinacion:
        factores: dict[str, float] = {}
        for casos, f in partes:
            for c in [casos] if isinstance(casos, str) else casos:
                factores[c] = factores.get(c, 0.0) + f
        if estado == "servicio":
            nombre = "Servicio " + nombre_de("9.5", factores)
            return Combinacion(nombre, factores, "servicio", _REF + "9.5")
        return Combinacion(
            nombre_de(f"({ecuacion})", factores),
            factores,
            "resistencia",
            _REF + f"9.2.1 ({ecuacion})",
        )

    def res(ecuacion: str, *partes: Parte, h: bool = False) -> Iterator[Combinacion]:
        for extra in con_h if h else [[]]:
            yield comb(ecuacion, "resistencia", *partes, *extra)

    if "resistencia" in opciones["estados"]:
        yield from res("9-1", (d, 1.4))
        for jl in juegos_l:
            # (9-2): 1.2D + 1.6(L + H) + 0.5(Lr o S o R)
            for x in [None, *cubierta]:
                yield from res("9-2", (d, 1.2), (jl, 1.6), *([(x, 0.5)] if x else []), h=True)
            # (9-3): 1.2D + 1.6(Lr o S o R) + (f1 L o 0.8 W)
            for x in cubierta:
                yield from res("9-3", (d, 1.2), (x, 1.6), (jl, f1))
                for w, s in viento:
                    yield from res("9-3", (d, 1.2), (x, 1.6), (w, 0.8 * s))
            # (9-4): 1.2D + 1.6W + f1 L + 0.5(Lr o S o R)
            for w, s in viento:
                for x in [None, *cubierta]:
                    yield from res(
                        "9-4", (d, 1.2), (w, 1.6 * s), (jl, f1), *([(x, 0.5)] if x else [])
                    )
            # (9-5): 1.2D + 1.0E + f1 L + f2 S
            for e, s in sismo:
                for x in [None, *nieve]:
                    yield from res("9-5", (d, 1.2), (e, s), (jl, f1), *([(x, f2)] if x else []))
        # (9-6): 0.9D + 1.6W + 1.6H ; (9-7): 0.9D + 1.0E + 1.6H
        for w, s in viento:
            yield from res("9-6", (d, 0.9), (w, 1.6 * s), h=True)
        for e, s in sismo:
            yield from res("9-7", (d, 0.9), (e, s), h=True)

    if "servicio" in opciones["estados"]:
        servicio_h: list[list[Parte]] = [[(empuje, 1.0)], []] if empuje else [[]]

        def serv(*partes: Parte) -> Iterator[Combinacion]:
            for extra in servicio_h:
                yield comb("", "servicio", *partes, *extra)

        yield from serv((d, 1.0))
        for jl in juegos_l:
            if jl:
                yield from serv((d, 1.0), (jl, 1.0))
            for x in cubierta:
                yield from serv((d, 1.0), (jl, 1.0), (x, 1.0))


#: Dónde define la normativa argentina cada tipo de carga, para citarlo al lado de
#: cada campo de la etapa Cargas (:func:`nervi.normas.cita_caso`). ``D``: cargas
#: permanentes (CIRSOC 101-2005 §3.1); ``L``: sobrecargas de diseño (§4.1);
#: ``Lr``: sobrecarga mínima de cubiertas (§4.9); ``S``: nieve (CIRSOC 104-2005);
#: ``W``: viento (CIRSOC 102-2005); las combinaciones, CIRSOC 201-2005 §9.2.1. El
#: empuje ``H`` no tiene artículo propio en CIRSOC 101 y va sin cita.
CITAS_CASOS = {
    "D": "§3.1",
    "L": "§4.1",
    "Lr": "§4.9",
    "S": "CIRSOC 104",
    "W": "CIRSOC 102",
    "combinaciones": "CIRSOC 201 §9.2.1",
}


#: Destinos (usos de los locales) para las cargas por uso (C8, issue #79), como
#: ``(clave, nombre, caso, reducible)``. Se cita la tabla donde la norma da la
#: sobrecarga mínima de cada uso; **no se transcriben sus valores**: quien proyecta
#: carga los kN/m² una vez y quedan en su biblioteca (decisión del 28/12/2026).
#: ``caso`` es ``"sobrecarga"`` (``L``) o ``"techo"`` (``Lr``). ``reducible``: si la
#: sobrecarga se puede reducir por área de influencia; no en lugares de reunión,
#: garajes ni depósitos (CIRSOC 101-2005 §4.8), y tampoco, cualquiera sea el destino, con
#: más de 4,79 kN/m² (lo controla :mod:`nervi.usos`).
DESTINOS: tuple[tuple[str, str, str, bool], ...] = (
    ("vivienda", "Vivienda", "sobrecarga", True),
    ("hotel", "Hotel: habitaciones", "sobrecarga", True),
    ("oficina", "Oficinas", "sobrecarga", True),
    ("corredor", "Corredores y pasillos", "sobrecarga", True),
    ("escalera", "Escaleras y salidas", "sobrecarga", True),
    ("balcon", "Balcones", "sobrecarga", True),
    ("aula", "Escuelas: aulas", "sobrecarga", True),
    ("hospital", "Hospitales: salas e internación", "sobrecarga", True),
    ("biblioteca", "Bibliotecas: salas de lectura", "sobrecarga", True),
    ("biblioteca_estantes", "Bibliotecas: estanterías", "sobrecarga", False),
    ("comercio", "Comercios", "sobrecarga", True),
    ("reunion_fijos", "Reunión con asientos fijos", "sobrecarga", False),
    ("reunion_moviles", "Reunión con asientos móviles", "sobrecarga", False),
    ("gimnasio", "Gimnasios", "sobrecarga", False),
    ("garaje", "Garajes de autos", "sobrecarga", False),
    ("deposito_liviano", "Depósitos livianos", "sobrecarga", False),
    ("deposito_pesado", "Depósitos pesados", "sobrecarga", False),
    ("cubierta_accesible", "Cubierta accesible", "sobrecarga", True),
    ("cubierta", "Cubierta inaccesible", "techo", False),
)
#: Dónde da la norma la sobrecarga de los destinos: ``caso → artículo``.
CITAS_DESTINOS = {"sobrecarga": "Tabla 4.1", "techo": "§4.9", "reduccion": "§4.8.1"}
