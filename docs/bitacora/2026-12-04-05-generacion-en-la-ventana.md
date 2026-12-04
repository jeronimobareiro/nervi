# 2026-12-04-05 · Idea 5, tanda 2: grilla de ejes, vigas y losas automáticas en la ventana

- **Agente:** Claude (Claude Code, Opus 5.5)
- **Pedido por:** Jerónimo Bareiro
- **Rama / PR / commit:** `claude/project-thread-ukw9ty` (mismo PR que la tanda 1, #127)
- **Fase de la hoja de ruta:** tarea U8 (Idea 5, *Modelo esencial*); Fase 7 (#73)

## Qué se pidió

Con la muestra visual del Modelo esencial aprobada por Jerónimo el 04/12/2026 ("Super bien, aprobado"; carpeta `nervi/gui/modelo-esencial/` de los archivos del proyecto), llevar a la ventana las herramientas de generación automática de la tanda 1 (M14, M15 y M16).

## Qué se hizo

- **Catálogo de íconos**: 9 íconos nuevos de la muestra (`grilla_ejes`, `vigas_auto` y `losas_auto` en uso; `mover`, `filtro`, `revision_geometria`, `fusionar`, `planta_tipo` y `reemplazar` reservados para las tandas que siguen), con la lámina regenerada (`scripts/lamina_iconos.py`) y `docs/iconos.md`.
- **Barra de dibujo del edificio** (`gui.dibujo.HERRAMIENTAS`): *Grilla de ejes*, *Vigas automáticas* y *Losas automáticas* después de *Muro*, separadas por un espacio, solo con ícono (etapa Modelo).
- **Vigas y losas automáticas** (`DibujoEdificio.previa`, `agregar_automaticos`): sin enganche ni clics; la planta muestra lo que se agregaría en el piso que se ve y el panel de la herramienta lleva sección o espesor, material y *Agregar N vigas/losas* (o Enter). Un solo Ctrl+Z por generación; después vuelve a Seleccionar. Si no hay nada que agregar, el botón queda apagado y Enter avisa en la barra de estado con «✕» (mecanismo ya aprobado de `docs/interfaz.md` §3.1).
- **Ventana emergente *Grilla de ejes*** (módulo nuevo `gui.generacion`, patrón P3): cantidad, separaciones (un valor para todos, uno por vano o `n*s`) y primer nombre de los ejes verticales y horizontales, origen y vuelo; vista previa en la planta mientras se escribe; *Aceptar* agrega todo en un Ctrl+Z, *Cancelar* no cambia nada. Un valor que no se entiende deja el motivo en el `aviso` de la ventana y apaga *Aceptar* (P7).
- `nervi.generacion` suma `tramos_vigas`, `contornos_losas` y `ejes_grilla` para las vistas previas (las mismas cuentas que agregan).

## Cómo se verificó

- `tests/test_gui_generacion.py` (5 pruebas): botones solo con ícono y nombre en la ayuda; grilla con vista previa, error y un Ctrl+Z; Cancelar no cambia nada; vigas y losas automáticas con el botón y con Enter, un Ctrl+Z cada una, botón apagado y aviso cuando no hay nada; lectura de separaciones y nombres.
- `tests/test_iconos.py` (los íconos en uso son los de la aplicación y la guía lista todo el catálogo) y `tests/test_gui_ventana_chica.py` (no sube el mínimo de la ventana) siguen en verde.
- Capturas de la ventana real en los dos temas en `nervi/gui/modelo-esencial/implementada-*.png` (archivos del proyecto) y en `docs/img/generacion-*.png`.
- Rendimiento: no hay cálculo nuevo; la vista previa usa las funciones de Rust de la tanda 1 y se calcula una vez por cambio del modelo.

## Decisiones tomadas

- *Vigas automáticas* y *Losas automáticas* son herramientas de la barra con panel propio (P1) en vez de botones que actúan al instante: así se ve antes qué se va a agregar, como en la muestra aprobada.
- La opción de la muestra "P2, P3, P4 (tipo A)" en el panel espera las plantas tipo vinculadas (M36); por ahora se genera en el piso que se ve.
- No se agregó ningún mecanismo de aviso nuevo.

## Documentación actualizada

- `docs/interfaz.md` (zonas 3 y 10 y registro de herramientas), `docs/diseno-interfaz.md` (generación automática con captura), `docs/iconos.md` y la lámina, `docs/ESTADO.md`, `docs/hoja-de-ruta.md` (U8), `README.md` y sus traducciones. El sitio no cambia: lista las metas, no las herramientas.

## Pendiente y problemas conocidos

- Tandas que siguen: revisión de geometría y fusionar nudos (M32, M33, en Rust), edición (M1 a M5), medición rápida (M26), plantas tipo vinculadas (M36, toca el `.nrv`) y reemplazar sección o material (M37).

## Para quien siga

- La muestra aprobada (`gen.py` en `nervi/gui/modelo-esencial/`) dice dónde va cada herramienta que falta.
