# 2026-12-04-08 · Idea 5, tanda 5: elegir por filtro, mover y copiar

- **Agente:** Claude (Claude Code, Opus 5.5)
- **Pedido por:** Jerónimo Bareiro
- **Rama / PR / commit:** `claude/project-thread-ukw9ty` (PR nuevo después del #129)
- **Fase de la hoja de ruta:** tarea U8 (Idea 5, *Modelo esencial*)

## Qué se pidió

Seguir con las tandas de la Idea 5 según la muestra aprobada el 04/12/2026 (carpeta `nervi/gui/modelo-esencial/` de los archivos del proyecto): elegir por filtro (M2), mover (M4) y copiar (M5).

## Qué se hizo

- **API**:
  - `nervi.seleccion.filtrar(mf, lista, piso, seccion, material)` da los elementos de un tipo que cumplen todo lo indicado. Con `piso=None` busca en todos los pisos.
  - `ModeloFisico.mover(elementos, dx, dy)` traslada columnas, vigas, losas, muros y ejes en planta.
  - `ModeloFisico.copiar(elementos, dx, dy, veces)` deja copias trasladadas `k·(dx, dy)` y devuelve las nuevas. Los ejes copiados llevan prima (`A'`), porque los ejes no repiten nombre.
  - Las dos funciones cambian todo o nada.
- **Ventana**:
  - *Mover* y *Copiar* van en la barra de dibujo del edificio, aparte, solo con ícono, y actúan sobre lo elegido (P1).
  - Se trabaja con un punto base y un destino, con los enganches y la entrada numérica de siempre. Mientras se busca el destino, lo elegido se ve allí a trazos.
  - *Mover* es un Ctrl+Z y vuelve a Seleccionar con lo movido elegido. *Copiar* deja una copia por clic desde el mismo punto base, hasta Esc.
  - Sin nada elegido, avisa en la barra de estado con «✕» (mecanismo aprobado en §3.1) y vuelve a Seleccionar.
  - *Elegir por filtro* va al pie de Propiedades en Modelo, sin elemento elegido o con varios: tipo, sección, material, pisos y *Elegir N vigas*.
- **Íconos**: `mover`, `copiar` y `filtro` pasan a estar en uso; se regeneró la lámina.

## Cómo se verificó

- `tests/test_seleccion.py`: `filtrar` por piso, sección y material, con sus errores; `mover` y `copiar` con columnas, vigas, losas y ejes, ida y vuelta al mismo modelo, nombres con prima y errores.
- `tests/test_gui_editar.py` (4 pruebas):
  - *Elegir por filtro* con la cuenta en el botón;
  - *Mover* con vista previa, un Ctrl+Z y lo movido elegido;
  - *Copiar* dos veces seguidas;
  - *Mover* sin nada elegido, que avisa.
- `tests/test_iconos.py` y el resto de la suite siguen pasando.
- Rendimiento: mover y copiar recorren solo los elementos elegidos y validan una vez, como `editar_varios`. No hay cálculo nuevo que recorra el modelo entero y no cambia ningún resultado existente.
- Capturas de la ventana real en los dos temas: `nervi/gui/modelo-esencial/implementada-*-mover.png` e `implementada-*-filtro.png` (archivos del proyecto) y `docs/img/mover.png`.

## Decisiones tomadas

- *Mover* y *Copiar* sin nada elegido no esperan a que se elija (como pide P1), sino que avisan y vuelven a Seleccionar. Así se evita mezclar en la misma herramienta los clics de elegir con el del punto base. Se puede revisar si resulta incómodo.
- *Copiar* copia en el mismo piso. Copiar a otros pisos ya lo hace el gestor de plantas, y lo harán las plantas tipo (M36).
- *Elegir por filtro* con *Todos* elige también en otros pisos: la edición de varios (M3) los cambia a todos, y al cambiar de piso la elección se suelta como siempre.
- No se agregó ningún mecanismo de aviso nuevo.
- Firma DCO: Jerónimo autorizó por escrito en el hilo del proyecto, el 08/12/2026, que se agregara su firma a los commits de este PR («Firmalo y pusheamelo»). Se usó su correo `noreply` de GitHub, el de sus firmas anteriores.

## Documentación actualizada

- `docs/interfaz.md` (zona 3 y registro), `docs/diseno-interfaz.md` (con captura), `docs/iconos.md` y la lámina, `docs/glosario.md`, `docs/ESTADO.md`, `docs/hoja-de-ruta.md` (U8), `README.md` y sus traducciones.

## Pendiente y problemas conocidos

- Tandas que siguen: medición rápida (M26), reemplazar sección o material (M37) y plantas tipo vinculadas (M36, que toca el `.nrv`).
- Mover no une lo movido con lo que queda cerca. Para eso está *Fusionar nudos cercanos* (M33).

## Para quien siga

- `DibujoEdificio.TRANSFORMAR` lista las herramientas que actúan sobre lo elegido con punto base y destino; una nueva (por ejemplo, espejar) entra ahí.
