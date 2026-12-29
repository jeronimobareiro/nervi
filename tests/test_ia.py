# SPDX-License-Identifier: GPL-3.0-or-later
"""Consultas para agentes de IA (``nervi.ia``) y servidor MCP ``nervi-mcp``.

Las herramientas tienen que devolver exactamente los números del motor, no cambiar
nunca el archivo y explicar por qué no pueden responder cuando no pueden."""

import asyncio
import json
import os
import subprocess
import sys
import warnings

import numpy as np
import pytest

from nervi import resultados
from nervi.design import proyecto as diseno_proyecto
from nervi.ia.herramientas import (
    ESCRIBEN,
    NOMBRES,
    NOMBRES_EDICION,
    NOMBRES_VENTANA,
    ErrorConsulta,
    FuenteArchivo,
    FuenteProyecto,
    Herramientas,
)
from nervi.proyecto import Proyecto, documento_ejemplo


@pytest.fixture
def proyecto():
    return Proyecto(documento_ejemplo())


@pytest.fixture
def h(proyecto):
    return Herramientas(FuenteProyecto(proyecto))


@pytest.fixture
def archivo(tmp_path):
    p = Proyecto(documento_ejemplo())
    ruta = tmp_path / "portico.nrv"
    p.guardar(ruta)
    return ruta


def test_publica_todas_las_herramientas(h):
    for nombre in NOMBRES:
        funcion = getattr(h, nombre)
        assert callable(funcion) and funcion.__doc__.strip()


def test_resumen(h, proyecto):
    r = h.resumen_proyecto()
    assert r["unidades"] == proyecto.modelo["unidades"]
    assert r["casos"] == ["D", "L", "W"]
    assert r["apoyos"][0]["nudo"] == "N1"
    assert r["tiene_datos_de_diseno"] is False
    assert r["huella_modelo"].startswith("sha256:")
    json.dumps(r)


def test_leer_nudo_da_los_numeros_del_motor(h, proyecto):
    _m, res, indices = proyecto._resolver_con_combinaciones()
    k = indices.nudos[2]
    for forma in (2, "2", "N2", " n2 "):
        r = h.leer_nudo(forma, "1.4D")
        d = r["resultados"]["1.4D"]["desplazamientos"]
        assert [d["ux"], d["uy"], d["rz"]] == res["1.4D"].desplazamientos[k].tolist()
        assert "reacciones" not in r["resultados"]["1.4D"]  # N2 no tiene apoyo
    todos = h.leer_nudo("N1")
    assert set(todos["resultados"]) == {*res.casos, *res.combinaciones}
    rx = todos["resultados"]["D"]["reacciones"]["Rx"]
    assert rx == float(res["D"].reacciones[indices.nudos[1], 0])


def test_leer_barra_extremos_y_diagrama(h, proyecto):
    _m, res, indices = proyecto._resolver_con_combinaciones()
    k = indices.barras[2]
    r = h.leer_barra("B2", "1.2D+1.6L")
    diagrama = res["1.2D+1.6L"].diagrama(k)
    for c, v in diagrama.items():
        assert np.array_equal(r["diagrama"][c], v)
    assert r["extremos"]["M"]["max"] == float(diagrama["M"].max())
    assert r["extremos"]["M"]["x_max"] == float(diagrama["x"][diagrama["M"].argmax()])
    assert list(r["fuerzas_extremo"].values()) == res["1.2D+1.6L"].fuerzas_extremo[k].tolist()


def test_envolvente_y_reacciones(h, proyecto):
    _m, res, indices = proyecto._resolver_con_combinaciones()
    env = h.envolvente_barra(2)["envolvente"]
    maximos = [res[c].diagrama(indices.barras[2])["M"].max() for c in res.combinaciones]
    assert env["M"]["max"] == float(max(maximos))
    assert env["M"]["combinacion_max"] in res.combinaciones
    reac = h.leer_reacciones()["apoyos"]["N1"]["Ry"]
    ry = [res[c].reacciones[indices.nudos[1], 1] for c in res.combinaciones]
    assert (reac["max"], reac["min"]) == (float(max(ry)), float(min(ry)))
    una = h.leer_reacciones("W")["apoyos"]["N4"]
    assert una["Mz"] == float(res["W"].reacciones[indices.nudos[4], 2])


@pytest.mark.parametrize(
    "llamada, texto",
    [
        (lambda h: h.leer_nudo("N99"), "No existe el nudo N99"),
        (lambda h: h.leer_nudo("B2"), "no es un id de nudo"),
        (lambda h: h.leer_nudo(True), "no es un id de nudo"),
        (lambda h: h.leer_barra(1, "2D"), "No hay un caso ni una combinación '2D'"),
        (lambda h: h.leer_verificaciones(), "no tiene datos de diseño"),
        (lambda h: h.leer_modos(), "no tiene datos de dinámica"),
    ],
)
def test_errores_que_entiende_el_agente(h, llamada, texto):
    with pytest.raises(ErrorConsulta, match=texto):
        llamada(h)


