# 2026-12-08-01 · Idea 10: tipo de proyecto, Edificio o Estructura de barras

- **Agente:** Claude (Claude Code, Opus 5.5)
- **Pedido por:** Jerónimo Bareiro
- **Rama / PR / commit:** `claude/project-thread-n8fwtg`
- **Fase de la hoja de ruta:** Idea 10 de la bitácora de ideas (interfaz, transversal a las etapas)

## Qué se pidió

Aplicar la Idea 10 según el diseño aprobado el 02/12/2026: separar el pórtico o sistema de barras del edificio con dos tipos de proyecto, *Edificio* y *Estructura de barras*, con el tipo siempre a la vista y cada uno con sus herramientas, sin romper los `.nrv` que ya existen.

## Qué se hizo

- **Formato y API.** `formato.Documento.tipo` (`"edificio"` si el proyecto tiene `fisico.json`, `"barras"` si no), `formato.TIPOS` con el nombre de cada tipo y `Documento.nuevo(tipo)`, que crea el edificio con el modelo físico vacío. En `nervi.proyecto.Proyecto`: `tipo`, `nombre_tipo` y `es_edificio`, que ahora sale del tipo. `Proyecto.proponer` rechaza propuestas de nudos y barras en un edificio, porque su modelo de cálculo se genera.
- **Barra de título.** Rótulo del tipo junto al nombre del archivo (`Ventana.tipo_proyecto`, `_pintar_tipo`): ícono `plantas` o `barras` del catálogo y el nombre; con la ventana angosta, solo el ícono. Estilo `QWidget#tipo_proyecto` y `QLabel#tipo` en `estilo.py`.
- **Cada tipo con sus herramientas** (`Ventana._modo_del_proyecto`). En un edificio no están las tablas de nudos y barras del menú Modelo ni sus entradas del buscador, `elegir_herramienta` de la vista 2D y `mostrar_tabla` no hacen nada, e *Importar DXF* está apagado. En una estructura de barras no están *Plantas* ni las herramientas del edificio, y `gestionar_plantas` no abre nada. El buscador (Ctrl+K) lista solo las acciones visibles y habilitadas. Si un script le agrega un modelo físico al proyecto, la ventana pasa a edificio (`_seguir_tipo`).
- **Archivo › Nuevo:** *Nuevo edificio* (Ctrl+N) y *Nueva estructura de barras* (antes *Nuevo pórtico plano*).
- **Visor 3D del edificio:** *Mostrar* pasa a *Físico · Analítico · Ambos* (`escena3d.MOSTRAR`) y aparece solo en la etapa *Cálculo*; en *Modelo* y *Cargas* el 3D muestra solo el edificio.
- Pruebas nuevas en `tests/test_tipo_proyecto.py`; `tests/test_vista3d.py` ahora comprueba que *Mostrar* no se ve en Modelo y sí en Cálculo.

## Cómo se verificó

- `pytest`: 771 pruebas en verde antes de unir `main` (incluidas las 16 nuevas y las de compatibilidad de `tests/datos/nrv/`, que no cambiaron). Los archivos de referencia viejos se abren con su tipo y sin migrar nada (`test_los_archivos_de_referencia_tienen_su_tipo`).
- Muestra visual en los dos temas (`nervi/gui/tipo-proyecto/` en los archivos del proyecto), aprobada por Jerónimo el 08/12/2026.
- No toca cálculo: el banco de tiempos no aplica.

## Decisiones tomadas

- **El tipo se deduce de los módulos y no se guarda en una clave.** Un proyecto con `fisico.json` ya era un edificio en la interfaz desde el 28/11/2026. Una clave `tipo` en `proyecto.json` obligaba a subir ese módulo, a escribir una migración que no podía deducir el tipo sin mirar otro módulo y a mantener dos fuentes que podían contradecirse. Así no cambia ninguna versión del `.nrv` y no se cruza con el `fisico` 4 de la Idea 6, que se hace en paralelo.
- **El tipo no cambia en la interfaz.** Desde Python, `editar_fisico` puede todavía volver edificio un proyecto (lo usan las pruebas y los scripts).
- **Importar DXF queda apagado en el edificio.** Hoy arma nudos y barras, que el edificio no usa. Jerónimo pidió no perderlo en el edificio, porque sirve para copiar los elementos ya dibujados en los planos. Hay que reformularlo para el edificio y está en consulta si va en un hilo aparte.
- **Firma DCO:** Jerónimo Bareiro autorizó por escrito en el hilo del proyecto (08/12/2026, «firmalo al 131») que el agente agregue su `Signed-off-by` a los commits de este PR, con su correo `noreply` de GitHub (AGENTS.md §3.5).
- Ajustar apoyos, articulaciones y brazos rígidos como propiedades del elemento físico (punto 2 de la idea) queda para U5, que ya lo tenía en la hoja de ruta.

## Documentación actualizada

- `docs/formato-nrv.md` §3.2 *Tipo de proyecto* (nuevo).
- `docs/diseno-interfaz.md` §Un solo modelo (dos tipos de proyecto, *Mostrar* Físico · Analítico · Ambos) y §Barra de título propia (rótulo del tipo).
- `docs/interfaz.md`: registro de la zona 1 (tipo de proyecto, hecho), zona 6 (*Mostrar*) y zona 10 (Importar DXF), y el árbol de cada tipo.
- `docs/glosario.md`: tipo de proyecto, estructura de barras, modelo físico y analítico.
- `docs/hoja-de-ruta.md`: Idea 10 en la tabla de ideas.
- `docs/ESTADO.md`.
- README, sitio y CONTRIBUTING no cambian: no nombran *Nuevo pórtico plano* ni el selector del 3D.

## Pendiente y problemas conocidos

- Reformular *Importar DXF* para el edificio (pedido de Jerónimo del 08/12/2026).
- Subestructura de barras dentro de un edificio (punto 5 de la idea), más adelante, en un módulo propio del edificio.
- Estructura de barras espacial en la interfaz: hoy es solo el pórtico plano.

## Para quien siga

- Todo lo que dependa del tipo va por `Proyecto.es_edificio` o `Proyecto.tipo`, no por `doc.fisico is not None`.
- Una herramienta nueva de un solo tipo tiene que ocultarse en el otro desde `Ventana._modo_del_proyecto`.
