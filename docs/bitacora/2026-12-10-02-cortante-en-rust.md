# 2026-12-10-02 · Cortante de vigas en Rust (C5, tanda 2a)

- **Agente:** Claude (Opus 5.5)
- **Pedido por:** Jerónimo Bareiro
- **Rama / PR / commit:** `claude/project-thread-jue3st`
- **Fase de la hoja de ruta:** C5, dimensionamiento del edificio (#23), segunda tanda, primera parte

## Qué se pidió

Seguir C5 por tandas. La tanda 2 (vigas continuas) se partió en dos para que los PR queden chicos. Esta parte pasa a Rust el cortante de vigas, que seguía en Python, con los mismos resultados. Así las vigas continuas del edificio (2b) diseñan todas sus secciones en Rust.

## Qué se hizo

- `crates/nervi-core/src/diseno/cortante.rs`: `armadura_cortante`, `elegir_estribos` y `separacion_maxima`, genéricas sobre la norma (`MaterialCortante<N>`), con `ErrorCortante` (fyt excedido, sección insuficiente, ningún estribo cumple).
- `NormaHormigon` suma lo que cambia entre normas en cortante: `phi_cortante`, `fyt_max_cortante`, `raiz_fc_cortante`, `vc_con_estribos`, `vs_tope_seccion`, `coef_estribos_minimos`, `vc_sin_estribos`, `av_s_minima` y `separacion_maxima_estribos`. Cada método es una expresión entera de la norma para que el orden de las operaciones, y con él cada bit, sea el de antes. En `Aci318_19`, con los artículos citados (§21.2.1, §20.2.2.4, §22.5.3.1, §22.5.5.1 a y c, §22.5.5.1.1, §22.5.5.1.3, §22.5.1.2, §9.6.3.1, §9.6.3.4, §9.7.6.2.2).
- `nervi-py`: `viga_armadura_cortante`, `viga_elegir_estribos` y `viga_separacion_maxima`. Los errores salen como `ValueError((tipo, a, b))` y el mensaje lo arma Python, igual que antes.
- `nervi.design.aci318.cortante`: misma API y mensajes, el cálculo en Rust. `factor_tamano` y las constantes quedan en Python como referencia.

## Cómo se verificó

- `crates/nervi-core/tests/cortante.rs` (3 pruebas): viga de 300 × 500 mm con `f'c` = 28 MPa contra las expresiones de ACI 318-19 a mano (`Vc`, `Vs`, `Av/s`, mínimo, separación máxima, tope y estribos Ø10 c/150), sección sin estribos, separación máxima reducida y errores.
- **Comparación cruzada contra la versión anterior:** `tests/test_cortante_rust.py` compara bit a bit (por `repr`) con la copia de la versión en Python (`tests/_referencia_cortante_python.py`) 2 304 combinaciones de material, sección, cortante y cuantía, con tres juegos de estribos, incluidos los errores y sus mensajes. Además, el mismo barrido volcado a JSON antes y después dio idéntico.
- `python scripts/medir_diseno.py --comparar` contra la referencia de `main`: igual a la referencia.
- `cargo fmt`, `cargo clippy -D warnings`, `cargo test -p nervi-core`, `ruff` y `pytest` en verde (832; la única que falla en este contenedor necesita PyVista, igual que en `main`).
- Banco de tiempos (mismo equipo, corridas intercaladas):

  | Medida | Antes | Ahora |
  |---|---|---|
  | Pórtico de referencia (`medir_diseno.py`, 130 barras): diseño | 2,02 a 2,04 s | 1,98 a 2,15 s (el cortante pesa poco ahí) |
  | `elegir_estribos` (3 diámetros, 2 y 4 ramas), por llamada | 12,5 µs | 3,9 µs |

## Decisiones tomadas

- El contrato del diseño sigue en la versión 2: las funciones nuevas no cambian las existentes (como `condicion` en el contrato 3D). Subirlo habría cambiado la versión que se exporta en `nervi-resultados` sin necesidad.
- La validación de `fyt` sigue también en Python para conservar el mensaje exacto (con el valor como lo escribió quien llama).
- `Vu` vuelve con el mismo tipo con que se pasó (por ejemplo, entero), para que los resultados sean iguales también en su `repr`.
- **Firma DCO:** Jerónimo Bareiro autorizó por escrito en el hilo del proyecto (10/12/2026, «Osea, firmalo por mi») que el agente agregue su `Signed-off-by` a los commits de este PR, con su correo `noreply` de GitHub (AGENTS.md §3.5).

## Documentación actualizada

- `docs/ESTADO.md`: viñeta nueva en *Qué funciona* y C5 al día en *Fase actual* y *En curso*.
- `docs/hoja-de-ruta.md`: C5 con la tanda 2a hecha.
- `docs/contrato-datos.md`: funciones de cortante del contrato del diseño (ampliación compatible).
- `docs/normas.md`: lo que el trait `NormaHormigon` suma para cortante.
- README y traducciones, `CONTRIBUTING.md`, `AGENTS.md` y sitio: no cambian, porque no cambia lo que Nervi hace para el usuario.

## Pendiente y problemas conocidos

- Tanda 2b: vigas continuas por elemento físico del edificio, con flexión y cortante de todas las secciones en un solo lote en Rust.
- Tanda 3: columnas biaxiales por tramo.
- Módulo de diseño según norma: queda pendiente la revisión de un ingeniero estructural (C7).

## Para quien siga

- `tests/_referencia_cortante_python.py` es la versión anterior congelada; se puede borrar junto con su prueba cuando C7 cierre la revisión del cortante.
