# 2026-12-10-01 · Envolventes 3D por elemento físico (C5, tanda 1)

- **Agente:** Claude (Opus 5.5)
- **Pedido por:** Jerónimo Bareiro
- **Rama / PR / commit:** `claude/project-thread-jue3st`
- **Fase de la hoja de ruta:** C5, dimensionamiento del edificio (#22, #23, #24), primera de tres tandas

## Qué se pidió

Hacer C5 por tandas chicas, una por PR. Esta primera tanda calcula las envolventes 3D de las combinaciones por elemento físico del edificio, que son la entrada del dimensionamiento de vigas continuas y columnas.

## Qué se hizo

- `nervi_core::espacial::analisis`: `Resultados3d::envolvente_barra` y `envolventes` (en paralelo por barra con `rayon`, en el orden de las barras), con el tipo `PuntoEnvolvente3d`: máximo y mínimo de `N, Vy, Vz, T, My, Mz` con el índice de la combinación que los da. Las estaciones son la unión de las de `diagrama_combinado` de cada combinación y en cada una se evalúan todas con `seccion_combinada`, exactas por superposición. Para eso, el cálculo de las estaciones de `diagrama_combinado` pasó a `estaciones_combinadas` (mismo código, mismo orden de operaciones).
- `nervi-py`: argumento opcional `envolvente` de `resolver_portico_3d` y salida `envolvente` (columnas planas), calculada en la misma llamada sin soltar el análisis.
- Python: `Modelo3D.resolver(..., envolvente=True)`, `Resultados3D.envolvente(barra=None)`, `envolvente_barras(barras)` y `tiene_envolvente`; `ModeloCalculo.resolver(..., envolvente=True)` y `ModeloCalculo.envolvente(res, lista, id)` por viga, columna o muro, con `s` sobre el eje del elemento.
- `scripts/medir_modelo_calculo.py --resolver` mide además resolver con la envolvente y armarla para todas las vigas y columnas.

## Cómo se verificó

- `crates/nervi-core/tests/envolvente_3d.rs` (4 pruebas): con una sola combinación da su diagrama bit a bit; la envolvente contiene todas las estaciones de cada combinación, las acota y el extremo es bit a bit el valor de la combinación que manda; el máximo de una viga apoyada con `1.4D` y `1.2D + 1.6L` es el de la estática (`wL²/8` frente a `R_A²/2w`, Hibbeler cap. 4) y el punto de cortante nulo de la segunda está entre las estaciones; en paralelo da lo mismo que barra por barra.
- `tests/test_envolvente_3d.py` (5 pruebas): lo mismo desde Python contra los diagramas de cada combinación, en un pórtico chico con puntual y en el edificio de referencia del #73 por elemento físico (vigas y columnas); resolver con envolvente no cambia ningún otro resultado; errores sin combinaciones y sin `envolvente=True`.
- **Comparación cruzada contra `main` (7ee7c76):** diagramas y fuerzas de extremo de casos y combinaciones del edificio de 4 × 4 vanos y 3 pisos iguales bit a bit (52 arreglos). `python scripts/medir_diseno.py --comparar` contra la referencia de `main`: igual a la referencia.
- `cargo fmt`, `cargo clippy -D warnings`, `cargo test -p nervi-core`, `ruff` y `pytest` en verde (826 pruebas; la única que falla en este contenedor es `test_vista3d.py::test_flechas_finas_con_su_rotulo` porque no está PyVista instalado, igual que en `main`).
- Banco de tiempos (mismo equipo, corridas intercaladas):

  | Medida | Antes | Ahora |
  |---|---|---|
  | Pórtico de referencia (`medir_diseno.py`, 130 barras): diseño | 1,99 s | 2,06 s (no cambia el código que mide) |
  | Edificio de 20 pisos (6 820 barras): resolver D, L y 2 combinaciones | 0,40 a 0,45 s | igual |
  | Mismo edificio: resolver con envolvente | — | 0,48 a 0,50 s (94 160 estaciones) |
  | Mismo edificio: envolvente de las 6 820 vigas y columnas por elemento | — | 0,15 s |

## Decisiones tomadas

- La envolvente se calcula dentro de la misma llamada a Rust que el análisis, porque ahí están las cargas de cada barra para evaluar cualquier sección exacta. Armarla después en Python habría obligado a interpolar entre las estaciones distintas de cada combinación.
- Es opcional (`envolvente=False` por omisión) para no cambiar el tiempo de *Calcular* hasta que la use el dimensionamiento.
- La primera versión de `ModeloCalculo.envolvente` filtraba toda la envolvente por cada elemento y tardaba 45 s en el edificio de 20 pisos; recortar por rangos de barra (`envolvente_barras`, con `searchsorted`) la dejó en 0,15 s.
- Las columnas no se diseñan con la envolvente sino con los esfuerzos simultáneos de cada combinación (tanda 3); así queda escrito en `convenciones.md`.
- **Firma DCO:** Jerónimo Bareiro autorizó por escrito en el hilo del proyecto (10/12/2026, «Firmalo por mi») que el agente agregue su `Signed-off-by` a los commits de este PR, con su correo `noreply` de GitHub (AGENTS.md §3.5).

## Documentación actualizada

- `docs/ESTADO.md`: viñeta nueva en *Qué funciona*, C5 en *Fase actual* y en *En curso*.
- `docs/hoja-de-ruta.md`: C5 en curso, con las tres tandas.
- `docs/contrato-datos.md`: argumento y salida `envolvente` del contrato 3D (agregado compatible, sin cambio de versión, como `condicion`).
- `docs/convenciones.md`: §Modelo de cálculo generado desde el edificio, envolventes del edificio.
- README y traducciones, `CONTRIBUTING.md`, `AGENTS.md` y sitio: no cambian, porque el usuario todavía no ve nada nuevo y no cambia cómo se trabaja.

## Pendiente y problemas conocidos

- Tanda 2: vigas continuas por elemento físico (tramos entre apoyos, flexión en caras y tramo, cortante a `d` de la cara) con ACI 318 por la capa de normas, con el cortante pasado a Rust.
- Tanda 3: columnas biaxiales por tramo con esbeltez en las dos direcciones.
- La envolvente no incluye desplazamientos; si hacen falta para flechas, se suman igual.
- Módulo de diseño según norma: queda pendiente la revisión de un ingeniero estructural (C7).

## Para quien siga

- Leer `Resultados3d::envolvente_barra` y `ModeloCalculo.envolvente`; la tanda 2 parte de `ModeloCalculo.envolvente(res, "vigas", id)` y de los brazos rígidos de `OrigenBarra` para ubicar las caras de los apoyos.
