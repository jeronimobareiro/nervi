# SPDX-License-Identifier: GPL-3.0-or-later
"""Vigas continuas del edificio (C5, tanda 2b; #22 y #23).

``nervi.design.edificio.disenar_vigas`` diseña en Rust, en un lote, todas las
secciones de cada viga física. Se comprueba:

- que las demandas salen de la envolvente 3D por elemento: el ``Mz`` más
  negativo en las caras de cada nudo, el ``Mz`` positivo más grande de cada
  tramo y el ``Vy`` entre las secciones críticas a ``d`` de las caras;
- que cada sección da bit a bit lo mismo que :func:`aci318.elegir_barras` y
  :func:`aci318.elegir_estribos` con esa demanda (los mismos núcleos de Rust);
- una viga continua de dos tramos: tres apoyos con el negativo mayor en el
  central, como en una viga continua de dos luces iguales (Hibbeler cap. 12:
  ``wL²/8`` en el apoyo central frente a ``9wL²/128`` en el tramo);
- que el modelo en cm da los mismos momentos y armaduras que en m.
"""

from __future__ import annotations

import warnings

import numpy as np
import pytest
from test_idealizacion import E_MPA, edificio

from nervi.design import aci318
from nervi.design.edificio import disenar_vigas
from nervi.fisico import ModeloFisico
from nervi.formato import diseno as formato_diseno
from nervi.idealizacion import combinaciones


@pytest.fixture(autouse=True)
def _sin_avisos():
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        yield


def _resolver(mf):
    mc = mf.modelo_calculo()
    return mc, mc.resolver(combinaciones(), envolvente=True)


def test_demandas_salen_de_la_envolvente_y_secciones_iguales_a_la_api():
    mf = edificio()
    mc, res = _resolver(mf)
    diseno = formato_diseno.nuevo()
    c = diseno["criterios"]
    out = disenar_vigas(mc, res, mf, diseno)
    assert len(out) == len(mf.lista("vigas"))
    for v in out:
        barras = mc.barras_de("vigas", v.id)
        env = mc.envolvente(res, "vigas", v.id)
        assert len(v.apoyos) == len(barras) + 1 and len(v.tramos) == len(barras)
        sec = aci318.SeccionRectangular(
            v.b, v.h, c["recubrimiento"], c["d_estribo"], c["d_agregado"]
        )
        mat = aci318.Materiales(fc=v.fc, fy=diseno["acero"]["fy"], fyt=diseno["acero"]["fyt"])
        for k, b in enumerate(barras):
            sel = np.flatnonzero(env["barra"] == b)
            # Tramo: el positivo más grande de la barra.
            assert v.tramos[k].Mu == env["Mz_max"][sel].max()
            # Apoyos: el negativo en las caras (primera y última estación).
            assert v.apoyos[k].Mu <= env["Mz_min"][sel[0]]
            assert v.apoyos[k + 1].Mu <= env["Mz_min"][sel[-1]]
        for s in v.apoyos + v.tramos:
            if s.requerida:
                ref = aci318.elegir_barras(abs(s.Mu), sec, mat)
                assert repr(s.disposicion) == repr(ref)
                assert s.disposicion.resistencia == ref.resistencia
        for t in v.cortante:
            ref = aci318.elegir_estribos(
                t.Vu, v.b, t.d, mat, rho_w=t.rho_w, diametros=(int(c["d_estribo"]),)
            )
            assert repr(t.estribos) == repr(ref)
        assert v.estado == "cumple"


def test_cortante_entre_las_secciones_criticas():
    mf = edificio()
    mc, res = _resolver(mf)
    out = disenar_vigas(mc, res, mf)
    for v in out[:6]:
        env = mc.envolvente(res, "vigas", v.id)
        for k, b in enumerate(mc.barras_de("vigas", v.id)):
            o = mc.origenes[b]
            sel = env["barra"] == b
            s = env["s"][sel]
            vabs = np.maximum(np.abs(env["Vy_max"][sel]), np.abs(env["Vy_min"][sel]))
            t = v.cortante[k]
            si = s[0] + t.d / 1000.0 if o.brazo_i > 0 else s[0]
            sj = s[-1] - t.d / 1000.0 if o.brazo_j > 0 else s[-1]
            dentro = (s >= si - 1e-12) & (s <= sj + 1e-12)
            assert t.Vu >= vabs[dentro].max()
            # Las secciones críticas de las vigas con columnas en los dos extremos.
            assert si - 1e-9 <= t.s <= sj + 1e-9
            assert t.Vu <= vabs.max()


