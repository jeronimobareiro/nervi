# 2026-12-29-01 · Estado de los hitos al día en la hoja de ruta

- **Agente:** Claude (Opus 5.5)
- **Pedido por:** Jerónimo Bareiro
- **Rama / PR / commit:** `claude/project-thread-8n9ju1`
- **Fase de la hoja de ruta:** ninguna (solo documentación)
- **Firma DCO:** la agrega Claude en nombre de Jerónimo Bareiro, con su correo `noreply` de GitHub, por su autorización escrita en el hilo del pedido ("Firmala por mi", 29/12/2026), según AGENTS.md §3.5.

## Qué se pidió

En la revisión general de la app del 29/12/2026 apareció que la tabla de hitos de la hoja de ruta seguía con el estado del 24/11/2026 y que el encabezado de `docs/ESTADO.md` no nombraba las entradas 2026-12-28-05 y 2026-12-28-06. La persona pidió ponerlos al día ("Hacelo porfa").

## Qué se hizo

- `docs/hoja-de-ruta.md`, tabla de hitos: la columna pasa a "Estado al 29/12/2026". Se actualiza el estado de la Fase 3 (CIRSOC 201-2005 en la capa de normas), la Fase 5 (dibujo con el mouse), la Fase 7 (modelo físico, dibujo y modelo de cálculo generado), la Fase 8 (cargas por uso y predimensionado) y la Fase 9 (barras de acero según AISC 360-22). Se toma lo que ya registraban `docs/ESTADO.md` y las entradas de la bitácora. No cambian las fases, los horizontes, las dependencias ni las prioridades.
- `docs/ESTADO.md`: el encabezado nombra esta entrada y las 2026-12-28-05 y 2026-12-28-06.

## Cómo se verificó

- `python scripts/verificar_bitacora.py origin/main` en verde.
- Cada estado nuevo de la tabla se contrastó con la sección *Qué funciona* de `docs/ESTADO.md` y con sus entradas de bitácora.

## Decisiones tomadas

- Solo se cambió la columna de estado. Los horizontes tentativos y el orden quedan como los dejó la persona.

## Documentación actualizada

- `docs/hoja-de-ruta.md` (tabla de hitos) y `docs/ESTADO.md` (encabezado). README, CONTRIBUTING, AGENTS.md y el sitio no cambian, porque no cambia lo que Nervi hace ni cómo se trabaja.

## Pendiente y problemas conocidos

- `.github/hoja-de-ruta.json` no lleva estados, así que no hizo falta cambiarlo.
- Otros hallazgos de la revisión: hay 48 módulos en la lista de deuda de mypy y 27 archivos en la deuda de anotaciones de `pyproject.toml`, 22 issues `detectado-por-ia` abiertos sin priorizar y 15 TODO o FIXME en el código.

## Para quien siga

- Al cerrar un hito o cambiar el estado de una fase, actualizar también esta tabla. Si no se actualiza, vuelve a quedar atrasada.
