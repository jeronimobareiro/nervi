# 2026-12-22-16 · Resultados en la planta y envolvente primero

- **Agente:** Claude (Opus 5.6)
- **Pedido por:** Jerónimo Bareiro
- **Rama / PR / commit:** `claude/project-thread-cvdtix`
- **Fase de la hoja de ruta:** línea Interfaz; sexta de siete tandas de la revisión de usabilidad del 22/12/2026

## Qué se pidió

La propuesta H de la maqueta aprobada: ver los diagramas en la planta, empezar por la envolvente ELU, saber qué combinación gobierna y leer nombres cortos y coma decimal en los resultados.

## Qué se hizo

- `nervi_core::espacial::resumen` (nuevo, Rust): extremos de cada elemento físico y de cada nudo sobre las combinaciones, con la combinación que da cada uno. `ModeloCalculo.resumen`, que recorría las estaciones con `numpy`, pasa a usarlo.
- `resolver_portico_3d(grupos=)` y `Resultados3d::envolventes_de`: una envolvente por grupo de combinaciones, para no mezclar resistencia con servicio.
- `nervi/envolvente.py` (nuevo) y `Proyecto.envolventes_edificio`, `envolvente_edificio`, `rotulo_resultado`. Calcular un edificio deja siempre la envolvente y dimensionar ya no resuelve de nuevo.
- `gui/diagramas_planta.py` (nuevo): M, V, N y δ sobre la planta, con el lado traccionado de P10.
- `gui/escena3d.py`: la envolvente también en 3D y en el pórtico de frente.
- `gui/resultados_edificio.py`: columna *Gobierna*, máximos y mínimos por nudo y por piso, ayuda con la combinación de cada número, coma decimal.
- `gui/etapas.py`, `gui/arbol.py`, `gui/ventana.py`: nombres cortos en el árbol, la etiqueta del visor y el buscador; Cálculo abre en la planta.
- **Corregido** al unir main con las cargas en planta (U19): con una carga a la vista, las cotas y la leyenda de la planta quedaban en negrita (`edificio._rotulo` no devolvía la letra).

## Cómo se verificó

- Resultados iguales bit a bit: `resumen` nuevo contra el anterior en 6 820 barras, y la envolvente optimizada contra la anterior (misma suma de verificación de todos sus arreglos).
- Edificio de ejemplo: V101 da −40,44 / 33,01 / −56,97 kN·m y 50,90 kN, y V102 da −57,03 / 33,01 / −40,38 kN·m y 50,93 kN; gobierna 1,2 D + 1,6 L. Son los valores de la maqueta.
- `tests/test_gui_resultados_planta.py` (nuevo) y casos nuevos en `tests/test_envolvente_3d.py`, `tests/test_edificio_calculo.py` y `crates/nervi-core/tests/envolvente_3d.rs`.
- `cargo fmt`, `clippy` y `test`, suite completa de Python, `ruff` y `mypy`.

### Tiempos (10 × 10 vanos, 20 pisos, 6 820 barras, 7 combinaciones, 4 núcleos)

| | Antes | Después |
|---|---|---|
| Calcular sin envolvente | 0,94 s | 0,88 s (sin cambios; variación de la medición) |
| Calcular con envolvente | 1,58 s | 1,10 s |
| Extremos de las vigas en todas las combinaciones | 70 a 87 ms (`numpy`) | 10 a 12 ms |
| Extremos de las columnas | 26 a 31 ms (`numpy`) | 6 a 8 ms |

La envolvente se acelera porque cada caso se evalúa una vez por estación y se reutiliza en todas las combinaciones, con las mismas operaciones en el mismo orden. Calcular pasa a incluirla: cuesta unos 0,2 s más en este edificio y se ahorra la segunda resolución al dimensionar.

## Decisiones tomadas

- El valor de un apoyo en la envolvente es el más negativo: el positivo, si lo hay, queda en M⁺ máx. Así ninguno de los dos se pierde.
- Se conserva M⁻ máx., que la maqueta no tenía: en una viga con columnas intermedias el mayor momento negativo no está en ningún extremo. Por lo mismo, columnas y muros suman N máx. (tracción).
- Los diagramas usan los colores de signo de las demás vistas (la maqueta los pintaba de un solo color): P10.
- Una envolvente no tiene deformada; el botón δ se apaga y su ayuda dice por qué.
- El axil se escribe en columnas y muros, no en las vigas: con el diafragma rígido el de las vigas es casi nulo.
- En un pórtico de frente, la envolvente deja afuera las barras oblicuas a su plano, como la memoria: su esfuerzo en el plano no sale de las envolventes de cada componente.
- Firma DCO: el 23/12/2026 a las 13:22 UTC, Jerónimo Bareiro autorizó por escrito, en la tarjeta del hilo, que el agente firme en su nombre las tandas 2 a 7 («Firmá esta y las cinco que faltan») (`AGENTS.md` §3.5). Se firmó como `Jerónimo Bareiro <345933350+bareirojero@users.noreply.github.com>`.

## Documentación actualizada

- `docs/interfaz.md`, `docs/diseno-interfaz.md`, `docs/convenciones.md`, `docs/contrato-datos.md`, `docs/ESTADO.md`. README, sitio y hoja de ruta no cambian.

## Pendiente y problemas conocidos

- La planta tarda unos 0,75 s en pintarse en el edificio de 20 pisos medido, con o sin diagrama: `EstadoEdificio.modelo()` vuelve a leer el modelo físico entero en cada pintado. Es anterior a este cambio.
- El dimensionamiento sigue usando la envolvente de todas las combinaciones, también las propias de servicio. No se cambió en esta tanda.
- Falta una tanda: pantalla de inicio.

## Para quien siga

- Para mostrar un resultado del edificio se pide primero `Proyecto.envolvente_edificio()` y, si es `None`, `resultado_edificio()`; solo uno de los dos existe a la vez.
- Los nombres internos de las combinaciones no cambian: los cortos salen de `Proyecto.rotulos_combinacion`.
