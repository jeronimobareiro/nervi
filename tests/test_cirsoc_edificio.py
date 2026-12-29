# SPDX-License-Identifier: GPL-3.0-or-later
"""Dimensionamiento de vigas y columnas con CIRSOC 201-2005 (Idea 7, experimental).

El diseño de los elementos del proyecto usa el mismo método para ACI 318-19 y
CIRSOC 201-2005; los números que dependen de la norma los calcula el motor en Rust
con la norma de los materiales (``cirsoc201.Materiales``) y los artículos citados se
pasan a los del reglamento (``nervi.design.hormigon.citar``). Se comprueba:

- columnas contra los ejemplos de *Ejemplos de aplicación del Reglamento Argentino
  de Estructuras de Hormigón* (INTI-CIRSOC, 2005): 5.VI b (columna zunchada,
  ``φ = 0.70``), 5.VII (columna rectangular con estribos, ``φPn,max`` de §10.3.6) y
  6.II (magnificación de momentos en nudos indesplazables, §10.12.3);
- que cada viga y cada tramo de columna del edificio dan bit a bit lo mismo que la
  API por sección (``cirsoc201.elegir_barras``, ``elegir_estribos`` y
  ``disenar_columna``) con los materiales de CIRSOC;
- que cada artículo de ACI 318-19 citado por el diseño tiene su equivalente y que
  los resultados con CIRSOC no citan ACI 318-19;
- que la etapa de diseño del proyecto (pórtico y edificio) usa la norma elegida.
"""

from __future__ import annotations

import math
import re
import warnings
from pathlib import Path

import numpy as np
import pytest
from test_columnas_edificio import _iguales, _resolver
from test_idealizacion import edificio

import nervi
from nervi import formato
from nervi.design import aci318, cirsoc201, combinaciones, hormigon, proyecto
from nervi.design.edificio import disenar, disenar_columnas, disenar_vigas
from nervi.design.proyecto import diametros_columna
from nervi.formato import diseno as formato_diseno
from nervi.idealizacion import combinaciones as combinaciones_edificio

CIRSOC = "CIRSOC 201-2005"
DISENO = Path(nervi.__file__).parent / "design"


@pytest.fixture(autouse=True)
def _sin_avisos():
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        yield


def _diseno_cirsoc() -> dict:
    d = formato_diseno.nuevo()
    d["normas"]["hormigon"] = CIRSOC
    return d


# --- Columnas: ejemplos INTI-CIRSOC -----------------------------------------------------


def test_ejemplo_5_vi_b_columna_zunchada():
    # H-30, ADN 420, Pu = 1256 kN, zunchada: Pn = Pu / (0,70 · 0,85) = 2110,92 kN y
    # Ast = 781 mm² con Ø300 mm; se adoptan 8Ø12 (904 mm²).
    mat = cirsoc201.Materiales(fc=30.0)
    sec = cirsoc201.SeccionColumna.circular(300.0, 8, 12.0, recubrimiento=20.0, d_estribo=10.0)
    ax = cirsoc201.resistencia_axial(sec, mat, zunchada=True)
    assert ax.phiPn_max == pytest.approx(0.70 * 0.85 * ax.Po)
    assert 1256.0 / (0.70 * 0.85) == pytest.approx(2110.92, abs=0.01)
    # Armadura necesaria con la misma área bruta: (Pn - 0,85 f'c Ag) / (fy - 0,85 f'c).
    ast = (2110.92e3 - 0.85 * 30.0 * sec.Ag) / (420.0 - 0.85 * 30.0)
    assert ast == pytest.approx(781.0, abs=1.0)
    assert ax.phiPn_max >= 1256.0
    # ACI 318-19 da más (φ = 0.75, §21.2.2): la diferencia es solo φ.
    aci = aci318.resistencia_axial(sec, aci318.Materiales(fc=30.0), zunchada=True)
    assert aci.phiPn_max / ax.phiPn_max == pytest.approx(0.75 / 0.70)


