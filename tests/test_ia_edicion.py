# SPDX-License-Identifier: GPL-3.0-or-later
"""Edición, cálculo y diseño desde agentes de IA (``nervi.ia``).

Lo que el agente arma con lotes de operaciones tiene que ser lo mismo que arma la API
de Python, y lo que calcula y diseña tiene que dar exactamente los números del motor.
En el proyecto propio del agente los cambios se aplican, se deshacen y quedan en el
historial; con la ventana abierta son propuestas; con un archivo, nada cambia."""

import asyncio
import json
import subprocess
import sys
import warnings

import numpy as np
import pytest

from nervi import formato
from nervi.design import edificio as diseno_edificio
from nervi.fisico import ModeloFisico
from nervi.ia import operaciones as ops
from nervi.ia.herramientas import (
    ESCRIBEN,
    NOMBRES,
    NOMBRES_EDICION,
    NOMBRES_TRABAJO,
    ErrorConsulta,
    FuenteArchivo,
    FuenteProyecto,
    FuenteTrabajo,
    Herramientas,
)
from nervi.proyecto import Proyecto, documento_ejemplo

#: Edificio de una planta: grilla 5 x 4 m, cuatro columnas, vigas y losa automáticas.
LOTE = [
    {"operacion": "agregar_piso", "nombre": "Planta baja", "nivel": 0.0},
    {
        "operacion": "agregar_piso",
        "nombre": "Piso 1",
        "nivel": 3.0,
        "permanente": 1.5,
        "sobrecarga": 2.0,
    },
    {"operacion": "agregar_material", "nombre": "H-25", "tipo": "hormigon", "fc": 25.0},
    {
        "operacion": "agregar_seccion",
        "nombre": "C 30x30",
        "forma": "rectangular",
        "b": 300.0,
        "h": 300.0,
    },
    {
        "operacion": "agregar_seccion",
        "nombre": "V 20x50",
        "forma": "rectangular",
        "b": 200.0,
        "h": 500.0,
    },
    {"operacion": "agregar_grilla", "separaciones_x": [5.0], "separaciones_y": [4.0]},
    *[
        {
            "operacion": "agregar_columna",
            "punto": [x, y],
            "desde": "$0",
            "hasta": "$1",
            "seccion": "$3",
            "material": "$2",
            "nombre": f"C{k + 1}",
        }
        for k, (x, y) in enumerate([(0.0, 0.0), (5.0, 0.0), (0.0, 4.0), (5.0, 4.0)])
    ],
    {"operacion": "vigas_automaticas", "piso": "$1", "seccion": "$4", "material": "$2"},
    {"operacion": "losas_automaticas", "piso": "$1", "espesor": 120.0, "material": "$2"},
]


def _a_mano() -> ModeloFisico:
    """El mismo edificio de :data:`LOTE`, armado con la API de Python."""
    mf = ModeloFisico()
    pb = mf.agregar_piso("Planta baja", 0.0)
    p1 = mf.agregar_piso("Piso 1", 3.0, permanente=1.5, sobrecarga=2.0)
    h25 = mf.agregar_material("H-25", "hormigon", fc=25.0)
    c30 = mf.agregar_seccion("C 30x30", "rectangular", b=300.0, h=300.0)
    v = mf.agregar_seccion("V 20x50", "rectangular", b=200.0, h=500.0)
    mf.agregar_grilla([5.0], [4.0])
    for k, punto in enumerate([(0.0, 0.0), (5.0, 0.0), (0.0, 4.0), (5.0, 4.0)]):
        mf.agregar_columna(punto, pb, p1, c30, h25, nombre=f"C{k + 1}")
    mf.vigas_automaticas(p1, v, h25)
    mf.losas_automaticas(p1, 120.0, h25)
    return mf


@pytest.fixture
def trabajo():
    return Herramientas(FuenteTrabajo())


@pytest.fixture
def edificio(trabajo):
    trabajo.editar_edificio(LOTE, "Edificio de prueba")
    return trabajo


# --- Proyecto propio: armar, calcular y diseñar -----------------------------------------


def test_el_lote_arma_lo_mismo_que_la_api(trabajo):
    r = trabajo.editar_edificio(LOTE, "Edificio de prueba")
    assert trabajo.fuente.vivo.fisico == _a_mano().a_json()
    assert r["resultados"][:5] == [1, 2, 1, 1, 2]
    assert r["resultados"][-2] == [1, 2, 3, 4] and r["resultados"][-1] == [1]
    assert "Agrega columna C1" in r["resumen"] and r["estado"].startswith("aplicado")