def _continua(longitud="m"):
    """Viga de dos luces de 6 m sobre tres columnas, sin losas: solo su peso."""
    f = {"m": 1.0, "cm": 100.0}[longitud]
    mf = ModeloFisico(longitud)
    pb = mf.agregar_piso("PB", 0.0)
    p1 = mf.agregar_piso("P1", 3.0 * f)
    h = mf.agregar_material("H-25", "hormigon", fc=25.0, E=E_MPA)
    col = mf.agregar_seccion("C 40x40", "rectangular", b=400.0, h=400.0)
    vig = mf.agregar_seccion("V 25x50", "rectangular", b=250.0, h=500.0)
    for x in (0.0, 6.0, 12.0):
        mf.agregar_columna((x * f, 0.0), pb, p1, col, h)
    mf.agregar_viga(p1, (0.0, 0.0), (12.0 * f, 0.0), vig, h)
    return mf


def test_viga_continua_de_dos_luces():
    mf = _continua()
    mc, res = _resolver(mf)
    (v,) = disenar_vigas(mc, res, mf)
    assert len(v.tramos) == 2 and len(v.apoyos) == 3
    izq, centro, der = (a.Mu for a in v.apoyos)
    # Simétrica: el negativo del apoyo central es el mayor y los extremos iguales.
    assert centro < izq and centro < der
    assert izq == pytest.approx(der, rel=1e-9)
    assert v.tramos[0].Mu == pytest.approx(v.tramos[1].Mu, rel=1e-9)
    assert v.apoyos[1].s == pytest.approx(6.0, abs=0.21)
    # Las columnas restringen el giro de los extremos: el negativo central queda
    # entre el de la viga empotrada (wL²/12) y el de la continua apoyada (wL²/8),
    # con la luz libre entre caras.
    w = 1.4 * 25.0 * 0.25 * 0.5
    luz = 6.0 - 0.4
    assert w * luz**2 / 12 <= -centro <= w * 6.0**2 / 8
    assert v.cortante[0].combinacion == v.cortante[1].combinacion


def test_en_cm_da_lo_mismo_que_en_m():
    vm = disenar_vigas(*_resolver(_continua("m"))[:2], _continua("m"))
    mf = _continua("cm")
    mc, res = _resolver(mf)
    vc = disenar_vigas(mc, res, mf)
    for a, b in zip(vm[0].apoyos + vm[0].tramos, vc[0].apoyos + vc[0].tramos, strict=True):
        assert a.Mu == pytest.approx(b.Mu, rel=1e-9)
        assert a.disposicion.descripcion == b.disposicion.descripcion
    # En el apoyo central las dos caras dan el mismo momento salvo el redondeo y
    # puede mandar cualquiera; en los tramos, la abscisa es la misma.
    for a, b in zip(vm[0].tramos, vc[0].tramos, strict=True):
        assert a.s * 100.0 == pytest.approx(b.s, rel=1e-9)
    for a, b in zip(vm[0].cortante, vc[0].cortante, strict=True):
        assert a.Vu == pytest.approx(b.Vu, rel=1e-9)
        assert repr(a.estribos) == repr(b.estribos)
        assert (a.sin_estribos is None) == (b.sin_estribos is None)


def test_errores_y_pendientes():
    mf = edificio()
    mc = mf.modelo_calculo()
    sin = mc.resolver(combinaciones())
    with pytest.raises(ValueError, match="envolvente=True"):
        disenar_vigas(mc, sin, mf)
    # Una viga circular queda pendiente.
    circ = mf.agregar_seccion("Circular", "circular", d=300.0)
    piso = mf.lista("vigas")[0]["piso"]
    h = mf.lista("materiales")[0]["id"]
    nueva = mf.agregar_viga(piso, (0.0, 0.0), (0.0, 5.0), circ, h)
    mc, res = _resolver(mf)
    out = disenar_vigas(mc, res, mf, ids=[nueva])
    assert out[0].estado == "pendiente" and "rectangulares" in out[0].mensajes[0]
