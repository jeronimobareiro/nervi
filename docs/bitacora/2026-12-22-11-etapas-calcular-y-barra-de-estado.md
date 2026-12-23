# 2026-12-22-11 · Flechas entre etapas, Calcular con estado y barra de estado con unidades y normas

- **Agente:** Claude (Opus 5.6)
- **Pedido por:** Jerónimo Bareiro
- **Rama / PR / commit:** `claude/project-thread-cvdtix`
- **Fase de la hoja de ruta:** línea Interfaz; primera de siete tandas de la revisión de usabilidad del 22/12/2026

## Qué se pidió

Revisar la usabilidad de Nervi para un ingeniero civil que no programa y aplicar en tandas la maqueta aprobada (`nervi/gui/usabilidad/` en los archivos del proyecto). Esta tanda reúne las propuestas A (etapas), B (*Calcular*) y G (barra de estado).

## Qué se hizo

- `gui/controles.py` (nuevo): `FlechaEtapa`, `PuntoEstado`, `BotonCalcular`, `BotonPie` y `EstadoCalculo` con sus textos y colores.
- `gui/ventana.py`: flechas en lugar de los puntos entre etapas, con el avance en el acento; *Calcular* con nombre, estado y F5; en la barra de estado, el punto del cálculo y los botones de unidades y de normas, que abren *Configuración del proyecto* en su apartado. Con la ventana angosta se pliegan y el estado se lee entero. Todo va en un solo control (`Ventana.pie`), porque `QStatusBar` oculta y muestra sus piezas con cada mensaje.
- `gui/ajustes.py`: *Configuración del proyecto › Unidades* de un edificio muestra kN y la longitud de su modelo físico, sin dejar cambiarlas. Antes ofrecía las del modelo de barras, que en un edificio no tienen efecto.
- `gui/estilo.py`: token `pendiente` y estilo `pie`.

## Cómo se verificó

- `tests/test_gui_controles.py` (nuevo): avance y color de las flechas, los cuatro estados de *Calcular*, su ancho fijo, la versión compacta, a dónde llevan los botones de la barra de estado y que un mensaje no se encime con ellos. `tests/test_gui_ventana_chica.py` sigue en verde: el mínimo de la ventana no sube.
- Suite completa, `ruff` y `mypy`. No cambia ningún cálculo, por eso no hace falta el banco de tiempos.

## Decisiones tomadas

- *Calcular* lleva nombre como excepción a P5: es la acción más usada y no debería depender de reconocer un triángulo. Las etapas siguen solo con ícono, por pedido de Jerónimo.
- La flecha es la candidata 2 con avance, elegida por Jerónimo entre 18.
- El ámbar del punto es un token propio (`pendiente`) y no `negativo`: falta calcular, no hay un error.
- El edificio dice «m · kN · MPa» en vez de «m · mm · MPa»: son las unidades de los resultados que se leen.
- Firma DCO: el 23/12/2026 a las 12:31 UTC, Jerónimo Bareiro autorizó por escrito en el hilo («Firmalo por mi») que el agente firme en su nombre, y precisó en la tarjeta que es solo para esta tanda («Firmá solo esta tanda») (`AGENTS.md` §3.5). Se firmó como `Jerónimo Bareiro <345933350+bareirojero@users.noreply.github.com>`.

## Documentación actualizada

- `docs/interfaz.md` (zonas 1 y 9, P5 y registro), `docs/diseno-interfaz.md`, `docs/ESTADO.md` y `docs/img/barra-titulo.png`. README, sitio y hoja de ruta no cambian: no describen estos controles.

## Pendiente y problemas conocidos

- Faltan seis tandas: riel y menús con modo guiado y experto; listas; barra única e íconos de elementos; Propiedades y tablas; resultados en planta y envolvente; pantalla de inicio.

- Ya pasaba en main: al abrir la ventana directamente con un edificio, la barra de dibujo no se ve hasta cambiar de etapa. Se corrige en la tanda de la barra única, que rehace esa barra.

## Para quien siga

- Leer `LEEME.md` de la carpeta de la maqueta. Los controles con estado nuevos van en `gui/controles.py`.