def test_el_lote_entra_entero_o_no_entra(edificio):
    antes = edificio.fuente.vivo.fisico
    malo = [
        {"operacion": "agregar_piso", "nombre": "Piso 2", "nivel": 6.0},
        {"operacion": "agregar_viga", "piso": "$0", "p1": [0, 0], "p2": [5, 0]},
    ]
    with pytest.raises(ErrorConsulta, match=r"No se aplicó nada\. operación 1 \(agregar_viga\)"):
        edificio.editar_edificio(malo, "Piso 2")
    with pytest.raises(ErrorConsulta, match="operación 0: 'hacer_magia' no existe"):
        edificio.editar_edificio([{"operacion": "hacer_magia"}], "x")
    with pytest.raises(ErrorConsulta, match="todavía no se hizo"):
        edificio.editar_edificio([{"operacion": "quitar", "lista": "vigas", "id": "$3"}], "x")
    with pytest.raises(ErrorConsulta, match="no existe 9 en vigas"):
        edificio.editar_edificio([{"operacion": "quitar", "lista": "vigas", "id": 9}], "x")
    assert edificio.fuente.vivo.fisico == antes


def test_calcular_y_esfuerzos_son_los_del_motor(edificio):
    r = edificio.calcular()
    assert r["tipo_proyecto"] == "edificio" and r["modelo_calculo"]["apoyos"] == 4
    p = edificio.fuente.vivo
    mc = ModeloFisico.desde_json(p.fisico).modelo_calculo()
    res = mc.resolver(p.combinaciones_edificio(), envolvente=True)
    nombre = res.combinaciones[1]
    resumen = mc.resumen(res[nombre], "columnas")
    datos = edificio.esfuerzos_edificio("columnas", nombre)["elementos"]
    assert [e["nombre"] for e in datos] == ["C1", "C2", "C3", "C4"]
    for k, e in enumerate(datos):
        assert e["Mz_max"] == float(resumen["Mz_max"][k])
        assert e["N_i"] == float(resumen["N_i"][k])
    env = mc.envolvente(res, "vigas", 1)
    leida = edificio.leer_elemento_edificio("vigas", "V1")["diagrama"]
    assert leida["Mz_min"] == env["Mz_min"].tolist()
    assert leida["Mz_min_comb"] == [str(c) for c in env["Mz_min_comb"]]
    envolvente = edificio.esfuerzos_edificio("vigas")["elementos"][0]
    assert envolvente["Mz"]["min"] == float(np.min(env["Mz_min"]))
    with pytest.raises(ErrorConsulta, match="No existe 'V9' en vigas"):
        edificio.leer_elemento_edificio("vigas", "V9")
    with pytest.raises(ErrorConsulta, match="No hay un caso ni una combinación"):
        edificio.esfuerzos_edificio("vigas", "1.0W")


def test_disenar_y_modos_son_los_del_motor(edificio):
    p = edificio.fuente.vivo
    mf = ModeloFisico.desde_json(p.fisico)
    mc = mf.modelo_calculo()
    res = mc.resolver(p.combinaciones_edificio(), envolvente=True)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        directo = diseno_edificio.disenar_vigas(mc, res, mf, p.diseno)
    d = edificio.disenar_edificio()
    assert d["vigas"] == ops.a_json(directo)
    assert d["vigas"][0]["apoyos"][0]["disposicion"]["descripcion"]
    json.dumps(d, allow_nan=False)  # lo que viaja por el canal es JSON estricto
    assert edificio.disenar_edificio(["V2"])["vigas"] == [ops.a_json(directo[1])]
    modal = mc.modal(p.masa_edificio(), 12)
    m = edificio.modos_edificio()
    assert [x["periodo_s"] for x in m["modos"]] == modal.periodos.tolist()


def test_deshacer_historial_y_guardar(edificio, tmp_path):
    p = edificio.fuente.vivo
    edificio.editar_edificio(
        [{"operacion": "editar", "lista": "secciones", "id": 2, "cambios": {"h": 550.0}}],
        "Vigas de 20 x 55",
    )
    assert edificio.deshacer()["deshecho"] == "Vigas de 20 x 55"
    assert ModeloFisico.desde_json(p.fisico).elemento("secciones", 2)["h"] == 500.0
    assert edificio.rehacer()["rehecho"] == "Vigas de 20 x 55"
    cambios = p.doc.historial["cambios"]
    assert [(c["accion"], c["parte"]) for c in cambios] == [
        ("aplicar", "fisico"),
        ("aplicar", "fisico"),
        ("deshacer", "fisico"),
        ("rehacer", "fisico"),
    ]
    assert {c["origen"] for c in cambios} == {"ia: agente MCP"}
    with pytest.raises(ErrorConsulta, match="es nuevo"):
        edificio.guardar_proyecto()
    ruta = tmp_path / "edificio.nrv"
    assert edificio.guardar_proyecto(str(tmp_path / "edificio"))["copia_anterior"] is None
    assert formato.abrir(ruta).fisico == p.fisico
    edificio.editar_edificio([{"operacion": "quitar", "lista": "losas", "id": 1}], "Sin losa")
    r = edificio.guardar_proyecto()
    assert r["copia_anterior"] == f"{ruta}.bak"
    assert formato.abrir(f"{ruta}.bak").fisico["losas"]
    assert not formato.abrir(ruta).fisico["losas"]
    otro = tmp_path / "otro.nrv"
    otro.write_bytes(b"de la persona")
    with pytest.raises(ErrorConsulta, match="ya existe y no es el proyecto abierto"):
        edificio.guardar_proyecto(str(otro))
    assert otro.read_bytes() == b"de la persona"


