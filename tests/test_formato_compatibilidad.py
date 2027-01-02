# SPDX-License-Identifier: GPL-3.0-or-later
"""Compatibilidad del formato .nrv para siempre (docs/formato-nrv.md §6).

Los archivos de ``tests/datos/nrv/`` son la garantía de que un proyecto hecho con
una versión vieja de Nervi se sigue abriendo y da los mismos resultados. No se
borran, no se regeneran y no se editan: si una prueba de este archivo falla, el
error está en el cambio nuevo, no en el archivo de referencia.
"""

import json
import zipfile
from pathlib import Path

import numpy as np
import pytest

from nervi import formato

DATOS = Path(__file__).parent / "datos" / "nrv"
REFERENCIAS = sorted(DATOS.glob("*.nrv"))


def _esperado(ruta: Path) -> dict:
    base = ruta.name.removesuffix(".nrv").removesuffix("-sin-modulos")
    return json.loads((DATOS / f"{base}.esperado.json").read_text(encoding="utf-8"))


def test_hay_archivos_de_referencia():
    # Cada módulo que conoce Nervi tiene al menos un archivo de cada versión publicada.
    for nombre, modulo in formato.MODULOS.items():
        for v in range(1, modulo.version + 1):
            assert list(DATOS.glob(f"{nombre}-v{v}*.nrv")), f"falta {nombre}-v{v}.nrv"


@pytest.mark.parametrize("ruta", REFERENCIAS, ids=lambda p: p.name)
def test_archivo_de_referencia_se_abre_y_da_lo_mismo(ruta, tmp_path):
    esperado = _esperado(ruta)
    doc = formato.abrir(ruta)
    assert doc.avisos == []
    m, _ = formato.construir_modelo(doc.modelo)
    res = m.resolver()
    assert res.casos == list(esperado["casos"])
    for nombre, valores in esperado["casos"].items():
        for clave, v in valores.items():
            np.testing.assert_allclose(
                getattr(res[nombre], clave), np.array(v), rtol=1e-9, atol=1e-12, err_msg=clave
            )
    # Guardar con esta versión y volver a abrir conserva el modelo.
    copia = tmp_path / "copia.nrv"
    formato.guardar(doc, copia)
    assert formato.abrir(copia).modelo == doc.modelo


def _con_manifiesto(tmp_path, cambio, extra=()):
    origen = DATOS / "modelo-v1.nrv"
    destino = tmp_path / "p.nrv"
    with zipfile.ZipFile(origen) as zi, zipfile.ZipFile(destino, "w") as zo:
        for info in zi.infolist():
            datos = zi.read(info)
            if info.filename == "nervi.json":
                man = json.loads(datos)
                cambio(man)
                datos = json.dumps(man).encode()
            zo.writestr(info, datos, info.compress_type)
        for nombre, datos in extra:
            zo.writestr(nombre, datos)
    return destino


def _modulo(nombre, version, miembros, requerido):
    def cambio(man):
        man["modulos"][nombre] = {"version": version, "miembros": miembros, "requerido": requerido}

    return cambio


def test_modulo_desconocido_opcional_se_conserva(tmp_path):
    # Hasta la entrada 2026-11-17-07 esta prueba usaba "diseno", que desde entonces
    # es un módulo conocido; "resultados" sigue siendo uno que Nervi no lee.
    ruta = _con_manifiesto(
        tmp_path,
        _modulo("resultados", 1, ["resultados.json", "resultados/"], False),
        [("resultados.json", '{"sha": "x"}'), ("resultados/casos.json", "[]")],
    )
    doc = formato.abrir(ruta)
    assert len(doc.avisos) == 1 and "'resultados'" in doc.avisos[0]
    formato.guardar(doc, ruta)
    doc2 = formato.abrir(ruta)
    assert doc2.manifiesto["modulos"]["resultados"]["version"] == 1
    assert doc2.otros["resultados.json"] == b'{"sha": "x"}'
    assert doc2.otros["resultados/casos.json"] == b"[]"
    assert doc2.manifiesto["modulos"]["modelo"] == formato.MODULOS["modelo"].entrada()


def test_diseno_de_version_futura_se_conserva(tmp_path):
    # Hasta la entrada 2026-11-24-01 esta prueba usaba la versión 2 y hasta la
    # 2026-12-01 la 3, que desde entonces es la que escribe Nervi; la 4 sigue siendo
    # una versión futura.
    ruta = _con_manifiesto(
        tmp_path,
        _modulo("diseno", 4, ["diseno.json"], False),
        [("diseno.json", '{"norma": "ACI 318-25"}')],
    )
    doc = formato.abrir(ruta)
    assert doc.diseno is None
    assert len(doc.avisos) == 1 and "'diseno' versión 4" in doc.avisos[0]
    formato.guardar(doc, ruta)
    doc2 = formato.abrir(ruta)
    assert doc2.manifiesto["modulos"]["diseno"]["version"] == 4
    assert doc2.otros["diseno.json"] == b'{"norma": "ACI 318-25"}'


