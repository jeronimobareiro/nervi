# 2026-12-23-13 · P-Δ desde la ventana del edificio (C6 en la interfaz)

- **Agente:** Claude (Claude Code, Opus 5.5)
- **Pedido por:** Jerónimo Bareiro
- **Rama / PR / commit:** `claude/project-thread-bdiesf`
- **Fase de la hoja de ruta:** Fase 2b, C6 en la interfaz (issue #19)

## Qué se pidió

Un control en la etapa Cálculo para prender el análisis P-Δ que ya hacía el motor y ver cuánto cambian los resultados respecto del primer orden. Primero una muestra en los dos temas, aprobada el 23/12/2026 (`gui/p-delta/` de la carpeta del proyecto), siguiendo la guía de usabilidad.

## Qué se hizo

- **Motor y puente** (`crates/nervi-py/src/segundo_orden.rs`): `pdelta_3d` acepta `grupos` y devuelve la envolvente P-Δ de cada grupo (ELU, ELS), con `envolventes_de` sobre las combinaciones ya resueltas. En `nervi_core::espacial::segundo_orden`, un GDL cargado que queda sin rigidez con la matriz geométrica pasa a ser `Inestabilidad` (antes salía como carga sin rigidez, con un mensaje engañoso).
- **`Modelo3D.resolver(..., segundo_orden=True)`**: valen los `grupos` y la misma llamada superpone las combinaciones en primer orden, con su envolvente y sus grupos, en `Resultados3D.primer_orden`.
- **`nervi.amplificacion`** (nuevo, sin Qt): amplificación del `|M| máx.` por elemento y de la deriva por piso, la mayor del cálculo y la estimación `1/(1 - Q)` con el índice de estabilidad.
- **Proyecto:** `segundo_orden` y `poner_segundo_orden` (un Ctrl+Z, deja los resultados vencidos), `primer_orden_edificio` (lo que se ve, en primer orden), «· P-Δ» en el rótulo de combinaciones y envolventes, y aviso con el nombre de la combinación cuando pasa la carga crítica. El dimensionamiento y la memoria usan el primer orden.
- **Formato:** `edificio` 3 con `analisis.segundo_orden` (`nervi.formato.edificio`), migración `edificio_2_a_3` sin cambios y referencia `tests/datos/nrv/edificio-v3.nrv`.
- **Interfaz:** botón `p_delta` en la barra de Cálculo (solo en edificios), fila *P-Δ* en el estado del árbol, columna *Ampl. |M| P-Δ*, pestaña *Segundo orden* y sección *Segundo orden · 1.er orden → P-Δ* en Propiedades. Pasar la carga crítica se avisa como cualquier error del cálculo (`docs/interfaz.md` §3.1). Con la ventana angosta, la fila de Cálculo acerca sus controles para que el botón nuevo no suba el ancho mínimo (error E1).
- `scripts/medir_modelo_calculo.py --resolver` mide también el P-Δ como lo pide la ventana.

## Cómo se verificó

- `crates/nervi-core/tests/segundo_orden.rs`: muy por encima de la crítica (2 a 100 veces) sigue siendo `Inestabilidad`.
- `tests/test_segundo_orden.py`: la envolvente de un grupo en segundo orden es la de solo sus combinaciones P-Δ, y `primer_orden` es bit a bit el análisis lineal (desplazamientos, reacciones, fuerzas de extremo, diagramas y envolventes por grupo).
- `tests/test_segundo_orden_edificio.py`: la opción se guarda y se deshace, el diseño del edificio da lo mismo con P-Δ prendido, el P-Δ de cada piso coincide con `1/(1 - Q)` al 0,5 % y una carga 400 veces D avisa la combinación.
- `tests/test_gui_segundo_orden.py`: botón, deshacer, estado del árbol, tablas, Propiedades y aviso en la barra de estado. `tests/test_formato_compatibilidad.py`: `edificio-v3.nrv` y la migración desde la versión 2.
- **El análisis lineal no cambió:** `medir_diseno.py --comparar` contra la versión anterior da lo mismo (tolerancia 1e-12).
- **Tiempos** (4 núcleos, una corrida; diferencias de pocos centésimos son ruido):

| Caso | Antes | Después |
|---|---|---|
| Pórtico de referencia, diseño (`medir_diseno.py`) | 2,89 s | 2,97 s |
| Edificio de 20 pisos (6 820 barras), resolver D, L y 2 combinaciones | 0,507 s | 0,572 s |
| Ídem, P-Δ de 2 combinaciones (ahora con su primer orden) | 0,796 s | 0,926 s |
| Ídem, P-Δ como en la ventana (envolvente, grupo y primer orden) | no existía | 1,178 s |

  El P-Δ sube unos 0,13 s porque la misma llamada superpone también las combinaciones en primer orden; antes, compararlas pedía otro `resolver` lineal con envolvente (0,66 s).
- Capturas de lo implementado en la carpeta del proyecto, `gui/p-delta/implementada-*.png`.

## Decisiones tomadas

- **El dimensionamiento y la memoria siguen sobre el análisis lineal** y amplifican con `δs` (ACI 318-19 §6.6.4.6): sumarles el P-Δ contaría el efecto dos veces. Lo aprobó Jerónimo con la muestra. Usar el P-Δ en el diseño (§6.7, con `δs = 1`) sería otro paso.
- **El primer orden sale de la misma llamada** que el P-Δ, sin un análisis lineal aparte: la ventana compara sin calcular dos veces.
- **Un caso suelto es siempre lineal**: el rótulo «· P-Δ» y la comparación van solo en combinaciones y envolventes.
- **`1/(1 - Q)` con las inercias del modelo**, las mismas del P-Δ, para que la comparación sea pareja. El dimensionamiento usa las inercias reducidas de §6.6.3.1.1.
- **Contrato de segundo orden sin subir la versión:** `grupos` es opcional y sin él todo sigue igual.
- **Numeración:** el número de esta entrada y la versión 3 del módulo `edificio` los asignó el coordinador del proyecto.

## Documentación actualizada

- `docs/ESTADO.md`, `README.md` y sus traducciones, `docs/convenciones.md` §Segundo orden, `docs/contrato-datos.md`, `docs/formato-nrv.md` §4g, `docs/interfaz.md` (zonas 2, 5, 7 y 8 y su registro), `docs/iconos.md` y la lámina de íconos (`p_delta` en uso), `docs/glosario.md` (primer orden, amplificación) y `tests/datos/nrv/README.md`.
- La hoja de ruta (C6, #19) y *Próximos pasos* de `ESTADO.md` los cambia quien mantiene el proyecto. `CONTRIBUTING.md`, `AGENTS.md` y el sitio no cambian: no hay reglas nuevas y el sitio no detalla la etapa Cálculo.

## Pendiente y problemas conocidos

- La carga crítica y las formas de pandeo todavía no están en la ventana.
- La memoria no tiene un capítulo de segundo orden.
- El pórtico plano no tiene P-Δ.
- Falta la revisión de un ingeniero estructural.

## Para quien siga

- La comparación está en `nervi.amplificacion`; la ventana la lee en `PanelResultadosEdificio._comparacion` y `_recargar_segundo_orden`.
