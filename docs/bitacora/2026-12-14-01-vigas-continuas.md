# 2026-12-14-01 · Vigas continuas del edificio (C5, tanda 2b)

- **Agente:** Claude (Opus 5.5)
- **Pedido por:** Jerónimo Bareiro
- **Rama / PR / commit:** `claude/project-thread-jue3st`
- **Fase de la hoja de ruta:** C5, dimensionamiento del edificio (#22 y #23), segunda tanda, segunda parte

## Qué se pidió

Seguir C5 por tandas: diseñar las vigas del edificio como vigas continuas por elemento físico, a flexión y cortante, sobre las envolventes 3D de la tanda 1 y con el cortante en Rust de la tanda 2a.

## Qué se hizo

- `crates/nervi-core/src/diseno/viga_continua.rs`: `disenar_vigas` diseña en un lote, en paralelo por viga, todas las secciones de cada viga física. Hay un **apoyo por nudo**, con armadura superior para el `Mz` más negativo en las caras que llegan, y un **tramo por barra**, con armadura inferior para el `Mz` positivo más grande y estribos para el `Vy` entre las secciones críticas (a `d` de la cara de columnas y muros, ACI 318-19 §9.4.3.2, o en el nudo cuando la viga apoya en otra). Usa `elegir_barras` y `elegir_estribos`.
- `viga.rs`: `CandidatasViga` arma una vez por sección las disposiciones posibles (ordenadas y filtradas por ancho), que no dependen del momento, y `elegir(mu)` elige con cualquier momento. `elegir_barras` ahora es `CandidatasViga::new(...).elegir(mu)`, con el mismo recorrido y la misma aritmética.
- `nervi-py`: `vigas_continuas` (ampliación compatible del contrato del diseño).
- `python/nervi/design/edificio.py`: `disenar_vigas(mc, res, mf, diseno=None, ids=None)` toma la sección y el hormigón de cada viga del modelo físico, el acero y los criterios de `diseno.json`, pasa la envolvente a kN·m y m y devuelve `DisenoVigaFisica` con apoyos, tramos, cortante, verificaciones (flexión, armadura mínima, cortante y tope de la sección), estado y mensajes. Avisa la torsión, que todavía no se verifica, y el axil mayor que `0,1 f'c Ag`. Una viga apoyada sobre un muro, una circular o una que no es de hormigón quedan pendientes, con su motivo.
- `scripts/medir_modelo_calculo.py --resolver` mide además el diseño de todas las vigas.

## Cómo se verificó

- `crates/nervi-core/tests/vigas_continuas.rs`: viga de dos tramos con la envolvente de una viga apoyada y empotrada armada a mano (`wL²/8` en el apoyo central y cortante `5wL/8 - w d` a `d` de la cara de la columna, frente a `3wL/8` en el nudo sin columna).
- `tests/test_vigas_edificio.py` (5 pruebas). Las demandas salen de la envolvente por elemento y cada sección da **bit a bit** lo mismo que `aci318.elegir_barras` y `elegir_estribos` con esa demanda en todas las vigas del edificio de referencia del #73. El cortante cae entre las secciones críticas. En una viga continua de dos luces sobre tres columnas, el negativo central es el mayor, es simétrica y queda entre `wL²/12` y `wL²/8`. El modelo en cm da lo mismo que en m. Hay pruebas de errores y pendientes.
- **Comparación cruzada:** `python scripts/medir_diseno.py --comparar` contra la referencia de `main` dio igual (el pórtico plano usa `elegir_barras`, que ahora pasa por `CandidatasViga`); `tests/test_viga_rust.py` también en verde.
- `cargo fmt`, `cargo clippy -D warnings`, `cargo test -p nervi-core`, `ruff` y `pytest` en verde (837; la única que falla en este contenedor necesita PyVista, igual que en `main`).
- Banco de tiempos (mismo equipo de 4 núcleos, corridas intercaladas):

  | Medida | Antes | Ahora |
  |---|---|---|
  | Pórtico de referencia (`medir_diseno.py`, 130 barras): diseño | 2,11 a 2,28 s | 2,13 a 2,51 s (ruido del equipo; el recorrido es el mismo) |
  | Edificio de 20 pisos: diseño de las 4 400 vigas continuas | — | 2,25 s (2,98 s sin armar las candidatas una vez por viga) |

## Decisiones tomadas

- Cada nudo es un apoyo, también donde una viga apoya en otra o la cruza: ahí el modelo da el momento que corresponde y, si es positivo, no pide armadura superior. Así no hace falta adivinar qué viga sostiene a cuál.
- La sección crítica a `d` solo se corre en los extremos con brazo rígido (columna o muro): en un apoyo indirecto sobre otra viga no se cumplen las condiciones de §9.4.3.2.
- Para el cortante se toman `d` y `ρw` de la disposición más desfavorable de las tres del tramo, el mismo criterio conservador que en el pórtico plano.
- Las vigas usan el `f'c` de su material del modelo físico y el acero y los criterios de `diseno.json`.
- **Firma DCO:** Jerónimo Bareiro autorizó en el hilo del proyecto (14/12/2026, eligió «Sí, y firmá el PR por mí» en la tarjeta de la tanda 2b) que el agente agregue su `Signed-off-by` a los commits de este PR, con su correo `noreply` de GitHub (AGENTS.md §3.5).

## Documentación actualizada

- `docs/ESTADO.md`: viñeta nueva en *Qué funciona* y C5 al día.
- `docs/hoja-de-ruta.md`: C5 con la tanda 2b hecha.
- `docs/contrato-datos.md`: `vigas_continuas` (ampliación compatible).
- `docs/convenciones.md`: §Modelo de cálculo generado, vigas continuas del edificio.
- README y traducciones, `CONTRIBUTING.md`, `AGENTS.md` y sitio: no cambian, porque el usuario todavía no lo ve en la interfaz (U7).

## Pendiente y problemas conocidos

- Torsión de vigas (ACI 318-19 §22.7) y flexión en el plano horizontal (`My`): se avisan y no se verifican.
- Armadura de compresión en vigas: si no alcanza la simple, la sección no cumple (como en el pórtico plano).
- Largos de barras, cortes y anclajes: van con el modelo de armado (C10).
- Tanda 3: columnas biaxiales por tramo.
- Módulo de diseño según norma: queda pendiente la revisión de un ingeniero estructural (C7).

## Para quien siga

- La tanda 3 puede seguir el mismo patrón: un lote en Rust por columna física y tramo (`fisico` 4 ya tiene tramos, pandeo y recubrimiento), con los esfuerzos simultáneos de cada combinación (`res[comb].fuerzas_extremo`) en lugar de la envolvente.