def test_referencia_del_modulo_diseno():
    # Los datos de diseño de diseno-v1.nrv se leen igual que cuando se guardaron.
    from nervi.design import proyecto

    esperado = _esperado(DATOS / "diseno-v1.nrv")["diseno"]
    doc = formato.abrir(DATOS / "diseno-v1.nrv")
    d = doc.diseno
    mat = esperado["materiales"]
    assert d["hormigon"]["fc"] == mat["fc"]
    assert d["acero"] == {"fy": mat["fy"], "fyt": mat["fyt"]}
    assert d["criterios"]["d_estribo"] == mat["d_estribo"]
    for el in proyecto.elementos(doc.modelo, d):
        e = esperado[f"B{el.barra}"]
        assert (el.tipo, el.b, el.h) == (e["tipo"], e["b"], e["h"])
    # La versión 1 buscaba la armadura de columnas con todos los diámetros: la
    # migración a la versión 2 lo deja escrito y los resultados no cambian.
    assert doc.migrado_desde == {"diseno": 1}
    assert d["criterios"]["diametros_columna"] == [12, 16, 20, 25, 32]


def test_referencia_del_modulo_diseno_v2():
    # diseno-v2.nrv limita las columnas a Ø16: la armadura sale con esas barras.
    import warnings

    from nervi.design import proyecto

    esperado = _esperado(DATOS / "diseno-v2.nrv")["diseno"]
    doc = formato.abrir(DATOS / "diseno-v2.nrv")
    d = doc.diseno
    # Desde la versión 3 se migra: la norma pasa a "normas" (diseno_2_a_3).
    assert doc.migrado_desde == {"diseno": 2}
    assert d["normas"] == {"cargas": "ASCE 7-16", "hormigon": "ACI 318-19", "acero": "AISC 360-22"}
    assert d["criterios"]["diametros_columna"] == esperado["diametros_columna"]
    m, indices = formato.construir_modelo(doc.modelo)
    combinaciones = {c["nombre"]: c["factores"] for c in doc.modelo["combinaciones"]}
    res = m.resolver(combinaciones=combinaciones)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        resultados = {r.elemento.barra: r for r in proyecto.disenar(doc.modelo, d, res, indices)}
    e = esperado["B1"]
    col = resultados[1]
    sec = col.detalle.seccion
    assert col.estado == e["estado"]
    assert sec.barras.shape[0] == e["barras"]
    assert sec.dimensiones["diametro"] == e["diametro"]


def test_referencia_del_modulo_proyecto():
    esperado = _esperado(DATOS / "proyecto-v1.nrv")["proyecto"]
    doc = formato.abrir(DATOS / "proyecto-v1.nrv")
    assert doc.proyecto == esperado
    assert formato.proyecto.para_caratula(doc.proyecto)["Ubicación"] == "Asunción, Paraguay"


def test_referencia_del_modulo_proyecto_v2():
    # proyecto 2 (U10): además de la carátula, los capítulos quitados de la memoria.
    esperado = _esperado(DATOS / "proyecto-v2.nrv")["proyecto"]
    doc = formato.abrir(DATOS / "proyecto-v2.nrv")
    assert doc.proyecto == esperado
    assert formato.proyecto.excluidos(doc.proyecto) == ["envolvente", "diseno"]


def test_proyecto_v1_se_migra_a_v2_sin_cambios():
    doc = formato.abrir(DATOS / "proyecto-v1.nrv")
    assert formato.proyecto.excluidos(doc.proyecto) == []
    formato.proyecto.validar(doc.proyecto)


def test_referencia_del_modulo_historial():
    # El historial de historial-v1.nrv se lee igual que cuando se guardó, y su última
    # huella es la del modelo guardado.
    from nervi.resultados import huella

    esperado = _esperado(DATOS / "historial-v1.nrv")["historial"]
    doc = formato.abrir(DATOS / "historial-v1.nrv")
    assert doc.historial == esperado
    assert [c["accion"] for c in doc.historial["cambios"]] == ["aplicar", "aplicar", "deshacer"]
    assert doc.historial["cambios"][-1]["huella_despues"] == huella(doc.modelo)


def test_referencia_del_modulo_historial_v2():
    # historial-v2.nrv: un edificio armado por un agente de IA (nervi-mcp --editar) con
    # cambios del modelo físico y del cálculo del edificio, el último deshecho.
    from nervi.resultados import huella

    esperado = _esperado(DATOS / "historial-v2.nrv")
    doc = formato.abrir(DATOS / "historial-v2.nrv")
    assert doc.historial == esperado["historial"] and doc.fisico == esperado["fisico"]
    cambios = doc.historial["cambios"]
    assert [(c["accion"], c["parte"]) for c in cambios] == [
        ("aplicar", "fisico"),
        ("aplicar", "fisico"),
        ("aplicar", "edificio"),
        ("deshacer", "edificio"),
    ]
    assert {c["origen"] for c in cambios} == {"ia: Claude"}
    assert cambios[1]["huella_despues"] == huella(doc.fisico)
    assert doc.edificio is None


