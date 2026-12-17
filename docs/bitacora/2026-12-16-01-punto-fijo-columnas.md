# 2026-12-16-01 · Punto fijo de las columnas: centro, cara o esquina

- **Agente:** Claude (Opus 5.5)
- **Pedido por:** Jerónimo Bareiro (16/12/2026)
- **Rama / PR / commit:** `claude/project-thread-m7qhop`
- **Fase de la hoja de ruta:** Fase 7, modelo físico del edificio (#73) y modelo de cálculo generado (#74). Resuelve el issue #144. No cambia la hoja de ruta.

## Qué se pidió

Dar la opción de ubicar las columnas por las distintas formas posibles (centro, caras y esquinas) al agregarlas y poder cambiarlo en la edición gráfica de la columna (#144). Con varios tramos de distinta sección, por omisión comparten el punto fijo (la cara o la esquina a plomo), pero se puede elegir alinearlos al eje.

## Qué se hizo

- **Formato.** `python/nervi/formato/fisico.py`: módulo `fisico` 7 con `fijo` (`"centro"`, `"x-"`, `"x+"`, `"y-"`, `"y+"`, `"x-y-"`, `"x+y-"`, `"x-y+"`, `"x+y+"`, en los ejes de la sección; en las circulares, del cuadrado circunscrito) y `alinear` (`"fijo"` o `"eje"`) opcionales en las columnas; `FIJOS`, `dimensiones`, `excentricidad` y `excentricidad_columna`. `migraciones.fisico_6_a_7` sin cambios. Archivo de referencia `tests/datos/nrv/fisico-v7.nrv` con su `.esperado.json`: el edificio de `fisico-v6.nrv` con las columnas de esquina por la esquina exterior y las de borde por la cara exterior.
- **Motor (Rust).** `crates/nervi-core/src/idealizacion.rs`: `ColumnaIdeal.excentricidad` (del punto fijo al eje del tramo); la columna tiene sus nudos en el punto fijo y la barra lleva `BarraIdeal.excentricidad`, un brazo rígido horizontal en los dos extremos (McGuire, Gallagher y Ziemian, *Matrix Structural Analysis*, 2.ª ed., §13.5); el brazo de una viga que llega a una columna excéntrica se mide desde el punto fijo, `d·e + semiancho`, nunca negativo. Puente `crates/nervi-py/src/idealizacion.rs`: contrato `VERSION_CONTRATO_IDEALIZACION = 3` (columnas y barras con 10 columnas).
- **API.** `python/nervi/fisico.py`: `agregar_columna(..., fijo=, alinear=)` y `centro_columna(id, piso)`; `editar(fijo=...)` deja el punto donde está y la columna se acomoda (es el nudo adonde llegan las vigas). `python/nervi/generacion.py`: `fijo_automatico` (esquina o cara exterior según los ejes extremos). `python/nervi/idealizacion.py` pasa la excentricidad de cada tramo y arma la barra con el brazo vectorial de `Modelo3D`.
- **Planta, elección y 3D.** `seleccion.py`, `gui/edificio.py`, `gui/dibujo.py` y `gui/escena3d.py` dibujan y eligen la columna en su eje.
- **Interfaz** (maqueta aprobada el 16/12/2026, `gui/punto-fijo/` en los archivos del proyecto). Herramienta Columna: desplegable *Punto fijo* con ícono (*Automático* y los nueve puntos), Espacio pasa al siguiente y la columna nueva se ve punteada con la marca del punto fijo. Propiedades: *Punto fijo* y, con varios tramos, *Alinear tramos*. Planta: nueve tiradores sobre la columna elegida; un clic en otro cambia el punto fijo en un Ctrl+Z. Ventana Columna: selector de nueve puntos, *Alinear tramos* y la mini planta con la marca. Diez íconos nuevos en el catálogo (`fijo_*`), con la lámina regenerada.
- **Agentes de IA.** `agregar_columna` y `editar` aceptan `fijo` y `alinear` (`docs/agentes-ia.md`).

## Cómo se verificó

- `crates/nervi-core/tests/idealizacion.rs`: columna por la cara y por la esquina (nudos en el punto fijo, brazos de la columna y de la viga, sin brazo hacia afuera de la cara), columna girada, tramos a plomo y alineados al eje, excentricidad no finita.
- `tests/test_punto_fijo.py` (nuevo): formato y API (centro en m y en cm, cambiar sección, ángulo y punto fijo), ménsula excéntrica contra la centrada (mismo acortamiento del eje y el momento `M = r x F` en la reacción), viga de borde que llega al punto fijo, esquina con dos vigas y dos tramos, los nueve puntos con equilibrio vertical exacto, `alinear="eje"`, y que `fijo="centro"` da el mismo modelo que sin la clave.
- `tests/test_gui_punto_fijo.py` (nuevo): herramienta Columna con *Automático* y Espacio, tiradores y Propiedades con Ctrl+Z, ventana Columna con el selector y *Alinear tramos*.
- `tests/test_formato_compatibilidad.py`: `fisico-v7.nrv` da las mismas reacciones y desplazamientos en los siete casos y las combinaciones; `fisico-v6.nrv` se migra a 7 sin cambios.
- **Exactitud.** Comparación cruzada contra `main` (edificio de 4 x 4 vanos y 3 pisos con una columna girada y de otra sección): nudos, desplazamientos, reacciones, fuerzas de extremo y envolvente de todos los casos y combinaciones **idénticos bit a bit** sin punto fijo.
- **Tiempos** (`scripts/medir_modelo_calculo.py`, 2420 columnas y 4400 vigas, mejor de 5): generar el modelo, 0,221 s antes y 0,175 a 0,195 s después (lo mismo, dentro del ruido); con todas las columnas excéntricas, 0,192 s.
- `cargo fmt`, `cargo clippy -D warnings`, `cargo test -p nervi-core`, `pytest` (todas las pruebas), `ruff`, `mypy` y `verificar_bitacora.py`.

## Decisiones tomadas

- **El punto fijo es el nudo.** Las vigas se dibujan de eje a eje y llegan al punto fijo; la columna excéntrica se une con un brazo rígido horizontal hasta su eje. Así una viga de borde y la columna por la cara exterior comparten nudo sin correr nada (lo que el caso del hotel tuvo que hacer a mano).
- **Cambiar el punto fijo no mueve el punto.** El punto es el nudo de las vigas; la columna se acomoda a su alrededor. La maqueta se ajustó con esta regla antes del visto bueno.
- **Tramos (decisión de la persona, 16/12/2026).** Por omisión comparten el punto fijo (la cara o la esquina a plomo); con `alinear="eje"`, los de arriba quedan centrados en el eje del de abajo.
- **La excentricidad se calcula en Python, una vez por tramo**, y Rust recibe el vector: es preparar los datos de entrada, como las dimensiones, y deja en un solo lugar la regla de `alinear`.
- **Automático** usa los ejes extremos del edificio (no el contorno de las losas): es lo que la persona dibuja primero y vale también al poner columnas con una ventana sobre los cruces.

## Documentación actualizada

- `docs/formato-nrv.md` (§4f y tabla de versiones), `docs/contrato-datos.md` (contrato de la idealización v3), `docs/convenciones.md` (ejes y brazos rígidos), `docs/glosario.md`, `docs/agentes-ia.md`, `docs/interfaz.md` (registro de controles y ventana Columna), `docs/iconos.md` y la lámina `docs/img/iconos-*.png`, `tests/datos/nrv/README.md` y `docs/ESTADO.md`. README, sitio y hoja de ruta no cambian: es un detalle de un faltante ya registrado.

## Firma DCO

Jerónimo Bareiro autorizó por escrito en el hilo de este trabajo (16/12/2026, «firmalo por mi») que la IA agregue su `Signed-off-by` a los commits de este PR. Se usó su correo `noreply` de GitHub.

## Pendiente y problemas conocidos

- Las columnas giradas en *Automático* van por el centro (los ejes extremos se comparan en X e Y de la planta).
- Arrastrar un tirador no mueve la columna: para eso sigue *Mover*.
- La tabla de columnas no muestra el punto fijo (está en Propiedades y en la ventana Columna).

## Para quien siga

- Las reglas del punto fijo están en `nervi.formato.fisico` (`FIJOS`, `excentricidad_columna`); lo que dibuja o elige una columna usa `ModeloFisico.centro_columna`, no `punto`.
