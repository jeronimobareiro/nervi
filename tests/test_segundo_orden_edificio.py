# SPDX-License-Identifier: GPL-3.0-or-later
"""Segundo orden P-Δ del edificio desde el proyecto (#19): la opción se guarda en
``edificio.json`` y se deshace, el cálculo trae el primer orden de la misma llamada, el
dimensionamiento y la memoria siguen sobre el análisis lineal y
:mod:`nervi.amplificacion` compara los dos."""

import importlib.util
import re
from pathlib import Path

import numpy as np
import pytest

from nervi import InestabilidadError, amplificacion, formato
from nervi.proyecto import Proyecto

RAIZ = Path(__file__).resolve().parents[1]


def _edificio(viento: float = 60.0) -> dict:
    spec = importlib.util.spec_from_file_location(
        "edificio_fisico", RAIZ / "examples" / "edificio_fisico.py"
    )
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    j = mod.armar().a_json()
    for p in j["pisos"][1:]:
        p["viento"] = [viento, 0.0]
    return j


def _proyecto(viento: float = 60.0) -> Proyecto:
    doc = formato.Documento.nuevo("edificio")
    doc.fisico = _edificio(viento)
    return Proyecto(doc)


def test_formato_valida_y_escribe_la_opcion():
    assert formato.edificio.con_segundo_orden({}, True) == {"analisis": {"segundo_orden": True}}
    assert formato.edificio.con_segundo_orden({"analisis": {"segundo_orden": True}}, False) == {}
    with pytest.raises(formato.FormatoError, match="verdadero o falso"):
        formato.edificio.validar({"analisis": {"segundo_orden": 1}})
    with pytest.raises(formato.FormatoError, match="clave desconocida"):
        formato.edificio.validar({"analisis": {"p_delta": True}})


def test_prender_guardar_y_deshacer(tmp_path):
    p = _proyecto()
    p.calcular_edificio()
    assert p.edificio_al_dia and not p.segundo_orden
    p.poner_segundo_orden(True)
    assert p.segundo_orden and not p.edificio_al_dia
    assert p.doc.edificio == {"analisis": {"segundo_orden": True}}
    ruta = tmp_path / "p.nrv"
    formato.guardar(p.doc, ruta)
    assert Proyecto(formato.abrir(ruta)).segundo_orden
    p.calcular_edificio()
    assert p.resultados_edificio is not None and p.resultados_edificio.segundo_orden
    p.deshacer()
    assert not p.segundo_orden and not p.edificio_al_dia and p.doc.edificio is None


def test_primer_orden_igual_al_lineal_y_diseno_sin_cambios():
    lineal = _proyecto()
    lineal.calcular_edificio()
    p = _proyecto()
    p.poner_segundo_orden(True)
    p.calcular_edificio()
    r, r0 = p.resultados_edificio, lineal.resultados_edificio
    assert r is not None and r0 is not None and r.primer_orden is not None
    for nombre in r0.combinaciones:
        np.testing.assert_array_equal(
            r.primer_orden[nombre].desplazamientos, r0[nombre].desplazamientos
        )
    for grupo in r0.grupos:
        for clave, valor in r0.envolvente_grupo(grupo).items():
            np.testing.assert_array_equal(r.primer_orden.envolvente_grupo(grupo)[clave], valor)
    # El dimensionamiento sigue sobre el lineal y amplifica con δs: lo mismo que sin P-Δ.
    d, d0 = p.disenar_edificio(), lineal.disenar_edificio()
    sin_direcciones = re.compile(r" at 0x[0-9a-f]+")
    assert sin_direcciones.sub("", repr(d)) == sin_direcciones.sub("", repr(d0))


def test_rotulo_y_comparacion_en_lo_que_se_ve():
    p = _proyecto()
    p.poner_segundo_orden(True)
    p.calcular_edificio()
    combinaciones = list(p.combinaciones_edificio())
    con_viento = next(n for n in combinaciones if "Wx" in n and "+ 1·Wx" in n)
    p.elegir_combinacion(con_viento)
    assert p.rotulo_resultado().endswith(" · P-Δ")
    lineal = p.primer_orden_edificio()
    actual = p.resultado_edificio()
    assert lineal is not None and actual is not None
    mc = p.modelo_calculo()
    comp = amplificacion.elementos(
        mc.resumen(lineal, "columnas"), mc.resumen(actual, "columnas"), "columnas"
    )
    # Edificio rígido: el P-Δ cambia los momentos de las columnas menos de un 10 %
    # (en algunas bajan: el segundo orden redistribuye).
    assert np.nanmin(comp.amplificacion) > 0.9 and np.nanmax(comp.amplificacion) < 1.1
    pisos = amplificacion.pisos(p.resultados_edificio, con_viento)
    assert np.all(pisos["amplificacion_x"] > 1.0)
    assert np.all(np.isnan(pisos["amplificacion_y"]))
    # El P-Δ de un piso se parece a la estimación 1/(1 - Q) con las mismas inercias.
    q = amplificacion.estimacion(
        mc.modelo, mc.casos, con_viento, p.combinaciones_edificio()[con_viento]
    )
    np.testing.assert_allclose(pisos["amplificacion_x"], q["estimada_x"], rtol=5e-3)
    # Un caso suelto es lineal: sin rótulo ni comparación.
    p.elegir_combinacion("D")
    assert "P-Δ" not in p.rotulo_resultado() and p.primer_orden_edificio() is None
    # La envolvente también se compara con su primer orden.
    p.elegir_combinacion(next(iter(p.envolventes_edificio())))
    assert p.rotulo_resultado().endswith(" · P-Δ") and p.primer_orden_edificio() is not None


def test_carga_sobre_la_critica_avisa_la_combinacion():
    p = _proyecto()
    p.editar_edificio(
        {
            # 400 veces D: con P-Δ un GDL cargado queda sin rigidez, que también es
            # pasar la carga crítica (no una carga sin rigidez).
            "combinaciones": [{"nombre": "Enorme", "factores": {"D": 400.0, "Wx": 1.0}}],
            "analisis": {"segundo_orden": True},
        }
    )
    with pytest.raises(InestabilidadError):
        p.calcular_edificio()
    assert p.avisos[0].nivel == "error" and "carga crítica" in p.avisos[0].texto
    assert "Enorme" in p.avisos[0].texto