def test_referencia_del_modulo_fisico():
    # El edificio de 3 pisos de fisico-v1.nrv se lee igual que cuando se guardó.
    from nervi.fisico import ModeloFisico

    esperado = _esperado(DATOS / "fisico-v1.nrv")["fisico"]
    doc = formato.abrir(DATOS / "fisico-v1.nrv")
    assert doc.fisico == esperado
    mf = ModeloFisico.desde_json(doc.fisico)
    assert [p["nivel"] for p in mf.pisos_ordenados()] == [0.0, 3.0, 6.0, 9.0]
    assert len(mf.lista("columnas")) == 18 and len(mf.lista("losas")) == 6
    assert len(mf.lista("muros")) == 1


def test_referencia_del_modulo_fisico_v2():
    # fisico-v2.nrv (cargas por planta, issue #78) se lee igual y reparte lo mismo.
    from nervi.fisico import ModeloFisico

    esperado = _esperado(DATOS / "fisico-v2.nrv")
    doc = formato.abrir(DATOS / "fisico-v2.nrv")
    assert doc.fisico == esperado["fisico"]
    r = ModeloFisico.desde_json(doc.fisico).repartir_cargas()
    for caso, total in esperado["reparto"]["totales"].items():
        assert r.total(caso) == pytest.approx(total, rel=1e-12)
    for fila in esperado["reparto"]["resultantes"]:
        apoyo = (fila["lista"], fila["id"])
        for caso in r.casos:
            # Los casos de techo y nieve (issue #150) no estaban: dan cero.
            esperada = fila.get(caso, 0.0)
            assert r.resultante(apoyo, caso) == pytest.approx(esperada, rel=1e-12, abs=1e-12)


def _calculo_igual(p, esperado):
    mc = p.modelo_calculo()
    r = mc.resolver(p.combinaciones_edificio())
    assert len(mc.apoyos) == esperado["apoyos"] and mc.n_barras == esperado["barras"]
    maestros = list(mc.maestros.values())
    for nombre, v in esperado["resultados"].items():
        np.testing.assert_allclose(
            r[nombre].reacciones[mc.apoyos], v["reacciones_apoyos"], rtol=1e-9, atol=1e-9
        )
        np.testing.assert_allclose(
            r[nombre].desplazamientos[maestros],
            v["desplazamientos_maestros"],
            rtol=1e-9,
            atol=1e-15,
        )


def test_referencia_del_modulo_fisico_v3():
    # fisico-v3.nrv (C4): base articulada, elástica, columna y vigas articuladas y
    # muro articulado; el modelo generado da las mismas reacciones y desplazamientos.
    from nervi.proyecto import Proyecto

    esperado = _esperado(DATOS / "fisico-v3.nrv")
    doc = formato.abrir(DATOS / "fisico-v3.nrv")
    assert doc.fisico == esperado["fisico"] and doc.edificio is None
    _calculo_igual(Proyecto(doc), esperado["calculo"])


def test_referencia_del_modulo_fisico_v4():
    # fisico-v4.nrv (Idea 6): la pila de columnas de (6, 0) es una sola columna de
    # tres tramos con 30 x 30 desde el piso 2, pandeo y recubrimiento propios; otra
    # columna con su pandeo. El modelo generado da las mismas reacciones y
    # desplazamientos.
    from nervi.fisico import ModeloFisico
    from nervi.proyecto import Proyecto

    esperado = _esperado(DATOS / "fisico-v4.nrv")
    doc = formato.abrir(DATOS / "fisico-v4.nrv")
    assert doc.fisico == esperado["fisico"] and doc.migrado_desde == {"fisico": 4}
    mf = ModeloFisico.desde_json(doc.fisico)
    tramos = [c for c in mf.lista("columnas") if c.get("tramos")]
    assert len(tramos) == 1 and len(mf.tramos_columna(tramos[0]["id"])) == 2
    _calculo_igual(Proyecto(doc), esperado["calculo"])


