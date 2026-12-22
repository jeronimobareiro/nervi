# 2026-12-22-04 · Editor de armados de vigas (Idea 12)

- **Agente:** Claude (Claude Code, Opus 5.5)
- **Pedido por:** Jerónimo Bareiro
- **Rama / PR / commit:** `claude/project-thread-botl61`
- **Fase de la hoja de ruta:** Fase 3 (dimensionamiento del edificio, C5 y U7); Idea 12 de la bitácora de ideas

## Qué se pidió

Hacer la Idea 12 con su maqueta aprobada: un editor del armado de cada viga, en una ventana emergente *Armado de viga* de la etapa Dimensionamiento, que deje editar gráficamente positivas, negativas, montaje, estribos y refuerzos y ver la sección resultante, con el cálculo de secciones en Rust.

## Qué se hizo

- **Motor** (`crates/nervi-core/src/diseno/armado.rs`, nuevo): verifica un armado barra por barra contra la envolvente de la viga en todas sus estaciones.
  - **Flexión** por compatibilidad de deformaciones (ACI 318-19 §22.2) con dos capas por cara (§25.2.2) y las barras de la otra cara comprimidas. Con una capa da lo mismo que `viga::resistencia`.
  - **Envolvente desplazada** `max(d, 12 db)` para los cortes de barras (§9.7.3.3).
  - **Anclaje**: verificación aparte. Cada barra cuenta `min(1, distancia / ld)` desde sus extremos rectos o con gancho (§25.4.2.3 y §25.4.3.1, largos de `aci318.detalle`), contra el momento de la estación sin desplazar.
  - **Cortante** con estribos por zonas (§22.5), tope de la sección, estribos mínimos y separación máxima (§9.6.3, §9.7.6.2.2), con la sección crítica a `d` de las caras (§9.4.3.2).
  - Además `εt ≥ 0,004` (§9.3.3.1), armadura mínima con la regla de 4/3 (§9.6.1), separación libre (§25.2.1), fisuración (§24.3.2) y pesos.
  - `optimizar` baja cantidades y diámetros en paralelo (rayon) y acorta los extremos rectos de negativas y refuerzos con búsqueda binaria, siempre que todo siga cumpliendo.
  - Puente PyO3 `armado_verificar` y `armado_optimizar` (`crates/nervi-py/src/armado.rs`), como ampliación compatible del contrato de diseño 2.
- **Python** (`nervi.design.armado`):
  - `viga_armable` arma los datos de la viga física (envolvente sobre el eje, apoyos con sus brazos y nombres, caras).
  - `proponer_armado` parte del diseño automático:
    - positivas de nudo a nudo, con gancho en los extremos;
    - negativas hasta el último momento negativo más `max(d, 12 db)` y al menos `ld` desde la cara;
    - montaje 2Ø10 donde no hay negativas;
    - estribos por tramo de cara a cara.
  - También `verificar_armado`, `optimizar_armado` (que estira el montaje hasta donde se acortan las negativas), `igual_a`, `barras_en` y los pesos.
- **Formato**: módulo nuevo `armados` 1 (`nervi.formato.armados`, `armados.json`, §4i de `formato-nrv.md`) con los armados editados a mano. El automático no se guarda. Archivo de referencia `tests/datos/nrv/armados-v1.nrv` y su `.esperado.json`.
- **Proyecto**: `Proyecto.armados`, `armado_viga`, `editar_armado` (con deshacer, parte `armados`), `viga_armable` y `armado_propuesto`. Evento y señal `armados_cambiados`.
- **Interfaz** (`nervi.gui.armado`, nuevo), ventana *Armado de viga* según la maqueta:
  - cabecera con ◀ ▶, lista de vigas y datos;
  - herramientas *Seleccionar*, *Positiva*, *Negativa*, *Montaje*, *Estribos*, *Refuerzo* y *Corte*, con *Deshacer* y *Rehacer* propios;
  - *Proponer armado*, *Optimizar acero* e *Igual a…*;
  - diagrama `Mu` contra `φMn`, alzado editable con tiradores (paso de 5 cm) y secciones de control;
  - tabla de barras y estribos editable, verificaciones con su artículo (doble clic: un corte ahí) y pie con el acero en kg y kg/m³ contra la propuesta;
  - *Cancelar*, *Aplicar* y *Aceptar*. *Aplicar* guarda un Ctrl+Z por viga cambiada.
