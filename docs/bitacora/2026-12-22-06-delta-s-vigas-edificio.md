# 2026-12-22-06 · δs en las vigas de los pisos desplazables

- **Agente:** Claude (Claude Code, Opus 5.6)
- **Pedido por:** Jerónimo Bareiro
- **Rama / PR / commit:** `claude/project-thread-6r1vf5`
- **Fase de la hoja de ruta:** tarea C5 (issue #177)

## Qué se pidió

Resolver el issue #177: en un piso desplazable, las columnas ya se diseñaban con los momentos de viento aumentados por `δs`, y las vigas que los equilibran no.

## Qué se hizo

- **Motor:** `Resultados3d::envolventes_amplificadas` (Rust, en paralelo por barra) rehace la envolvente de las barras pedidas con los casos laterales por `δs`, exacta por superposición. En Python, `Modelo3D.envolvente_amplificada`.
- **`nervi.design.estabilidad`** (nuevo): `EstabilidadEdificio`, que estaba dentro de `edificio.py`, y `DemandasVigas`, la envolvente con que se diseñan las vigas.
- `disenar_vigas` la usa para flexión y corte, avisa el `δs` de cada viga y agrega la verificación *Estabilidad del piso* cuando `δs` pasa de 1,5.
- El **editor de armado** (Idea 12) verifica contra la misma envolvente que el diseño.
- `disenar` calcula el índice de los pisos una sola vez para vigas y columnas.

## Cómo se verificó

- `tests/test_vigas_desplazables.py`:
  - la envolvente de cada viga, bit a bit, contra el edificio resuelto con los factores de viento ya multiplicados por `δs`;
  - el diseño y el editor de armado usan esos momentos;
  - sin viento, con un edificio rígido o con resultados P-Δ, la envolvente es la del análisis;
  - un piso demasiado flexible y los datos inválidos.
- `crates/nervi-core/tests/segundo_orden.rs`: la envolvente amplificada contra los factores multiplicados a mano.
- Batería completa de Python: 1016 pruebas pasaron. En Rust se corrió el archivo de segundo orden (12 de 12), `fmt` y `clippy`.
- **Tiempos** (edificio de 20 pisos, 4 400 vigas, 4 núcleos, una corrida):

| Caso | Antes | Después |
|---|---|---|
| Sin viento (2 combinaciones), diseño de vigas | 2,82 s | 2,83 s |
| Con viento (10 combinaciones), envolvente con `δs` | no existía | 1,61 s |
| Con viento, diseño de vigas | 3,20 s | 3,17 s |

En ese edificio con viento, 3 960 vigas están en pisos desplazables y 440 no cumplen, porque `Q` llega a 0,355 y `δs` pasa de 1,5.

## Decisiones tomadas

- **Se amplifica el caso lateral completo en la barra**, no solo los momentos de extremo: así cortes y momentos siguen en equilibrio.
- **`Q` es el mayor de los dos pisos que llegan al nudo**, y `δs` se aplica aunque sus columnas no sean esbeltas. Las dos cosas, del lado seguro.
- **Con resultados P-Δ no se amplifica**, para no contar dos veces el segundo orden.
- El artículo §6.6.4.6.3 y el límite `δs ≤ 1,5` están citados sin cotejar con la norma.
- **Firma DCO:** Jerónimo Bareiro autorizó por escrito, en el hilo del proyecto el 22/12/2026 (eligió «Firmá ese PR» para el PR de `δs` en las vigas), que el agente agregue su firma `Signed-off-by` al commit de este PR, con su correo `noreply` de GitHub (AGENTS.md §3.5).

## Documentación actualizada

- `docs/ESTADO.md`, `docs/hoja-de-ruta.md` (C5 y C6), `docs/convenciones.md` y `docs/contrato-datos.md`.
- README, `CONTRIBUTING.md` y `AGENTS.md` no cambian: no hay reglas nuevas ni cambia lo que describen.

## Pendiente y problemas conocidos

- Los muros y las fundaciones, que todavía no se diseñan, también tendrán que llevar `δs`.
- Si las columnas se diseñan con resultados P-Δ, `δs` se suma igual y cuenta dos veces el segundo orden, del lado seguro. La aplicación no lo hace: usa siempre el análisis lineal.
- Falta la revisión de un ingeniero estructural (C7).

## Para quien siga

- La clasificación de los pisos está en `nervi.design.estabilidad`.