def test_referencia_del_modulo_fisico_v5():
    # fisico-v5.nrv (#150): el edificio de fisico-v4.nrv con techo y nieve en el
    # Piso 3 (y nieve propia en la losa 6), viento en los tres pisos y empuje en el
    # muro: los casos Lr, S, H, Wx y Wy y las combinaciones de ASCE 7-16 con ellos.
    from nervi.proyecto import Proyecto

    esperado = _esperado(DATOS / "fisico-v5.nrv")
    doc = formato.abrir(DATOS / "fisico-v5.nrv")
    # Desde fisico 6 (huecos, #148) se migra 5 → 6 sin cambios.
    assert doc.fisico == esperado["fisico"] and doc.migrado_desde == {"fisico": 5}
    p = Proyecto(doc)
    assert p.casos_edificio() == esperado["calculo"]["casos_modelo"]
    assert [*p.casos_edificio(), *p.combinaciones_edificio()] == list(
        esperado["calculo"]["resultados"]
    )
    _calculo_igual(p, esperado["calculo"])


def test_fisico_v4_se_migra_a_5_sin_cambios():
    from nervi.proyecto import Proyecto

    doc = formato.abrir(DATOS / "fisico-v4.nrv")
    assert doc.migrado_desde == {"fisico": 4}
    assert doc.fisico == _esperado(DATOS / "fisico-v4.nrv")["fisico"]
    # Sin las cargas nuevas, el edificio sigue con D y L y las mismas combinaciones.
    assert Proyecto(doc).casos_edificio() == ["D", "L"]


def test_referencia_del_modulo_fisico_v6():
    # fisico-v6.nrv (huecos, #148): el edificio de fisico-v5.nrv con una escalera de
    # 2 x 1,5 m en L102 (Piso 1) y en L202 (Piso 2), un ducto en L de 2 m² en L201 y
    # un hueco de 2 x 1,5 m sobre la viga entre L301 y L302 (Piso 3). El reparto da
    # las mismas áreas netas, totales y resultantes, y el modelo generado las mismas
    # reacciones y desplazamientos.
    from nervi.fisico import ModeloFisico
    from nervi.proyecto import Proyecto

    esperado = _esperado(DATOS / "fisico-v6.nrv")
    doc = formato.abrir(DATOS / "fisico-v6.nrv")
    # Desde fisico 7 (punto fijo, #144) se migra 6 → 7 sin cambios.
    assert doc.fisico == esperado["fisico"] and doc.migrado_desde == {"fisico": 6}
    mf = ModeloFisico.desde_json(doc.fisico)
    assert len(mf.lista("huecos")) == 4
    r = mf.repartir_cargas()
    for k, area in esperado["reparto"]["areas"].items():
        assert r.areas[int(k)] == pytest.approx(area, rel=1e-12)
    for caso, total in esperado["reparto"]["totales"].items():
        assert r.total(caso) == pytest.approx(total, rel=1e-12)
        assert r.total_losas(caso) == pytest.approx(total, rel=1e-12)
    for fila in esperado["reparto"]["resultantes"]:
        apoyo = (fila["lista"], fila["id"])
        for caso in r.casos:
            assert r.resultante(apoyo, caso) == pytest.approx(fila[caso], rel=1e-12, abs=1e-12)
    _calculo_igual(Proyecto(doc), esperado["calculo"])


def test_fisico_v5_se_migra_a_6_sin_cambios():
    doc = formato.abrir(DATOS / "fisico-v5.nrv")
    assert doc.migrado_desde == {"fisico": 5}
    assert doc.fisico == _esperado(DATOS / "fisico-v5.nrv")["fisico"]
    assert "huecos" not in doc.fisico or doc.fisico["huecos"] == []


def test_referencia_del_modulo_fisico_v7():
    # fisico-v7.nrv (punto fijo, #144): el edificio de fisico-v6.nrv con las columnas
    # de esquina por la esquina exterior y las de borde por la cara exterior (la de
    # (6, 0), de dos tramos, con la cara a plomo); la CA2 del Piso 2 al 3 por el
    # centro. Las columnas tienen un brazo rígido horizontal del punto fijo a su eje y
    # el modelo generado da las mismas reacciones y desplazamientos.
    from nervi.fisico import ModeloFisico
    from nervi.proyecto import Proyecto

    esperado = _esperado(DATOS / "fisico-v7.nrv")
    doc = formato.abrir(DATOS / "fisico-v7.nrv")
    # Desde fisico 8 (cargas en planta, U19) se migra 7 → 8 sin cambios.
    assert doc.fisico == esperado["fisico"] and doc.migrado_desde == {"fisico": 7}
    mf = ModeloFisico.desde_json(doc.fisico)
    fijos = [c.get("fijo", "centro") for c in mf.lista("columnas")]
    assert fijos.count("centro") == 1 and fijos.count("y-") == 1
    assert "cargas" not in doc.fisico
    _calculo_igual(Proyecto(doc), esperado["calculo"])