- **Etapa Dimensionamiento** (`gui/ventana.py`, cambio mínimo):
  - Botón *Editar armado* en la barra contextual. Con una viga elegida abre la ventana. Si no hay ninguna, sigue P1: cursor en cruz, la viga bajo el mouse resaltada en la planta y «Elegí la viga a editar · Esc cancela» en la barra de estado.
  - Doble clic en una viga de la pestaña *Diseño del edificio* (U7) abre su armado. En una columna sigue abriendo las verificaciones.
- **Íconos**: siete nuevos en el catálogo (`editar_armado`, `positiva`, `negativa`, `montaje`, `refuerzo`, `cortar`, `optimizar`, dibujos de la maqueta). `estribos` y `dimensionar` pasan a estar en uso. La lámina está regenerada.

## Cómo se verificó

- 5 pruebas en Rust (`cargo test -p nervi-core --lib armado`):
  - una capa y armadura doble dan lo mismo que `viga::resistencia`;
  - el anclaje da la mitad del área a `ld/2`, y la flexión con toda el área cumple donde el anclaje no;
  - cortante con estribos;
  - optimizar baja el peso y sigue cumpliendo.
- `tests/test_armado.py` (9 pruebas) contra `aci318.resistencia_flexion` (§22.2, ya verificada a mano) y `φVn = 0,75 (Vc + Av fyt d / s)` en una viga simplemente apoyada con carga uniforme. También cubre el refuerzo que cuenta lo que desarrolla, el anclaje aparte, optimizar, `igual_a`, la validación, `barras_en`, la propuesta que cumple, el deshacer y rehacer, y la ida y vuelta por el `.nrv`.
- `tests/test_gui_armado.py` (5 pruebas, sin pantalla): editor con deshacer, la ventana edita desde la tabla y aplica en un Ctrl+Z, optimizar, el botón solo en el edificio con la espera y Esc, y el doble clic en el panel de U7.
- `test_referencia_del_modulo_armados`: lee `armados-v1.nrv` y compara los armados, el estado, los pesos y cada verificación con `rtol = 1e-9`.
- Banco de tiempos:
  - `scripts/medir_diseno.py` (pórtico de referencia, 130 barras): 3,0 s antes y después, y `--comparar` da «igual a la referencia», porque este aporte no toca el diseño existente.
  - Editor, en las 18 vigas de `fisico-v7.nrv` (1041 estaciones): verificar 7 ms en total (0,4 ms por viga), optimizar 67 ms (3,7 ms por viga), proponer 32 ms.
- `cargo fmt`, `cargo clippy -D warnings`, `cargo test -p nervi-core`, `pytest`, `ruff`, `mypy` y `verificar_bitacora.py` en verde.

## Decisiones tomadas

- **Flexión y anclaje por separado.** La flexión cuenta toda el área de las barras que pasan por la sección, como el dimensionamiento automático. El anclaje se verifica aparte con lo que cada barra desarrolla desde sus extremos, contra el momento sin desplazar: la prolongación más allá del corte ya la cubre la flexión con la envolvente desplazada, y mezclar las dos contaba dos veces lo mismo. El diagrama dibuja la capacidad con el anclaje: el escalón de cada barra es una rampa en su largo de anclaje.
- **Largos de anclaje del lado seguro.**
  - Recto: la expresión simplificada §25.4.2.3 en condiciones favorables, porque la separación libre y los estribos mínimos se verifican aparte. `ψt = 1,3` en las superiores con más de 300 mm de hormigón debajo.
  - Gancho de 90°: `ψr = 1,6` y `ψo = 1,25`, sin confinamiento.
  - Por eso, en `fisico-v7.nrv` varias propuestas no cumplen el anclaje en las columnas extremas de 40 cm. Ejemplo: 2Ø32 con gancho en V101 piden `ldh` = 1,11 m y hay 0,36 m. Es un dato real del detalle que el diseño automático no mira.
