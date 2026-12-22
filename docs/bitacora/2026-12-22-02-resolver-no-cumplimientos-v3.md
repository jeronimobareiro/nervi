# 2026-12-22-02 · Resolver no cumplimientos v3 y Resolver todo (U7)

- **Agente:** Claude (Opus 5.5), Claude Code
- **Pedido por:** Jerónimo Bareiro
- **Rama / PR / commit:** `claude/project-thread-n2du8k`
- **Fase de la hoja de ruta:** U7, etapa *Dimensionamiento* del edificio

## Qué se pidió

Hacer más intuitiva y amigable la ventana *Resolver no cumplimientos*. La muestra v3 se aprobó el 22/12/2026 («Hacelo»). Después, al compararla con los programas comerciales, se sumó **Resolver todo** («Perfecto, ahora si hacelo»). Las dos muestras están en `/mnt/project-files/nervi/gui/dimensionamiento-edificio/v3/` (`todo/` para Resolver todo).

## Qué se hizo

- **Motor** (`nervi.design.soluciones`):
  - `preparar` y `probar` separan la prueba de cada candidata. Cada una trabaja sobre una copia del documento, así que se puede llamar fuera del hilo de la ventana. `proponer` da exactamente lo mismo que antes.
  - `recomendada` elige la menor sección que cumple. `grupos` agrupa lo que no cumple por lista y sección.
  - `resolver_todo` aplica la recomendada a cada grupo y dimensiona de nuevo después de cada cambio. Repite por rondas mientras algo cambie, saltea los grupos sin solución, avisa el avance y se puede detener. Trabaja sobre una copia.
  - `Proyecto.aplicar_resolver_todo` aplica el resultado en un solo Ctrl+Z y dimensiona de nuevo.
- **Ventana** (`nervi.gui.resolver`, que reemplaza la de `gui.diseno_edificio`):
  - Lista de problemas agrupados, con *Resueltos N de M* en la cabecera.
  - *Qué pasa* en palabras ("Las vigas V102, V104 y V106 no resisten el momento sobre sus apoyos…", "les falta más altura") y el detalle técnico desplegable. "Sin solución" reemplaza a "× —".
  - Miniplanta del piso: el grupo en `negativo` y, con la solución elegida, en `acento`; lo que dejaría de cumplir va a trazos.
  - Soluciones como tarjetas: sección nueva sobre la de antes, relación con barra, hormigón que suma y armadura, con la **recomendada** marcada y *A mano*. Se calculan en un hilo (`HiloSoluciones`) y aparecen a medida que salen ("Probando 2 de 3…"). Las partes pesadas en Rust ya liberan el GIL, así que la ventana sigue respondiendo.
  - El botón principal dice qué hace ("Aplicar 25×70 a V102, V104 y V106"). Al aplicar pasa al problema siguiente y deja la fila resuelta y un aviso con *Deshacer*. Al terminar muestra *Todo cumple*.
  - **Resolver todo** (`HiloResolverTodo`) muestra el avance por grupo, *Detener* (lo aplicado queda) y el resultado: "Se resolvieron 6 de 10", qué cambió y qué no tuvo solución. Tiene *Deshacer todo* y *Revisar los N que quedan*.

## Cómo se verificó

- `tests/test_soluciones_edificio.py` suma 4 pruebas:
  - la prueba por partes da lo mismo que `proponer`, y la recomendada es la correcta;
  - los grupos cubren todo lo que no cumple;
  - Resolver todo no toca el proyecto hasta aplicarlo, da **exactamente** el diseño que calculó y se deshace en un solo Ctrl+Z;
  - Resolver todo se detiene y, sin cambios, no deja nada en el historial.
- `tests/test_gui_dimensionamiento.py`:
  - flujo de un problema (textos, recomendada, botón, detalle, aplicar y Ctrl+Z);
  - pasar al problema siguiente, cancelar una búsqueda en curso y *Deshacer*;
  - Resolver todo, con su resultado y su Ctrl+Z;
  - *A mano*.
- Suite completa de Python, `ruff` y `mypy` en verde. El módulo nuevo no entra en la lista de deuda.
- Capturas reales de la ventana en los dos temas.

## Decisiones tomadas

- La recomendada es la de menor área (menos hormigón) entre las que cumplen; a igual área, la primera probada.
- Resolver todo trabaja sobre una copia y aplica el resultado de una vez: un solo Ctrl+Z para todo. Si se detiene, aplica lo hecho hasta ahí.
- Resolver todo no reintenta un grupo sin solución en las rondas siguientes, aunque otro cambio pudiera ayudarlo. Lo deja para revisar uno por uno.
- **Firma DCO:** sigue vigente la autorización escrita de Jerónimo Bareiro del 16/12/2026 («firmalo por mi») para firmar con su correo `noreply` de GitHub los commits de este trabajo (AGENTS.md §3.5).
- No cambia ningún módulo del `.nrv`.

## Documentación actualizada

- `docs/interfaz.md`: registro de la ventana con la v3 y Resolver todo.
- `docs/ESTADO.md`: estado de U7.

## Pendiente y problemas conocidos

- En un edificio grande, cada candidata tarda lo que un dimensionamiento entero (unos 5 s en el edificio de 6 vanos y 10 pisos). Ahora no bloquea la ventana, pero Resolver todo puede tardar minutos. Acelerar `columnas_tramos` en Rust es lo que más ayudaría.
- Solo se proponen tres aumentos fijos de sección rectangular; una circular se resuelve a mano.

## Para quien siga

- `nervi/gui/resolver.py` (ventana, tarjetas, miniplanta e hilos) y `nervi/design/soluciones.py` (`resolver_todo`).
