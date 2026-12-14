# 2026-12-14-04 · El agente de IA edita, calcula y dimensiona

- **Agente:** Claude (Claude Code, Opus 5.5)
- **Pedido por:** Jerónimo Bareiro
- **Rama / PR / commit:** `claude/project-thread-n0aszl`
- **Fase de la hoja de ruta:** línea transversal *Integración con agentes de IA* (etapa 6b, después de importar DXF, y etapa 8 reemplazada) y tarea C5 (dimensionamiento del edificio) para la parte de diseño.

## Qué se pidió

Que el MCP pueda trabajar directamente con el motor y la capa de Python para diseñar y parametrizar todo, sea un edificio o una estructura de barras. La persona eligió cómo se controlan los cambios con la ventana abierta (decisión del 14/12/2026, ver abajo). Después pidió un botón neutral *Configurar en mi IA* para varias apps de IA y harness, con una opción local gratuita, en lugar del chat propio con clave de API de la etapa 8.

## Qué se hizo

- `python/nervi/ia/operaciones.py` (nuevo): lotes de operaciones `{"operacion": nombre, ...argumentos}` que se aplican en orden sobre una copia y entran enteros o no entran, con referencias `"$k"` y `"$k[i]"` a lo que devolvió una operación anterior. Edificio: los métodos de `ModeloFisico` y `generacion.agregar_grilla` (21 operaciones). Barras: las funciones de `nervi.edicion` más casos y combinaciones (12 operaciones). `a_json` pasa resultados (dataclasses, NumPy) a JSON estricto sin redondear. Los catálogos y las firmas salen del código, así la descripción de la herramienta no se desactualiza.
- `python/nervi/ia/herramientas.py`: 13 herramientas nuevas. Lectura y cálculo: `leer_datos`, `calcular`, `esfuerzos_edificio`, `leer_elemento_edificio`, `modos_edificio`, `disenar_edificio` (vigas continuas de `design.edificio.disenar_vigas`). Edición: `editar_edificio`, `editar_barras`, `reemplazar_datos`. Proyecto propio: `nuevo_proyecto`, `abrir_proyecto`, `guardar_proyecto`, `deshacer`, `rehacer`. Nueva fuente `FuenteTrabajo` (`nervi-mcp --editar [archivo.nrv]`). La copia de las consultas con la ventana abierta ahora también se renueva cuando cambian el edificio o su cálculo.
- `python/nervi/proyecto.py`: `Proyecto.proponer(..., parte=)` acepta `modelo`, `fisico`, `diseno`, `edificio` y `dinamica` (`PARTES_PROPONIBLES`), con `validar_parte`, `editar_parte`, `datos_parte` y resúmenes por elemento (`resumir_fisico`, `resumir_parte`, `codigo_elemento`). `Propuesta.modelo` pasa a `Propuesta.datos` con su `parte`. `editar_fisico` y `editar_edificio` reciben `origen`, así los cambios del agente quedan en el historial. `guardar(copia_bak=)`.
- `python/nervi/ia/servidor.py`: modo `--editar`, instrucciones nuevas para el agente, `destructiveHint` en `guardar_proyecto` y descripciones con el catálogo de operaciones.
- Formato `.nrv`: módulo `historial` 2 (partes `fisico` y `edificio`), migración 1 → 2 sin cambios y archivo de referencia `tests/datos/nrv/historial-v2.nrv`, armado por un agente con `nervi-mcp --editar`.
- `python/nervi/gui/asistente.py`: la tarjeta de una propuesta del edificio, del diseño o de la dinámica no muestra *Vista previa* (la vista previa dibuja el modelo de barras); se revisa por su resumen. Sin otros cambios visuales.
- `python/nervi/ia/clientes.py` (nuevo) y `DialogoConfigurarIA` en `python/nervi/gui/asistente.py`: ventana *Configurar en mi IA* (pie del panel del asistente y buscador, Ctrl+K), con la app (Claude Desktop, Claude Code, Gemini CLI, Cursor, VS Code, LM Studio como IA local gratuita u otra app MCP), el modo (con la ventana abierta o `--editar`) en un control segmentado, el archivo que se va a tocar y el JSON antes de escribirlo; *Copiar configuración* y *Configurar*. Solo agrega o reemplaza la entrada `nervi`, deja `.bak`, escribe por un archivo temporal y no toca un archivo con JSON inválido. El comando registrado es el de esta instalación (AppImage, ejecutable congelado, `PATH` o `python -m nervi.ia.servidor`). El resultado va a la barra de estado y los errores al aviso de siempre (`avisos`). La muestra visual en los dos temas (`/mnt/project-files/nervi/gui/ia/configurar-en-mi-ia/`) se aprobó antes de implementarla. El pie del panel pasa a *Desconectar*, *Configurar en mi IA…* y *Ayuda*.

## Cómo se verificó

