# 2026-11-28-12 · Nervi se cerraba al abrir en Windows

- **Agente:** Claude (Claude Code)
- **Pedido por:** Jerónimo Bareiro
- **Rama / PR / commit:** `claude/project-thread-isqnl8`
- **Fase de la hoja de ruta:** vía paralela de interfaz (instaladores)

## Qué se pidió

Un instalador de Windows nuevo desde `main`, con el dibujo con mouse, los paneles, el visor único, la barra de título propia y el modelo único ya integrados.

## Qué se hizo

- `python/nervi/gui/marco.py`: la barra de título propia de Windows toma el HWND del mensaje (`msg.hWnd`) en lugar de pedir `winId()`. Windows manda `WM_NCCALCSIZE` mientras crea la ventana; pedir `winId()` ahí la volvía a crear, eso mandaba otro `WM_NCCALCSIZE`, y así hasta agotar la pila: Nervi se cerraba sin mensaje al abrir.
- `packaging/pyinstaller/nervi_gui.py`: el ejecutable guarda los errores de arranque y los cierres abruptos (`faulthandler`) en `%LOCALAPPDATA%\Nervi\nervi-error.log`. Sin consola no quedaba ningún rastro.
- `.github/workflows/publicacion.yml`: si la prueba de arranque falla, muestra el código de salida y ese registro.
- `tests/test_gui_marco.py`: prueba que atender `WM_NCCALCSIZE` no pide `winId()` y que la ventana se prepara una sola vez.

## Cómo se verificó

- Corrida 46195773958 sobre `main`: Windows falló en la prueba de arranque sin ningún mensaje. Con el registro (corrida 46197899784), el volcado de `faulthandler` mostró la recursión `nativeEvent → evento → _preparar → winId → nativeEvent…`.
- `pytest tests/test_gui_marco.py` en verde, con la prueba nueva.
- El workflow de Publicación se volvió a correr sobre esta rama.

## Decisiones tomadas

- El registro de errores queda en el ejecutable para siempre: si a una persona Nervi no le abre, ese archivo dice por qué.

## Documentación actualizada

- `docs/ESTADO.md`. README y manuales no cambian: no hay funciones nuevas para quien usa Nervi.

## Pendiente y problemas conocidos

- La prueba de arranque de Linux corre sin pantalla (`offscreen`) y no ejercita la barra de título de Windows; solo el job de Windows la cubre.

## Para quien siga

- En `nativeEvent` no hay que pedir `winId()` ni crear ventanas: el mensaje ya trae el HWND.
