# 2026-12-28-02 · Ventana de deformada (Idea 13)

- **Agente:** Claude (Claude Code, Opus 5.5)
- **Pedido por:** Jerónimo Bareiro
- **Rama / PR / commit:** `claude/project-thread-va4ap3`
- **Firma DCO:** la agrega Claude en nombre de Jerónimo Bareiro, con su correo `noreply` de GitHub, por su autorización escrita en el hilo del pedido ("firmala por mi", 28/12/2026), según AGENTS.md §3.5.
- **Fase de la hoja de ruta:** Fase 2a y 2b (resultados del pórtico espacial y de la dinámica) e interfaz de la etapa Cálculo del edificio. Idea 13 de la bitácora de ideas.

## Qué se pidió

Avanzar en el núcleo y en una idea de la bitácora: la Idea 13, una ventana especial donde el motor emule la deformada del edificio con sus casos, combinaciones y modos, distintas variables, un gradiente de color y varias vistas útiles a la vez, después del cálculo. El diseño se aprobó el 03/12/2026 con la maqueta `gui/deformada/` de los archivos del proyecto.

## Qué se hizo

- **Núcleo en Rust** (`crates/nervi-core/src/espacial/deformada.rs`): `deformada_3d(modelo, desplazamientos, factores, axiles, n_tramos)` muestrea cada barra en tramos iguales de su parte flexible con la elástica exacta del elemento: Hermite de los desplazamientos de extremo (con los de los GDL liberados, por condensación, y en P-Δ con la matriz geométrica de cada barra) más la flecha de la barra biempotrada bajo las cargas del caso o de la combinación. Devuelve posición, desplazamiento y giro globales de cada punto, las seis variables de la ventana (`|U|`, `Ux`, `Uy`, `Uz`, giro `θz` y deriva), el extremo de cada una y la deriva de cada columna. Se calcula en paralelo por barra (rayon).
- `elemento::giro_biempotrada`: la derivada exacta de `flecha_biempotrada` para cada carga (uniforme, puntual, trapezoidal por Gauss de 3 puntos, que sigue siendo exacto, momento concentrado y térmica), para los giros de flexión de cada punto.
- **Puente Python** (`crates/nervi-py/src/deformada.rs`): `_core.deformada_3d` con la versión del contrato 3D (función nueva, el contrato no cambia). `pdelta_3d` devuelve además `axiles_geometricos` (agregado compatible).
- **API Python**: módulo `nervi.deformada` (`Deformada3D`, `deformada`, `VARIABLES`, `CON_SIGNO`), `Resultados3D.deformada(nombre, factores=None, n_tramos=12)` para casos, combinaciones resueltas (también P-Δ, con sus axiles) o armadas por superposición, y `ResultadosModal3D.deformada(modo)`. `Resultados3D` guarda los arreglos del modelo para pedirla sin resolver de nuevo.
- **Ventana** (`python/nervi/gui/deformada.py`): `VentanaDeformada`, no modal, según la maqueta: panel de caso (casos, combinaciones y modos con su período), variable (segmentado), emulación (*Emular*/*Pausa*, ir al extremo, fase, escala ×, sin deformar a trazos, marcar el máximo) y escala de color; vistas 3D (se orbita arrastrando), planta del nivel elegido y dos elevaciones por eje con la misma escala; gradiente por tramo de barra con la escala multicolor de la maqueta (`estilo.ESCALA_DEFORMADA`, convención P10), nudos, brazos rígidos y apoyos; máximo marcado con círculo y etiqueta en `negativo`; pie con caso, máximo y deriva máxima con su piso (en los modos, «Forma modal normalizada») y *Exportar imagen* (PNG). Si el análisis modal falta, se calcula al abrir; si no se puede, en lugar de los modos dice por qué. Se cierra sola si los resultados del proyecto cambian.
- `Ventana.b_deformada` (barra de Cálculo, solo con ícono, junto a P-Δ), `a_deformada` en el menú *Calcular* y el buscador, y `Ventana.abrir_deformada` (calcula si hace falta y pasa a Cálculo). Con la ventana angosta el botón se oculta y queda en el menú y el buscador, para no subir el ancho mínimo (error E1, `tests/test_gui_ventana_chica.py`). `Proyecto.hora_calculo_edificio` para la etiqueta de la cabecera.
- Íconos nuevos del catálogo: `ventana_deformada`, `reproducir`, `pausa` y `al_extremo`.
- Banco de tiempos nuevo: `scripts/medir_deformada.py`.

## Cómo se verificó

- `crates/nervi-core/tests/deformada_3d.rs` (7 pruebas): elástica y giro del voladizo con carga uniforme contra la fórmula cerrada (Timoshenko y Gere); un pórtico espacial con viga articulada, brazos rígidos y cargas uniformes, puntuales y trapezoidales locales y globales, comparado punto a punto con `Resultados3d::seccion` en casos y combinaciones (`u, v, w, rx`); giros y desplazamientos de los extremos iguales a los de los nudos; deriva de las columnas; P-Δ con los axiles de la matriz geométrica contra las secciones del análisis P-Δ; `giro_biempotrada` contra la derivada numérica de `flecha_biempotrada` en las cuatro cargas; datos inválidos.
- `tests/test_deformada.py` (7 pruebas): en el edificio de ejemplo, la deformada coincide con los `u, v, w, rx` de los diagramas en sus estaciones (casos, combinación y P-Δ), los extremos de las barras sin brazos con los desplazamientos de los nudos, la combinación armada en Python con la resuelta, y los modos.
- `tests/test_gui_deformada.py` (6 pruebas): el botón solo en Cálculo y en edificios, casos y modos, variables y escala de color, emulación y fase, escala automática, dibujo en los dos temas, exportar imagen, cierre al recalcular y aviso en una estructura de barras. `tests/test_iconos.py` con los íconos nuevos.
- Banco de tiempos (`python scripts/medir_deformada.py`, 4 núcleos compartidos): pórtico de referencia (edificio de ejemplo, 116 barras, 1508 puntos) 1,1 ms por caso y 0,4 ms por modo; edificio de 10 × 10 vanos y 20 pisos (6820 barras, 88 660 puntos) 75 ms por caso y 28 ms por modo, contra 674 ms de resolverlo. Es un cálculo nuevo a pedido de la ventana: no cambia el tiempo de Calcular ni ningún resultado anterior (el análisis no se tocó; `pdelta_3d` solo suma un arreglo a su salida).
- `cargo fmt`, `cargo clippy -D warnings`, `cargo test -p nervi-core`, `pytest`, `ruff`, `ruff format` y `mypy` en verde.

## Decisiones tomadas

- La deformada se pide al motor desde los desplazamientos de los nudos y las cargas del caso (con sus factores), sin resolver de nuevo ni guardarla en cada cálculo: así Calcular no se hace más lento y sirve igual para casos, combinaciones, P-Δ y modos.
- La deriva por variable se define por columna (la barra cuya proyección vertical supera a la horizontal): `√(Δux² + Δuy²) / |Δz|` entre sus nudos. Las vigas no tienen deriva y se dibujan en `texto_3`, en lugar del azul de la maqueta, para que no parezca un valor cero.
- Una deriva menor que 1/100 000 (cargas gravitatorias simétricas) no se informa en el pie: es redondeo.
- La escala de la deformación se elige sola al cambiar de caso (el mayor desplazamiento se ve como el 8 % del modelo) y se mueve entre valores redondos (×1, 2, 5, 10…).
- El pie no muestra «Límite 1/400 cumple» de la maqueta: Nervi todavía no trae el límite de deriva de ninguna norma, y ninguna norma se nombra a mano fuera de su módulo.
- La ventana dibuja con `QPainter` (proyección axonométrica, planta y elevaciones), sin VTK: es liviana, se prueba sin pantalla y las cuatro vistas usan el mismo dibujo.

## Documentación actualizada

- `docs/ESTADO.md` (qué funciona y cantidad de íconos), `docs/interfaz.md` (registro de la zona 2 y de la zona 10), `docs/iconos.md` (los cuatro íconos nuevos), `docs/contrato-datos.md` (§Deformada a lo largo de las barras y `axiles_geometricos` de `pdelta_3d`) y `docs/glosario.md`.
- No hizo falta tocar README ni el sitio: siguen describiendo Nervi en general sin bajar a la etapa Cálculo; la hoja de ruta cambia solo con el visto bueno de quien mantiene el proyecto.
- La lámina de íconos (`docs/img/iconos-*.png`) se regenera cuando se aprueben los cuatro íconos nuevos.

Los cuatro íconos nuevos (`ventana_deformada`, `reproducir`, `pausa` y `al_extremo`) tienen el visto bueno de la persona del 28/12/2026 sobre la muestra `gui/deformada/iconos-nuevos-*.png` (`docs/iconos.md` §Cómo se agrega).

## Pendiente y problemas conocidos

- *Copiar a la memoria* (la imagen de la deformada como figura de la memoria) y el límite de deriva de la norma activa en el pie.
- La ventana es del edificio; el pórtico plano y un `Modelo3D` armado a mano siguen con la deformada del visor.

## Para quien siga

- El núcleo está en `nervi_core::espacial::deformada` y la API en `nervi.deformada`; la ventana solo proyecta y dibuja (`VistaDeformada.dibujar`).
- Para sumar *Copiar a la memoria*, `VentanaDeformada.imagen()` ya da las vistas como imagen.
