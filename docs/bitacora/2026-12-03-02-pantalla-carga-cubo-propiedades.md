# 2026-12-03-02 · Pantalla de carga, cubo de vistas, Propiedades debajo del árbol y Ctrl+P

- **Agente:** Claude (Claude Code, Opus 5.5)
- **Pedido por:** Jerónimo Bareiro
- **Rama / PR / commit:** `claude/project-thread-1boy97`
- **Fase de la hoja de ruta:** línea Interfaz (U), ideas de la bitácora 4, 8 y 11 y error E2; toca el visor 3D (#30)

## Qué se pidió

Hacer juntas, en un solo PR, las ideas fáciles de la bitácora de ideas: la pantalla de carga al iniciar (Idea 4, diseño aprobado el 03/12/2026), la brújula de vistas cuadrada y minimalista (Idea 8, cubo de vistas aprobado el 01/12/2026), Propiedades debajo del árbol por defecto (Idea 11) y el error E2 (Ctrl+P no exporta la memoria).

## Qué se hizo

- **Error E2** (`gui/ventana.py`, `gui/app.py`): la causa era que `QAction.triggered(bool)` le pasa el estado de la casilla a la función conectada si esta acepta un argumento. `exportar_memoria(ruta=None)` recibía `ruta=False`, salteaba el diálogo y fallaba en `Path(False)` con un `TypeError` que Qt tragaba sin mostrar nada. El mismo error hacía que *Nuevo edificio* (Ctrl+N) llamara a `nuevo(edificio=False)` y armara un pórtico plano, y le pasaba `False` a `exportar_resultados`. `Ventana._accion` ahora llama a cada función sin argumentos. Además, `app.avisar_errores` instala un `sys.excepthook` que muestra toda excepción no atrapada en un aviso con el detalle técnico desplegable, para que ningún fallo vuelva a ser silencioso.
- **Idea 8, cubo de vistas** (`gui/brujula.py`, reescrito): cubo proyectado con la cámara del visor, con rótulos rectos en cada cara proyectados con ella; 9 zonas por cara (26 vistas) con resaltado de la zona bajo el mouse en todas las caras que la comparten y de la vista actual en acento; clic va a esa vista con la transición del visor; arrastrar el cubo orbita tipo plato sin cambiar el zoom (umbral de 3 px entre clic y órbita); anillo con N, E, S y O que gira con el acimut, se arrastra para girar en planta y lleva un punto cardinal arriba con un clic; botones de vista inicial, giro de 90° y menú ⋯ (paralela o perspectiva, fijar y volver a la vista inicial, tamaño del cubo, mostrar anillo y flechas); flechas a la cara vecina en una vista de cara; nombre de la vista y ángulos debajo y triedro que sigue la cámara. `camara3d.orientacion_de` y `VISTA_INICIAL` (esquina Arriba · Frente · Derecha, 45° y 35,26°), `Vista3D.orientar` (giro sin cambiar el zoom) y `Ventana._conectar_brujula` para las dos vistas. Cuatro íconos nuevos en el catálogo: `vista_inicial`, `girar_antihorario`, `girar_horario` y `mas_opciones`.
- **Idea 11** (`gui/ventana.py`, `gui/paneles.py`): la distribución de fábrica pone Propiedades a la izquierda, debajo del árbol, apilados con su barra de título, con algo más de la mitad del alto (unos 340 y 430 px en la ventana de 1440 × 900). `paneles.VERSION` pasa de 1 a 2, así quien tenía guardada la distribución de antes abre con la nueva.
- **Idea 4, pantalla de carga** (`gui/pantalla_carga.py`, nuevo; `gui/app.py`): según la especificación del LEEME de la maqueta: ventana sin marco y translúcida, tarjeta de 640 × 380 px, rótulo de 190 px con sobretítulo espaciado con `QFontMetricsF`, logotipo con la geometría de `nervi.memoria.marca` (cian en el tema oscuro), pie con paso, contador y barra de 3 px, y el triángulo de 21 isotipos que se trazan en azul y se rellenan por diagonales con la carga. Los pasos son reales (`app.PASOS_CARGA`): interfaz, `nervi._core`, normas, PyVista y VTK, y el proyecto. Al terminar completa los isotipos que faltan cada 30 ms, se funde en 0,2 s y deja al frente la ventana. `--sin-pantalla-carga` o `NERVI_SIN_PANTALLA_CARGA=1` arrancan sin ella. La aplicación toma el tema guardado antes de mostrarla.
- Capturas para la documentación: `docs/img/brujula-cubo-claro.png` y `-oscuro.png`, `docs/img/pantalla-carga-claro.png` y `-oscuro.png`; lámina de íconos regenerada.

## Cómo se verificó

- `tests/test_gui.py`: Ctrl+P con el teclado abre el diálogo y escribe el PDF, también desde el menú, y *Nuevo edificio* crea un edificio; la prueba de Ctrl+P falla sin el arreglo con el mismo `TypeError` de `Path(False)`. El aviso de errores muestra la excepción.
- `tests/test_vista3d.py`: la prueba de la brújula vieja se reemplazó por dos del cubo (zonas, flecha a la cara vecina, vuelta a la vista de frente, vista inicial, órbita sin cambiar el zoom, giro de 90° y punto cardinal arriba).
- `tests/test_gui_paneles.py`: Propiedades debajo del árbol en la misma columna, sin pestañas y con 50 a 65 % del alto; restablecer vuelve a esa distribución y una distribución guardada con la versión 1 no se usa.
- `tests/test_gui_pantalla_carga.py` (nuevo): 21 isotipos por diagonales, ventana sin marco y translúcida en los dos temas, avance por pasos, cierre al terminar y los pasos del arranque.
- `pytest` completo, `ruff check` y `ruff format --check` en verde. Arranque real con `python -m nervi.gui` (sin pantalla) sin errores.
- No toca cálculo: no corresponde el banco de tiempos.

## Decisiones tomadas

- Interfaz: la brújula, la pantalla y la distribución siguen los diseños aprobados en las maquetas (01/12 y 03/12/2026), así que no se pidió otra muestra. Lo que difiere de la maqueta: el triedro va dentro de la tarjeta de la brújula, abajo a la izquierda, y no en la esquina del lienzo, porque esa esquina es de la etiqueta del piso (zona 6 de `docs/interfaz.md`); la tarjeta tiene fondo porque el visor de VTK no deja transparentar un widget encima.
- El clic en el cubo encuadra el modelo desde la vista elegida, como hacía la brújula anterior; la órbita no encuadra.
- En la planta o desde abajo el acimut no queda definido: se conserva el actual redondeado al cuarto de vuelta, para que la planta no gire sola.
- La pantalla de carga no espera la animación completa: la ventana ya está abierta detrás y lo que falta entra rápido (menos de un segundo).
- La fecha del rótulo de la pantalla de carga es el mes y año del día, como la fecha de la memoria.
- `paneles.VERSION` sube a 2 a propósito: así la Idea 11 llega también a quien ya tenía una distribución guardada. Las distribuciones con nombre guardadas con la versión 1 dejan de aplicarse (dan el aviso de siempre).
- Ninguno de los cambios es de cálculo, así que no sale de Python (regla de rendimiento): el cubo proyecta 8 vértices y 54 zonas por cuadro.

## Documentación actualizada

- `docs/diseno-interfaz.md`: cubo de vistas en §Visor (reemplaza a la brújula circular), distribución de fábrica en §Paneles acoplables y nueva sección §Pantalla de carga.
- `AGENTS.md` y `.github/pull_request_template.md`: regla de avisos al usuario (P9).
- `docs/diseno-interfaz.md` §Ventanas de aviso; `docs/iconos.md`: `aviso` e `info` pasan a en uso.
- `docs/interfaz.md`: patrón P9 y tabla §3.1 de avisos al usuario; registro de la brújula, de la pantalla de carga, del aviso de errores y de Exportar memoria (E2 corregido); la Idea 11 pasa a hecha.
- `docs/iconos.md` y la lámina `docs/img/iconos-*.png`: los cuatro íconos nuevos.
- `docs/hoja-de-ruta.md`: tabla de la bitácora de ideas (4, 8, 11 y E2) y #30.
- `docs/glosario.md`: cubo de vistas, vista inicial, pantalla de carga y distribución de fábrica.
- `docs/ESTADO.md`: visor, paneles, íconos, pantalla de carga y E2.
- README, CONTRIBUTING, AGENTS y el sitio no cambian: no cambia lo que Nervi calcula ni cómo se instala o se trabaja, y el sitio ya describe Ctrl+P como tiene que andar.
- Bitácora de ideas del proyecto (fuera del repo): estado de las ideas 4, 8 y 11 y del error E2.

- **Avisos al usuario (regla pedida por Jerónimo el 03/12/2026):** todo mecanismo para avisarle algo a la persona se propone primero, se consulta y, con el visto bueno, entra a las reglas. Lo pidió después de aprobar el aviso de error inesperado de E2. Quedó como patrón P9 y tabla §3.1 de `docs/interfaz.md`, en `AGENTS.md` y en la plantilla de PR. El aviso de E2 figura como aprobado. Jerónimo revisó uno por uno los demás mecanismos que ya existían (capturas en los dos temas) y aprobó del 1 al 7. Para el 8 pidió que la ayuda de la herramienta, que estaba escrita al pie del panel, pase a un ícono universal de ayuda que la muestra al pasar el mouse (`avisos.IconoAyuda`).
- **Ventanas de aviso** (aprobado por Jerónimo el 03/12/2026, «las acepto, hacelas»): al revisar los avisos encontré que los botones salían en inglés y los íconos eran los nativos del sistema. Ahora todas las ventanas de aviso salen de `gui.avisos`, con los íconos `aviso`, `info` y `ayuda` del catálogo y los botones en español, y la app carga la traducción de Qt al arrancar.
- **Convenciones técnicas primero** (regla de Jerónimo, 03/12/2026): la nomenclatura y los colores técnicos de elementos, deformadas y diagramas de esfuerzos están por encima de los colores de Nervi. Quedó como P10 en `docs/interfaz.md`, en `AGENTS.md`, en `diseno-interfaz.md` y en la plantilla de PR. No cambia código en este PR. Revisar los dibujos que ya existen contra esta regla queda pendiente.
- **DCO:** Jerónimo Bareiro autorizó por escrito en el hilo de este trabajo (03/12/2026, «Sí, firmalos con mi nombre») que los commits de este PR lleven su `Signed-off-by` con su correo `noreply` de GitHub.

## Pendiente y problemas conocidos

- E2 se reprodujo y se corrigió en Linux; falta que Jerónimo lo confirme en Windows con el pórtico donde lo vio.
- Arrastrar el cubo en la vista de frente del pórtico pasa a 3D, pero el arrastre se corta al cambiar de lienzo: hay que volver a apretar para seguir girando.
- La pantalla de carga no se probó en Windows ni en Wayland real (sí en el modo sin pantalla de Qt). El fundido se pinta y no usa la opacidad de la ventana, que Wayland no admite.

## Para quien siga

- Revisar contra P10 los colores y símbolos que ya dibujan la vista 2D, el visor 3D y la memoria (diagramas, deformada, apoyos).

- La cámara y la orientación están en `camara3d.py` (sin Qt); el cubo solo pide `(acimut, elevación)` con `orientacion_pedida` (clic, encuadra) o `giro_pedido` (órbita, sin encuadrar).
- Para sumar un paso real a la pantalla de carga, agregalo a `app.PASOS_CARGA`.
