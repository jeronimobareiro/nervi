# 2026-12-15-03 · Columnas por tramo y nombres en las operaciones del agente

- **Agente:** Claude (Opus 5.5)
- **Pedido por:** Jerónimo Bareiro (15/12/2026)
- **Rama / PR / commit:** `claude/project-thread-nzar26`
- **Fase de la hoja de ruta:** integración con agentes de IA (línea transversal) y C5. Issues #156 y #165.

## Qué se pidió

Resolver juntos, en un PR, los issues #156 (herramienta MCP para dimensionar las columnas del edificio) y #165 (referirse a pisos, materiales y secciones por nombre en las operaciones del agente).

## Qué se hizo

- `python/nervi/ia/herramientas.py`: herramienta nueva `disenar_columnas(columnas?)`, que llama a `nervi.design.edificio.disenar_columnas` (el diseño biaxial por tramo en Rust) sobre el mismo modelo de cálculo y la misma envolvente que `disenar_edificio`. Por cada columna da el estado, la relación y los mensajes, y por cada tramo los pisos y la sección (id y nombre), las medidas, la armadura (descripción, barras por diámetro, `Ast`, cuantía, recubrimiento), la resistencia axial, la solicitación que manda, la esbeltez de la combinación que manda y las verificaciones con su artículo. No lleva cada solicitación verificada (todas las estaciones de todas las combinaciones), solo cuántas son. Se suma a `NOMBRES`, así que está en las tres fuentes (archivo, ventana y proyecto propio).
- `python/nervi/ia/operaciones.py`: `aplicar_edificio` traduce los nombres de pisos, materiales y secciones a sus ids antes de aplicar cada operación, ya con las referencias `"$k"` resueltas y sobre el modelo tal como lo dejaron las operaciones anteriores del lote (vale el nombre de algo creado en el mismo lote). Cubre `piso`, `desde`, `hasta`, `material`, `seccion` y `tramos` en las operaciones que los usan, `origen` y `destinos` de `copiar_piso`, los `cambios` de `editar` y `editar_varios`, y el `id`/`ids` de `editar`, `editar_varios`, `quitar` y `quitar_varios` cuando la lista es `pisos`, `materiales` o `secciones`. Un nombre que no existe da *no existe 'H-30' en materiales; hay: 'H-25'* y el lote no entra. Un id entero pasa tal cual. `_aplicar` recibe un paso opcional `preparar` para esto; las operaciones de barras no cambian (los casos ya se nombraban).
- `python/nervi/ia/servidor.py`: las instrucciones del servidor nombran `disenar_columnas`. La descripción de `editar_edificio` explica los nombres.
- `tests/test_ia_edicion.py`: `test_disenar_columnas_es_el_del_motor` (los mismos números, estado, armadura, solicitación crítica, axial y verificaciones que la API, JSON estricto, filtro por nombre o id, error con una columna que no existe), `test_pisos_materiales_y_secciones_por_nombre` (el lote con nombres arma exactamente lo mismo que la API con ids, también tramos, `editar`, `copiar_piso`, `cambiar_nivel` y `quitar`) y `test_un_nombre_que_no_existe_no_aplica_nada`.

## Cómo se verificó

- `pytest` completo, `ruff check`, `ruff format --check` y `mypy` en verde. No hay código de Rust nuevo.
- Rendimiento y exactitud: no cambia ningún cálculo. `disenar_columnas` es la misma función que ya usaba la API y la prueba compara sus números sin tolerancia; la traducción de nombres es una búsqueda en las listas de pisos, materiales y secciones antes de cada operación.

## Decisiones tomadas

- **Firma DCO:** Jerónimo Bareiro autorizó por escrito, en el hilo del proyecto el 15/12/2026 (tarjeta «¿Firmo el commit del PR 166 con tu nombre (DCO)?», opción «Sí, firmalo»), que el agente agregue su `Signed-off-by` con su correo `noreply` de GitHub al commit de este PR.
- **Herramienta aparte** en vez de sumar las columnas a `disenar_edificio`: el issue pide una herramienta para columnas, y así el agente pide solo lo que necesita (la respuesta de columnas es larga) y `disenar_edificio` no cambia para quien ya la usa.
- **Sin la lista de solicitaciones verificadas** en la respuesta: en un edificio real son miles de puntos por tramo; la que manda (`critica`) y su cantidad alcanzan para responder. Si hiciera falta, se puede sumar un argumento más adelante.
- **Solo pisos, materiales y secciones por nombre**, que son las listas con nombre único en el formato (`_NOMBRES_UNICOS`). Los ejes también lo son, pero ninguna operación los referencia. Columnas, vigas, losas y muros pueden repetir nombre (C1 en cada piso), así que siguen por id.
- La traducción vive en `nervi.ia.operaciones` y no en `ModeloFisico`: la API de Python sigue pidiendo ids, y los nombres son una comodidad del agente.

## Documentación actualizada

- `docs/agentes-ia.md`: fila de `disenar_columnas`, la de `disenar_edificio` sin la nota de "llega con la tanda 3", la de `editar_edificio` con los nombres, y el ejemplo de lote con nombres.
- `docs/ESTADO.md`: cabecera, el punto *El agente edita, calcula y dimensiona* y, en *Próximos pasos sugeridos*, se quita "sumar las columnas por tramo a `disenar_edificio`" porque quedó hecho (pedido por la persona al priorizar #156).
- README, sitio y glosario no cambian: el README ya dice que el agente dimensiona, y no hay términos nuevos. La hoja de ruta tampoco: el punto 6b no se toca sin el visto bueno de la persona.

## Pendiente y problemas conocidos

- El diseño de columnas sigue experimental y sin revisión de un ingeniero estructural, con los supuestos de `SUPUESTOS_COLUMNAS` (pórtico no desplazable, `lu` igual a la altura del tramo, sin estribos).

## Para quien siga

- La respuesta de `disenar_columnas` se arma en `_tramo_columna` (`herramientas.py`); si `TramoColumnaDiseno` gana datos, sumalos ahí.
- Para referenciar por nombre otra lista u otro argumento, agregalo a `_ARGUMENTOS_REF` o `_REFERENCIAS_EDIFICIO` en `operaciones.py`.