- `tests/test_ia_edicion.py` (13 pruebas nuevas): el lote arma exactamente el mismo `fisico.json` que la API de Python; un lote con un error no cambia nada; `calcular`, `esfuerzos_edificio`, `leer_elemento_edificio`, `modos_edificio` y `disenar_edificio` dan exactamente (con `==`, sin tolerancia) lo mismo que `ModeloCalculo.resolver`, `resumen`, `envolvente`, `modal` y `disenar_vigas` llamados a mano; deshacer, rehacer e historial; guardar con `.bak` y sin pisar otro archivo; propuestas del edificio con la ventana y su base vencida; estructura de barras por operaciones contra el cálculo directo; sesión `stdio` de punta a punta con `nervi-mcp --editar`.
- `tests/test_formato_compatibilidad.py`: referencia `historial-v2.nrv`.
- `tests/test_ia_clientes.py` (5 pruebas nuevas): rutas de cada app por sistema, el JSON de cada modo, que configurar conserve las demás entradas y deje `.bak`, que un JSON inválido no se toque, y el diálogo con Qt sin pantalla.
- Suite completa: 872 pruebas en Python en verde; `ruff check`, `ruff format --check` y `mypy` limpios.
- Rendimiento: no se tocó ningún cálculo. Las herramientas llaman al motor en Rust por la misma API que la interfaz (una sola llamada para el edificio con sus combinaciones y su envolvente) y dan los mismos números; el banco de tiempos no cambia.

## Decisiones tomadas

- **Control de los cambios** (consultado a la persona con una tarjeta de decisión el 14/12/2026; se implementó la opción recomendada mientras tanto): con la ventana abierta, todo cambio del agente es una propuesta que la persona aplica o descarta; en el proyecto propio del agente (`--editar`) los cambios se aplican directo, con deshacer, historial y `.bak`. Un modo en que el agente edite directo la ventana pediría un interruptor nuevo en el panel ✦, con su muestra visual antes.
- **Lotes en vez de una herramienta por operación**: un edificio son decenas de elementos; un lote es una sola llamada, atómica, y las operaciones son las funciones que ya usa la interfaz, sin duplicar validaciones.
- `nervi-mcp proyecto.nrv` sigue siendo de solo lectura, como antes: editar un archivo pide `--editar` explícito.
- Reglas de Python seguro: `nervi.ia.herramientas`, `nervi.ia.servidor`, `nervi.proyecto`, `nervi.gui.asistente` y `nervi.formato.historial` salen de la lista de deuda de mypy (se corrigieron sus errores, entre ellos el atributo `_sesion` del diálogo de vista previa, que pasa a una subclase tipada). Dos `type: ignore` justificados en `servidor.py`: los nombres repetidos de la importación compatible con los SDK de MCP 1.x y 2.x, y `__signature__`, que el SDK lee para armar el esquema.

- **Configurar en mi IA en vez de un chat propio** (la persona aprobó la muestra y pidió reemplazar la etapa 8, 14/12/2026): con el MCP, la persona usa la app de IA que ya tiene y no paga tokens aparte; la opción gratuita es un modelo local en LM Studio. La etapa 8 de la hoja de ruta pasa a ser *conectar la IA de cada uno, con opción local gratuita*.
- **Aviso del resultado**: se reutilizan los mecanismos registrados en `docs/interfaz.md` §3.1 (mensaje en la barra de estado para lo que salió bien, `avisos.aviso` para el error), sin uno nuevo.
- **Firma DCO**: Jerónimo Bareiro autorizó por escrito en el hilo del proyecto (14/12/2026, "Firmalo por mi") que el agente agregue su `Signed-off-by` a los commits de este aporte.

## Documentación actualizada

- `docs/agentes-ia.md`: los tres modos, *Configurar en mi IA*, herramientas de edición, cálculo y diseño, lotes con ejemplo y uso desde Python.
- `docs/formato-nrv.md` §4e y tabla de versiones (`historial` 2); `tests/datos/nrv/README.md`.
- `docs/ESTADO.md`, `docs/hoja-de-ruta.md` (etapa 6b y etapa 8 reemplazada, U17), `docs/interfaz.md` (registro: vista previa y *Configurar en mi IA* hecha), `docs/glosario.md`.
- `README.md` y sus traducciones, y la portada del sitio en los cuatro idiomas (lo que hace el asistente de IA).

## Pendiente y problemas conocidos

- Sumar las columnas por tramo (`design.edificio.disenar_columnas`, PR #139) a `disenar_edificio` cuando entre.
- *Configurar en mi IA*: probarla en Windows y macOS reales con cada app (las rutas salen de la documentación de cada una y se probaron en Linux sin pantalla).
- Las cargas puntuales y lineales sobre elementos del edificio todavía no existen en el modelo físico (U19), así que el agente tampoco puede ponerlas.
- El diseño del edificio es experimental y falta la revisión de un ingeniero estructural.

## Para quien siga

Empezar por `docs/agentes-ia.md` §Herramientas y `nervi/ia/operaciones.py`. Una operación nueva del edificio se suma agregando el método a `ModeloFisico` y su nombre a `OPERACIONES_EDIFICIO`; su firma aparece sola en la descripción para el agente.