def test_mecanismo_se_explica(proyecto):
    m = proyecto.copia_modelo()
    m["apoyos"] = [{"nudo": 1, "ux": True, "uy": True, "rz": False}]
    proyecto.editar(m)
    with pytest.raises(ErrorConsulta, match="no se puede calcular"):
        Herramientas(FuenteProyecto(proyecto)).listar_resultados()


def test_verificaciones_y_modos_iguales_al_proyecto(proyecto):
    proyecto.editar_diseno(proyecto.diseno)
    din = proyecto.dinamica
    din["masas"]["casos"] = {"D": 1.0}
    proyecto.editar_dinamica(din)
    h = Herramientas(FuenteProyecto(proyecto))
    r = h.leer_verificaciones("B2")
    assert r["aviso"] == diseno_proyecto.AVISO_EXPERIMENTAL
    assert [e["barra"] for e in r["elementos"]] == ["B2"]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        directo = proyecto.disenar()
    b2 = next(x for x in directo if x.elemento.barra == 2)
    assert r["elementos"][0]["relacion"] == b2.relacion
    modos = h.leer_modos()["modos"]
    analisis = proyecto.analizar_dinamica()
    assert [m["periodo_s"] for m in modos] == analisis.modal.periodos.tolist()


def test_archivo_no_cambia_y_se_relee(archivo):
    antes = archivo.read_bytes()
    h = Herramientas(FuenteArchivo(archivo))
    for nombre in ("resumen_proyecto", "leer_modelo", "revisar_modelo", "listar_resultados"):
        json.dumps(getattr(h, nombre)())
    h.leer_barra("B1", "D")
    huella = h.resumen_proyecto()["huella_modelo"]
    h.leer_reacciones()
    assert archivo.read_bytes() == antes
    # La persona cambia el proyecto y lo guarda: la siguiente consulta ve lo nuevo.
    p = Proyecto()
    p.abrir(archivo)
    m = p.copia_modelo()
    m["nudos"][1]["y"] += 0.5
    p.editar(m)
    p.guardar()
    os.utime(archivo, ns=(1, 1))  # por si el sistema de archivos tiene poca resolución
    assert h.leer_modelo()["nudos"][1]["y"] == m["nudos"][1]["y"]
    assert h.resumen_proyecto()["huella_modelo"] == resultados.huella(m) != huella


def test_archivo_que_no_existe(tmp_path):
    with pytest.raises(ErrorConsulta, match="No se puede leer"):
        Herramientas(FuenteArchivo(tmp_path / "no.nrv")).resumen_proyecto()


# --- Servidor MCP ------------------------------------------------------------------------


def test_servidor_lista_y_llama(proyecto):
    pytest.importorskip("mcp")
    from nervi.ia.servidor import crear_servidor

    s = crear_servidor(FuenteProyecto(proyecto))

    async def probar():
        herramientas = await s.list_tools()
        assert [t.name for t in herramientas] == [*NOMBRES, *NOMBRES_VENTANA, *NOMBRES_EDICION]
        for t in herramientas:
            solo_lectura = t.annotations.model_dump(by_alias=True)["readOnlyHint"]
            assert solo_lectura is (t.name not in ESCRIBEN)
        salida = await s.call_tool("leer_nudo", {"nudo": "N2", "resultado": "D"})
        contenido = salida if isinstance(salida, list | tuple) else salida.content
        if isinstance(contenido, tuple):  # SDK 1.x: (contenido, estructurado)
            contenido = contenido[0]
        datos = json.loads(contenido[0].text)
        assert datos == Herramientas(FuenteProyecto(proyecto)).leer_nudo("N2", "D")
        with pytest.raises(Exception, match="No existe el nudo N9"):
            await s.call_tool("leer_nudo", {"nudo": "N9"})

    asyncio.run(probar())


def _rpc(proceso, id_, metodo, params=None):
    mensaje = {"jsonrpc": "2.0", "id": id_, "method": metodo, "params": params or {}}
    proceso.stdin.write(json.dumps(mensaje) + "\n")
    proceso.stdin.flush()
    while True:
        linea = proceso.stdout.readline()
        assert linea, proceso.stderr.read()
        respuesta = json.loads(linea)
        if respuesta.get("id") == id_:
            return respuesta