def test_nuevo_y_abrir_no_pierden_cambios(edificio, tmp_path):
    with pytest.raises(ErrorConsulta, match="cambios sin guardar"):
        edificio.nuevo_proyecto("barras")
    assert edificio.nuevo_proyecto("barras", longitud="cm", descartar_cambios=True)["tipo"] == (
        "barras"
    )
    assert edificio.fuente.vivo.modelo["unidades"] == {"fuerza": "kN", "longitud": "cm"}
    with pytest.raises(ErrorConsulta, match="Unidades no válidas"):
        edificio.nuevo_proyecto("edificio", longitud="pies")
    ruta = tmp_path / "portico.nrv"
    Proyecto(documento_ejemplo()).guardar(ruta)
    assert edificio.abrir_proyecto(str(ruta))["cantidades"]["barras"] == 3
    with pytest.raises(ErrorConsulta, match="se edita con editar_barras"):
        edificio.editar_edificio(LOTE, "x")


def test_estructura_de_barras_con_operaciones(trabajo):
    trabajo.nuevo_proyecto("barras")
    ejemplo = Proyecto(documento_ejemplo()).modelo
    viga = next(b for b in ejemplo["barras"] if b["id"] == 2)
    columna = next(b for b in ejemplo["barras"] if b["id"] == 1)
    props = {k: columna[k] for k in ("E", "A", "I")}
    lote = [
        {"operacion": "agregar_barra", "a": [0, 0], "b": [0, 3], **props},
        {"operacion": "agregar_barra", "a": [0, 3], "b": [6, 3], **{k: viga[k] for k in "EAI"}},
        {"operacion": "agregar_barra", "a": [6, 0], "b": [6, 3], **props},
        {"operacion": "poner_apoyo", "nudo": 1, "tipo": "empotrado"},
        {"operacion": "poner_apoyo", "nudo": 4, "tipo": "empotrado"},
        {
            "operacion": "agregar_carga_barra",
            "caso": "D",
            "barra": "$1[0]",
            "carga": {"tipo": "uniforme", "ejes": "global", "qy": -20.0},
        },
        {"operacion": "poner_combinacion", "nombre": "1.4D", "factores": {"D": 1.4}},
    ]
    r = trabajo.editar_barras(lote, "Pórtico de una crujía")
    assert r["resultados"][:3] == [[1], [2], [3]]
    assert trabajo.calcular()["combinaciones"] == ["1.4D"]
    a_mano = Proyecto(formato.Documento.nuevo("barras"))
    a_mano.doc.modelo = trabajo.fuente.vivo.copia_modelo()
    a_mano.calcular()
    assert trabajo.leer_nudo("N2", "D")["resultados"]["D"]["desplazamientos"]["ux"] == float(
        a_mano.resultados["D"].desplazamientos[a_mano.indices.nudos[2], 0]
    )
    with pytest.raises(ErrorConsulta, match="Se edita con editar_edificio"):
        Herramientas(FuenteTrabajo()).editar_barras(lote, "x")
    with pytest.raises(ErrorConsulta, match="tipo de apoyo 'pegado'"):
        trabajo.editar_barras([{"operacion": "poner_apoyo", "nudo": 2, "tipo": "pegado"}], "x")


def test_reemplazar_y_leer_datos(edificio):
    edif = edificio.leer_datos("edificio")
    assert edif["por_defecto"] is True
    datos = edif["datos"]
    datos["combinaciones"] = [{"nombre": "1.4D", "factores": {"D": 1.4}}]
    edificio.reemplazar_datos("edificio", datos, "Solo 1.4D")
    assert list(edificio.calcular()["combinaciones"]) == ["1.4D"]
    with pytest.raises(ErrorConsulta, match="no son válidos"):
        edificio.reemplazar_datos("diseno", {"acero": "mucho"}, "x")
    with pytest.raises(ErrorConsulta, match="La parte es una de"):
        edificio.reemplazar_datos("calco", {}, "x")
    with pytest.raises(ErrorConsulta, match="estructura de barras"):
        Herramientas(FuenteTrabajo(tipo="barras")).reemplazar_datos("fisico", {}, "x")