- **Solo se optimiza lo que se puede acortar.** Las positivas entran a los apoyos (§9.7.3.8) y el montaje sostiene los estribos, así que la optimización acorta solo los extremos rectos de negativas y refuerzos. Después estira el montaje hasta donde terminan las negativas.
- **Lo editado se guarda aparte.** Un módulo propio del `.nrv` (asignado por el coordinador) guarda solo lo editado. Un armado igual a la propuesta se guarda como «sin armado propio».
- **Avisos.** No se sumó ningún mecanismo nuevo. La espera de la elección sigue P1 y la tabla §3.1, donde la Idea 12 ya figuraba como ejemplo. Si la viga no se puede armar, sale `avisos.aviso` («No se puede editar el armado»). Los errores de edición van al pie de la ventana con «✕», como en *Columna*.
- **Doble clic en el panel de U7.** En una viga abre el armado, que ya trae sus verificaciones con el artículo; en una columna sigue abriendo las verificaciones.

## Documentación actualizada

- `docs/ESTADO.md`:
  - entrada del editor y U7 al día;
  - pedido del coordinador: M2, M4 y M5 de la Idea 5 hechos en el PR 130, y «M30 hecho (calco, entrada 2026-12-08-04); el reconocimiento espera C13»;
  - cantidad de íconos.
- `docs/formato-nrv.md`: §3.1, §4i nuevo, árbol del ZIP, §8 y §9.
- `docs/contrato-datos.md`: funciones de armado e historial.
- `docs/interfaz.md`: zona 2, *Editar armado*, y zona 10, *Armado de viga*.
- `docs/iconos.md` y la lámina.
- `docs/glosario.md`: armado, positiva y negativa, montaje, refuerzo, marca, capa, envolvente desplazada y corte.
- `docs/hoja-de-ruta.md`: U7 menciona el editor.
- `tests/datos/nrv/README.md`.
- README, CONTRIBUTING y AGENTS.md no cambian: no hay comandos ni reglas nuevas.

## Pendiente y problemas conocidos

- **Revisión de un ingeniero.** Todo el módulo de diseño es experimental y espera esa revisión. Hay que mirar en especial los factores de gancho del lado seguro y la regla de corte de negativas de la propuesta.
- **Fuera de alcance:**
  - columnas;
  - flechas y torsión (la torsión solo se avisa);
  - empalmes;
  - armadura de piel;
  - estribos con ganchos sísmicos;
  - planillas de doblado.
- **La propuesta no corrige el anclaje.** Si un gancho no entra en la columna, no cambia a más barras de menor diámetro: lo hace quien edita.
- **Resaltado al elegir.** El resaltado de la viga bajo el mouse está solo en la planta. En el 3D cambia el cursor y la elección funciona, pero sin resaltado.
- **Doble clic en la planta.** El doble clic sobre una viga de la planta en Dimensionamiento todavía no abre el armado. Por ahora se usa el botón o el panel.

## Para quien siga

- Empezar por `nervi_core::diseno::armado::calcular` y `nervi.design.armado.proponer_armado`.
- La ventana está en `nervi.gui.armado`, con el estado de edición en `EditorArmado` separado de los widgets. La maqueta y su LEEME están en los archivos del proyecto, `gui/armado/`.
- Para sumar un tipo de barra hay que tocar `formato.armados.TIPOS`, `design.armado.CARA`, `CANTIDAD_MINIMA` y `NOMBRES_TIPO`, y las herramientas de la ventana.
