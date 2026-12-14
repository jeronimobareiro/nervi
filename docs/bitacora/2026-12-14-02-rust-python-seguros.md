# 2026-12-14-02 · Rust y Python seguros: lints, correcciones y deuda

- **Agente:** Claude (Opus 5.5)
- **Pedido por:** Jerónimo Bareiro
- **Rama / PR / commit:** `claude/project-thread-esedjk`
- **Fase de la hoja de ruta:** transversal (estándares de código, especificación §8)
- **Firma DCO:** Jerónimo Bareiro autorizó por escrito, en el hilo del proyecto el 14/12/2026 ("Firmalos por mi"), que el agente agregue su `Signed-off-by` con su correo `noreply` de GitHub a los commits de este trabajo (AGENTS.md §3.5).

## Qué se pidió

Fijar en el repositorio el criterio de usar Rust y Python de la forma óptima de cada lenguaje para evitar errores, sin artificios que simplifiquen el código a costa de las garantías por las que se eligieron: lints automáticos en la CI, correcciones de lo trivial y documentación del criterio.

## Qué se hizo

- **Rust:** `[workspace.lints]` en `Cargo.toml`, heredados por `nervi-core` y `nervi-py` con `[lints] workspace = true`: `unsafe_code = "forbid"` y, en clippy, `unwrap_used`, `expect_used`, `panic`, `todo`, `unimplemented`, `dbg_macro`, `cast_possible_truncation`, `cast_sign_loss`, `cast_possible_wrap` y `rc_buffer` como `deny`. `clippy.toml` habilita `unwrap`/`expect`/`panic` en `#[cfg(test)]`, y cada archivo de `crates/nervi-core/tests/` lo habilita en su encabezado.
- Módulo nuevo `nervi_core::numeros` con `piso_i64` y `piso_usize`: las conversiones de coma flotante a entero (celdas de grilla en `planta`, `idealizacion` y `enganche`, clave de memoria en `diseno::viga`) pasan por ahí, con su comportamiento en los extremos escrito y probado; dan lo mismo que el `as` de antes.
- `IndiceEnganche::nuevo` devuelve `Result`: con más de `u32::MAX` puntos o segmentos da `ModeloInvalido` en vez de recortar los índices `u32` en silencio. `nervi-py` lo pasa a `ValueError`.
- `losas`: los dos `expect` sobre invariantes (lado cubierto, apoyo del grupo) pasan a `let … else` con el motivo comentado.
- `nervi-py`: índices de NumPy con `usize::try_from` (`nudo_de_barra`, mismo mensaje que antes para los negativos) y salidas con `indice_i64` (`i64::try_from`, error de Python si no entra); `codigo_tipo` da el tipo de barra como entero sin pasar por `f64`.
- **Al unir main con la tanda 2b de C5** (vigas continuas, entrada 2026-12-14-01, que llegó en paralelo): la clave de memoria de `CandidatasViga` usa `piso_i64`; el `expect` de `viga_continua::cortante_de_diseno` pasa a considerar la única estación cuando la barra tiene una sola (antes ahí se caía el programa; en todo lo demás da lo mismo); `rangos` de `nervi-py` valida los desplazamientos con `usize::try_from` (mismos mensajes). `nervi.design.edificio` entra a las listas de deuda de ANN y mypy (el error de mypy es un falso positivo por `*datos` en `Estribos(*datos, requerido=…)`).
- **Python:** `ruff` suma BLE, S102, S307, S110, S112, PGH, PLW0603 y ANN (no en `tests/`). Las tres lecturas de la versión instalada atrapan `PackageNotFoundError` en vez de `Exception`. Los bordes que muestran el error (consola de Python, panel de diseño, visor 3D, canal del agente, prueba de la GUI en hilo) quedan con `# noqa: BLE001` y su motivo; la consola, con `# noqa: S102`.
- `mypy` 2.3.1 en la CI (trabajo de Python 3.13) con `[tool.mypy]` en `pyproject.toml` y en las dependencias `dev`.
- Listas de deuda en `pyproject.toml`: 67 archivos sin anotar (ANN) y 53 módulos con errores de mypy (`ignore_errors`).

## Cómo se verificó

- `cargo fmt --all -- --check`, `cargo clippy --workspace --all-targets -- -D warnings` y `cargo test -p nervi-core`: en verde (con pruebas nuevas de `numeros`).
- `ruff check` y `ruff format --check` sobre `python tests examples scripts`, y `mypy`: en verde.
- `pytest` completo con `maturin develop --release`: 847 pruebas en verde.
- Exactitud: `python scripts/medir_diseno.py --guardar` en `main` y `--comparar` en la rama: "igual a la referencia" (tolerancia por defecto, 1e-12). `medir_enganche.py`: 300 consultas iguales al recorrido completo; `medir_reparto.py`: equilibrio exacto en los 3 casos.
- Después de unir main: `medir_diseno.py --comparar` contra el nuevo `main`, igual a la referencia; las 420 vigas continuas de un edificio de 6 × 6 vanos y 5 pisos dan un resultado idéntico carácter por carácter (`repr`) al de `main`, en 0,21 s contra 0,20 s.
- Tiempos (mismo equipo, `main` contra la rama, cinco corridas alternadas; el equipo es ruidoso, ±10 %): pórtico de referencia, diseño con mediana 2,25 s contra 2,26 s (mejor 2,08 s contra 2,18 s), análisis 0,004 s en los dos; enganche, índice 6,7 ms contra 6,7 ms y consulta 1,9 µs contra 1,8 µs (mejores); reparto 0,024 s contra 0,026 s; modelo de cálculo 0,159 s contra 0,152 s (mejores). Sin diferencias fuera del ruido.

## Decisiones tomadas

- `cast_precision_loss` (`usize as f64`) no se prohíbe: es exacto hasta 2⁵³ y se usa en todo el motor.
- `clippy::indexing_slicing` no se activa: son unas 2 800 indexaciones, casi todas sobre índices validados, y la regla no lo pide (anotado en `ESTADO.md`).
- `piso_i64`/`piso_usize` mantienen la saturación del `as` en vez de devolver error, para no cambiar ningún resultado (regla de exactitud); en las grillas un valor saturado solo junta celdas.
- mypy con versión fija, para que una versión nueva no rompa la CI sin que nadie lo decida.
- Lo existente que no cumple queda en listas que solo se achican, en vez de desactivar las reglas.

## Documentación actualizada

- `CONTRIBUTING.md`: regla 11 y sección nueva §Rust y Python seguros; `mypy` en la lista de comandos.
- `AGENTS.md`: regla en §2 y `mypy` en la lista de comandos.
- `.github/pull_request_template.md`: punto de la lista de control.
- `docs/especificacion-tecnica.md` §8: qué controlan los lints.
- `docs/ESTADO.md`: estado de la regla y §Deuda de Rust y Python seguros.
- README, sitio y hoja de ruta: no cambia lo que Nervi hace ni el estado de una fase.

## Pendiente y problemas conocidos

- Achicar las listas de deuda de ANN y mypy de `pyproject.toml`.
- `nervi.gui.estilo.aplicar` sigue con estado global (`global`), con `noqa` hasta una tarea propia.

## Para quien siga

- Leé `CONTRIBUTING.md` §Rust y Python seguros. Si tocás un archivo de las listas de deuda de `pyproject.toml`, anotalo entero, dejalo sin errores de mypy y sacalo de la lista.