def test_referencia_del_modulo_fisico_v8():
    # fisico-v8.nrv (cargas en planta, U19): el edificio de fisico-v7.nrv con ocho
    # cargas dibujadas en la planta: en el Piso 1 una lineal sobre V104, un tabique a lo
    # ancho de L101, una zona en L102, una puntual sobre V106 y otra en la escalera (no
    # llega a ningún apoyo); en el Piso 2 un tabique oblicuo de 4 a 8 kN/m de
    # sobrecarga; en el Piso 3 una zona de techo que pisa el hueco y una puntual de
    # nieve sobre el borde. El reparto da los mismos totales, lo que recibe cada viga y
    # lo que no se reparte, y el modelo generado las mismas reacciones y
    # desplazamientos.
    from nervi.fisico import ModeloFisico
    from nervi.proyecto import Proyecto

    esperado = _esperado(DATOS / "fisico-v8.nrv")
    doc = formato.abrir(DATOS / "fisico-v8.nrv")
    # Desde fisico 9 (destinos, C8) se migra 8 → 9 sin cambios.
    assert doc.fisico == esperado["fisico"] and doc.migrado_desde == {"fisico": 8}
    mf = ModeloFisico.desde_json(doc.fisico)
    assert len(mf.lista("cargas")) == 8
    r = mf.repartir_cargas()
    e = esperado["reparto"]
    for caso in r.casos:
        assert r.total(caso) == pytest.approx(e["totales"][caso], rel=1e-12, abs=1e-12)
        assert r.total_cargas(caso) == pytest.approx(e["cargas"][caso], rel=1e-12, abs=1e-12)
        # Equilibrio: lo que reciben vigas y muros es lo de las losas y las cargas.
        assert r.total(caso) == pytest.approx(r.total_losas(caso) + r.total_cargas(caso))
    assert {str(k): v for k, v in r.sin_repartir.items()} == pytest.approx(e["sin_repartir"])
    for k, filas in e["de_carga"].items():
        recibe = r.de_carga(int(k))
        assert len(recibe) == len(filas)
        for fila in filas:
            assert recibe[(fila["lista"], fila["id"])] == pytest.approx(fila["fuerza"], rel=1e-12)
    for fila in e["resultantes"]:
        apoyo = (fila["lista"], fila["id"])
        for caso in r.casos:
            assert r.resultante(apoyo, caso) == pytest.approx(fila[caso], rel=1e-12, abs=1e-12)
    _calculo_igual(Proyecto(doc), esperado["calculo"])


def test_referencia_del_modulo_fisico_v9():
    # fisico-v9.nrv (cargas por uso, C8): el edificio de fisico-v8.nrv con cuatro
    # destinos: Oficinas (2,5 kN/m²) en los pisos 1 y 2, Corredores (4 kN/m²) en L102,
    # Cubierta inaccesible (techo 0,96 kN/m²) en el Piso 3 y Aulas sin valor en L301
    # (que por eso toma el destino de su piso). Cada losa toma las mismas cargas, el
    # reparto da los mismos totales y el predimensionado las mismas propuestas.
    from nervi.fisico import ModeloFisico
    from nervi.predimensionado import predimensionar

    esperado = _esperado(DATOS / "fisico-v9.nrv")
    doc = formato.abrir(DATOS / "fisico-v9.nrv")
    assert doc.fisico == esperado["fisico"] and not doc.migrado_desde
    mf = ModeloFisico.desde_json(doc.fisico)
    for k, cargas in esperado["cargas_losas"].items():
        assert mf.cargas_losa(int(k)) == pytest.approx(cargas, rel=1e-12)
    r = mf.repartir_cargas()
    for caso, total in esperado["reparto"]["totales"].items():
        assert r.total(caso) == pytest.approx(total, rel=1e-12)
    pred = predimensionar(mf, reducir_sobrecarga=True)
    e = esperado["predimensionado"]
    for x, fila in zip(pred.losas, e["losas"], strict=True):
        assert (x.id, x.tipo, x.espesor, x.motivo) == (
            fila["id"],
            fila["tipo"],
            fila["espesor"],
            fila["motivo"],
        )
        assert x.h_minima == pytest.approx(fila["h_minima"], rel=1e-12)
    for x, fila in zip(pred.vigas, e["vigas"], strict=True):
        assert (x.id, x.apoyos, x.h) == (fila["id"], fila["apoyos"], fila["h"])
        assert x.h_minima == pytest.approx(fila["h_minima"], rel=1e-12)
    for c, fila in zip(pred.columnas, e["columnas"], strict=True):
        assert c.id == fila["id"]
        for t, ft in zip(c.tramos, fila["tramos"], strict=True):
            assert (t.piso, t.lado) == (ft["piso"], ft["lado"])
            for clave in ("area", "factor", "pu", "ag"):
                assert getattr(t, clave) == pytest.approx(ft[clave], rel=1e-12)


def test_fisico_v6_se_migra_a_7_sin_cambios():
    from nervi.fisico import ModeloFisico

    doc = formato.abrir(DATOS / "fisico-v6.nrv")
    assert doc.migrado_desde == {"fisico": 6}
    assert doc.fisico == _esperado(DATOS / "fisico-v6.nrv")["fisico"]
    mf = ModeloFisico.desde_json(doc.fisico)
    assert all("fijo" not in c for c in mf.lista("columnas"))


