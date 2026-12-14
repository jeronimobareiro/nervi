## Qué cambia

## Fuente de las fórmulas

<!-- Norma con edición y artículo, libro con página o derivación. Escribí "no aplica" si no hay fórmulas nuevas. -->

## Verificación

<!-- Pruebas agregadas y contra qué se comparan. -->

## Rendimiento

<!-- Si el cambio toca cálculo: tiempo del pórtico de referencia antes y después (`python scripts/medir_diseno.py`). Escribí "no aplica" si no toca cálculo. -->

## Documentación actualizada

<!-- Archivos informativos actualizados en este PR (README y traducciones, CONTRIBUTING.md, AGENTS.md, docs/ESTADO.md, hoja de ruta, sitio, docs técnicos), o por qué no hizo falta. Ver CONTRIBUTING.md §Documentación al día. -->

## Interfaz

<!-- Si toca python/nervi/gui/, completá la lista de control de la guía de interfaz (docs/interfaz.md). Si no, escribí "no aplica". -->

- [ ] Lo nuevo está en una zona y una etapa de `docs/interfaz.md` y lo sumé a su registro de herramientas e íconos (o lo quité, si se fue).
- [ ] Lo que depende de la etapa está declarado en `etapas.py` y se ve solo en su etapa; solo Modelo y Cargas editan.
- [ ] Usa un patrón de interacción de la guía (P1 a P8): Esc cancela, una sola elección, cada cambio es un Ctrl+Z.
- [ ] Los botones de las barras van solo con ícono del catálogo, con nombre y atajo en la ayuda emergente y el nombre accesible.
- [ ] Toma su estilo de `estilo.py` en los dos temas y, si cambia el diseño, mostré antes una muestra visual.
- [ ] No sube el mínimo de la ventana (`tests/test_gui_ventana_chica.py`).
- [ ] Si dibuja elementos, deformadas o diagramas, sigue la convención técnica de la profesión antes que los colores de Nervi (`docs/interfaz.md` P10).
- [ ] Si avisa algo a la persona, usa un mecanismo de `docs/interfaz.md` §3.1, o el nuevo tiene el visto bueno del responsable y quedó en esa tabla (P9).
- [ ] Actualicé `docs/interfaz.md`, `docs/diseno-interfaz.md` y `docs/iconos.md` si cambian.

## Lista de control

- [ ] Los commits están firmados (`git commit -s`, ver CONTRIBUTING.md).
- [ ] Agregué una entrada en `docs/bitacora/` y actualicé `docs/ESTADO.md`, o pido ayuda para hacerlo.
- [ ] Actualicé en este mismo PR la documentación que el cambio deja desactualizada (README y traducciones, CONTRIBUTING, AGENTS, hoja de ruta, sitio, docs técnicos).
- [ ] Si toca cálculo que recorre barras, nudos, combinaciones o puntos, está en Rust con la misma API de Python, medí el tiempo antes y después y da exactamente los mismos resultados (`scripts/medir_diseno.py --comparar`, sin bajar tolerancias).
- [ ] Usa Rust y Python de forma segura e idiomática (CONTRIBUTING.md §Rust y Python seguros): sin `unsafe`, sin `unwrap`/`expect`/`panic` ni `as` con pérdida en producción, sin excepciones tragadas, con tipos. Si hay un `#[allow]` o `# noqa` nuevo, lo justifico acá.
- [ ] Si toca la interfaz, usa el sistema de diseño de `estilo.py` en los dos temas y, si cambia el diseño, mostré antes una muestra visual.
- [ ] Si toca la interfaz, completé la sección **Interfaz** de arriba.
- [ ] No incluye código, texto de normas ni gráficos de terceros con derechos incompatibles.
- [ ] Si es un módulo normativo, queda marcado como experimental hasta la revisión de un ingeniero.