@pytest.mark.parametrize(
    ("pu", "barras", "publicado"),
    [(800.0, 16.0, 653.75), (400.0, 12.0, None)],
)
def test_ejemplo_5_vii_columna_rectangular(pu, barras, publicado):
    # 250 x 300 mm, H-20, ADN 420: Pn = Pu / (0,65 · 0,80) y Ast = 653,75 mm² con
    # Pu = 800 kN (se adoptan 4Ø16); con Pu = 400 kN alcanza el hormigón (4Ø12).
    mat = cirsoc201.Materiales(fc=20.0)
    pn = pu / (0.65 * 0.80)
    ast = (pn * 1e3 - 0.85 * 20.0 * 250.0 * 300.0) / (420.0 - 0.85 * 20.0)
    if publicado is None:
        assert ast < 0.0
    else:
        assert ast == pytest.approx(publicado, abs=0.01)
    sec = cirsoc201.SeccionColumna.rectangular(300.0, 250.0, 2, 2, barras, recubrimiento=20.0)
    ax = cirsoc201.resistencia_axial(sec, mat)
    po = 0.85 * 20.0 * (sec.Ag - sec.Ast) + 420.0 * sec.Ast
    assert ax.phiPn_max == pytest.approx(0.65 * 0.80 * po / 1e3, rel=1e-12)
    assert ax.phiPn_max >= pu
    # Con estribos, φPn,max es el mismo en los dos reglamentos (§10.3.6 y §22.4.2.1).
    assert aci318.resistencia_axial(sec, aci318.Materiales(fc=20.0)) == ax


def test_ejemplo_6_ii_magnificacion_sin_desplazamiento():
    # Columna 0,20 x 0,40 m, H-20, Pu = 1400 kN con 70 % permanente, M1 = -17,5 y
    # M2 = 35 kN·m en curvatura doble, k·lu = 2,593 m. Publicado: k·lu/r = 43,22 > 40,
    # Cm = 0,40, Ec = 21019 MPa, EI = 1319 kN·m², Pc = 1935 kN, δns = 11,281 y
    # Mc = 394,84 kN·m.
    mat = cirsoc201.Materiales(fc=20.0)
    r = 0.30 * 200.0
    assert 2593.0 / r == pytest.approx(43.22, abs=0.01)
    m1_m2 = 17.5 / 35.0  # positivo en curvatura doble (convención del módulo)
    assert aci318.limite_esbeltez(m1_m2) == 40.0
    cm = aci318.coeficiente_cm(m1_m2)
    assert cm == pytest.approx(0.40)
    assert aci318.modulo_hormigon(mat) == pytest.approx(21019, abs=1)
    ig = 400.0 * 200.0**3 / 12.0
    ei = aci318.rigidez_efectiva(mat, ig, 0.70)
    assert ei / 1e9 == pytest.approx(1319, abs=1)  # N·mm² → kN·m²
    pc = aci318.carga_critica(ei, 1.0, 2593.0)
    assert pc == pytest.approx(1935, abs=2)
    # Pu / (0,75 Pc) = 0,96: δ es muy sensible a Pc. Con el Pc publicado (redondeado
    # a 1935 kN) δ queda a 0,5 % del ejemplo, y con el Pc sin redondear, a 1 %.
    assert aci318.factor_magnificacion(1400.0, 1935.0, cm) == pytest.approx(11.281, rel=5e-3)
    delta = aci318.factor_magnificacion(1400.0, pc, cm)
    assert delta == pytest.approx(11.281, rel=1e-2)
    assert delta * 35.0 == pytest.approx(394.84, rel=1e-2)


def test_columna_biaxial_difiere_de_aci_solo_donde_corresponde():
    # f'c = 25 MPa (β1 igual): solo cambia la zona de transición de φ, que en CIRSOC
    # termina antes (εt = 0,005 en lugar de εty + 0,003 = 0,0051), así que su
    # capacidad no es menor.
    sec = aci318.SeccionColumna.rectangular(400, 400, 3, 3, 20)
    cir = cirsoc201.verificar_columna(sec, cirsoc201.Materiales(fc=25.0), Pu=300, Mz=150, My=60)
    aci = aci318.verificar_columna(sec, aci318.Materiales(fc=25.0), Pu=300, Mz=150, My=60)
    assert float(cir.phiMn[0]) >= float(aci.phiMn[0])
    assert float(cir.phiMn[0]) == pytest.approx(float(aci.phiMn[0]), rel=0.02)
    # f'c = 30 MPa: β1 = 0,85 en CIRSOC (§10.2.7.3) y 0,836 en ACI 318-19.
    assert cirsoc201.Materiales(fc=30.0).beta1 == 0.85
    assert aci318.Materiales(fc=30.0).beta1 == pytest.approx(0.85 - 0.05 * 2 / 7)


# --- Edificio: lote en Rust igual a la API por sección ---------------------------------