def test_sesion_stdio_de_punta_a_punta(archivo):
    """Lo que hace un cliente MCP real: lanzar ``nervi-mcp`` y hablarle por stdio."""
    pytest.importorskip("mcp")
    antes = archivo.read_bytes()
    proceso = subprocess.Popen(
        [sys.executable, "-m", "nervi.ia.servidor", str(archivo)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
    )
    try:
        inicio = _rpc(
            proceso,
            1,
            "initialize",
            {
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": {"name": "prueba", "version": "0"},
            },
        )
        assert inicio["result"]["serverInfo"]["name"] == "nervi"
        assert "Nunca inventes" in inicio["result"]["instructions"]
        proceso.stdin.write(
            json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n"
        )
        proceso.stdin.flush()
        lista = _rpc(proceso, 2, "tools/list")["result"]["tools"]
        assert [t["name"] for t in lista] == list(NOMBRES)
        r = _rpc(proceso, 3, "tools/call", {"name": "leer_reacciones", "arguments": {}})
        datos = json.loads(r["result"]["content"][0]["text"])
        assert datos == Herramientas(FuenteArchivo(archivo)).leer_reacciones()
        error = _rpc(
            proceso,
            4,
            "tools/call",
            {"name": "leer_barra", "arguments": {"barra": 7, "resultado": "D"}},
        )
        assert error["result"]["isError"] is True
        assert "No existe la barra B7" in error["result"]["content"][0]["text"]
        recurso = _rpc(proceso, 5, "resources/read", {"uri": "nervi://modelo"})
        assert json.loads(recurso["result"]["contents"][0]["text"])["barras"]
    finally:
        proceso.stdin.close()
        proceso.wait(timeout=10)
        proceso.stdout.close()
        proceso.stderr.close()
    assert archivo.read_bytes() == antes


def test_main_con_archivo_que_no_existe(tmp_path, capsys):
    pytest.importorskip("mcp")
    from nervi.ia.servidor import main

    assert main([str(tmp_path / "no.nrv")]) == 2
    assert "No se puede leer" in capsys.readouterr().err


# --- Ventana abierta: selección, propuestas y canal local ------------------------------


def test_herramientas_de_la_ventana(proyecto):
    from nervi.proyecto import Seleccion

    h = Herramientas(FuenteProyecto(proyecto))
    assert h.leer_seleccion() == {"seleccion": None, "combinacion": None}
    proyecto.seleccionar(Seleccion("barra", 2))
    assert h.leer_seleccion()["seleccion"] == {"tipo": "barra", "id": "B2"}
    modelo = h.leer_modelo()
    antes = proyecto.copia_modelo()
    modelo["nudos"][1]["y"] += 0.5
    r = h.proponer_modelo(modelo, "Sube N2 medio metro")
    assert r["resumen"] == ["Cambia N2 (y)"]
    assert proyecto.modelo == antes  # nada cambia hasta que la persona aplica
    pendientes = h.listar_propuestas()
    assert pendientes[0]["origen"] == "ia: agente MCP"
    proyecto.aplicar(r["propuesta"])
    assert h.listar_propuestas() == []
    assert h.leer_modelo()["nudos"][1]["y"] == modelo["nudos"][1]["y"]
    with pytest.raises(ErrorConsulta, match="no es válido"):
        h.proponer_modelo({"nudos": "no"}, "Rompe todo")
    with pytest.raises(ErrorConsulta, match="Falta la descripción"):
        h.proponer_modelo(modelo, " ")


def test_proponer_un_dxf(proyecto, tmp_path):
    from nervi.importar import dxf

    ruta = tmp_path / "portico.dxf"
    ruta.write_text(dxf._EJEMPLO, encoding="utf-8")
    h = Herramientas(FuenteProyecto(proyecto))
    antes = proyecto.copia_modelo()
    with pytest.raises(ErrorConsulta, match="no agrega ninguna barra"):
        h.proponer_dxf(str(ruta))  # el ejemplo ya tiene ese pórtico
    r = h.ejecutar("proponer_dxf", {"ruta": str(ruta), "capas": ["VIGAS"], "unidad": "cm"})
    assert r["capas"] == {"COLUMNAS": 2, "VIGAS": 1} and r["unidad"] == "cm"
    assert r["barras_nuevas"] == 1 and r["estado"].startswith("pendiente")
    assert proyecto.modelo == antes  # solo queda la propuesta
    assert proyecto.propuestas[0].origen == "ia: agente MCP"
    with pytest.raises(ErrorConsulta, match="No se pudo abrir"):
        h.proponer_dxf(str(tmp_path / "no-esta.dxf"))
    with pytest.raises(ErrorConsulta, match="no tienen líneas"):
        h.proponer_dxf(str(ruta), capas=["COTAS"])


def test_con_un_archivo_no_se_propone(archivo):
    h = Herramientas(FuenteArchivo(archivo))
    assert "proponer_modelo" not in h.nombres
    with pytest.raises(ErrorConsulta, match="No hay una herramienta"):
        h.ejecutar("proponer_modelo", {"modelo": {}, "descripcion": "x"})
    with pytest.raises(ErrorConsulta, match="ventana de Nervi abierta"):
        h.proponer_modelo({}, "x")


def test_consultar_no_cambia_el_proyecto_abierto(proyecto):
    """Calcular, diseñar o analizar para responder se hace sobre una copia."""
    proyecto.editar_diseno(proyecto.diseno)
    din = proyecto.dinamica
    din["masas"]["casos"] = {"D": 1.0}
    proyecto.editar_dinamica(din)
    eventos = []
    proyecto.suscribir(eventos.append)
    h = Herramientas(FuenteProyecto(proyecto))
    h.leer_verificaciones()
    h.leer_modos()
    h.leer_barra("B1", "D")
    assert eventos == []
    assert not proyecto.al_dia and not proyecto.diseno_al_dia and not proyecto.dinamica_al_dia
    # Lo que cambia la persona se ve en la consulta siguiente.
    m = proyecto.copia_modelo()
    m["nudos"][1]["y"] += 1.0
    proyecto.editar(m)
    assert h.leer_modelo()["nudos"][1]["y"] == m["nudos"][1]["y"]


def test_ejecutar_valida_nombre_y_argumentos(h):
    assert h.ejecutar("listar_resultados") == h.listar_resultados()
    with pytest.raises(ErrorConsulta, match="No hay una herramienta '__init__'"):
        h.ejecutar("__init__", {})
    with pytest.raises(ErrorConsulta, match="Argumentos que no corresponden"):
        h.ejecutar("leer_nudo", {"nodo": 1})
    with pytest.raises(ErrorConsulta, match="tienen que ser un objeto"):
        h.ejecutar("leer_nudo", [1])


def test_atender_pedidos_del_canal(h):
    from nervi.ia import canal

    def pedido(**cambios):
        datos = {"version": 1, "secreto": "s", "herramienta": "leer_nudo"}
        datos["argumentos"] = {"nudo": "N2", "resultado": "D"}
        datos.update(cambios)
        return json.dumps(datos).encode()

    respuesta, nombre, ok = canal.atender(h, "s", pedido())
    assert (nombre, ok) == ("leer_nudo", True)
    assert json.loads(respuesta)["resultado"] == h.leer_nudo("N2", "D")
    respuesta, nombre, ok = canal.atender(h, "s", pedido(secreto="otro"))
    assert (nombre, ok) == (None, False) and b"secreto incorrecto" in respuesta
    assert b"no soportada" in canal.atender(h, "s", pedido(version=2))[0]
    assert b"No existe el nudo N9" in canal.atender(h, "s", pedido(argumentos={"nudo": 9}))[0]
    assert b"no es JSON" in canal.atender(h, "s", b"{roto")[0]


def test_sin_ventana_se_explica(tmp_path, monkeypatch):
    from nervi.ia import canal

    monkeypatch.setenv("NERVI_CANAL", str(tmp_path / "canal.json"))
    with pytest.raises(canal.SinVentana, match="Conectar con mi IA"):
        canal.consultar("resumen_proyecto")
    canal.publicar(1, "s")  # puerto cerrado: la ventana se cerró sin borrar el archivo
    with pytest.raises(canal.SinVentana):
        canal.consultar("resumen_proyecto")
    if os.name == "posix":
        assert (tmp_path / "canal.json").stat().st_mode & 0o077 == 0
    canal.retirar("otro")
    assert (tmp_path / "canal.json").exists()  # no es el de este canal
    canal.retirar("s")
    assert not (tmp_path / "canal.json").exists()


def test_servidor_publica_las_recetas(proyecto):
    """Las recetas (prompts de MCP) salen tal cual de ``nervi.ia.recetas``, con sus
    argumentos, y nombran solo herramientas que existen."""
    pytest.importorskip("mcp")
    from nervi.ia.recetas import RECETAS
    from nervi.ia.servidor import crear_servidor

    s = crear_servidor(FuenteProyecto(proyecto))

    async def probar():
        recetas = await s.list_prompts()
        assert [r.name for r in recetas] == list(RECETAS)
        args = {r.name: [(a.name, a.required) for a in r.arguments or []] for r in recetas}
        assert args["explicar_elemento"] == [("elemento", True), ("resultado", False)]
        salida = await s.get_prompt("explicar_elemento", {"elemento": "V2"})
        assert salida.messages[0].content.text == RECETAS["explicar_elemento"]("V2")

    asyncio.run(probar())
    todas = set(NOMBRES) | set(NOMBRES_VENTANA) | set(NOMBRES_EDICION)
    import re

    for receta in RECETAS.values():
        texto = receta(*["x"] * receta.__code__.co_argcount)
        citadas = set(re.findall(r"\b[a-z]+_[a-z_]+\b", texto))
        assert citadas <= todas | {"vigas_automaticas", "losas_automaticas"}, citadas
