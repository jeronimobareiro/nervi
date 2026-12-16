# 2026-12-16-02 · Editar los casos Lr, S, W y H en la etapa Cargas

- **Agente:** Claude (Opus 5.5)
- **Pedido por:** Jerónimo Bareiro (16/12/2026)
- **Rama / PR / commit:** `claude/project-thread-c00ewk`
- **Fase de la hoja de ruta:** Fase 7, modelo de cálculo generado desde el edificio (#74); interfaz del issue #150 (sigue a la entrada 2026-12-15-04).

## Qué se pidió

El PR #168 sumó al edificio los casos `Lr`, `S`, `H` y `W`, pero no se podían editar desde la ventana. Se pidió editarlos en la interfaz «sustentada en normativa»: que los campos, los nombres y las combinaciones sigan a la norma de cargas activa y la citen. Primero una muestra visual (claro y oscuro, `estilo.py`, etapa Cargas), aprobada por la persona el 16/12/2026 con los títulos de columna con el símbolo del caso y el viento como fuerza por piso.

## Qué se hizo

- **Citas de la norma** (`nervi/design/normas/asce7_16.py`, `nervi/normas.py`): el módulo de la norma de cargas declara `CITAS_CASOS`, el artículo donde define cada tipo de carga (ASCE 7-16: `D` §3.1, `L` §4.3, `Lr` §4.8, `S` §7.3, `W` cap. 26 y 27, `H` §3.2, combinaciones §2.3.1), y `normas.cita_caso(norma, tipo)` lo lee. La interfaz no nombra normas a mano: toma la norma de cargas activa del proyecto (`EstadoEdificio.norma_cargas`). Solo se citan los artículos; no se transcriben tablas ni valores.
- **Tablas de la etapa Cargas** (`gui/edificio.py`, `gui/etapas.py`): Pisos suma `Lr`, `S`, `Wx` y `Wy`; Losas suma `Lr` y `S` (vacías, muestran en gris la del piso, como `D` y `L`); la pestaña **Muros** entra en Cargas con `H cabeza`, `H base` (presión sin signo) y *Lado del suelo* (desplegable *Derecha* o *Izquierda*, mirando el muro de `p1` a `p2`). Los títulos usan el símbolo del caso (`D [kN/m²]`, `L [kN/m²]`, …). Vaciar `Wx` y `Wy` quita el viento del piso; vaciar las dos presiones quita el empuje. Un empuje guardado con una presión de cada signo se muestra con su signo y lado *Mixto*.
- **Propiedades en Cargas**: cada campo de carga lleva el símbolo y el nombre del caso, su unidad y el artículo de la norma (y la cita completa en la ayuda emergente). Sin nada elegido: cargas de las losas del piso (D, L, Lr, S), el bloque *Viento* (Wx, Wy) y cuántas combinaciones salen con los casos del edificio. En una losa: D, L, Lr y S con la del piso de marcador. En un muro: el bloque *Empuje de suelo (H)* con la presión en la cabeza y en la base, el lado del suelo, el diagrama trapecial en corte (`DiagramaEmpuje`) y, debajo, lo que recibe de las losas como antes.
- **Planta**: el selector de caso suma *Viento en X (Wx)*, *Viento en Y (Wy)* y *Empuje de suelo (H)* solo si el edificio los usa (`casos_vista`); si el caso que se veía desaparece, vuelve a *Total de servicio*. Con un caso de viento se dibuja la fuerza del piso como flecha al centro de su diafragma, con el símbolo de centro de masa, y flechas cortas en la fachada que lo recibe; con `H`, el terreno rayado del lado del suelo y las flechas hacia cada muro con su rótulo (convención de los planos, regla de convenciones técnicas). El centro es el nudo maestro del diafragma del modelo de cálculo generado, donde se aplica el viento (`ModeloCalculo.centro_diafragma`, que usa `Modelo3D.coordenadas`, nuevo).
- Pruebas: `tests/test_gui_casos_laterales.py` (14 pruebas: citas, símbolos, empuje con lado, edición en tablas y en Propiedades con deshacer, selector de casos, centro del diafragma y dibujo de los tres casos). En `tests/test_gui_cargas.py` los campos se buscan también dentro de las filas con unidad y artículo, y la prueba de tablas de Cargas suma la pestaña Muros (`test_tablas_de_cargas_pisos_losas_y_muros`).

## Cómo se verificó

- `pytest` (ver el PR), `ruff check`, `ruff format --check` y `mypy` en verde. No se tocó Rust.
- **Exactitud y rendimiento:** no cambia ningún cálculo. Lo nuevo de la API (`Modelo3D.coordenadas`, `ModeloCalculo.centro_diafragma`, `normas.cita_caso`) solo lee; el modelo generado, el reparto y las combinaciones son los mismos, y no hizo falta el banco de tiempos. El dibujo del viento usa el modelo de cálculo que la sesión ya guarda hasta el próximo cambio del edificio.
- Capturas de la ventana real en los dos temas, comparadas con la muestra aprobada (carpeta del proyecto `nervi/gui/casos-lr-s-h-w/`).

## Decisiones tomadas

- **Firma DCO:** Jerónimo Bareiro autorizó por escrito, en el hilo del proyecto el 16/12/2026 («Firmalo por mi»), que el agente agregue su `Signed-off-by` (con su correo `noreply` de GitHub) al commit de este PR.
- **`Lr` cita §4.8**, donde ASCE 7-16 define la sobrecarga de techo `Lr` a partir de la mínima de §4.3; así quedó en la muestra aprobada.
- **Presión sin signo y lado del suelo** en vez del signo de `fisico.json`: es como se dibuja y se piensa el empuje; el formato no cambia (positivo empuja a la izquierda de `p1` → `p2`, el suelo está a la derecha). Escribir una presión negativa avisa que el lado se elige aparte.
- **El viento y el empuje no se editan juntos en varios elementos elegidos** (cada par depende del valor que ya tiene cada uno); `D`, `L`, `Lr` y `S` sí.
- El centro del diafragma sale del modelo generado y no de un cálculo propio de la interfaz, para que la flecha quede donde el cálculo aplica la fuerza.
- No hay mecanismo nuevo de aviso: los errores de edición usan el texto de error de Propiedades, como hasta ahora.

## Documentación actualizada

- `docs/ESTADO.md`: los casos nuevos ya se editan desde la ventana.
- `docs/interfaz.md`: zonas 6, 7 y 8 de la etapa Cargas y el registro del desplegable *Caso*.
- `docs/normas.md`: una norma de cargas nueva declara `CITAS_CASOS`.
- `docs/glosario.md`: lado del suelo.
- No hizo falta tocar README, sitio, `CONTRIBUTING.md` ni `AGENTS.md`: no cambia cómo se instala ni las reglas. La hoja de ruta no se tocó (la cambia quien mantiene el proyecto).

## Pendiente y problemas conocidos

- El viento sigue siendo la fuerza por piso que da quien proyecta: presiones, fachadas y torsión accidental son el #80. El empuje desde los datos del suelo es el #151. La reducción de la sobrecarga por área tributaria (#164) no se hizo.
- La vista 3D todavía no dibuja el viento ni el empuje.
- Revisión de un ingeniero estructural de las citas de la norma (módulo experimental).

## Para quien siga

- Una norma de cargas nueva declara su `CITAS_CASOS`; sin él, los campos van sin artículo.
- Para sumar otra carga editable al edificio: su columna en `edificio.COLUMNAS`, su clave en `etapas.COLUMNAS_CARGA` y su símbolo en `edificio.CAMPOS_CARGA`.