def test_vigas_del_edificio_iguales_a_la_api():
    mf = edificio()
    mc = mf.modelo_calculo()
    res = mc.resolver(combinaciones_edificio(), envolvente=True)
    diseno = _diseno_cirsoc()
    c = diseno["criterios"]
    out = disenar_vigas(mc, res, mf, diseno)
    assert out and all(v.estado == "cumple" for v in out)
    distintas = 0
    for v in out:
        sec = cirsoc201.SeccionRectangular(
            v.b, v.h, c["recubrimiento"], c["d_estribo"], c["d_agregado"]
        )
        mat = cirsoc201.Materiales(fc=v.fc, fy=diseno["acero"]["fy"], fyt=diseno["acero"]["fyt"])
        for s in v.apoyos + v.tramos:
            if s.requerida:
                ref = cirsoc201.elegir_barras(abs(s.Mu), sec, mat)
                assert repr(s.disposicion) == repr(ref)
                assert s.disposicion.resistencia == ref.resistencia
                assert s.disposicion.resistencia.phi == 0.90  # εt ≥ 0,005 (§10.3.4)
        for t in v.cortante:
            # La API de ACI 318-19 con los materiales de CIRSOC calcula con CIRSOC.
            ref = aci318.elegir_estribos(
                t.Vu, v.b, t.d, mat, rho_w=t.rho_w, diametros=(int(c["d_estribo"]),)
            )
            assert repr(t.estribos) == repr(ref)
            if t.estribos is not None:
                distintas += 1
                # Vc = (1/6) √f'c bw d (§11.3.1.1), sin el efecto de tamaño de ACI.
                req = t.estribos.requerido
                assert req.Vc == pytest.approx(math.sqrt(v.fc) * v.b * t.d / 6.0 / 1e3)
    assert distintas > 0


def test_columnas_del_edificio_iguales_a_la_api():
    mf = edificio()
    mc, res = _resolver(mf)
    diseno = _diseno_cirsoc()
    c = diseno["criterios"]
    out = disenar_columnas(mc, res, mf, diseno)
    for col in out:
        for t in col.tramos:
            assert t.diseno is not None and t.estado == "cumple"
            sec = aci318.SeccionColumna.rectangular(
                t.dimensiones["h"], t.dimensiones["b"], 2, 2, 16.0,
                recubrimiento=c["recubrimiento"], d_estribo=c["d_estribo"],
                d_agregado=c["d_agregado"],
            )  # fmt: skip
            mat = cirsoc201.Materiales(fc=25.0, fy=diseno["acero"]["fy"])
            ref = cirsoc201.disenar_columna(
                res, t.barra, sec, mat, {n: res.factores(n) for n in res.combinaciones},
                permanentes=["D"], k=(1.0, 1.0), buscar_armadura=True,
                diametros=diametros_columna(c),
            )  # fmt: skip
            assert _iguales(t.diseno, ref)


# --- Citas --------------------------------------------------------------------------------


def _articulos_citados() -> set[str]:
    """Los artículos ``§x.y`` de ACI 318-19 que citan los módulos del diseño de
    elementos (fuente de los mensajes y las verificaciones)."""
    fuentes = [
        DISENO / "edificio.py",
        DISENO / "proyecto.py",
        DISENO / "estabilidad.py",
        *sorted((DISENO / "aci318").glob("*.py")),
    ]
    citados: set[str] = set()
    for f in fuentes:
        if f.name in ("servicio.py", "detalle.py", "__init__.py", "materiales.py"):
            # Flechas, fisuración y detalle no los usa el diseño de elementos; los
            # límites de materiales.py son de aci318.Materiales (CIRSOC tiene los suyos).
            continue
        citados |= set(re.findall(r"§(\d+(?:\.\d+)*)", f.read_text(encoding="utf-8")))
    # §5.1 de la especificación técnica de Nervi, no de la norma.
    return citados - {"5.1"}


def test_cada_articulo_citado_tiene_su_equivalente():
    faltan = _articulos_citados() - set(cirsoc201.EQUIVALENCIAS_ACI318_19)
    assert not faltan, f"faltan en EQUIVALENCIAS_ACI318_19: {sorted(faltan)}"
    for v in cirsoc201.EQUIVALENCIAS_ACI318_19.values():
        assert re.fullmatch(r"\d+(\.\d+)*(, §\d+(\.\d+)*)*", v) or v.startswith("criterio")


def test_citar():
    assert hormigon.citar("ACI 318-19 §22.5.1.2", CIRSOC) == "CIRSOC 201-2005 §11.5.7.9"
    assert (
        hormigon.citar("supera 1.4 veces (§6.2.5.3)", CIRSOC)
        == "supera 1.4 veces (criterio adicional de ACI 318-19 §6.2.5.3)"
    )
    texto = "ACI 318-19 §9.6.1.2, §9.6.1.3"
    assert hormigon.citar(texto, "ACI 318-19") is texto
    with pytest.raises(KeyError):
        hormigon.citar("§99.1", CIRSOC)
    with pytest.raises(ValueError, match="todavía no tiene diseño"):
        hormigon.materiales("NBR 6118", fc=25.0, fy=500.0)


