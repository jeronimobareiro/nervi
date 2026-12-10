# 2026-12-08-03 · Condicionamiento del sistema de ecuaciones

- **Agente:** Claude (Opus 5.5)
- **Pedido por:** Jerónimo Bareiro
- **Rama / PR / commit:** `claude/project-thread-rnt5pv`
- **Fase de la hoja de ruta:** transversal al motor (robustez de `nervi-core`, paso 1 del diagnóstico del 08/12/2026); toca la verificación del pórtico espacial (#15)

## Qué se pidió

Primer paso del diagnóstico de robustez de `nervi-core`: que el solver no pierda exactitud ni confunda una matriz mal condicionada con un mecanismo, y que la biela funcione en milímetros.

## Qué se hizo

- Módulo nuevo `crates/nervi-core/src/solucion.rs` con `resolver_sistema`, que reemplaza al de `analisis.rs` y usan el pórtico plano, el espacial y el modal:
  - Cholesky disperso como antes. Si falla, mecanismo con su diagnóstico, como antes.
  - **Número de condición** `κ` de la matriz escalada por su diagonal (`Â = S K S`, el mismo escalado de Jacobi del diagnóstico de mecanismos), con `‖Â⁻¹‖₁` estimado por el método de Hager y Higham (Higham, *Accuracy and Stability of Numerical Algorithms*, 2.ª ed., §15.3). No depende de las unidades. Reemplaza al control anterior `max|u| · max(K_ii) / max|F| > 1e12`, que mezclaba traslaciones con giros.
  - `κ ≥ 1e15`: singular al redondeo, sigue siendo mecanismo. `1e12 ≤ κ < 1e15`: error nuevo `ErrorNervi::MalCondicionada { condicion }`, con un mensaje que explica la causa probable (rigideces exageradas) y qué hacer. El límite `1e12` es el mismo del control anterior.
  - **Refinamiento iterativo** `U ← U + K⁻¹ (F - K U)` con el residuo calculado con el doble de precisión (`Dot2` de Ogita, Rump y Oishi, con el producto exacto de Dekker, sin depender de que el procesador tenga FMA). Corta cuando la corrección ya no cambia `U` en doble precisión (`64 κ δ ≤ 1`) o deja de achicarse. El estimador y la primera pasada van en paralelo (`rayon::join`); los dos son deterministas.
- `Resultados.condicion` (plano), `Resultados3d.condicion` y `ResultadosModal3d.condicion` en Rust; clave `condicion` en la salida de `resolver_portico_2d`, `resolver_portico_3d` y `resolver_modal_3d`; atributo `condicion` en `nervi.Resultados`, `nervi.Resultados3D` y `nervi.ResultadosModal3D`.
- `nervi.CondicionamientoError` (subclase de `RuntimeError`, con el atributo `condicion`). `Proyecto.calcular` lo deja como aviso de error y la ventana lo muestra con el mismo mecanismo que los errores de cálculo (`_error_calculo`, barra de estado y revisión): no hay mecanismo visual nuevo.
- **Biela en mm** (problema conocido de la entrada 2026-12-02-01): la condensación estática (`elemento.rs` y `espacial/elemento.rs`) deja en cero exacto los términos que se anulan (resto menor que `64 ε` por el tamaño de los términos restados). Antes, el giro de torsión del extremo `i` de una biela quedaba con un resto de redondeo que en mm parecía una rigidez y hacía fallar el Cholesky.
- `verification/espacial/mgz-5-4-cercha-espacial-mm.toml`: la cercha del ejemplo 5.4 en kN y mm, las unidades del libro.
- `crates/nervi-core/tests/condicionamiento.rs`: voladizo de dos tramos con rigideces distintas contra su solución cerrada, independencia de las unidades (m y mm), mal condicionamiento frente a mecanismo y biela en mm.
- `memoria/dibujo.py`: en el diagrama de la memoria, un valor del orden del redondeo (menos de `1e-12` del máximo) no cuenta como parte positiva o negativa.
- `tests/test_edificio_calculo.py`: la comparación de las reacciones de los resortes compara en relativo un momento torsor nulo por simetría (`3,6e-31` frente a `3,8e-31`, puro redondeo). Se le sumó una tolerancia absoluta de `1e-15` por la mayor reacción; la relativa (`1e-9`) no cambió.

## Cómo se verificó

- `cargo fmt`, `cargo clippy -D warnings`, `cargo test -p nervi-core` (todas en verde, con las 4 pruebas nuevas), `ruff` y `pytest` (764 pruebas en verde).
- Voladizo de dos tramos, error relativo de la flecha y el giro de la punta frente a la solución cerrada:

  | Contraste de rigidez | Antes | Ahora |
  |---|---|---|
  | 1 | 1,8e-15 | 0 |
  | 10⁴ | 2,1e-11 | 1,4e-16 |
  | 10⁸ | 8,5e-8 | 1,4e-16 |
  | 10⁹ | 4,4e-7 | 1,4e-16 |

- Edificio de 3 × 3 vanos y 5 pisos con vigas `k` veces más rígidas que las columnas: hasta `k = 10⁸` (`κ ≈ 4e11`) se resuelve; con `k = 10⁹` a `10¹¹` da `MalCondicionada` (antes, "mecanismo" desde `10¹²` y resultados con error creciente antes de eso); con `10¹²` o más, mecanismo.
- La prueba de la biela en mm y el caso `.toml` en mm fallan con el código anterior ("la matriz de rigidez no es definida positiva") y pasan ahora.
- **Comparación cruzada contra la versión anterior** (`origin/main` en 6de2c98): todos los casos de `verification/` y los edificios de 4 × 4 vanos y 3 pisos y de 10 × 10 vanos y 20 pisos de `scripts/medir_modelo_calculo.py` (casos, combinaciones, diagramas y periodos modales). Diferencia máxima, relativa a la mayor magnitud del mismo tipo en el caso: 4e-14 en desplazamientos, 1e-15 en esfuerzos y 3e-15 en periodos. En las cerchas, los cortantes y momentos que antes eran restos de redondeo (del orden de 1e-14) ahora son cero exacto.
- `python scripts/medir_diseno.py --comparar antes.json` (tolerancia 1e-12): igual a la referencia.
- Banco de tiempos (mismo equipo, corridas intercaladas con la versión anterior):

  | Modelo | Antes | Ahora |
  |---|---|---|
  | Pórtico de referencia (`medir_diseno.py`, 130 barras): diseño | 3,18 a 3,69 s | 3,01 a 3,43 s |
  | Edificio de 20 pisos (`medir_modelo_calculo.py --resolver`): resolver | 0,55 a 0,68 s | 0,58 a 0,67 s |
  | Mismo edificio: modal de 12 modos | 0,69 a 0,84 s | 0,73 a 0,89 s |
  | Pórtico espacial sin diafragmas, 6 820 barras, 3 casos (Rust) | 0,37 a 0,42 s | 0,44 a 0,46 s |
  | Pórtico espacial sin diafragmas, 29 440 barras, 3 casos (Rust) | 3,03 a 3,19 s | 3,35 a 3,59 s |

## Decisiones tomadas

- El refinamiento cambia las últimas cifras de todos los resultados: es más exacto, no menos. La regla de exactitud se cumple con la comparación cruzada (1e-12).
- Se estima `κ` con Hager y Higham (como `dpocon` de LAPACK) en vez de un cociente de una sola solución, que es una cota inferior y puede no ver el problema si las cargas no lo excitan. Cuesta unas pocas sustituciones con la factorización ya hecha.
- El límite de error es `κ ≥ 1e12`, igual al control de flexibilidad anterior, aunque con el refinamiento los desplazamientos salen exactos hasta `κ ≈ 1e15`: los esfuerzos de las barras más rígidas salen de diferencias de desplazamientos y perderían unas `log10 κ` cifras.
- Por debajo de `1e12` no se avisa nada: el número queda en `Resultados.condicion`. Mostrarlo en la interfaz sería un mecanismo visual nuevo y, según la regla del 03/12/2026, primero hay que consultarlo.

- **Firma DCO:** Jerónimo Bareiro autorizó por escrito en el hilo del proyecto (09/12/2026, «Firmalos a mi nombre y pushealos») que el agente agregue su `Signed-off-by` a los commits de este PR, con su correo `noreply` de GitHub (AGENTS.md §3.5).

## Documentación actualizada

- `docs/ESTADO.md`: viñeta nueva en *Qué funciona*, la biela en mm deja de figurar como pendiente.
- `docs/contrato-datos.md`: clave `condicion` en las salidas del plano, del espacial y de la dinámica, y `nervi.CondicionamientoError` en la tabla de errores (agregados compatibles, sin cambio de versión, como los atributos de `MecanismoError`).
- `docs/glosario.md`: número de condición, mal condicionada y refinamiento iterativo.
- README, `CONTRIBUTING.md`, `AGENTS.md`, hoja de ruta y sitio: no cambian, porque no cambia lo que Nervi hace para el usuario ni cómo se trabaja.

## Pendiente y problemas conocidos

- El costo extra (de 0 a 20 % en el análisis según el modelo, en los edificios con diafragma no se nota) viene de las sustituciones del estimador. Se puede bajar si `faer` resuelve varias columnas a la vez más rápido o con un estimador por bloques (Higham y Tisseur, 2000).
- El análisis modal por Lanczos usa su propia factorización: tiene el control de condición, pero sus vectores no se refinan.
- Avisar en la interfaz cuando `condicion` es alta (por ejemplo `≥ 1e8`) queda para consultar con quien mantiene el proyecto, con una muestra antes.
- En la vista 2D y 3D de la interfaz, el diagrama sigue tratando como positivo o negativo cualquier valor distinto de cero; no hizo falta tocarlo para las pruebas.

## Para quien siga

- Pasos 2 y 3 del diagnóstico: pruebas de propiedades (`proptest`) y fuzzing del motor; cobertura y banco de tiempos en el CI. Las pruebas de `condicionamiento.rs` son una buena base para las propiedades (unidades, contraste de rigideces).
