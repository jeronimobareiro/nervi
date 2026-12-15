# 2026-12-15-03 · Huecos en las losas: motor, formato y API

- **Agente:** Claude (Opus 5.5)
- **Pedido por:** Jerónimo Bareiro (15/12/2026)
- **Rama / PR / commit:** `claude/project-thread-ida4l8`
- **Fase de la hoja de ruta:** Fase 7, modelo físico del edificio (#73) y cargas por planta (#78). Avanza el issue #148. No cambia la hoja de ruta.

## Qué se pidió

Suspender el issue #152 (elementos sin peso) porque lo que el caso necesitaba eran huecos en las losas: en Nervi no hay elementos sin peso, y el agente que cargó el hotel los usó como artificio para cerrar las aberturas. Y agregar la opción de declarar huecos.

## Qué se hizo

- **Motor (Rust).** `crates/nervi-core/src/huecos.rs` (nuevo): triangulación de polígonos simples por el método de las orejas (`triangular`), recorte de un polígono con un triángulo (`dentro_de_triangulo`, Sutherland y Hodgman) y área de un polígono que cae dentro de unos huecos (`area_quitada`), con fuentes. `crates/nervi-core/src/losas.rs`: `repartir_con_huecos` (y `repartir` queda como el caso sin huecos) le resta a cada zona tributaria lo que cae dentro de los triángulos de los huecos de su piso; el ancho tributario neto sigue siendo lineal entre cortes, así que cada pieza sigue siendo un trapecio exacto, y `Reparto::area_huecos` da el área que pierde cada losa. El cálculo del ancho de la zona pasó a una función (`anchos`) con la misma aritmética de antes. `crates/nervi-core/src/planta.rs`: `panos_libres_con_huecos` saltea los paños que un hueco tapa entero (*Losas automáticas*).
- **Puente (PyO3).** `crates/nervi-py/src/losas.rs`: contrato `VERSION_CONTRATO_LOSAS = 2` con `huecos`, `inicio_huecos`, `grupos_huecos` y la salida `area_huecos`. `crates/nervi-py/src/enganche.rs`: `panos_libres` acepta `huecos` y `areas_en_huecos` (nueva).
- **Formato.** `python/nervi/formato/fisico.py`: módulo `fisico` 5 con la lista `huecos` (`id`, `piso`, `contorno`, `nombre` opcional); los huecos de un mismo piso no se tocan ni se superponen. `migraciones.fisico_4_a_5` sin cambios. Archivo de referencia `tests/datos/nrv/fisico-v5.nrv` con su `.esperado.json`.
- **API.** `python/nervi/fisico.py`: `agregar_hueco`, `huecos_en_piso`, `area_losa` neta; `mover`, `copiar`, `quitar_varios`, `quitar_piso` y `copiar_piso` llevan los huecos (copiar un piso no repite un hueco que el destino ya tiene ahí). `python/nervi/reparto.py`: pasa los huecos al motor y las áreas de `RepartoCargas` son netas. `python/nervi/generacion.py`: *Losas automáticas* respeta los huecos. `python/nervi/ia/operaciones.py` y `herramientas.py`: operación `agregar_hueco` para agentes.
- **Banco de tiempos.** `scripts/medir_reparto.py --huecos` pone un hueco en L en cada losa.
- Fuera del repositorio: el issue #152 se cerró como «no planificado» con la explicación de la persona y un enlace a #148.

## Cómo se verificó

- `crates/nervi-core/tests/huecos_losas.rs` (nuevo): hueco centrado en una losa cuadrada (cada viga recibe su triángulo menos 1 m², contado a mano, y el ancho en cada abscisa), hueco en L no convexo en una esquina (las vigas lejanas no cambian; las cercanas pierden 1,5 m² cada una), hueco sobre la viga entre dos losas y hueco de otro piso que no toca, hueco que tapa la losa entera, triangulación de una U y área dentro de un hueco, y *Losas automáticas* con huecos. Un hueco lejos de la losa deja las piezas iguales bit a bit.
- `tests/test_huecos.py` (nuevo): descuento de área, peso propio, permanente y sobrecarga con equilibrio exacto; la reacción vertical del modelo de cálculo baja lo que pesaba la parte del hueco; huecos que se tocan, se cortan a sí mismos o están en un piso que no existe no entran; mover, copiar, copiar piso, quitar y quitar piso; *Losas automáticas*; operación del agente.
- `tests/test_formato_compatibilidad.py`: `fisico-v5.nrv` se abre y da las mismas áreas netas, totales, resultantes, reacciones y desplazamientos; `fisico-v4.nrv` se migra a 5 sin cambios (la prueba de `fisico-v4.nrv` ahora espera esa migración). `tests/test_fisico.py`, `tests/test_reparto.py` y `tests/test_edificio_calculo.py` esperaban la versión 4 del módulo al guardar: ahora la 5.
- **Exactitud.** Comparación cruzada contra `main`: el reparto del edificio de 10 x 10 vanos y 20 pisos (20 000 tramos), el de `examples/edificio_fisico.py` y los arreglos completos de sus modelos de cálculo dan **los mismos números bit a bit** sin huecos.
- **Tiempos** (`scripts/medir_reparto.py`, 2000 losas y 4400 vigas, mejor de 15): antes 0,015 a 0,017 s, después 0,015 a 0,018 s sin huecos (lo mismo, dentro del ruido) y 0,022 s con 2000 huecos en L. `scripts/medir_modelo_calculo.py`: generar el modelo, 0,123 s antes y 0,125 s después.
- `cargo fmt`, `cargo clippy -D warnings`, `cargo test -p nervi-core`, `pytest` (888 pruebas), `ruff`, `mypy` y `verificar_bitacora.py`.

## Decisiones tomadas

- **Firma DCO:** Jerónimo Bareiro autorizó por escrito, en el hilo del proyecto el 15/12/2026 («Está ok, firmalo por mí»), que el agente agregue su `Signed-off-by` (con su correo `noreply` de GitHub) a los commits de este PR.
- **Huecos por piso, no por losa.** Un hueco se declara en el piso y descuenta de todas las losas que toca, así una escalera que cae sobre una viga entre dos losas se dibuja una sola vez. Es lo que pedía #148 («polígonos interiores») y lo que hace falta para que *Losas automáticas* respete un paño marcado como hueco.
- **Reparto con la losa llena menos el hueco.** Las zonas tributarias se arman como si la losa fuera llena y se les resta la parte del hueco: cada punto que tiene losa sigue yendo a su borde apoyado más cercano, que es el método de las áreas tributarias que ya usa Nervi. Los bordes del hueco no se toman como apoyos (quedaría una losa no convexa, que el reparto todavía no hace).
- **Los huecos de un piso no se tocan.** Así las áreas que quitan se suman sin contar dos veces; dos huecos pegados se declaran como uno solo. Lo controla el formato, en Python, con las pruebas de segmentos que ya usaba el contorno de las losas.
- **Sin elementos sin peso.** Se mantiene que todo material tiene peso específico mayor que cero; el #152 se cerró.
- **La herramienta de dibujo va aparte.** La interfaz (herramienta *Hueco* en la etapa Modelo con el ícono `abertura`, el hueco en la planta y en la vista 3D) espera la muestra visual y el visto bueno de la persona, según las reglas de diseño.

## Documentación actualizada

- `docs/ESTADO.md`: huecos en las losas en *Qué funciona*; contrato de losas en la versión 2.
- `docs/formato-nrv.md`: módulo `fisico` 5, lista `huecos`, reglas de los huecos y su fila en el historial del esquema.
- `docs/contrato-datos.md`: §Reparto de losas, versión 2.
- `docs/glosario.md`: «hueco».
- `docs/agentes-ia.md`: operación `agregar_hueco`.
- `tests/datos/nrv/README.md`: `fisico-v5.nrv` y su `.esperado.json`.
- README, CONTRIBUTING, AGENTS y el sitio no cambian: todavía no hay nada nuevo en la interfaz que un usuario pueda usar. La hoja de ruta no se toca sin el visto bueno de la persona.

## Pendiente y problemas conocidos

- Herramienta *Hueco* en la interfaz (etapa Modelo), dibujo del hueco en la planta (con la cruz de las aberturas) y en la vista 3D: espera la muestra visual.
- Losas no convexas alrededor de un hueco con vigas de borde: el reparto todavía no las reparte (sigue en #148). Con los huecos, se puede dejar la losa entera entre las vigas del paño y declarar el hueco adentro.
- Vigas en el borde de un hueco dentro de una losa: no reciben carga de esa losa (los bordes del hueco no son apoyos).
- El diafragma rígido del piso no tiene en cuenta los huecos.

## Para quien siga

- Leé la documentación de `nervi_core::losas` (§Huecos) y `nervi_core::huecos`. La interfaz empieza por la muestra visual de la herramienta *Hueco* (docs/interfaz.md §5 *Dónde va algo nuevo*).
