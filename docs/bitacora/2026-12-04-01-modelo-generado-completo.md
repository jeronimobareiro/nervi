# 2026-12-04-01 · Modelo generado completo: vínculos, articulaciones, combinaciones en Rust y modal del edificio (C4)

- **Agente:** Claude (Claude Code, Opus 5.5)
- **Pedido por:** Jerónimo Bareiro
- **Rama / PR / commit:** `claude/project-thread-bv4yeo`
- **Fase de la hoja de ruta:** tarea C4 del cronograma (Fase 7, issues #74 y #21 en 3D); camino crítico C3 → C4 → C5 → U7

## Qué se pidió

"Arrancá C4": completar el modelo de cálculo generado desde el edificio con apoyos y liberaciones, combinaciones propias del edificio, análisis modal y módulo `.nrv` propio, conectado con el motor, para destrabar el dimensionamiento del edificio (C5).

## Qué se hizo

- **Combinaciones del pórtico espacial en Rust** (`nervi_core::espacial::analisis`): `Resultados3d::seccion_combinada`, `diagrama_combinado` (estaciones propias con los puntos de cortante nulo de la combinación, cada sección evaluada exacta), `combinar_extremos` y diagramas de todas las barras en paralelo con `rayon` (`diagramas_caso`, `diagramas_combinados`; el orden no depende de los hilos). `resolver_portico_3d` acepta `combinaciones (n_combinaciones, n_casos)` y las devuelve después de los casos: contrato 3D versión 3. En Python, `Modelo3D.resolver(combinaciones=)`, `Resultados3D.combinaciones`, `factores` y `res[nombre]`, como el pórtico plano. `Resultados3D.combinar` sigue para lo que se arma después de calcular.
- **Vínculos con la fundación y articulaciones** (módulo `fisico` 3 del `.nrv`, `python/nervi/formato/fisico.py`, migración `fisico_2_a_3` sin cambios): `apoyo` (`empotrado`, `articulado`, `elastico`) y `resortes` en columnas y muros; `articulada_base`/`articulada_cabeza` en columnas y `articulada_p1`/`articulada_p2` en vigas. `ModeloFisico.agregar_columna`, `agregar_viga` y `agregar_muro` los aceptan; `editar` ya los cambia.
- **Idealización** (`nervi_core::idealizacion`, contrato `VERSION_CONTRATO_IDEALIZACION = 2`): la salida dice de qué columna o muro sale cada apoyo (`origen_apoyos`). `nervi.idealizacion.generar` pone en cada apoyo el vínculo de su elemento (resortes pasados de kN/m y kN·m/rad a la unidad del modelo) y las articulaciones solo en los extremos del elemento físico (no donde el modelo lo parte), en la cara del brazo rígido.
- **Módulo nuevo `edificio` 1** (`edificio.json`, `python/nervi/formato/edificio.py`): combinaciones propias (con `estado` resistencia o servicio) y datos del modal (`masa`, `n_modos`). `Proyecto.editar_edificio` (con deshacer), `combinaciones_edificio` (las propias o las de la norma), `masa_edificio` y `calcular_modal_edificio`. `calcular_edificio` resuelve casos y combinaciones en una sola llamada a Rust (`ModeloCalculo.resolver`) y `resultado_edificio` usa la combinación resuelta si sigue siendo la misma.
- **Modal del edificio**: `ModeloCalculo.modal(masa, n_modos)` con `m = Fz · factor / g` y la gravedad en la unidad del modelo; masa por omisión de la norma de cargas (`FACTORES_MASA` en `asce7_16.py`, ASCE 7-16 §12.7.2: `D` completo) vía `idealizacion.masa_por_defecto`.
- `scripts/medir_modelo_calculo.py --resolver` mide además el cálculo con combinaciones y el modal.

## Cómo se verificó

- `crates/nervi-core/tests/combinaciones_3d.rs`: viga simplemente apoyada con uniforme (D) y puntual (L); en `1.2D + 1.6L` el diagrama combinado tiene la estación de cortante nulo de la combinación (`x₀ = R_A/w`, que no está en ningún caso suelto) y el momento máximo `R_A²/2w` exacto; con un caso de factor 1 da el mismo diagrama bit a bit; extremos por superposición y equilibrio.
- `tests/test_edificio_calculo.py` (29 pruebas): el edificio de referencia del #73 con base articulada, con base elástica (también en cm), con vigas articuladas en los dos extremos y su modal con `D + 0,25 L` da los mismos desplazamientos, reacciones y periodos que el mismo modelo armado a mano con `Modelo3D`; articulación solo en los extremos de una viga partida y de columnas; muro articulado; combinaciones de Rust iguales a la superposición de Python; mecanismo si todo está articulado; `edificio.json` y vínculos inválidos; ida y vuelta por el `.nrv` y deshacer.
- Archivos de referencia nuevos `tests/datos/nrv/fisico-v3.nrv` y `edificio-v1.nrv` con sus `.esperado.json`; `fisico-v2.nrv` se migra a 3 sin cambios y genera el mismo modelo empotrado y continuo.
- **Comparación cruzada con la versión anterior** (edificio de 6 × 6 vanos y 10 pisos): los casos `D` y `L` dan desplazamientos, reacciones, fuerzas de extremo y diagramas **idénticos bit a bit**; las combinaciones, nudos y extremos iguales a menos de 1e-14 relativo y, en las estaciones de la versión anterior, los mismos valores de los diagramas (diferencia 0,0).
- **Banco de tiempos** (`scripts/medir_modelo_calculo.py`, mismo equipo):

  | Edificio | Antes: resolver + 2 combinaciones | Después | Generar el modelo antes / después |
  |---|---|---|---|
  | 6 × 6 vanos, 10 pisos (1330 barras) | 1,22 s | 0,11 s | 0,024 s / 0,029 s (ruido) |
  | 10 × 10 vanos, 20 pisos (6820 barras) | 25,8 s | 0,44 s | 0,137 s / 0,131 s |

  Casi todo lo de antes era `Resultados3D.combinar` en Python, que interpolaba barra por barra cuando las estaciones de los casos difieren. El modal de 12 modos tarda lo mismo (0,6 a 0,8 s) y da el mismo primer periodo (3,4346 s).
- `cargo fmt`, `cargo clippy -D warnings`, `cargo test -p nervi-core`, `pytest`, `ruff check` y `ruff format --check` en verde.

## Decisiones tomadas

- **Firma DCO:** Jerónimo Bareiro autorizó por escrito en el hilo del proyecto ("Firmalo por mi", 04/12/2026) que el agente agregue su firma a los commits de este trabajo; va con su correo `noreply` de GitHub (AGENTS.md §3.5).

- Vínculos y articulaciones van en `fisico.json` (son propiedades de cada elemento); combinaciones y modal van en un módulo aparte, `edificio`, porque dicen cómo se calcula y no qué es el edificio (regla de AGENTS.md: lo nuevo de una fase en un módulo propio). Sin ese módulo, todo sigue como antes (combinaciones de la norma).
- Las combinaciones propias **reemplazan** a las de la norma (no se suman), para que la lista sea una sola y editable en U5.
- La articulación libera `My` y `Mz` y deja pasar el torsor, como `Modelo3D.agregar_barra(articulada_i=...)`, para no crear mecanismos de torsión en vigas articuladas en los dos extremos.
- Masa modal por omisión: solo `D` (ASCE 7-16 §12.7.2); el 25 % de `L` en depósitos u otros agregados los decide quien proyecta en `edificio.json`.
- El contrato 3D sube a 3 aunque el argumento nuevo es opcional, porque cambia la forma de la salida cuando se usa.
- Los diagramas combinados ahora son exactos en estaciones propias en vez de interpolados: es más exacto que antes, no menos; en las estaciones viejas dan lo mismo.

## Documentación actualizada

- `docs/ESTADO.md` (Fase actual, pórtico espacial, modelo generado y punto nuevo *Modelo generado completo*, próximos pasos).
- `docs/hoja-de-ruta.md`: C4 marcada como hecha en el motor y fila de #74.
- `docs/formato-nrv.md`: `fisico` 3 (§4f, vínculos y articulaciones), módulo `edificio` 1 (§4g), tabla de módulos, migraciones e historial del esquema.
- `docs/contrato-datos.md`: contrato 3D versión 3 (`combinaciones`) y contrato de idealización versión 2 (`origen_apoyos`).
- `docs/convenciones.md` §Modelo de cálculo generado: apoyos, articulaciones, combinaciones en Rust y modal del edificio.
- `docs/normas.md`: combinaciones propias del edificio y `FACTORES_MASA` de la norma de cargas.
- `docs/glosario.md`: vínculo con la fundación, articulada en base/cabeza/p1/p2, cálculo del edificio, combinación resuelta con el modelo y masa del modal.
- `README.md` y sus traducciones (en, pt, ru): lo que hace el modelo de cálculo generado.
- `tests/datos/nrv/README.md`: los dos archivos de referencia nuevos.
- No se tocaron `sitio/` (todavía no hay nada nuevo que se pueda hacer desde la ventana), `AGENTS.md`, `CONTRIBUTING.md` ni la plantilla de PR (no cambia ninguna regla; el banco `medir_modelo_calculo.py` ya estaba nombrado), ni `docs/interfaz.md` (no hay cambios de interfaz).

## Pendiente y problemas conocidos

- **Interfaz** (U5 y U6): editar el vínculo y las articulaciones en Propiedades, dibujar sus símbolos convencionales en la planta y en 3D, editar las combinaciones del edificio en *Cargas* y ver los modos del edificio en *Cálculo*. Antes de implementarlo hay que mostrar una muestra visual en los dos temas.
- Vínculo de columnas que arrancan sobre una viga (no en la base): siguen unidas al nudo de la viga, sin vínculo propio.
- Casos de techo, viento y sismo del edificio (C11) y láminas (C12).
- Módulo experimental hasta la revisión de un ingeniero estructural.

## Para quien siga

- C5 (dimensionamiento del edificio) puede tomar `p.resultados_edificio[nombre]` de cada combinación: los diagramas ya son exactos y comparten las estaciones de cada caso que interviene; para envolventes punto a punto conviene sumar en Rust estaciones comunes a todas las combinaciones (como `estaciones_comunes` del plano).
- Leer `docs/formato-nrv.md` §4f y §4g y `docs/convenciones.md` §Modelo de cálculo generado.
