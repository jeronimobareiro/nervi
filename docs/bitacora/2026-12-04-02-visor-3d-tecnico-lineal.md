# 2026-12-04-02 · Visor 3D en estilo técnico lineal (Idea 9, opción A)

- **Agente:** Claude (Opus 5.5)
- **Pedido por:** Jerónimo Bareiro
- **Rama / PR / commit:** `claude/project-thread-skzzr5`
- **Fase de la hoja de ruta:** Fase 5 · Interfaz gráfica (#30, visor 3D)

## Qué se pidió

Aplicar la Idea 9 de la bitácora de ideas: que el 3D deje de verse "de caricatura" y tome el estilo A · Técnico lineal de la maqueta `gui/visor-3d-estilos/` para los elementos sin dimensionar, con la misma tipografía que la vista de frente. El estilo B (Sólido CAD, para los elementos ya dimensionados) espera a la etapa Dimensionamiento.

## Qué se hizo

- `python/nervi/gui/vista3d.py`: `dibujar` pasa al estilo A, todo sin luces y sin tubos ni esferas. Barras de 2,2 px; nudos como cuadraditos huecos (borde y relleno en dos capas de puntos cuadrados); apoyos como símbolos de línea (`_apoyos`: placa con rayado, pirámide y pirámide sobre placa); cargas finas (`_flechas`: cuerpos como segmentos, puntas como conos chicos en un solo glifo, línea que une las colas de cada distribuida y rótulo «q = …» o «P = …»); diagramas con relleno al 10 %, contorno de 1,3 px y ordenadas; deformada discontinua (`trazos`, que corta las líneas en rayas con `numpy` porque VTK no dibuja líneas discontinuas con OpenGL moderno); ejes de proyecto con burbujas (`_ejes_proyecto`). Las medidas quedan como constantes del módulo (`ANCHO_BARRA`, `LADO_NUDO`…).
- Tipografía: los rótulos de VTK (`_rotulos`) usan el archivo de la fuente de la interfaz (`archivo_fuente`, con `fc-match` o el registro de Windows) a 8 pt en píxeles (`Vista3D.tam_texto`). La etiqueta del diagrama sale de VTK y pasa a un `QLabel#etiqueta_lienzo` (regla nueva en `estilo.qss`) abajo a la izquierda, igual a la de la vista de frente, con la notación «Momento [kN·m] · …». `capturar` la dibuja con VTK con el mismo marco (`_texto_etiqueta`).
- La ayuda de navegación ya no flota abajo a la derecha (chocaba con la brújula y la guía dice que nada más flota sobre el dibujo): `Ventana.mostrar_vista` la muestra 8 s en la barra de estado al pasar a 3D.
- `python/nervi/gui/escena3d.py`: `ordenadas` arma el rayado de los diagramas cada `PASO_ORDENADAS` (0,5 m en la unidad del modelo) para todas las barras juntas con `numpy`, con el signo de cada una; `Flecha.barra` para unir y rotular las distribuidas (las de dos barras que llegan al mismo nudo ya no se suman en una flecha); `Escena.unidades`, `Escena.ejes_proyecto` (del modelo físico, a la altura del terreno) y `Escena.dimensionadas` con `ESTILOS`, preparados para el estilo B.
- `tests/test_vista3d.py`: 7 pruebas nuevas (ordenadas y su signo en el pórtico y el edificio, ejes de proyecto, distribuidas por barra, trazos discontinuos, flechas y rótulos, dibujo sin luces ni esferas, etiqueta chica y ayuda en la barra de estado).

## Cómo se verificó

- `pytest`: 717 pruebas en verde con `QT_QPA_PLATFORM=offscreen` y `NERVI_EXIGIR_3D=1`. `ruff check` y `ruff format --check` en verde. No se tocó Rust.
- Tiempo (armar la escena y dibujar, mediana de 5, edificio de 6 × 6 vanos y 8 pisos de `scripts/medir_modelo_calculo.py`, 1064 barras, sin pantalla): antes 41,7 ms + 60,6 ms; después 53,5 ms + 44,5 ms. Las ordenadas suman unos 10 ms a la escena y el dibujo sin tubos ni esferas baja unos 15 ms. No cambia ningún cálculo: son solo dibujos.
- Capturas de la ventana antes y después, del pórtico de ejemplo y del edificio de ejemplo, en los dos temas (en el PR).

## Decisiones tomadas

- Etiqueta del diagrama como `QLabel` sobre el lienzo y no texto de VTK: así tiene exactamente la fuente, el tamaño y el marco de la vista de frente. Es opaca (fondo `panel`), porque un superpuesto translúcido sobre la ventana nativa de VTK no se compone bien en todas las plataformas.
- Abajo a la izquierda y no arriba como en la maqueta, porque la guía de interfaz (zona 6) pone ahí la etiqueta del piso o del diagrama, igual que la vista de frente.
- Números con el formato de la vista de frente (dos decimales y punto), no con la coma de la maqueta, para que las dos vistas digan lo mismo.
- Cargas en `texto` (casi negro) como en la maqueta aprobada, en vez del verde `ok` de antes.
- La ayuda de navegación en la barra de estado es un mecanismo visual nuevo: se consultó y Jerónimo Bareiro lo aprobó el 04/12/2026 (frente a ponerla en la ayuda emergente del botón 3D o dejarla sobre el dibujo). Quedó en la tabla de `docs/interfaz.md` §3.1.
- Las ordenadas se arman en Python con `numpy`, sin bucle por barra en el edificio: es geometría de dibujo (como el resto de `escena3d`) y el banco de tiempos muestra que no pesa.

## Documentación actualizada

- `docs/diseno-interfaz.md` §Visor: estilo A, tipografía, ayuda en la barra de estado, estilo B pendiente y capturas nuevas (`docs/img/visor-3d-tecnico-claro.png` y `-oscuro.png`).
- `docs/interfaz.md`: registro de la etiqueta del diagrama (hecho), zona 9 con la ayuda del 3D y fila nueva en la tabla de avisos §3.1 (aprobada el 04/12/2026).
- `docs/ESTADO.md`: visor 3D con el estilo A y cantidad de pruebas.
- `docs/hoja-de-ruta.md`: estado de #30.
- `docs/glosario.md`: ordenadas, trazo discontinuo y eje de proyecto.
- README, sitio y `CONTRIBUTING.md` no cambian: lo que el usuario puede hacer es lo mismo, solo cambia cómo se ve.

## Firma (DCO)

- Jerónimo Bareiro autorizó por escrito en el hilo del proyecto, el 04/12/2026, que se agregue su firma a los commits de este trabajo («Firmalo por mi»). Se usó su correo `noreply` de GitHub, el mismo de sus firmas anteriores.

## Pendiente y problemas conocidos

- Estilo B · Sólido CAD para las barras ya dimensionadas: cuando la etapa Dimensionamiento diga qué barras están dimensionadas (C5/U7), `Escena.dimensionadas` las marca y `dibujar` las extruye con su sección.
- En pantallas con escala (HiDPI) los anchos de línea de VTK son píxeles físicos, como antes de este aporte; los rótulos sí se escalan.
- En el edificio con muchas vigas los rótulos de valores se pisan (ya pasaba); conviene rotular solo los extremos de cada vano o ocultar los que se superponen.

## Para quien siga

- El estilo está en `vista3d.dibujar` y sus constantes; la geometría nueva (ordenadas, ejes de proyecto) en `escena3d`. Para el estilo B, empezar por `Escena.dimensionadas` y `escena3d.cajas`, que ya arma prismas de sección.
