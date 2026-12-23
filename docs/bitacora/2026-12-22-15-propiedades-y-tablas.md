# 2026-12-22-15 · Propiedades con unidades y tablas que siguen a la elección

- **Agente:** Claude (Opus 5.6)
- **Pedido por:** Jerónimo Bareiro
- **Rama / PR / commit:** `claude/project-thread-cvdtix`
- **Fase de la hoja de ruta:** línea Interfaz; quinta de siete tandas de la revisión de usabilidad del 22/12/2026

## Qué se pidió

Las propuestas E (Propiedades) y F (tablas) de la maqueta aprobada.

## Qué se hizo

- `gui/cruces.py` (nuevo): nombre de un punto por el cruce de dos ejes y el punto de un cruce.
- `planilla.py` (nuevo): escribe `.xlsx` con la biblioteca estándar, sin dependencias.
- `gui/edificio.py`: columnas *Inicio*, *Fin* y *Ubicación* en lugar de las coordenadas sueltas; *Largo*, *b × h* y *Piso* calculados; unidad en cada valor; `FiltroElementos`; `TablasEdificio` con *Más ▾* y la pestaña que sigue a la elección.
- `gui/resultados_edificio.py`: Vigas, Columnas y Muros como pestañas de primer nivel.
- `gui/ventana.py` y `gui/paneles.py`: ícono del filtro en el título del árbol, *Exportar tablas a planilla*.
- **Corregido:** las tablas y Propiedades mostraban los números con seis cifras también al editar, y confirmar un campo sin cambiarlo podía redondear el valor guardado. Ahora se edita el valor completo. Al unir main con las cargas en planta (U19) se extendió a su tabla y a los contornos de losas y huecos.

## Cómo se verificó

- `tests/test_planilla.py` y `tests/test_gui_tablas_edificio.py` (nuevos). La planilla se abrió además con LibreOffice.
- Se adaptaron las pruebas que leían los títulos y el punto decimal anteriores.
- Suite completa, `ruff` y `mypy`. No cambia ningún cálculo.

## Decisiones tomadas

- *b × h* se lee y no se edita en la viga: la sección la comparten otros elementos y cambiarla ahí los cambiaría a todos. Se elige otra sección.
- Un punto se nombra por un cruce solo si está a menos de 1 mm de los dos ejes.
- La planilla lleva los elementos de todos los pisos, los números sin redondear y, con resultados al día, los esfuerzos de la combinación que se ve.
- El botón usa el ícono `exportar`: `planilla` está reservado para la planilla de armaduras (#29).
- Firma DCO: el 23/12/2026 a las 13:22 UTC, Jerónimo Bareiro autorizó por escrito, en la tarjeta del hilo, que el agente firme en su nombre las tandas 2 a 7 («Firmá esta y las cinco que faltan») (`AGENTS.md` §3.5). Se firmó como `Jerónimo Bareiro <345933350+bareirojero@users.noreply.github.com>`.

## Documentación actualizada

- `docs/interfaz.md`, `docs/diseno-interfaz.md`, `docs/iconos.md` y su lámina, `docs/ESTADO.md`. README, sitio y hoja de ruta no cambian.

## Pendiente y problemas conocidos

- Los resultados siguen con punto decimal y con el nombre largo de la combinación: cambian con la tanda de resultados.
- Faltan dos tandas: resultados en planta y envolvente; pantalla de inicio.

## Para quien siga

- Una columna nueva lleva la unidad entre corchetes en su título (`Col`), con `{u}` para la unidad de longitud del modelo; Propiedades la toma de ahí.