def test_el_edificio_con_cirsoc_no_cita_aci():
    mf = edificio()
    mc = mf.modelo_calculo()
    res = mc.resolver(combinaciones_edificio(), envolvente=True)
    d = disenar(mc, res, mf, _diseno_cirsoc())
    textos = [x for v in d.vigas for x in v.mensajes]
    textos += [x.articulo for v in d.vigas for x in v.verificaciones]
    for c in d.columnas:
        textos += c.mensajes
        for t in c.tramos:
            textos += t.mensajes + [x.articulo for x in t.verificaciones]
    assert textos
    assert all("ACI 318-19 §" not in t or "criterio adicional" in t for t in textos)
    assert any(t.startswith("CIRSOC 201-2005 §") for t in textos)
    # Las mismas armaduras de columnas que el diseño por separado, sin aviso de norma.
    assert [c.estado for c in d.columnas] == ["cumple"] * len(d.columnas)


def test_aci_sigue_igual_con_la_norma_por_defecto():
    # Sin norma en los datos de diseño, el edificio se dimensiona con ACI 318-19 y
    # sus textos citan ACI 318-19.
    mf = edificio()
    mc = mf.modelo_calculo()
    res = mc.resolver(combinaciones_edificio(), envolvente=True)
    d = disenar(mc, res, mf, formato_diseno.nuevo())
    arts = {x.articulo for v in d.vigas for x in v.verificaciones}
    assert arts and all(a.startswith("ACI 318-19 §") for a in arts)


# --- Pórtico plano (etapa Diseño) ---------------------------------------------------------


def _portico() -> tuple[formato.Documento, dict]:
    m = nervi.Modelo()
    n = [m.agregar_nudo(x, y) for x, y in ((0, 0), (0, 3), (6, 3), (6, 0))]
    col = dict(E=2.5e7, A=0.16, I=0.4**4 / 12)
    m.apoyar(n[0])
    m.apoyar(n[3])
    m.agregar_barra(n[0], n[1], **col)
    v = m.agregar_barra(n[1], n[2], E=2.5e7, A=0.125, I=0.25 * 0.5**3 / 12)
    m.agregar_barra(n[3], n[2], **col)
    m.carga_uniforme("D", v, qy=-20.0)
    m.carga_uniforme("L", v, qy=-10.0)
    combs = combinaciones.como_diccionario(
        combinaciones.generar({"D": "D", "L": "L"}, norma="CIRSOC 101-2005")
    )
    return formato.Documento.desde_modelo(m, combs), combs


def test_portico_con_cirsoc():
    doc, combs = _portico()
    m, idx = formato.construir_modelo(doc.modelo)
    res = m.resolver(combinaciones=combs)
    d = _diseno_cirsoc()
    salida = proyecto.disenar(doc.modelo, d, res, idx)
    assert {r.elemento.tipo for r in salida} == {"viga", "columna"}
    assert all(r.estado == "cumple" for r in salida)
    viga = next(r for r in salida if r.elemento.tipo == "viga")
    mat = proyecto.materiales(d)
    assert isinstance(mat, cirsoc201.Materiales)
    assert isinstance(viga.detalle, aci318.DisenoViga)
    ref = cirsoc201.elegir_barras(viga.detalle.Mu_pos, _seccion(viga, d), mat)
    assert viga.detalle.inferior == ref
    for r in salida:
        for v in r.verificaciones:
            assert v.articulo.startswith("CIRSOC 201-2005 §"), v.articulo
        assert all("ACI 318-19" not in m or "criterio adicional" in m for m in r.mensajes)
    # La memoria del pórtico cita el reglamento.
    cap = proyecto.capitulo_memoria(salida, d)
    assert "CIRSOC 201-2005" in cap.titulo
    # Con ACI 318-19 la viga es la misma salvo lo que cambia la norma.
    aci = proyecto.disenar(doc.modelo, formato_diseno.nuevo(), res, idx)
    assert np.isclose(
        next(r for r in aci if r.elemento.tipo == "viga").detalle.Mu_pos, viga.detalle.Mu_pos
    )


def _seccion(r, d):
    c = d["criterios"]
    return aci318.SeccionRectangular(
        r.elemento.b, r.elemento.h, c["recubrimiento"], c["d_estribo"], c["d_agregado"]
    )
