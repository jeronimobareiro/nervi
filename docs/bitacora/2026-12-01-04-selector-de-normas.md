# 2026-12-01-04 · Selector de normas en la interfaz

- **Agente:** Claude (Claude Code)
- **Pedido por:** Jerónimo Bareiro
- **Rama / PR / commit:** `claude/project-thread-y7ab9e`
- **Fase de la hoja de ruta:** C2 (#20), segundo de los tres aportes de la capa de normas

## Qué se pidió

Elegir las normas del proyecto desde la interfaz, según la maqueta aprobada el 01/12/2026 (`nervi/gui/normas/` en los archivos del proyecto): un apartado *Normas* en Configuración del proyecto y el ícono con el desplegable de la norma en la barra de *Dimensionamiento*.

## Qué se hizo

- `gui/ajustes.py`: apartado **Normas** entre Unidades y Materiales, con un desplegable por familia (`combo_normas`), el ícono de la familia en la etiqueta y una marca a la derecha (`marca_norma`: *experimental* o *sin diseño todavía*). Aplicar escribe `diseno.json` → `normas`. `agregar_apartado` acepta etiquetas `(ícono, texto)`.
- `gui/ventana.py`: en la barra contextual, `ctx_norma` con el botón `norma` (solo ícono; abre Configuración › Normas) y `combo_norma`, que muestra la norma de hormigón activa y la cambia; se sincroniza con cada cambio del diseño. Visible solo en *Dimensionamiento* (`etapas.CONTROLES_BARRA`).
- `gui/diseno.py`: el rótulo "Norma ACI 318-19" del panel Diseño se quita, porque la norma ahora está en la barra.
- `gui/iconos.py`: ícono nuevo `norma` (libro con §); `hormigon` y `acero` pasan a en uso. Lámina regenerada.
- `nervi/normas.py`: se registra **ACI 318-25** (familia hormigón, sin implementar). Aparece *en preparación* y deshabilitada en los desplegables.

## Cómo se verificó

- Pruebas nuevas en `tests/test_gui.py`: el apartado Normas (valores por defecto, ACI 318-25 deshabilitada, marcas, aplicar sin cambios no agrega el módulo) y el control de la barra (solo en Dimensionamiento, sincronizado con el proyecto en los dos sentidos). `tests/test_iconos.py` suma los íconos nuevos en uso.
- `pytest` completo, con las pruebas de la interfaz: 625 en verde. `ruff` en verde.
- Capturas reales en los dos temas en los archivos del proyecto (`nervi/gui/normas/implementado/`).
- No toca cálculo: el banco de tiempos no aplica.

## Decisiones tomadas

- En acero ninguna norma tiene diseño todavía, así que el desplegable se puede usar igual (*sin diseño todavía*); en hormigón, las normas sin implementar quedan deshabilitadas para no dejar el proyecto sin diseño.
- La barra muestra solo la norma de hormigón, que es la que decide el dimensionamiento; las tres familias están en Configuración.

- **Firma DCO:** con la autorización escrita de Jerónimo Bareiro para este trabajo (hilo del proyecto, 01/12/2026, "Firmalo por mi", anotada en la entrada 2026-12-01-03), el agente agrega su `Signed-off-by` con su nombre y su correo `noreply` de GitHub.

## Documentación actualizada

- `docs/diseno-interfaz.md` (§Normas, tabla de etapas y Configuración del proyecto), `docs/normas.md`, `docs/iconos.md` y su lámina, `docs/ESTADO.md`.
- README, CONTRIBUTING, AGENTS y el sitio no cambian.

## Pendiente y problemas conocidos

- Tercer aporte: que el modelo físico genere sus combinaciones con la norma de cargas, citando ASCE 7.
- Implementar ACI 318-25. Mientras tanto, un `.nrv` que la elija (por ejemplo, escrito a mano) se abre pero no se diseña: el diseño avisa que no hay diseñadores para esa norma.

## Para quien siga

- `docs/normas.md` y `docs/diseno-interfaz.md` §Normas.
