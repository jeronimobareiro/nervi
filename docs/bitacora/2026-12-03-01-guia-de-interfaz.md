# 2026-12-03-01 · Guía de interfaz normativa

- **Agente:** Claude (Claude Code)
- **Pedido por:** Jerónimo Bareiro
- **Rama / PR / commit:** `claude/project-thread-1693qp`
- **Fase de la hoja de ruta:** transversal a la línea Interfaz (U); suma la tarea U19

## Qué se pidió

Un «mandante» que oriente cada implementación nueva de la interfaz, porque las funciones se estaban sumando de forma desordenada: una guía normativa con el mapa de zonas de la ventana por etapa, patrones de interacción únicos, un registro de herramientas e íconos y una lista de control para cada PR de interfaz.

## Qué se hizo

- `docs/interfaz.md` (nuevo): diez zonas fijas de la ventana con su regla; tabla de qué muestra cada zona en cada etapa (*Modelo › Cargas › Cálculo › Dimensionamiento › Memoria*); patrones P1 a P8; registro de herramientas, controles, superpuestos y ventanas emergentes con su zona, etapa, ícono, código y estado (hecho, aprobado, pendiente); cómo decidir dónde va algo nuevo; lista de control y cómo se cambia la guía.
- Lámina en los dos temas (`docs/img/guia-interfaz-claro.png` y `-oscuro.png`), generada con `gen.py` en la carpeta del proyecto `nervi/gui/guia-interfaz/` con los tokens de `estilo.py` y los íconos de `iconos.py`.
- Plantilla de PR: sección **Interfaz** con la lista de control de la guía (reemplaza al ítem suelto de etapas de la lista general).
- Registra en su zona, sin rediseñarlas, las Ideas 2 y 3 (hechas en la entrada 2026-12-02-02), 1, 5, 6, 8, 9, 10, 11 y 12.

## Cómo se verificó

- Solo documentación: no cambia código ni cálculo, así que no corresponde banco de tiempos. El registro se armó leyendo `etapas.py`, `ventana.py`, `dibujo.py`, `dibujo_calculo.py`, `estilo.py` e `iconos.py` en `origin/main` (con el PR #122 unido); los íconos citados existen en el catálogo, salvo `editar_armado`, marcado como nuevo.
- Lámina aprobada por Jerónimo el 03/12/2026 («Con eso estamos, escribí la guía»), después de pedir que Plantas esté también en la barra contextual de Cargas.

## Decisiones tomadas

- La guía es un archivo aparte de `diseno-interfaz.md`: la guía dice dónde va y cómo se usa; `diseno-interfaz.md`, cómo se ve. Si la guía y el código no coinciden, manda la guía o se cambia en el mismo PR.
- Las zonas son lógicas, no posiciones: la Idea 11 (Propiedades debajo del árbol) mueve el panel sin cambiar su zona.
- Cargas en distintos niveles del edificio (pregunta de Jerónimo, 03/12/2026): van en la etapa Cargas, en la planta que se ve, con Puntual, Repartida y Lineal en losa en la barra de dibujo y Plantas para cambiar de nivel. Hoy el edificio solo tiene cargas de superficie en losas, así que queda como tarea U19, detrás de las cargas sobre elementos en el modelo físico, el `.nrv` y el modelo generado.
- *Editar armado* (Idea 12) pide un ícono propio (`editar_armado`): el de *Editar* del riel es la flecha de deshacer. Se suma al catálogo con la Idea 12.
- La vista previa de propuestas de la IA y Exportar PDF quedan como transversales; Exportar PDF pasa a Memoria con la Fase 4.
- Firma DCO: el commit va con `Signed-off-by` de Jerónimo, que lo autorizó por escrito para este PR («Firmalo por mi», 03/12/2026; AGENTS.md §3.5). Se firmó con su nombre y su correo `noreply` de GitHub.

## Documentación actualizada

- `docs/interfaz.md` (nuevo) y su lámina en `docs/img/`.
- `AGENTS.md` (§1 paso 3 y regla nueva en §2), `CONTRIBUTING.md` (regla 9 y tabla de Documentación al día), `.github/pull_request_template.md` (sección Interfaz).
- `docs/diseno-interfaz.md` (remite a la guía), `docs/hoja-de-ruta.md` (U19 y nota en Interfaz), `docs/ESTADO.md`.
- README y sitio no cambian: no cambia lo que Nervi hace.

## Pendiente y problemas conocidos

- Llevar al código lo que la guía fija como norma y hoy no se cumple del todo: el título del 3D en la etiqueta chica (Idea 9) y *Mostrar* Físico, Analítico, Ambos (Idea 10).
- U19 (cargas del edificio por nivel) espera al motor.

## Para quien siga

- Antes de tocar `python/nervi/gui/`, leé `docs/interfaz.md` §5 *Dónde va algo nuevo* y actualizá el registro (§4) en el mismo PR.
