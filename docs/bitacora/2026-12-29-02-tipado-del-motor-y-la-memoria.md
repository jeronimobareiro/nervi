# 2026-12-29-02 · Tipado completo del motor, el diseño, el formato y la memoria

- **Agente:** Claude (Opus 5.5)
- **Pedido por:** Jerónimo Bareiro
- **Rama / PR / commit:** `claude/project-thread-nfzqez`
- **Fase de la hoja de ruta:** C1 (cerrar la Fase 1: `mypy`, issue #8) y deuda de la regla de uso seguro de Python (14/12/2026)
- **Firma DCO:** la agrega Claude en nombre de Jerónimo Bareiro, con su correo `noreply` de GitHub, por su autorización escrita en el hilo del pedido ("firmalo por mi", 30/12/2026), según AGENTS.md §3.5.

## Qué se pidió

Achicar la deuda de tipos de Python: anotar los módulos que estaban fuera de `mypy` (`ignore_errors` en `pyproject.toml`) y los archivos con funciones sin anotar (lista de `ANN` de ruff), empezando por los más usados, y sacarlos de esas listas sin cambiar ningún resultado. Puede ir en varios PR; este es el primero.

## Qué se hizo

- **Fuera de la lista de `mypy` (19 módulos):** `nervi.modelo`, `modelo3d`, `dinamica`, `dinamica_plana`, `edicion`, `idealizacion`, `reparto`, `revision_geometria`, `formato.modelo`, `design.proyecto`, `design.edificio`, `design.aci318.columna`, `cortante` y `servicio`, y `memoria.analisis`, `dinamica`, `documento`, `marca` y `pdf`. Quedan 29, todos de `nervi.gui`.
- **Fuera de la lista de `ANN` (37 archivos):** los mismos más `enganche`, `fisico`, `generacion`, `proyecto`, `resultados`, `seleccion`, `formato/*`, `importar/dxf`, `ia/*`, `design/aci318/detalle`, los dos ejemplos 3D y tres scripts (`medir_enganche`, `medir_generacion`, `verificar_bitacora`). Quedan 29, todos de `python/nervi/gui/`.
- Lo que mypy encontró al revisar esos módulos se corrigió sin cambiar el cálculo:
  - Variables reusadas con otro tipo (por ejemplo `r` de restricciones y de resortes, `caso` como objeto y como índice, `e` como excepción y como entero): se renombraron.
  - `sum()` de arreglos en las combinaciones de `Resultados.combinar` y `Resultados3D.combinar`: mypy no sabe que nunca es el `0` inicial (la combinación tiene al menos un caso); se envolvió con `np.asarray`, que devuelve el mismo arreglo sin copiar. La suma sigue siendo la misma, en el mismo orden.
  - `area_barra` acepta un diámetro o un arreglo (`@overload`), como ya se usaba.
  - `Resultados3D.envolvente` y `envolvente_barras` comparten la verificación de que hay envolvente (`_envolvente_calculada`), con el mismo mensaje.
  - Tipos nuevos donde hacía falta decir qué se espera: `FilaVerificacion` (memoria), `Combinaciones`, `PorEje`, `Punto` y `_Candidata` (columnas), `SegmentoDado` y `PoligonoDado` (enganche). Los resultados que las columnas leen por *duck typing* (`Resultados`, `Resultados3D` o la vista del edificio) quedan como `Any` explícito.
  - `ModeloFisico.agregar_grilla` declara sus opciones (`origen`, `vuelo`, `nombres_x`, `nombres_y`) en vez de `**opciones`.
- Solo cambian los errores de casos que antes fallaban por otro lado (ningún resultado):
  - `SeccionColumna.con_barras` y `_barras_con` con la cantidad equivocada para la forma (un número en la rectangular o un par en la circular) dan un `TypeError` con un mensaje claro; antes era un `TypeError` de Python.
  - `solicitaciones_columna` con `k=(…, None)` da `ValueError("falta 'k' para el eje …")`; antes, un `TypeError` al multiplicar `None`.
  - `ResultadoEspectro3D.derivas` sin diafragmas da el mismo `ValueError` que `derivas_de_piso`, ahora antes de llamarla.
  - En la IA, `diseno` y `leer_modos` dan `ErrorConsulta` si el diseño o la dinámica no quedaron calculados (antes, un error interno); el canal rechaza una herramienta que no es texto con el mismo mensaje de siempre.

## Cómo se verificó

- `mypy` (2.3.1, la de la CI): sin errores en los 132 módulos.
- `ruff check python tests examples scripts` y `ruff format --check`: en verde.
- `pytest`: 1266 pruebas en verde, las mismas que en `main` antes del cambio.
- `python scripts/medir_diseno.py --comparar` contra el JSON guardado con `main`: *igual a la referencia* (pórtico de referencia, 130 barras, 6 combinaciones). Tiempo del diseño: 2,66 s antes y 2,90 s después en la misma máquina, dentro del ruido: el cambio no toca el camino de cálculo (solo anotaciones, nombres de variables y `np.asarray` sobre un arreglo).

## Decisiones tomadas

- Se empezó por el motor, el diseño, el formato, la memoria y la IA porque los usa todo lo demás (la interfaz, la memoria y el servidor MCP) y tenían pocos errores (87 de 1410). La interfaz, con unos 1300 errores, va en PR siguientes, de a grupos.
- `Any` solo donde el código ya acepta tipos distintos por *duck typing* (los resultados de las columnas y los `**cambios` de `ModeloFisico.editar`), y está permitido por la configuración (`ANN401` ignorada: un `Any` explícito es tipado explícito).
- Los scripts y ejemplos no están en `files` de `[tool.mypy]`; se anotaron para ruff y no se sumaron a mypy en este PR.

## Documentación actualizada

- `docs/ESTADO.md`: §Deuda de Rust y Python seguros con lo que queda en cada lista.
- No cambian reglas ni controles, así que `README`, `CONTRIBUTING.md`, `AGENTS.md`, la hoja de ruta y el sitio no hacían falta.

## Pendiente y problemas conocidos

- Quedan 29 módulos de `nervi.gui` en las dos listas. Los más grandes son `gui/edificio` (300 errores) y `gui/ventana` (183).

## Para quien siga

- Seguir con la interfaz por los módulos chicos y más usados (`estilo`, `iconos`, `avisos`, `paleta`, `paneles`) y dejar `ventana` y `edificio` para el final.
- Para medir qué queda: poner `ignore_errors = false` en una copia de `pyproject.toml` y correr `mypy --config-file` con ella; para ANN, sacar el archivo de la lista y correr `ruff check`.
