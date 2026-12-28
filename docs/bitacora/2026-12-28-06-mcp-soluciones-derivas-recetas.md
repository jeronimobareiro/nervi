# 2026-12-28-06 · Más herramientas y recetas para el agente de IA

- **Agente:** Claude (Opus 5.5)
- **Pedido por:** Jerónimo Bareiro
- **Rama / PR / commit:** `claude/project-thread-w2bpxd`
- **Fase de la hoja de ruta:** línea transversal de integración con agentes de IA (etapa 6b)
- **Firma DCO:** la agrega Claude en nombre de Jerónimo Bareiro, con su correo `noreply` de GitHub, por su autorización escrita en el hilo del pedido ("Firmalo por mi y mergealo", 28/12/2026), según AGENTS.md §3.5.

## Qué se pidió

Sumarle al servidor MCP las propuestas 1 a 5 de la revisión del 28/12/2026, en un solo PR: soluciones para lo que no cumple, reacciones y derivas del edificio, las opciones del proyecto (normas, casos y claves válidas), el reparto de las losas y recetas (*prompts*) de MCP.

## Qué se hizo

- `python/nervi/ia/herramientas.py`, seis herramientas nuevas, todas sobre funciones del núcleo que ya usa la interfaz:
  - `reacciones_edificio(resultado?)`: reacciones de cada apoyo de la base (`Rx, Ry, Rz, Mx, My, Mz`) con su posición, en un caso o combinación con su suma, o la envolvente de las combinaciones con la combinación de cada extremo (`_core.extremos_por_valor`, en Rust, como la tabla *Reacciones*).
  - `derivas_edificio(resultado?)`: desplazamientos y derivas de cada piso con diafragma (`Resultados3D.derivas`) o su envolvente; con el segundo orden P-Δ prendido y una combinación, la comparación por piso de `nervi.amplificacion.pisos` (una llamada al motor en segundo orden, guardada hasta que cambie el edificio).
  - `reparto_losas(piso?, elemento?)`: área tributaria y fuerza por caso de cada viga y muro, totales con el equilibrio y avisos; con un elemento, sus tramos trapezoidales y fuerzas concentradas (`ModeloFisico.repartir_cargas`).
  - `proponer_soluciones(lista, elemento, juntos?)`: las secciones de *Resolver no cumplimientos* (`nervi.design.soluciones.preparar`, `probar` y `recomendada`) sobre una copia dimensionada, con la recomendada, lo que deja de cumplir y los parecidos que conviene cambiar juntos.
  - `aplicar_solucion(lista, elemento, b, h, juntos?, descripcion?)`: herramienta de edición que usa `soluciones.aplicar`; en el proyecto propio se aplica y se deshace, con la ventana queda como propuesta.
  - `opciones_proyecto`: normas de cada familia con la activa (`nervi.normas`), casos del edificio con su cita y los posibles, combinaciones vigentes y su origen, y los valores válidos y por defecto de `diseno.json`.
- `python/nervi/ia/recetas.py` (nuevo): cuatro recetas como funciones de Python (`revisar_proyecto`, `explicar_elemento`, `armar_edificio`, `auditar_dimensionamiento`); `servidor.py` las publica como *prompts* de MCP y las instrucciones del servidor nombran las herramientas nuevas.
- Pruebas: `tests/test_ia_edicion.py` (cinco nuevas) y `tests/test_ia.py` (recetas en el servidor).

## Cómo se verificó

- Cada herramienta se compara con la llamada directa al núcleo: reacciones y derivas iguales a `res[...].reacciones` y `res.derivas` (y la envolvente al máximo y mínimo sobre las combinaciones), P-Δ igual a `amplificacion.pisos`, reparto igual a `repartir_cargas`, soluciones iguales a `soluciones.proponer` sobre una copia dimensionada. Se comprueba que `proponer_soluciones` no toca el proyecto, que `aplicar_solucion` se deshace y que con la ventana deja una propuesta.
- Las recetas que lista el servidor son las de `nervi.ia.recetas`, con sus argumentos, y solo nombran herramientas que existen.
- `pytest` (sin las pruebas de la interfaz, que en este entorno no tienen Qt), `ruff check`, `ruff format --check` y `mypy` (sin errores fuera de `gui/`, que necesita PySide6).
- No hay cálculo nuevo: las herramientas arman pedidos y respuestas sobre el motor, así que el tiempo del pórtico de referencia no cambia.

## Decisiones tomadas

- `aplicar_solucion` se suma aunque la propuesta 1 hablaba solo de proponer: aplicar la sección a mano con `editar_edificio` obliga al agente a rehacer la lógica de tramos de columna de `soluciones.aplicar`, y es fácil equivocarse.
- Las herramientas de consulta del edificio siguen resolviendo en primer orden, como antes; el P-Δ se agrega solo en `derivas_edificio`, como comparación, sin cambiar lo que devuelven las demás.
- Las recetas no calculan ni cambian nada: solo ordenan herramientas, y las instrucciones repiten que cada número sale de Nervi.

## Documentación actualizada

- `docs/agentes-ia.md`: tablas de herramientas con las seis nuevas y tabla de recetas.
- `docs/ESTADO.md`: lo que hace ahora el servidor.
- `docs/hoja-de-ruta.md`: etapa 6b de la línea de IA, lo hecho el 28/12/2026 (sin cambiar prioridades).
- `docs/glosario.md`: «receta del agente».
- README y sitio no cambian: ya dicen que el agente consulta, arma, calcula y dimensiona.

## Pendiente y problemas conocidos

- Las reacciones no dicen qué columna o muro llega a cada apoyo (la tabla de la interfaz tampoco).
- Cuando entre el diseño de CIRSOC 201 y el de acero AISC (C9), `opciones_proyecto` los muestra solos como implementados, pero hará falta una herramienta de diseño de acero equivalente a `disenar_columnas`.

## Para quien siga

- Las propuestas que quedaron de la revisión (memoria PDF desde el agente, calcular una propuesta antes de aplicarla, selección del edificio y `mostrar_en_ventana`, planillas, espectro y armado barra por barra) siguen esperando que la persona las priorice.
