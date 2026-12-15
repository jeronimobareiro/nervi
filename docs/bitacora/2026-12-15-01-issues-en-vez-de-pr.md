# 2026-12-15-01 · Plantillas de issues y regla para lo que detecta una IA

- **Agente:** Claude (Opus 5.5)
- **Pedido por:** Jerónimo Bareiro (15/12/2026)
- **Rama / PR / commit:** `claude/project-thread-4t9c54`
- **Fase de la hoja de ruta:** transversal (proceso de aportes). No cambia la hoja de ruta.

## Qué se pidió

Otra forma de que las IA y los usuarios detecten problemas y propongan ideas, en vez del mecanismo del PR #142 (informe de brechas con sondas que ponían en rojo la CI de otros PR). Cerrar ese PR sin unir y pasar cada faltante de su informe a su propio issue.

## Qué se hizo

- `.github/ISSUE_TEMPLATE/`: tres formularios nuevos, *Algo falla* (etiqueta `error`: pasos, caso mínimo, resultado esperado con su fuente, versión), *Le falta a Nervi* (etiqueta `faltante`: caso de ejemplo, recurso provisorio, impacto, norma) e *Idea* (etiqueta `propuesta`), los tres con la pregunta de quién lo detectó. `config.yml` apaga los issues en blanco y enlaza a Discussions y a `SECURITY.md`. Reemplazan a `error.md` y `propuesta.md`.
- `.github/hoja-de-ruta.json`: etiquetas `faltante` y `detectado-por-ia`.
- `AGENTS.md` §2 y §4 y `CONTRIBUTING.md` (§Formas de aportar y §Usar IA para contribuir): lo que una IA detecta por su cuenta va a un issue con `detectado-por-ia`, uno por cosa, y no a un PR; el PR llega cuando la persona prioriza el issue. La hoja de ruta y las secciones *Próximos pasos sugeridos* y *Decisiones abiertas* de `docs/ESTADO.md` cambian solo con su visto bueno.
- Fuera del repositorio: el PR #142 se cerró sin unir. Sus faltantes quedaron en los issues #144 a #161 y en comentarios en #9, #75, #78, #80, #86, #89, #93 y #101, con tres correcciones al informe: en la franja de escalera llegan 5 kN/m a la viga del borde (10 kN/m es el total), los ábacos se extienden 0,16 de la luz a cada lado de la columna, y el control global es 17 160 contra 17 830 kN.

## Cómo se verificó

- Los formularios se cargaron con un lector YAML; `hoja-de-ruta.json` con `json`.
- `python scripts/verificar_bitacora.py origin/main`.
- No toca código: no hace falta correr el motor ni la interfaz.

## Decisiones tomadas

- **Firma DCO:** Jerónimo Bareiro autorizó por escrito, en el hilo del proyecto el 15/12/2026 («firmalo»), que el agente agregue su `Signed-off-by` (con su correo `noreply` de GitHub) al commit de este PR.
- Se descartó el mecanismo de sondas en la CI: ponía en rojo PR ajenos cuando Nervi ganaba una capacidad y dependía de nombres internos.
- Los faltantes que ya tenían un issue fueron a un comentario ahí, no a un issue duplicado.
- Los issues nuevos no llevan etiqueta de fase, para no asignarlos a un hito de la hoja de ruta sin el visto bueno de la persona.
- Las ideas abiertas van a GitHub Discussions; habilitarlo es un ajuste del repositorio que hace quien lo administra.

## Documentación actualizada

- `AGENTS.md`, `CONTRIBUTING.md` y `docs/ESTADO.md` (cabecera y *En curso o bloqueado*). La plantilla de PR, el README y el sitio no hablan de cómo se reportan errores, así que no cambian.

## Pendiente y problemas conocidos

- Discussions quedó habilitado por la persona el 15/12/2026.
- Las etiquetas `faltante` y `detectado-por-ia` se crearon a mano en GitHub; el flujo *Organizar hoja de ruta* las mantiene desde `hoja-de-ruta.json` al unir.

## Para quien siga

- Antes de abrir un issue, buscá si ya existe uno y comentá ahí.
- Los issues `detectado-por-ia` esperan que la persona los priorice: no los tomes sin eso.
