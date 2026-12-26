# 2026-12-26-01 · El 3D perdía la cámara al guardar, dimensionar o editar

- **Agente:** Claude (Opus 5.6)
- **Pedido por:** Jerónimo Bareiro
- **Rama / PR / commit:** `claude/project-thread-42tpl5`
- **Fase de la hoja de ruta:** visor 3D (#30)

## Qué se pidió

En el instalador de Windows armado el 26/12, desplazar la vista 3D de un edificio con el botón del medio mostraba "Error inesperado · AttributeError: 'NoneType' object has no attribute 'desplazar'".

## Qué se hizo

- Causa: `Vista3D` olvidaba la cámara con cada `archivo_cambiado`, como si fuera un proyecto nuevo. Ese aviso también sale al guardar, al dimensionar por primera vez, al cambiar la carátula, los datos de diseño, el calco o los armados. En esos casos nada volvía a dibujar la escena, así que el edificio seguía a la vista sin cámara: el botón del medio fallaba y la rueda, el giro y el cubo no respondían.
- Por la misma causa, cada edición hecha mirando el 3D devolvía la vista a la isométrica.
- `python/nervi/gui/vista3d.py`: la cámara se olvida solo si se abrió otro documento. Si la geometría cambia con el 3D tapado (dibujando en la planta), al volver se encuadra todo, como antes; si se lo está mirando, la vista queda donde está. Además, desplazar sin nada dibujado no hace nada en vez de fallar.

## Cómo se verificó

- `tests/test_vista3d.py`: 3 pruebas nuevas (guardar, dimensionar y cambiar la carátula conservan la cámara y el botón del medio desplaza; editar mirando el 3D no mueve la vista; los botones sin nada dibujado no fallan). Con el código anterior fallan las 3, una con el mismo `AttributeError` del aviso.
- Pasan las 1195 pruebas de Python, `ruff` y `mypy`.
- Los fixtures de la ventana ya no preguntan por los cambios sin guardar al cerrar: una prueba que fallaba a mitad de camino quedaba colgada en ese diálogo.
- Falta confirmarlo a mano en el instalador de Windows.

## Decisiones tomadas

- Comparar el documento abierto en vez de sumar un evento nuevo a `Proyecto`: `nuevo` y `abrir` son los únicos que lo reemplazan.

## Documentación actualizada

- `docs/ESTADO.md` (visor 3D y cantidad de pruebas). La guía de interfaz, el README y el sitio no cambian: los controles son los mismos.

## Firma (DCO)

- Jerónimo Bareiro autorizó por escrito, en el hilo del proyecto, el 26/12/2026 a las 18:36 UTC ("firmalo"), que se agregue su firma a este trabajo. Se usó `bareirojero <345933350+bareirojero@users.noreply.github.com>`.

## Pendiente y problemas conocidos

- Rearmar el `.exe` y el AppImage con este arreglo.

## Para quien siga

- `archivo_cambiado` avisa cualquier cambio que afecta al archivo, no solo abrir otro proyecto: no lo uses para reiniciar el estado de una vista.
