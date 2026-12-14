# 2026-12-14-02 · Sitio: visor en carrusel y patrón de isotipos en la portada

- **Agente:** Claude (Opus 5.5)
- **Pedido por:** Jerónimo Bareiro
- **Rama / PR / commit:** `claude/project-thread-mp9i7u`
- **Fase de la hoja de ruta:** comunidad y difusión (sitio público); no avanza una fase del motor.

## Qué se pidió

Actualizar la web de Nervi con el estado actual del proyecto, cambiar la captura fija de la portada por un visor en carrusel con todas las vistas que tiene hoy la aplicación y sumar a la vista inicial el patrón de isotipos de la pantalla de carga.

## Qué se hizo

- **Patrón de la portada** (`sitio/js/portada.js`, `sitio/estilos/nervi.css`): el triángulo de 21 isotipos de la pantalla de carga (6 filas, la fila f con 6 − f, paso de 48 × 56 px, isotipo de 30 px), con la geometría de `docs/marca/nervi-isotipo.svg` y la misma aparición: contornos tenues desde el inicio y, por diagonales desde la esquina y de a uno cada 110 ms, trazo azul en 0,45 s, relleno en 0,4 s desde los 0,4 s y trazo que se apaga. La opacidad de cada isotipo baja de 0,95 a 0,45 al alejarse de la esquina. Tonos de la carátula en el tema claro y cian `#00E5FF` en el oscuro. Con `prefers-reduced-motion` se ven rellenos sin animación. A la derecha va el rótulo como en la pantalla de carga: sobretítulo "Análisis y diseño estructural" en azul espaciado, logotipo, lema, texto y botones alineados a la derecha. En el teléfono el patrón queda chico y tenue arriba a la izquierda.
- **Visor en carrusel** (portada en los cuatro idiomas): diez láminas en el orden de las etapas, cada una en tema claro y nocturno con su etapa, título y una oración: planta del edificio, edificio en 3D con el cubo de vistas, ventana *Columna* de varios tramos, reparto de losas a vigas, momentos del edificio en 3D, deformada, pórtico plano, análisis dinámico (modo 2 con el espectro), dimensionamiento de hormigón armado (viga elegida con sus verificaciones) y memoria en PDF (carátula y resultados). Arriba, las etapas *Modelo › Cargas › Cálculo › Dimensionamiento › Memoria* llevan a su primera lámina; abajo, flechas y contador «n de 10». Se desliza con el dedo, con las flechas del teclado, Inicio y Fin. Sin JavaScript es una tira que se desliza (scroll-snap) y todas las láminas se pueden ver.
- **Capturas propias** en `sitio/img/visor/` (WebP, 1440 × 900, 1,5 MB las 20), sacadas de la ventana real con `scripts/capturas_sitio.py` (nuevo): arma un edificio de 3 × 2 vanos con vigas y losas automáticas y un pórtico plano de tres vanos y cuatro niveles, abre cada vista sin pantalla (con Xvfb y Mesa para el visor 3D) y exporta la memoria a PDF. Se borran `sitio/img/interfaz-claro.png` e `interfaz-oscuro.png`, que ya no usa ninguna página.
- **Textos de la portada** (es, en, pt, ru): el párrafo de entrada dice que Nervi modela edificios y estructuras de barras, los calcula en 3D y dimensiona el hormigón armado con memoria en PDF; el aviso de versión preliminar suma el modelo del edificio; *Qué hace hoy* suma las vigas continuas del edificio sobre la envolvente 3D (C5, tanda 2b, sin interfaz todavía), la grilla de ejes, vigas y losas automáticas, revisión de geometría y columnas de varios tramos, brazos rígidos, diafragma y vínculos del modelo generado, el calco DXF, las etapas de la interfaz y un punto "Rápido y seguro" (cálculo en Rust sin código `unsafe`, misma exactitud en cada optimización, edificio de 20 pisos en menos de medio segundo).
- **Colores del sitio alineados con `estilo.py`**: acento `#2563EB` y botón principal negro `#14171C` en el claro (tema A · Claro preciso) y botón azul `#3B82F6` en el oscuro (B · Nocturno Nervi), como el botón primario de la interfaz. Los enlaces del oscuro siguen en `#93C5FD` para leerse bien sobre el fondo.

## Cómo se verificó

- `python scripts/construir_sitio.py` arma los cuatro idiomas sin errores. Capturas con Playwright de la portada en 1440 × 900 (claro y oscuro, a mitad de la animación y al terminar), del visor al elegir la etapa *Cálculo* y en un teléfono de 390 px. La consola solo muestra los recursos de CDN que la red del entorno no deja bajar (KaTeX).
- `ruff check` y `ruff format --check` del script nuevo. No cambia código de `python/` ni de `crates/`, así que no hace falta el banco de tiempos.
- Las afirmaciones nuevas del sitio salen de `docs/ESTADO.md` (vigas continuas, columnas de varios tramos, 0,44 s del edificio de 20 pisos) y de que `crates/` no tiene bloques `unsafe`.

## Decisiones tomadas

- El patrón se dibuja en el navegador desde la geometría del isotipo (126 polígonos) en vez de una imagen: pesa menos, se ve nítido en cualquier pantalla, toma los colores del tema y permite la misma animación de la pantalla de carga.
- El carrusel no avanza solo: lo maneja quien lee, para no mover la página mientras se lee la leyenda y por accesibilidad.
- No se muestra el armado de vigas (Idea de la bitácora con maqueta) ni las vigas continuas del edificio en la interfaz, porque todavía no están en la ventana: el visor muestra solo lo que la aplicación hace hoy.

## Documentación actualizada

- `sitio/index.md` y `sitio/idiomas/{en,pt,ru}/index.md` (portada), `docs/ESTADO.md` (línea del sitio), `CONTRIBUTING.md` §Documentación al día (regenerar las capturas del visor con `scripts/capturas_sitio.py` cuando cambia una vista). README, hoja de ruta y documentación técnica no cambian: no cambia lo que Nervi hace.

## Firma (DCO)

- Jerónimo Bareiro autorizó por escrito en el hilo del proyecto (14/12/2026) que el agente agregue su firma `Signed-off-by` a los commits de este trabajo; se usó su correo `noreply` de GitHub.

## Pendiente y problemas conocidos

- Al abrir sin pantalla la vista 3D del edificio en la etapa Modelo, el edificio queda muy chico aunque se encuadre (el script acerca 9 veces para la captura). No se comprobó si pasa también con pantalla; vale la pena mirarlo.
- Las capturas se regeneran a mano cuando cambia una vista; no hay control en el CI.

## Para quien siga

- Para sumar una lámina: agregar la vista en `VISTAS` de `scripts/capturas_sitio.py`, sacar sus capturas y sumar la `<figure>` en la portada de los cuatro idiomas.