def test_referencia_del_modulo_edificio_v2():
    # edificio-v2.nrv (#150): combinaciones propias con Lr, S, H, Wx y Wy (una de
    # servicio) y modal con masa D + 0,25 L + 0,2 S y 4 modos.
    from nervi.proyecto import Proyecto

    esperado = _esperado(DATOS / "edificio-v2.nrv")
    doc = formato.abrir(DATOS / "edificio-v2.nrv")
    assert doc.edificio == esperado["edificio"]
    assert doc.migrado_desde == {"fisico": 5, "edificio": 2}
    p = Proyecto(doc)
    assert list(p.combinaciones_edificio()) == [
        c["nombre"] for c in esperado["edificio"]["combinaciones"]
    ]
    _calculo_igual(p, esperado["calculo"])
    md = p.calcular_modal_edificio()
    np.testing.assert_allclose(md.periodos, esperado["modal"]["periodos"], rtol=1e-9)
    np.testing.assert_allclose(md.masa_total, esperado["modal"]["masa_total"], rtol=1e-12)


def test_edificio_v1_se_migra_a_2_sin_cambios():
    doc = formato.abrir(DATOS / "edificio-v1.nrv")
    assert doc.migrado_desde["edificio"] == 1
    assert doc.edificio == _esperado(DATOS / "edificio-v1.nrv")["edificio"]


def test_fisico_v3_se_migra_a_4_sin_cambios():
    doc = formato.abrir(DATOS / "fisico-v3.nrv")
    assert doc.migrado_desde == {"fisico": 3}
    assert doc.fisico == _esperado(DATOS / "fisico-v3.nrv")["fisico"]


def test_referencia_del_modulo_edificio():
    # edificio-v1.nrv (C4): combinaciones propias (una de servicio) y modal con
    # D + 0,25 L y 4 modos: mismas combinaciones, reacciones y periodos.
    from nervi.proyecto import Proyecto

    esperado = _esperado(DATOS / "edificio-v1.nrv")
    doc = formato.abrir(DATOS / "edificio-v1.nrv")
    assert doc.edificio == esperado["edificio"]
    p = Proyecto(doc)
    assert list(p.combinaciones_edificio()) == ["1.4D", "1.2D+1.6L", "D+L"]
    _calculo_igual(p, esperado["calculo"])
    md = p.calcular_modal_edificio()
    np.testing.assert_allclose(md.periodos, esperado["modal"]["periodos"], rtol=1e-9)
    np.testing.assert_allclose(md.masa_total, esperado["modal"]["masa_total"], rtol=1e-12)


def test_fisico_v2_se_migra_a_3_sin_cambios():
    from nervi.proyecto import Proyecto

    doc = formato.abrir(DATOS / "fisico-v2.nrv")
    assert doc.migrado_desde == {"fisico": 2}
    assert doc.fisico == _esperado(DATOS / "fisico-v2.nrv")["fisico"]
    mc = Proyecto(doc).modelo_calculo()
    assert all(not any(b["liberaciones"]) for b in mc.modelo._barras)
    assert all(mc.modelo._restricciones[n] == [True] * 6 for n in mc.apoyos)


def test_fisico_v1_se_migra_y_reparte_solo_el_peso_propio():
    from nervi.fisico import ModeloFisico

    doc = formato.abrir(DATOS / "fisico-v1.nrv")
    assert doc.migrado_desde == {"fisico": 1}
    r = ModeloFisico.desde_json(doc.fisico).repartir_cargas()
    assert r.total("peso_propio") == pytest.approx(6 * 30.0 * 0.12 * 25.0, rel=1e-12)
    assert r.total("permanente") == 0.0 == r.total("sobrecarga")


def test_modulo_desconocido_requerido_no_abre(tmp_path):
    ruta = _con_manifiesto(
        tmp_path, _modulo("portico_3d", 1, ["portico_3d.json"], True), [("portico_3d.json", "{}")]
    )
    with pytest.raises(formato.FormatoError, match=r"'portico_3d'.*Actualizá Nervi"):
        formato.abrir(ruta)


def test_modelo_de_version_futura_no_abre(tmp_path):
    def cambio(man):
        man["modulos"]["modelo"]["version"] = 2

    with pytest.raises(formato.FormatoError, match="'modelo' versión 2"):
        formato.abrir(_con_manifiesto(tmp_path, cambio))


def test_falta_el_modulo_modelo(tmp_path):
    def cambio(man):
        del man["modulos"]["modelo"]

    with pytest.raises(formato.FormatoError, match="'modelo'"):
        formato.abrir(_con_manifiesto(tmp_path, cambio))


