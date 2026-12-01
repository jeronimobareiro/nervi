# 2026-12-01-01 · Etapas de trabajo e íconos sin texto

- **Agente:** Claude (Claude Code)
- **Pedido por:** Jerónimo Bareiro
- **Rama / PR / commit:** `claude/project-thread-m1yyxg`
- **Fase de la hoja de ruta:** vía paralela de la interfaz (Fase 7, sobre #74)

## Qué se pidió

Un esquema de la arquitectura de Nervi y reorganizar la ventana por instancias de trabajo (modelado, cargas y variables, cálculo y dimensionamiento), porque todo estaba "muy desordenado alrededor de la pantalla": que lo que se ve dependa de la etapa en la que se está. Se aprobó el 01/12/2026 el nombre *Dimensionamiento*, que *Cálculo* y *Dimensionamiento* no editen y que el pórtico plano siga las mismas etapas (Puntual y Repartida en *Cargas*). Además pidió que todo tenga un ícono sin la palabra escrita, para no sobrecargar la interfaz; la maqueta con solo íconos se aprobó el mismo día, con la etapa activa mostrando también su nombre. Por último fijó como regla normativa que cada implementación nueva se incorpore a esta lógica de etapas.

## Qué se hizo

- **Reglas de las etapas** (`nervi.gui.etapas`, nuevo, sin Qt): nombres, íconos y títulos; herramientas del pórtico, secciones del árbol y tablas del edificio por etapa; columnas de carga; qué etapa edita; filas del árbol de *Cargas* (casos, cargas por piso, losas del piso, combinaciones y variables del proyecto) y de *Cálculo* (estado, combinaciones, casos y modelo de cálculo) del edificio.
- **Ventana** (`nervi.gui.ventana`): las cinco etapas *Geometría › Cargas › Análisis › Resultados › Diseño* pasan a *Modelo › Cargas › Cálculo › Dimensionamiento* (con *Memoria* apagada). `_aplicar_etapa` decide barra de dibujo, herramientas del pórtico, solo lectura, diagramas, cargas en la planta, propiedades, tablas, título del panel y la vista que recuerda cada etapa; `ir_a_etapa` elige además la pestaña de entrada. Ctrl+1 a Ctrl+4. Sale el botón *Cargas* de la barra contextual: su lugar es la etapa *Cargas*, con *Caso* en la planta. *Revisión* y *Dinámica* pasan a ser pestañas de *Cálculo* (en el edificio, junto a *Modelo de cálculo*). Diagrama, Combinación y Valores se ven solo en *Cálculo*.
- **Edificio** (`nervi.gui.edificio`): `TablasEdificio.poner_etapa` (en *Cargas*, solo Pisos y Losas con sus columnas de carga; en *Modelo*, sin ellas) y `PropiedadesEdificio.poner_etapa` (*modelo*: geometría; *cargas*: solo cargas; *lectura*: texto y *Esfuerzos* de la combinación que se ve, de `PanelResultadosEdificio.esfuerzos`). La planta no borra con Supr fuera de las etapas que editan.
- **Vistas** (`nervi.gui.vista2d`, `nervi.gui.vista3d`): `ver_resultados` (diagramas solo en *Cálculo*) y `solo_lectura` en la vista 2D.
- **Íconos sin texto** (`nervi.gui.ventana._solo_icono`): Buscar, Calcular, el selector de vista, Paralela y Perspectiva, Diagrama, Valores y las barras de dibujo y enganche van solo con su ícono y el nombre en la ayuda emergente y el nombre accesible; salen las etiquetas tenues (Vista, Planta, Diagrama, Combinación, Caso, Dibujar, Enganche). Las etapas muestran su ícono, la activa con su nombre y las que están al día con ✓ (`_rotular_etapas`). `_iconos_dibujo` repinta con el tema todo botón con la propiedad `icono`. Catálogo (`nervi.gui.iconos`): diez íconos nuevos (cinco enganches, `orto`, `proyeccion_paralela`, `proyeccion_perspectiva`, `valores` y `dimensionar`, este reservado) y pasan a uso `vista_planta`, `buscar`, los cuatro diagramas, `armadura` y `memoria`.
- **Regla normativa**: `AGENTS.md` §2, `CONTRIBUTING.md` (regla 9) y la plantilla del PR piden que todo lo nuevo de la interfaz entre en una etapa y lleve solo ícono.

## Cómo se verificó

- `tests/test_gui_cargas.py`: la etapa *Cargas* reemplaza al botón (árbol, caso, tablas con solo Pisos y Losas, propiedades de cada etapa) y la prueba nueva del pórtico plano: herramientas de cada etapa, elegir *Puntual* pasa a *Cargas*, solo lectura y diagramas en *Cálculo* y los atajos Ctrl+1 a Ctrl+4.
- `tests/test_iconos.py`: los íconos en uso son los de la aplicación (etapas, diagramas, enganches, proyección y Valores incluidos) y `docs/iconos.md` lista todo el catálogo.
- `tests/test_gui.py`, `tests/test_gui_edificio.py`, `tests/test_arbol.py` y `tests/test_vista3d.py` adaptados a los nombres e índices nuevos (Revisión y Dinámica dentro de *Cálculo*, Mostrar y Combinación solo en *Cálculo*).
- Toda la suite de Python en verde; capturas de humo del edificio y del pórtico en cada etapa. No cambió nada del cálculo: Rust intacto y los mismos resultados.

## Decisiones tomadas

- Las reglas viven en un módulo sin Qt (`gui.etapas`) para probarlas sin ventana y para que el resto de la ventana pregunte en un solo lugar.
- *Análisis* y *Resultados* se juntan en *Cálculo*: la revisión del modelo y los resultados se miran juntos y ninguno edita.
- *Cálculo* del edificio abre en 3D isométrica la primera vez; cada etapa recuerda después su vista mientras el proyecto no cambie de tipo.
- Las combinaciones del edificio siguen fijas (ACI 318-19 §5.3.1) y se muestran en *Cargas* como de solo lectura.

## Documentación actualizada

- `docs/diseno-interfaz.md` §Etapas de trabajo (nueva, con la tabla de qué cambia en cada etapa), §Controles, §Modelo físico, §Cargas por planta, §Dibujar en la vista 2D y §Un solo modelo.
- `docs/ESTADO.md`, `docs/glosario.md` (etapa) y `docs/iconos.md` (lista completa regenerada desde el catálogo y lámina en los dos temas).
- `AGENTS.md` §2, `CONTRIBUTING.md` (regla 9) y `.github/pull_request_template.md`: la regla de etapas e íconos.
- `README.md` y sus traducciones (`README.en.md`, `README.pt.md`, `README.ru.md`) y *Primeros pasos* del sitio en los cuatro idiomas.
- La hoja de ruta no cambia: no hay fases nuevas.

## Pendiente y problemas conocidos

- *Dimensionamiento* del edificio todavía dice que llega en una próxima versión.
- Las capturas de `docs/img` de aportes anteriores siguen con las etapas y los textos viejos; conviene renovarlas en el próximo aporte que toque esas pantallas.
- Firma DCO: los commits van con `Signed-off-by` de Jerónimo, que lo autorizó por escrito para este PR ("Firmalo por mí", 01/12/2026; AGENTS.md §3.5).

## Para quien siga

- Leer `nervi/gui/etapas.py` y `Ventana._aplicar_etapa`: una etapa nueva o un panel nuevo se suma ahí, no en cada widget. Un botón nuevo de una barra se crea con `_solo_icono` y un ícono del catálogo.
