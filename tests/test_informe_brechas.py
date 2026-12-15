# SPDX-License-Identifier: GPL-3.0-or-later
"""Catálogos de brechas de docs/casos/ y su estado.md (scripts/informe_brechas.py).

Si esta prueba falla porque un ``estado.md`` quedó viejo, casi siempre es porque Nervi
ganó una capacidad que un caso necesitaba: corré
``python scripts/informe_brechas.py --escribir``, mirá la sección *Para volver a
cargar* y actualizá el estado de esa brecha en ``brechas.json``.
"""

import importlib.util
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location(
    "informe_brechas", RAIZ / "scripts" / "informe_brechas.py"
)
assert _spec is not None and _spec.loader is not None
ib = importlib.util.module_from_spec(_spec)
sys.modules["informe_brechas"] = ib
_spec.loader.exec_module(ib)

CARPETAS = ib.carpetas([])


def test_hay_al_menos_un_caso():
    assert any(c.name == "hotel-aci-318" for c in CARPETAS)


@pytest.mark.parametrize("carpeta", CARPETAS, ids=lambda c: c.name)
def test_catalogo_valido(carpeta):
    datos = ib.cargar(carpeta)
    assert (carpeta / datos["informe"]).exists()
    assert datos["brechas"]


@pytest.mark.parametrize("carpeta", CARPETAS, ids=lambda c: c.name)
def test_estado_al_dia(carpeta):
    esperado = ib.generar(ib.cargar(carpeta))
    actual = (carpeta / ib.SALIDA).read_text("utf-8")
    assert actual == esperado, (
        f"{carpeta.name}/estado.md está desactualizado: corré "
        "`python scripts/informe_brechas.py --escribir` y revisá *Para volver a cargar*"
    )


def test_validar_catalogo_detecta_errores():
    datos = {
        "areas": {"a": "A"},
        "brechas": [
            {
                "id": "X1",
                "area": "b",
                "requisito": "",
                "como_se_cargo": "",
                "estado": "casi",
                "impacto": "alto",
                "que_falta": "",
                "issues": ["#1"],
                "sonda": {"tipo": "inexistente"},
            },
            {"id": "X1"},
        ],
    }
    errores = ib.validar_catalogo(datos)
    assert any("área desconocida" in e for e in errores)
    assert any("estado desconocido" in e for e in errores)
    assert any("issues" in e for e in errores)
    assert any("sonda desconocida" in e for e in errores)
    assert any("faltan" in e for e in errores)


def test_sondas_responden_lo_que_ya_existe():
    # Capacidades que Nervi ya tiene: la sonda tiene que decir que sí.
    assert ib.sonda_clave("losas", "tipo")
    assert ib.sonda_clave("columnas", "angulo")
    assert ib.sonda_tipo_losa(["maciza"])
    assert ib.sonda_caso_edificio("D")
    assert ib.sonda_norma("hormigon", "ACI 318-19")
    assert ib.sonda_criterio_diseno("diametros_columna")
    assert ib.sonda_diametro_estribo(10)
    assert ib.sonda_herramienta_mcp("disenar_edificio")
    assert ib.sonda_lista_fisico("losas")
    # Y que no, en algo que no existe.
    assert not ib.sonda_clave("losas", "clave_que_no_existe")
    assert not ib.sonda_criterio_diseno("clave_que_no_existe")


def test_verificar_sale_con_error_si_esta_viejo(tmp_path):
    carpeta = tmp_path / "caso"
    carpeta.mkdir()
    origen = RAIZ / "docs" / "casos" / "hotel-aci-318"
    (carpeta / ib.CATALOGO).write_text((origen / ib.CATALOGO).read_text("utf-8"), "utf-8")
    (carpeta / "informe.md").write_text("informe", "utf-8")
    assert ib.main(["--verificar", str(carpeta)]) == 1
    assert ib.main(["--escribir", str(carpeta)]) == 0
    assert ib.main(["--verificar", str(carpeta)]) == 0