@pytest.mark.parametrize(
    ("entrada", "mensaje"),
    [
        ({"version": 0, "miembros": ["x.json"]}, "entero"),
        ({"version": 1, "miembros": []}, "miembros"),
        ({"version": 1, "miembros": ["../x.json"]}, "miembros"),
        ({"version": 1, "miembros": ["x.json"], "requerido": "si"}, "true o false"),
    ],
)
def test_manifiesto_de_modulos_invalido(tmp_path, entrada, mensaje):
    def cambio(man):
        man["modulos"]["otro"] = entrada

    with pytest.raises(formato.FormatoError, match=mensaje):
        formato.abrir(_con_manifiesto(tmp_path, cambio))


def test_migracion_de_un_modulo(tmp_path, monkeypatch):
    # Simula el futuro: el módulo "modelo" pasa a la versión 2 y renombra una clave.
    from nervi.formato import contenedor, migraciones

    def migrar_1_a_2(datos):
        datos["modelo.json"]["extensiones"]["prueba.migrado"] = True
        return datos

    monkeypatch.setitem(migraciones.MIGRACIONES, "modelo", {1: migrar_1_a_2})
    monkeypatch.setitem(
        contenedor.MODULOS, "modelo", contenedor.Modulo("modelo", 2, ("modelo.json",), True)
    )
    doc = formato.abrir(DATOS / "modelo-v1-sin-modulos.nrv")
    assert doc.migrado_desde == {"modelo": 1}
    assert doc.modelo["extensiones"] == {"prueba.migrado": True}
    formato.guardar(doc, tmp_path / "p.nrv")
    assert formato.abrir(tmp_path / "p.nrv").manifiesto["modulos"]["modelo"]["version"] == 2


def test_referencia_del_modulo_calco():
    # calco-v1.nrv (Idea 5, M30): el edificio de edificio-v1.nrv con un calco de dos
    # capas en el Piso 1 y otro en todas las plantas; se leen igual y no cambian la
    # estructura.
    esperado = _esperado(DATOS / "calco-v1.nrv")
    doc = formato.abrir(DATOS / "calco-v1.nrv")
    assert doc.calco == esperado["calco"]
    assert doc.fisico == formato.abrir(DATOS / "edificio-v1.nrv").fisico


def test_referencia_del_modulo_armados():
    # armados-v1.nrv (Idea 12): el edificio de fisico-v7.nrv con el armado de V101
    # editado (un refuerzo inferior en segunda capa y estribos Ø8 c/150) y el de V201
    # con la positiva anclada con gancho en los dos extremos. Se lee igual y la
    # verificación de cada armado da lo mismo.
    import numpy as np

    from nervi.design.armado import verificar_armado
    from nervi.proyecto import Proyecto

    esperado = _esperado(DATOS / "armados-v1.nrv")
    doc = formato.abrir(DATOS / "armados-v1.nrv")
    assert doc.armados == esperado["armados"]
    assert doc.fisico == formato.abrir(DATOS / "fisico-v7.nrv").fisico
    p = Proyecto()
    p.abrir(DATOS / "armados-v1.nrv")
    p.disenar_edificio()
    for vid, ref in esperado["verificacion"].items():
        armado = p.armado_viga(int(vid))
        assert armado is not None
        r = verificar_armado(p.viga_armable(int(vid)), armado)
        assert r.estado == ref["estado"]
        np.testing.assert_allclose(r.peso_barras, ref["peso_barras"], rtol=1e-9)
        np.testing.assert_allclose(r.peso_estribos, ref["peso_estribos"], rtol=1e-9)
        assert [x.nombre for x in r.verificaciones] == [x[0] for x in ref["verificaciones"]]
        np.testing.assert_allclose(
            [[x.solicitacion, x.resistencia] for x in r.verificaciones],
            [x[1:] for x in ref["verificaciones"]],
            rtol=1e-9,
        )