# --- Ventana abierta: propuestas --------------------------------------------------------


def test_con_la_ventana_los_cambios_son_propuestas():
    vivo = Proyecto(formato.Documento.nuevo("edificio"))
    h = Herramientas(FuenteProyecto(vivo))
    assert set(NOMBRES_EDICION) <= set(h.nombres) and not set(NOMBRES_TRABAJO) & set(h.nombres)
    antes = vivo.fisico
    r = h.editar_edificio(LOTE, "Edificio de prueba")
    assert r["estado"].startswith("pendiente") and r["resultados"][-1] == [1]
    assert vivo.fisico == antes and vivo.propuestas[0].parte == "fisico"
    assert "Agrega viga V1" in vivo.propuestas[0].resumen or vivo.propuestas[0].resumen
    vivo.aplicar(r["propuesta"])
    assert vivo.fisico == _a_mano().a_json()
    assert vivo.doc.historial["cambios"][-1]["parte"] == "fisico"
    # Una propuesta hecha sobre un edificio que después cambió no se aplica.
    otra = h.editar_edificio([{"operacion": "quitar", "lista": "losas", "id": 1}], "Sin losa")
    vivo.editar_fisico(_a_mano().a_json() | {"ejes": []})
    with pytest.raises(ValueError, match="cambió desde que se hizo"):
        vivo.aplicar(otra["propuesta"])
    # Las consultas calculan sobre una copia que sigue al edificio de la ventana.
    assert h.calcular()["elementos"]["losas"] == 1


def test_con_un_archivo_no_se_edita(tmp_path):
    ruta = tmp_path / "p.nrv"
    Proyecto(documento_ejemplo()).guardar(ruta)
    h = Herramientas(FuenteArchivo(ruta))
    assert not set(ESCRIBEN) & set(h.nombres)
    with pytest.raises(ErrorConsulta, match="solo para leer"):
        h.editar_barras([{"operacion": "agregar_nudo", "x": 1, "y": 1}], "x")


def test_a_json_estricto():
    assert ops.a_json({"a": (1, np.float64(np.inf)), "b": np.arange(2)}) == {
        "a": [1, "inf"],
        "b": [0, 1],
    }


# --- Servidor ---------------------------------------------------------------------------


def test_servidor_editar_publica_el_catalogo():
    pytest.importorskip("mcp")
    from nervi.ia.servidor import crear_servidor

    s = crear_servidor(FuenteTrabajo())

    async def probar():
        herramientas = {t.name: t for t in await s.list_tools()}
        assert list(herramientas) == [*NOMBRES, *NOMBRES_EDICION, *NOMBRES_TRABAJO]
        assert (
            "- agregar_columna(punto, desde, hasta" in herramientas["editar_edificio"].description
        )
        assert "- poner_combinacion(nombre, factores)" in herramientas["editar_barras"].description
        anotaciones = herramientas["guardar_proyecto"].annotations.model_dump(by_alias=True)
        assert anotaciones["destructiveHint"] is True

    asyncio.run(probar())


def test_stdio_editar_de_punta_a_punta(tmp_path):
    """Un cliente MCP lanza ``nervi-mcp --editar``, arma un edificio y lo guarda."""
    pytest.importorskip("mcp")
    from test_ia import _rpc

    proceso = subprocess.Popen(
        [sys.executable, "-m", "nervi.ia.servidor", "--editar"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
    )
    try:
        _rpc(
            proceso,
            1,
            "initialize",
            {
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": {"name": "prueba", "version": "0"},
            },
        )
        proceso.stdin.write(
            json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n"
        )
        proceso.stdin.flush()
        llamar = {"operaciones": LOTE, "descripcion": "Edificio"}
        r = _rpc(proceso, 2, "tools/call", {"name": "editar_edificio", "arguments": llamar})
        assert r["result"].get("isError") is not True, r
        ruta = tmp_path / "agente.nrv"
        r = _rpc(
            proceso, 3, "tools/call", {"name": "guardar_proyecto", "arguments": {"ruta": str(ruta)}}
        )
        assert json.loads(r["result"]["content"][0]["text"])["guardado"] == str(ruta)
    finally:
        proceso.stdin.close()
        proceso.wait(timeout=10)
        proceso.stdout.close()
        proceso.stderr.close()
    assert formato.abrir(ruta).fisico == _a_mano().a_json()
