# 2026-12-15-01 · El visor 3D del instalador no arrancaba: faltaban las normas de cargas

- **Agente:** Claude (Opus 5.5)
- **Pedido por:** Jerónimo Bareiro
- **Rama / PR / commit:** `claude/project-thread-42tpl5`
- **Fase de la hoja de ruta:** instaladores y visor 3D (#30)

## Qué se pidió

En el instalador armado desde `main`, el visor 3D mostraba "No se pudo iniciar el visor 3D: No module named 'nervi.design.normas'". Encontrar la causa, corregirla y cubrirla con una prueba.

## Qué se hizo

- Causa: las normas de cargas se cargan por nombre con `importlib.import_module` (`Norma.cargar()` en `nervi/normas.py` y el nombre de siempre `"aci318-19"` en `nervi/design/combinaciones.py`). PyInstaller sigue solo las sentencias `import`, así que dejaba afuera el paquete `nervi.design.normas` entero. Desde el código fuente andaba bien; solo fallaba el ejecutable. El visor lo muestra porque, al crearse con un edificio abierto, termina pidiendo las combinaciones de la norma de cargas del proyecto (`Proyecto.combinaciones_edificio`) y atrapa el error para mostrarlo en su lugar.
- `packaging/pyinstaller/nervi.spec`: nueva lista `PAQUETES_POR_NOMBRE = ["nervi.design.normas"]`, que se suma entera con `collect_submodules` a los dos ejecutables (Nervi y `nervi-mcp`, que también calcula y dimensiona). Una norma nueva en ese paquete entra sola.
- `tests/test_empaquetado.py` (nuevo, 3 pruebas): cada módulo que Nervi importa por nombre (registro de normas y nombres de siempre de `combinaciones`) tiene que estar en un paquete de `PAQUETES_POR_NOMBRE`, nombrado en la receta o importado con `import` en algún archivo; los dos ejecutables llevan esos paquetes; y un `import_module` en un archivo nuevo obliga a revisar la receta.

## Cómo se verificó

- `tests/test_empaquetado.py`: con la receta vieja fallan 2 de 3 (señala `nervi.design.normas.asce7_16`); con la nueva pasan las 3.
- Armado real con PyInstaller en Linux: con la receta vieja el archivo de módulos (`PYZ`) no tiene ningún `nervi.design.normas*`; con la nueva tiene `nervi.design.normas`, `aci318_19` y `asce7_16` en los dos ejecutables. `packaging/probar_nervi_mcp.py` contra el `nervi-mcp` armado: responde con 23 herramientas.
- No se probó el visor 3D dentro del ejecutable en una pantalla real (el entorno no tiene pantalla ni PyVista); queda para el instalador nuevo.

## Decisiones tomadas

- Incluir el paquete entero en vez de nombrar cada módulo: una norma nueva en `nervi/design/normas/` no puede volver a quedar afuera.
- La prueba lee la receta como texto (con `ast`) en vez de correr PyInstaller, que tarda minutos y no está en el CI de pruebas.

## Documentación actualizada

- `docs/ESTADO.md` (instaladores) y `docs/normas.md` (cómo sumar una norma de cargas: la receta y la prueba). README, sitio y hoja de ruta no cambian: Nervi hace lo mismo, solo se corrige el instalador.

## Firma (DCO)

- Jerónimo Bareiro autorizó por escrito, en el hilo del proyecto, el 15/12/2026 a las 01:01 UTC ("firmalo por mi"), que se agregue su firma a este trabajo. Se usó `bareirojero <345933350+bareirojero@users.noreply.github.com>`, el mismo de sus commits anteriores.

## Pendiente y problemas conocidos

- Rearmar los instaladores (Windows, AppImage y `.rpm`) desde `main` con este arreglo y abrir el visor 3D con un edificio para confirmarlo en un equipo real.

## Para quien siga

- Si agregás otro `importlib.import_module` en `python/nervi`, sumá su paquete a `PAQUETES_POR_NOMBRE` de la receta y el archivo a `conocidos` de `tests/test_empaquetado.py`.