def test_referencia_del_modulo_edificio_v3():
    # edificio-v3.nrv (#19): el edificio de edificio-v2.nrv con el segundo orden P-Δ
    # prendido (analisis.segundo_orden). Las combinaciones dan lo mismo con P-Δ y, en
    # primer orden, lo mismo que la versión 2.
    from nervi.proyecto import Proyecto

    esperado = _esperado(DATOS / "edificio-v3.nrv")
    doc = formato.abrir(DATOS / "edificio-v3.nrv")
    # Se guardó con el módulo fisico 7 y edificio 3; desde entonces los dos subieron de
    # versión (edificio 4, con el sismo, C11).
    assert doc.edificio == esperado["edificio"]
    assert doc.migrado_desde == {"fisico": 7, "edificio": 3}
    p = Proyecto(doc)
    assert p.segundo_orden
    p.calcular_edificio()
    r = p.resultados_edificio
    assert r is not None and r.segundo_orden and r.primer_orden is not None
    mc = p.modelo_calculo()
    maestros = list(mc.maestros.values())
    calculo = esperado["calculo"]
    assert len(mc.apoyos) == calculo["apoyos"] and mc.n_barras == calculo["barras"]
    for nombre, v in calculo["segundo_orden"].items():
        assert r.iteraciones_pdelta[nombre] == v["iteraciones"]
        np.testing.assert_allclose(
            r[nombre].reacciones[mc.apoyos], v["reacciones_apoyos"], rtol=1e-9, atol=1e-9
        )
        np.testing.assert_allclose(
            r[nombre].desplazamientos[maestros],
            v["desplazamientos_maestros"],
            rtol=1e-9,
            atol=1e-15,
        )
    lineal = _esperado(DATOS / "edificio-v2.nrv")["calculo"]["resultados"]
    for nombre, v in lineal.items():
        if nombre in r.primer_orden.combinaciones:
            np.testing.assert_allclose(
                r.primer_orden[nombre].reacciones[mc.apoyos],
                v["reacciones_apoyos"],
                rtol=1e-9,
                atol=1e-9,
            )


def test_edificio_v2_se_migra_a_3_sin_cambios():
    doc = formato.abrir(DATOS / "edificio-v2.nrv")
    assert doc.migrado_desde["edificio"] == 2
    assert doc.edificio == _esperado(DATOS / "edificio-v2.nrv")["edificio"]
    assert not formato.edificio.segundo_orden(doc.edificio)


def test_referencia_del_modulo_edificio_v4():
    # edificio-v4.nrv (C11, #81): el edificio de edificio-v3.nrv sin P-Δ, con 12 modos,
    # el sismo de diseño de ASCE 7-16 (escalado, 100-30, CQC) y dos combinaciones
    # propias con E, que se resuelven con +E y con -E.
    from nervi.proyecto import Proyecto

    esperado = _esperado(DATOS / "edificio-v4.nrv")
    doc = formato.abrir(DATOS / "edificio-v4.nrv")
    assert doc.edificio == esperado["edificio"]
    assert not doc.migrado_desde
    p = Proyecto(doc)
    assert p.sismo == esperado["edificio"]["sismo"] and not p.segundo_orden
    p.calcular_edificio()
    r = p.resultados_edificio
    assert r is not None and r.sismo is not None
    mc = p.modelo_calculo()
    calculo = esperado["calculo"]
    assert len(mc.apoyos) == calculo["apoyos"] and mc.n_barras == calculo["barras"]
    assert p.modal_edificio is not None
    np.testing.assert_allclose(p.modal_edificio.periodos, calculo["periodos"], rtol=1e-9)
    np.testing.assert_allclose(p.modal_edificio.masa_total, calculo["masa_total"], rtol=1e-12)
    s = r.sismo[1]
    assert s.escalados is not None
    for e, v in zip(s.escalados, calculo["sismo"]["escalados"], strict=True):
        assert e["ecuacion"] == v["ecuacion"]
        for k in ("Cs", "V", "Vt", "factor_fuerzas", "factor_derivas", "factor_desplazamientos"):
            assert e[k] == pytest.approx(v[k], rel=1e-9)
    np.testing.assert_allclose(s.cortante_basal, calculo["sismo"]["cortante_basal"], rtol=1e-9)
    np.testing.assert_allclose(
        s.reacciones[mc.apoyos], calculo["sismo"]["reacciones_apoyos"], rtol=1e-9, atol=1e-9
    )
    maestros = list(mc.maestros.values())
    assert [n for n in r.combinaciones if "E" in r.factores(n)] == list(calculo["resultados"])
    for nombre, v in calculo["resultados"].items():
        assert r.factores(nombre) == v["factores"]
        np.testing.assert_allclose(
            r[nombre].reacciones[mc.apoyos], v["reacciones_apoyos"], rtol=1e-9, atol=1e-9
        )
        np.testing.assert_allclose(
            r[nombre].desplazamientos[maestros],
            v["desplazamientos_maestros"],
            rtol=1e-9,
            atol=1e-15,
        )
    # Las combinaciones sin sismo dan lo mismo que en primer orden la versión 2.
    lineal = _esperado(DATOS / "edificio-v2.nrv")["calculo"]["resultados"]
    for nombre, v in lineal.items():
        if nombre in r.combinaciones:
            np.testing.assert_allclose(
                r[nombre].reacciones[mc.apoyos], v["reacciones_apoyos"], rtol=1e-9, atol=1e-9
            )


def test_edificio_v3_se_migra_a_4_sin_cambios():
    doc = formato.abrir(DATOS / "edificio-v3.nrv")
    assert doc.migrado_desde["edificio"] == 3
    assert doc.edificio == _esperado(DATOS / "edificio-v3.nrv")["edificio"]
    assert formato.edificio.sismo(doc.edificio) is None
